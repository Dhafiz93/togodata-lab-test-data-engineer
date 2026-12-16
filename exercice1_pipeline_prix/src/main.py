import logging

from config import INBOX_DIR, LOG_LEVEL
from database import get_connection
from extract import discover_files
from load import load_references, process_file


logging.basicConfig(
    level=LOG_LEVEL,
    format=(
        "%(asctime)s | %(levelname)s | "
        "%(name)s | %(message)s"
    ),
)

logger = logging.getLogger(__name__)


def main():
    """Point d'entree du pipeline ETL."""

    logger.info("Demarrage du pipeline ETL")

    conn = get_connection()

    try:

        with conn.transaction():

            markets, conversions = load_references(
                conn
            )

        files = discover_files(INBOX_DIR)

        logger.info(
            "Fichiers disponibles=%d",
            len(files),
        )

        if not files:
            logger.info("Aucun fichier a traiter")
            return 0

        processed = 0
        skipped = 0

        for file_path in files:

            result = process_file(
                conn,
                file_path,
                markets,
                conversions,
            )

            if result is None:
                skipped += 1
            else:
                processed += 1

        logger.info(
            "Pipeline termine traites=%d ignores=%d",
            processed,
            skipped,
        )

        return 0

    finally:
        conn.close()


if __name__ == "__main__":

    try:
        exit_code = main()

    except Exception:
        logger.exception("Echec du pipeline ETL")
        exit_code = 1

    raise SystemExit(exit_code)