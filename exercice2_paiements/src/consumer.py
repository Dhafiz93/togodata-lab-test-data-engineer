"""Consommateur transactionnel des evenements de paiement."""

import csv
import logging
import time

from collections import Counter

from config import (
    SERVICES_FILE,
    CONSUMER_BATCH_SIZE,
    POLL_INTERVAL_SECONDS,
    LOG_LEVEL,
)

from database import get_connection
from normalizer import normalize_event, ValidationError


logging.basicConfig(
    level=LOG_LEVEL,
    format="%(asctime)s | %(levelname)s | %(message)s",
)

logger = logging.getLogger("consommateur")


# Champs utilises pour comparer deux evenements.
# La version du schema et les metadonnees techniques
# ne font pas partie de la comparaison metier.

BUSINESS_FIELDS = (
    "event_id",
    "transaction_id",
    "type_evenement",
    "horodatage_utc",
    "montant_xof",
    "devise",
    "service_code",
    "canal",
    "region",
    "motif_echec",
)


def load_services(conn):
    """Charge les services de reference dans PostgreSQL."""

    services = []

    with SERVICES_FILE.open(
        encoding="utf-8-sig",
        newline="",
    ) as fichier:

        dialect = csv.Sniffer().sniff(
            fichier.read(4096),
            delimiters=",;\t",
        )

        fichier.seek(0)

        for row in csv.DictReader(
            fichier,
            dialect=dialect,
        ):

            services.append((
                row["service_code"].strip().upper(),
                row["libelle"].strip(),
                int(row["montant_reference_xof"]),
            ))

    if not services:
        raise ValueError(
            "Referentiel des services vide"
        )

    with conn.transaction():

        with conn.cursor() as cursor:

            cursor.executemany(
                """
                INSERT INTO core.services (
                    service_code,
                    libelle,
                    montant_reference_xof
                )
                VALUES (%s, %s, %s)
                ON CONFLICT (service_code)
                DO UPDATE SET
                    libelle = EXCLUDED.libelle,
                    montant_reference_xof =
                        EXCLUDED.montant_reference_xof
                """,
                services,
            )

        rows = conn.execute(
            """
            SELECT service_code
            FROM core.services
            """
        ).fetchall()

    valid_services = {
        row["service_code"]
        for row in rows
    }

    logger.info(
        "Services de reference disponibles : %s",
        len(valid_services),
    )

    return valid_services


def fetch_pending_messages(conn, batch_size):
    """Selectionne et verrouille les messages en attente."""

    return conn.execute(
        """
        SELECT
            message_id,
            session_id,
            numero_ligne,
            contenu_brut
        FROM staging.messages_bruts
        WHERE statut = 'EN_ATTENTE'
        ORDER BY message_id
        LIMIT %s
        FOR UPDATE SKIP LOCKED
        """,
        (batch_size,),
    ).fetchall()


def update_message_status(conn, message_id, status):
    """Met a jour le statut du message brut."""

    conn.execute(
        """
        UPDATE staging.messages_bruts
        SET statut = %s,
            date_traitement = clock_timestamp()
        WHERE message_id = %s
        """,
        (status, message_id),
    )


def reject_message(conn, message_id, code, reason):
    """Enregistre un message dans la quarantaine."""

    conn.execute(
        """
        INSERT INTO quarantaine.messages_rejetes (
            message_id,
            code_rejet,
            motif_rejet
        )
        VALUES (%s, %s, %s)
        """,
        (message_id, code, reason),
    )

    update_message_status(
        conn,
        message_id,
        "REJETE",
    )


def insert_event(conn, message_id, event):
    """Insere un evenement canonique sans doublon."""

    result = conn.execute(
        """
        INSERT INTO core.evenements (
            event_id,
            message_id,
            transaction_id,
            type_evenement,
            horodatage_utc,
            montant_xof,
            devise,
            service_code,
            canal,
            region,
            motif_echec,
            schema_version
        )
        VALUES (
            %(event_id)s,
            %(message_id)s,
            %(transaction_id)s,
            %(type_evenement)s,
            %(horodatage_utc)s,
            %(montant_xof)s,
            %(devise)s,
            %(service_code)s,
            %(canal)s,
            %(region)s,
            %(motif_echec)s,
            %(schema_version)s
        )
        ON CONFLICT (event_id) DO NOTHING
        RETURNING event_id
        """,
        {
            **event,
            "message_id": message_id,
        },
    ).fetchone()

    return result is not None


def get_existing_event(conn, event_id):
    """Recupere un evenement deja enregistre."""

    return conn.execute(
        """
        SELECT
            event_id,
            transaction_id,
            type_evenement,
            horodatage_utc,
            montant_xof,
            devise,
            service_code,
            canal,
            region,
            motif_echec
        FROM core.evenements
        WHERE event_id = %s
        """,
        (event_id,),
    ).fetchone()


def events_are_identical(existing, incoming):
    """Compare les champs metier des deux evenements."""

    return all(
        existing[field] == incoming[field]
        for field in BUSINESS_FIELDS
    )


def process_message(conn, message, valid_services):
    """Normalise et traite un message individuel."""

    message_id = message["message_id"]

    try:

        event = normalize_event(
            message["contenu_brut"],
            valid_services,
        )

    except ValidationError as erreur:

        reject_message(
            conn,
            message_id,
            erreur.code,
            erreur.message,
        )

        return "REJETE"

    inserted = insert_event(
        conn,
        message_id,
        event,
    )

    if inserted:

        update_message_status(
            conn,
            message_id,
            "TRAITE",
        )

        return "TRAITE"

    existing = get_existing_event(
        conn,
        event["event_id"],
    )

    if existing is None:
        raise RuntimeError(
            "Evenement en conflit introuvable"
        )

    if events_are_identical(existing, event):

        update_message_status(
            conn,
            message_id,
            "DOUBLON",
        )

        return "DOUBLON"

    # Meme identifiant, mais contenu metier different.
    # L'evenement initial reste conserve.

    reject_message(
        conn,
        message_id,
        "DOUBLON_CONFLICTUEL",
        (
            "Un evenement possede deja cet event_id "
            "avec un contenu metier different"
        ),
    )

    return "REJETE"


def process_batch(conn, valid_services, batch_size):
    """Traite un lot dans une transaction atomique."""

    counters = Counter()

    with conn.transaction():

        messages = fetch_pending_messages(
            conn,
            batch_size,
        )

        for message in messages:

            status = process_message(
                conn,
                message,
                valid_services,
            )

            counters[status] += 1

    # Les compteurs sont retournes uniquement
    # apres validation de la transaction.

    return counters


def consume():
    """Execute la boucle de consommation."""

    logger.info("Demarrage du consommateur")

    logger.info(
        "Taille des lots : %s",
        CONSUMER_BATCH_SIZE,
    )

    logger.info(
        "Intervalle de consultation : %s secondes",
        POLL_INTERVAL_SECONDS,
    )

    totals = Counter()
    debut = time.monotonic()
    dernier_log = 0

    with get_connection() as conn:

        conn.autocommit = True

        valid_services = load_services(conn)

        try:

            while True:

                counters = process_batch(
                    conn,
                    valid_services,
                    CONSUMER_BATCH_SIZE,
                )

                nombre = sum(counters.values())

                if nombre == 0:

                    time.sleep(
                        POLL_INTERVAL_SECONDS
                    )

                    continue

                totals.update(counters)

                total = sum(totals.values())

                if total - dernier_log >= 5000:

                    logger.info(
                        "Total=%s | Traites=%s | "
                        "Doublons=%s | Rejetes=%s",
                        total,
                        totals["TRAITE"],
                        totals["DOUBLON"],
                        totals["REJETE"],
                    )

                    dernier_log = total

        except KeyboardInterrupt:

            logger.info(
                "Arret demande du consommateur"
            )

        finally:

            duree = time.monotonic() - debut

            logger.info(
                "Bilan de cette execution : %s",
                dict(totals),
            )

            logger.info(
                "Duree : %.2f secondes",
                duree,
            )


if __name__ == "__main__":
    consume()