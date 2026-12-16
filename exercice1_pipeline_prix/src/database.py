import logging

import psycopg
from psycopg.rows import dict_row

from config import (
    DB_HOST,
    DB_PORT,
    DB_NAME,
    DB_USER,
    DB_PASSWORD,
)


logger = logging.getLogger(__name__)


def get_connection():
    """Ouvre une connexion vers PostgreSQL."""

    if not DB_PASSWORD:
        raise ValueError(
            "La variable POSTGRES_PASSWORD est absente."
        )

    try:
        connection = psycopg.connect(
            host=DB_HOST,
            port=DB_PORT,
            dbname=DB_NAME,
            user=DB_USER,
            password=DB_PASSWORD,
            connect_timeout=10,
            row_factory=dict_row,
        )

        logger.info("Connexion PostgreSQL etablie.")

        return connection

    except psycopg.Error:
        logger.exception(
            "Impossible de se connecter a PostgreSQL."
        )
        raise