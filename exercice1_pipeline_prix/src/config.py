import os
from pathlib import Path
from decimal import Decimal

from dotenv import load_dotenv


# Chargement des variables d'environnement
BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")


# Configuration PostgreSQL
DB_HOST = os.getenv("DB_HOST", "db")
DB_PORT = int(os.getenv("DB_PORT", "5432"))
DB_NAME = os.getenv("POSTGRES_DB", "prix_marches")
DB_USER = os.getenv("POSTGRES_USER", "data_engineer")
DB_PASSWORD = os.getenv("POSTGRES_PASSWORD")


# Repertoires des donnees
INBOX_DIR = Path(
    os.getenv("INBOX_DIR", str(BASE_DIR / "data" / "inbox"))
)

REFERENCE_DIR = Path(
    os.getenv(
        "REFERENCE_DIR",
        str(BASE_DIR / "data" / "reference")
    )
)


# Fichiers de reference
MARCHES_FILE = REFERENCE_DIR / "marches_ref.csv"

UNITES_FILE = REFERENCE_DIR / "unites_conversion.csv"


# Configuration des journaux
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")


# Taux de conversion EUR vers XOF
EUR_TO_XOF = Decimal("655.957")