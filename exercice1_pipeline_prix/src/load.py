import json
import logging

from collections import Counter, defaultdict
from datetime import date

from psycopg.types.json import Jsonb

from config import MARCHES_FILE, UNITES_FILE
from extract import read_csv
from transform import (
    normalize_market,
    normalize_product,
    normalize_unit,
    parse_price,
)
from quality import (
    validate_and_transform,
    is_outlier,
)

logger = logging.getLogger(__name__)


def load_references(conn):
    """Charge et normalise les referentiels."""

    markets = {}
    conversions = {}

    # Referentiel des marches
    for item in read_csv(MARCHES_FILE)["lignes"]:

        row = item["ligne_brute"]

        record = {
            "code_marche": normalize_market(
                row["code_marche"]
            ),
            "nom_marche": row["nom_marche"].strip(),
            "prefecture": row["prefecture"].strip(),
            "region": row["region"].strip(),
        }

        conn.execute(
            """
            INSERT INTO core.marches (
                code_marche, nom_marche,
                prefecture, region
            )
            VALUES (
                %(code_marche)s, %(nom_marche)s,
                %(prefecture)s, %(region)s
            )
            ON CONFLICT (code_marche) DO NOTHING
            """,
            record,
        )

        markets[record["code_marche"]] = record

    # Referentiel des conversions
    for item in read_csv(UNITES_FILE)["lignes"]:

        row = item["ligne_brute"]

        produit = (
            "*"
            if row["produit"].strip() == "*"
            else normalize_product(row["produit"])
        )

        unite = normalize_unit(row["unite"])

        quantite = parse_price(
            row["quantite_equivalente"]
        )

        unite_reference = normalize_unit(
            row["unite_reference"]
        )

        if (
            not produit
            or not unite
            or quantite is None
            or quantite <= 0
            or unite_reference not in ("kg", "litre")
        ):
            raise ValueError(
                f"Conversion invalide : {row}"
            )

        record = {
            "produit": produit,
            "unite": unite,
            "quantite_equivalente": quantite,
            "unite_reference": unite_reference,
        }

        conn.execute(
            """
            INSERT INTO core.unites_conversion (
                produit, unite,
                quantite_equivalente,
                unite_reference
            )
            VALUES (
                %(produit)s, %(unite)s,
                %(quantite_equivalente)s,
                %(unite_reference)s
            )
            ON CONFLICT (produit, unite) DO NOTHING
            """,
            record,
        )

        conversions[(produit, unite)] = record

    # Utiliser les referentiels effectivement stockes
    markets = {
        row["code_marche"]: row
        for row in conn.execute(
            "SELECT * FROM core.marches"
        ).fetchall()
    }

    conversions = {
        (row["produit"], row["unite"]): row
        for row in conn.execute(
            "SELECT * FROM core.unites_conversion"
        ).fetchall()
    }

    logger.info(
        "Referentiels charges marches=%d conversions=%d",
        len(markets),
        len(conversions),
    )

    return markets, conversions


def is_file_processed(conn, fingerprint):
    """Verifie si le contenu a deja ete traite."""

    result = conn.execute(
        """
        SELECT id
        FROM staging.ingestion_fichiers
        WHERE empreinte = %s
          AND statut = 'SUCCES'
        """,
        (fingerprint,),
    ).fetchone()

    return result is not None


def register_file(conn, file_data):
    """Enregistre le fichier dans le journal."""

    result = conn.execute(
        """
        INSERT INTO staging.ingestion_fichiers (
            nom_fichier, empreinte,
            lignes_lues, statut
        )
        VALUES (%s, %s, %s, 'EN_COURS')
        ON CONFLICT (empreinte)
        DO UPDATE SET
            nom_fichier = EXCLUDED.nom_fichier,
            date_ingestion = NOW(),
            lignes_lues = EXCLUDED.lignes_lues,
            statut = 'EN_COURS',
            message_erreur = NULL
        RETURNING id
        """,
        (
            file_data["nom_fichier"],
            file_data["empreinte"],
            len(file_data["lignes"]),
        ),
    ).fetchone()

    return result["id"]


def insert_raw_row(conn, file_id, filename, item):
    """Conserve une ligne brute dans staging."""

    result = conn.execute(
        """
        INSERT INTO staging.releves_bruts (
            fichier_id, fichier_source,
            numero_ligne, ligne_brute
        )
        VALUES (%s, %s, %s, %s)
        RETURNING id
        """,
        (
            file_id,
            filename,
            item["numero_ligne"],
            Jsonb(item["ligne_brute"]),
        ),
    ).fetchone()

    return result["id"]


def insert_rejected_row(
    conn, filename, item, raw_id, reason
):
    """Enregistre une ligne en quarantaine."""

    row = item["ligne_brute"]

    conn.execute(
        """
        INSERT INTO quarantaine.releves_rejetes (
            ligne_brute_id, fichier_source,
            numero_ligne, releve_id,
            ligne_brute, motif_rejet
        )
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (
            raw_id,
            filename,
            item["numero_ligne"],
            row.get("releve_id"),
            Jsonb(row),
            reason,
        ),
    )


def deduplicate_records(records):
    """Conserve la version valide la plus recente."""

    latest = {}
    duplicates = 0

    for entry in records:

        record = entry["record"]
        releve_id = record["releve_id"]

        previous = latest.get(releve_id)

        if previous is None:
            latest[releve_id] = entry
            continue

        duplicates += 1

        if (
            record["date_saisie"]
            > previous["record"]["date_saisie"]
        ):
            latest[releve_id] = entry

    return list(latest.values()), duplicates


def build_reference_prices(conn, records):
    """Construit les groupes mensuels par produit."""

    existing = conn.execute(
        """
        SELECT
            releve_id, produit, annee, mois,
            unite_reference, prix_unitaire_xof,
            date_saisie
        FROM core.releves_prix
        """
    ).fetchall()

    latest = {
        row["releve_id"]: row
        for row in existing
    }

    for entry in records:

        record = entry["record"]
        releve_id = record["releve_id"]

        previous = latest.get(releve_id)

        if (
            previous is None
            or record["date_saisie"]
            > previous["date_saisie"]
        ):
            latest[releve_id] = record

    groups = defaultdict(list)

    for record in latest.values():

        key = (
            record["produit"],
            record["annee"],
            record["mois"],
            record["unite_reference"],
        )

        groups[key].append(
            record["prix_unitaire_xof"]
        )

    return groups


def upsert_record(conn, record):
    """Insere ou actualise un releve valide."""

    existing = conn.execute(
        """
        SELECT date_saisie
        FROM core.releves_prix
        WHERE releve_id = %s
        """,
        (record["releve_id"],),
    ).fetchone()

    if (
        existing is not None
        and existing["date_saisie"]
        >= record["date_saisie"]
    ):
        return "IGNORE"

    columns = (
        "releve_id",
        "date_releve",
        "code_marche",
        "produit",
        "unite",
        "prix_original",
        "devise_originale",
        "prix_xof",
        "quantite_equivalente",
        "unite_reference",
        "prix_unitaire_xof",
        "enqueteur",
        "date_saisie",
        "annee",
        "mois",
        "semaine_iso",
        "region",
        "ligne_brute_id",
    )

    column_names = ", ".join(columns)

    placeholders = ", ".join(
        f"%({column})s"
        for column in columns
    )

    updates = ", ".join(
        f"{column} = EXCLUDED.{column}"
        for column in columns
        if column != "releve_id"
    )

    query = f"""
        INSERT INTO core.releves_prix (
            {column_names}
        )
        VALUES ({placeholders})
        ON CONFLICT (releve_id)
        DO UPDATE SET
            {updates},
            date_chargement = NOW()
        WHERE EXCLUDED.date_saisie
            > core.releves_prix.date_saisie
    """

    cursor = conn.execute(query, record)

    if cursor.rowcount == 0:
        return "IGNORE"

    return "UPDATE" if existing else "INSERT"


def update_ingestion_log(conn, file_id, stats):
    """Actualise les compteurs du chargement."""

    conn.execute(
        """
        UPDATE staging.ingestion_fichiers
        SET
            lignes_acceptees = %s,
            lignes_rejetees = %s,
            doublons_ecartes = %s,
            lignes_inserees = %s,
            lignes_mises_a_jour = %s,
            statut = 'SUCCES'
        WHERE id = %s
        """,
        (
            stats["accepted"],
            stats["rejected"],
            stats["duplicates"],
            stats["inserted"],
            stats["updated"],
            file_id,
        ),
    )


def process_file(
    conn, file_path, markets, conversions
):
    """Traite un fichier dans une transaction."""

    file_data = read_csv(file_path)

    filename = file_data["nom_fichier"]

    stats = {
        "read": len(file_data["lignes"]),
        "accepted": 0,
        "rejected": 0,
        "duplicates": 0,
        "inserted": 0,
        "updated": 0,
    }

    reasons = Counter()

    try:

        with conn.transaction():

            # Serialise les chargements concurrents
            conn.execute(
                "SELECT pg_advisory_xact_lock(20261216)"
            )

            if is_file_processed(
                conn, file_data["empreinte"]
            ):
                logger.info(
                    "Fichier deja traite fichier=%s",
                    filename,
                )
                return None

            file_id = register_file(
                conn, file_data
            )

            candidates = []

            # Conservation et validation des lignes
            for item in file_data["lignes"]:

                raw_id = insert_raw_row(
                    conn, file_id, filename, item
                )

                record, reason = validate_and_transform(
                    item["ligne_brute"],
                    markets,
                    conversions,
                    reference_date=date.today(),
                )

                if reason:

                    insert_rejected_row(
                        conn, filename, item,
                        raw_id, reason
                    )

                    stats["rejected"] += 1
                    reasons[reason] += 1

                    continue

                record["ligne_brute_id"] = raw_id

                candidates.append({
                    "record": record,
                    "item": item,
                    "raw_id": raw_id,
                })

            # Deduplication
            records, duplicates = deduplicate_records(
                candidates
            )

            stats["duplicates"] += duplicates

            # Groupes de reference statistiques
            groups = build_reference_prices(
                conn, records
            )

            # Detection des anomalies et UPSERT
            for entry in records:

                record = entry["record"]

                key = (
                    record["produit"],
                    record["annee"],
                    record["mois"],
                    record["unite_reference"],
                )

                if is_outlier(
                    record["prix_unitaire_xof"],
                    groups[key],
                ):

                    reason = "PRIX_ABERRANT"

                    insert_rejected_row(
                        conn,
                        filename,
                        entry["item"],
                        entry["raw_id"],
                        reason,
                    )

                    stats["rejected"] += 1
                    reasons[reason] += 1

                    continue

                action = upsert_record(
                    conn, record
                )

                if action == "INSERT":
                    stats["inserted"] += 1
                    stats["accepted"] += 1

                elif action == "UPDATE":
                    stats["updated"] += 1
                    stats["accepted"] += 1

                else:
                    stats["duplicates"] += 1

            # Verification de la coherence des compteurs
            assert stats["read"] == (
                stats["accepted"]
                + stats["rejected"]
                + stats["duplicates"]
            )

            update_ingestion_log(
                conn, file_id, stats
            )

        logger.info(
            "Chargement termine fichier=%s compteurs=%s rejets=%s",
            filename,
            json.dumps(stats),
            json.dumps(dict(reasons)),
        )

        return stats

    except Exception as error:

        logger.exception(
            "Echec du chargement fichier=%s",
            filename,
        )

        # Journalisation apres annulation de la transaction
        with conn.transaction():

            conn.execute(
                """
                INSERT INTO staging.ingestion_fichiers (
                    nom_fichier, empreinte,
                    lignes_lues, statut,
                    message_erreur
                )
                VALUES (%s, %s, %s, 'ECHEC', %s)
                ON CONFLICT (empreinte)
                DO UPDATE SET
                    statut = 'ECHEC',
                    message_erreur = EXCLUDED.message_erreur,
                    date_ingestion = NOW()
                WHERE staging.ingestion_fichiers.statut
                    <> 'SUCCES'
                """,
                (
                    filename,
                    file_data["empreinte"],
                    stats["read"],
                    str(error),
                ),
            )

        raise