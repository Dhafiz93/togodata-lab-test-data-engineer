"""Simulateur de flux de paiements avec reprise sur incident."""

import argparse
import hashlib
import logging
import time

from pathlib import Path

from config import (
    EVENTS_FILE,
    EVENTS_PER_SECOND,
    PRODUCER_BATCH_SIZE,
    LOG_LEVEL,
)

from database import get_connection


logging.basicConfig(
    level=LOG_LEVEL,
    format="%(asctime)s | %(levelname)s | %(message)s",
)

logger = logging.getLogger("simulateur")


def calculate_fingerprint(file_path):
    """Calcule l'empreinte SHA256 du fichier source."""

    sha256 = hashlib.sha256()

    with file_path.open("rb") as fichier:
        for bloc in iter(lambda: fichier.read(65536), b""):
            sha256.update(bloc)

    return sha256.hexdigest()


def get_or_create_session(conn, file_path, fingerprint):
    """Cree une session ou recupere une session existante."""

    with conn.transaction():
        conn.execute(
            """
            INSERT INTO staging.sessions_rejeu (
                nom_fichier,
                empreinte_fichier
            )
            VALUES (%s, %s)
            ON CONFLICT (empreinte_fichier) DO NOTHING
            """,
            (file_path.name, fingerprint),
        )

        session = conn.execute(
            """
            SELECT
                session_id,
                derniere_ligne,
                statut
            FROM staging.sessions_rejeu
            WHERE empreinte_fichier = %s
            """,
            (fingerprint,),
        ).fetchone()

    return session


def publish_batch(conn, session_id, batch):
    """Enregistre un lot et sa progression atomiquement."""

    with conn.transaction():

        with conn.cursor() as cursor:
            cursor.executemany(
                """
                INSERT INTO staging.messages_bruts (
                    session_id,
                    numero_ligne,
                    contenu_brut
                )
                VALUES (%s, %s, %s)
                ON CONFLICT (
                    session_id,
                    numero_ligne
                ) DO NOTHING
                """,
                [
                    (session_id, numero, contenu)
                    for numero, contenu in batch
                ],
            )

        conn.execute(
            """
            UPDATE staging.sessions_rejeu
            SET derniere_ligne = GREATEST(
                    derniere_ligne, %s
                ),
                statut = 'EN_COURS',
                date_fin = NULL
            WHERE session_id = %s
            """,
            (batch[-1][0], session_id),
        )


def finish_session(conn, session_id):
    """Marque la session comme terminee."""

    with conn.transaction():
        conn.execute(
            """
            UPDATE staging.sessions_rejeu
            SET statut = 'TERMINE',
                date_fin = NOW()
            WHERE session_id = %s
            """,
            (session_id,),
        )


def simulate(file_path, rate, batch_size):
    """Rejoue le fichier source a un debit configurable."""

    if not file_path.is_file():
        raise FileNotFoundError(file_path)

    if rate <= 0 or batch_size <= 0:
        raise ValueError(
            "Le debit et la taille du lot doivent etre positifs."
        )

    fingerprint = calculate_fingerprint(file_path)

    logger.info("Fichier source : %s", file_path.name)
    logger.info("Empreinte SHA256 : %s", fingerprint)
    logger.info("Debit cible : %s evenements/s", rate)
    logger.info("Taille des lots : %s", batch_size)

    with get_connection() as conn:

        conn.autocommit = True

        # Un seul producteur actif par fichier.
        lock_key = int.from_bytes(
            bytes.fromhex(fingerprint[:16]),
            byteorder="big",
            signed=True,
        )

        verrou = conn.execute(
            "SELECT pg_try_advisory_lock(%s) AS acquis",
            (lock_key,),
        ).fetchone()

        if not verrou["acquis"]:
            raise RuntimeError(
                "Un simulateur traite deja ce fichier."
            )

        session = get_or_create_session(
            conn, file_path, fingerprint
        )

        session_id = session["session_id"]
        derniere_ligne = session["derniere_ligne"]

        if session["statut"] == "TERMINE":
            logger.info(
                "Fichier deja integralement rejoue : %s lignes",
                derniere_ligne,
            )
            return

        logger.info(
            "Session %s | Reprise apres la ligne %s",
            session_id,
            derniere_ligne,
        )

        batch = []
        total_envoye = 0
        debut = time.monotonic()

        def send_batch(messages):
            nonlocal total_envoye

            # Regulation du debit moyen.
            cible = (
                total_envoye + len(messages)
            ) / rate

            attente = cible - (
                time.monotonic() - debut
            )

            if attente > 0:
                time.sleep(attente)

            publish_batch(conn, session_id, messages)

            total_envoye += len(messages)

            if total_envoye % 5000 < len(messages):
                logger.info(
                    "Progression : %s lignes",
                    messages[-1][0],
                )

        try:
            with file_path.open(
                "r",
                encoding="utf-8",
                newline="",
            ) as fichier:

                for numero, ligne in enumerate(fichier, start=1):

                    if numero <= derniere_ligne:
                        continue

                    # Retire uniquement le separateur de ligne.
                    # Aucun parsing JSON a cette etape.
                    contenu = ligne.rstrip("\r\n")

                    batch.append((numero, contenu))

                    if len(batch) >= batch_size:
                        send_batch(batch)
                        batch.clear()

                if batch:
                    send_batch(batch)

            finish_session(conn, session_id)

        except KeyboardInterrupt:
            logger.warning(
                "Simulation interrompue. "
                "La progression validee est conservee."
            )
            raise

        except Exception:
            logger.exception("Echec de la simulation")

            try:
                conn.execute(
                    """
                    UPDATE staging.sessions_rejeu
                    SET statut = 'ECHEC'
                    WHERE session_id = %s
                    """,
                    (session_id,),
                )
            except Exception:
                logger.exception(
                    "Impossible de mettre a jour la session"
                )

            raise

        duree = time.monotonic() - debut

        logger.info("Simulation terminee")
        logger.info("Messages envoyes : %s", total_envoye)
        logger.info("Duree : %.2f secondes", duree)

        if duree > 0:
            logger.info(
                "Debit moyen : %.2f evenements/s",
                total_envoye / duree,
            )


def main():
    parser = argparse.ArgumentParser(
        description="Simulateur de paiements e-services"
    )

    parser.add_argument(
        "--file",
        type=Path,
        default=EVENTS_FILE,
    )

    parser.add_argument(
        "--rate",
        type=int,
        default=EVENTS_PER_SECOND,
    )

    parser.add_argument(
        "--batch-size",
        type=int,
        default=PRODUCER_BATCH_SIZE,
    )

    args = parser.parse_args()

    simulate(
        args.file,
        args.rate,
        args.batch_size,
    )


if __name__ == "__main__":
    main()