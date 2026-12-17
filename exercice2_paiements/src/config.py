"""Configuration centralisee du pipeline de paiements."""

import os
from pathlib import Path

from dotenv import load_dotenv


# Repertoire racine de l'exercice 2
BASE_DIR = Path(__file__).resolve().parent.parent

# Chargement des variables d'environnement
load_dotenv(BASE_DIR / ".env")


# ==================================================
# CONFIGURATION POSTGRESQL
# ==================================================

DB_HOST = os.getenv("DB_HOST", "db")
DB_PORT = int(os.getenv("DB_PORT", "5432"))

DB_NAME = os.getenv(
    "POSTGRES_DB", "paiements_eservices"
)

DB_USER = os.getenv(
    "POSTGRES_USER", "data_engineer"
)

DB_PASSWORD = os.getenv("POSTGRES_PASSWORD", "")


# ==================================================
# FICHIERS SOURCES
# ==================================================

EVENTS_FILE = Path(
    os.getenv(
        "EVENTS_FILE",
        str(
            BASE_DIR
            / "data"
            / "paiements_eservices_2026-11.jsonl"
        )
    )
)

SERVICES_FILE = Path(
    os.getenv(
        "SERVICES_FILE",
        str(BASE_DIR / "data" / "services_ref.csv")
    )
)


# ==================================================
# CONFIGURATION DU SIMULATEUR
# ==================================================

EVENTS_PER_SECOND = int(
    os.getenv("EVENTS_PER_SECOND", "500")
)

PRODUCER_BATCH_SIZE = int(
    os.getenv("PRODUCER_BATCH_SIZE", "100")
)


# ==================================================
# CONFIGURATION DU CONSOMMATEUR
# ==================================================

CONSUMER_BATCH_SIZE = int(
    os.getenv("CONSUMER_BATCH_SIZE", "100")
)

POLL_INTERVAL_SECONDS = float(
    os.getenv("POLL_INTERVAL_SECONDS", "0.5")
)


# ==================================================
# JOURNALISATION
# ==================================================

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()


# ==================================================
# REGLES METIER
# ==================================================

TYPES_EVENEMENTS = frozenset({
    "INITIE",
    "REUSSI",
    "ECHOUE",
    "REMBOURSE"
})

CANAUX_AUTORISES = frozenset({
    "TMONEY",
    "FLOOZ",
    "CARTE"
})

DEVISE_AUTORISEE = "XOF"

FENETRE_MINUTES = 15

SEUIL_MIN_TRANSACTIONS = 10

SEUIL_TAUX_ECHEC = 40


# ==================================================
# VALIDATION DE LA CONFIGURATION
# ==================================================

def validate_config():
    """Verifie les parametres indispensables."""

    if not DB_PASSWORD:
        raise ValueError(
            "POSTGRES_PASSWORD est absent."
        )

    if not 1 <= DB_PORT <= 65535:
        raise ValueError(
            "DB_PORT doit etre compris entre 1 et 65535."
        )

    if EVENTS_PER_SECOND <= 0:
        raise ValueError(
            "EVENTS_PER_SECOND doit etre positif."
        )

    if PRODUCER_BATCH_SIZE <= 0:
        raise ValueError(
            "PRODUCER_BATCH_SIZE doit etre positif."
        )

    if CONSUMER_BATCH_SIZE <= 0:
        raise ValueError(
            "CONSUMER_BATCH_SIZE doit etre positif."
        )

    if POLL_INTERVAL_SECONDS <= 0:
        raise ValueError(
            "POLL_INTERVAL_SECONDS doit etre positif."
        )

    if LOG_LEVEL not in {
        "DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"
    }:
        raise ValueError("LOG_LEVEL invalide.")