"""Gestion des connexions PostgreSQL."""

import psycopg

from psycopg.rows import dict_row

from config import (
    DB_HOST,
    DB_PORT,
    DB_NAME,
    DB_USER,
    DB_PASSWORD,
    validate_config,
)


def get_connection():
    """Ouvre une connexion PostgreSQL configuree en UTC."""

    validate_config()

    return psycopg.connect(
        host=DB_HOST,
        port=DB_PORT,
        dbname=DB_NAME,
        user=DB_USER,
        password=DB_PASSWORD,
        connect_timeout=10,
        row_factory=dict_row,
        options="-c timezone=UTC",
        application_name="pipeline_paiements",
    )


def test_connection():
    """Verifie la connexion et retourne les informations."""

    with get_connection() as conn:
        with conn.cursor() as cursor:

            cursor.execute("""
                SELECT
                    current_database() AS database,
                    current_user AS utilisateur,
                    current_setting('TimeZone') AS timezone,
                    version() AS version;
            """)

            return cursor.fetchone()


if __name__ == "__main__":

    try:
        informations = test_connection()

        print("Connexion PostgreSQL reussie")

        for cle, valeur in informations.items():
            print(f"{cle}: {valeur}")

    except (psycopg.Error, ValueError) as erreur:

        print(f"Erreur de connexion : {erreur}")

        raise SystemExit(1)