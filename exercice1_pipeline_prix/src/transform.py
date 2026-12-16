
import re
import unicodedata

from datetime import datetime
from decimal import Decimal, InvalidOperation

from config import EUR_TO_XOF


def normalize_text(value):
    """Normalise la casse, les accents et les espaces."""

    text = str(value or "").strip().lower()

    text = unicodedata.normalize("NFKD", text)

    text = "".join(
        char for char in text
        if not unicodedata.combining(char)
    )

    return " ".join(text.split())


# Correspondance des libelles vers les produits officiels
PRODUCT_ALIASES = {
    "mais": "Maïs",
    "mais blanc": "Maïs",
    "riz importe": "Riz importé",
    "riz local": "Riz local",
    "sorgho": "Sorgho",
    "mil": "Mil",
    "petit mil": "Mil",
    "haricot": "Haricot (niébé)",
    "haricot niebe": "Haricot (niébé)",
    "haricot (niebe)": "Haricot (niébé)",
    "niebe": "Haricot (niébé)",
    "gari": "Gari",
    "gari blanc": "Gari",
    "igname": "Igname",
    "ignames": "Igname",
    "huile de palme": "Huile de palme",
    "huile palme": "Huile de palme",
    "tomate": "Tomate fraîche",
    "tomate fraiche": "Tomate fraîche",
}


def normalize_product(value):
    """Retourne le libelle officiel du produit."""

    return PRODUCT_ALIASES.get(normalize_text(value))


def normalize_market(value):
    """Standardise le code du marche."""

    code = str(value or "").strip().upper()

    code = re.sub(r"\s+", "", code)

    match = re.fullmatch(r"([A-Z]+)-?(\d+)", code)

    if match:
        return f"{match.group(1)}-{match.group(2)}"

    return code


def normalize_unit(value):
    """Standardise les unites de vente."""

    unit = normalize_text(value)

    unit = re.sub(r"(?<=\d)(?=[a-z])", " ", unit)
    unit = re.sub(r"(?<=[a-z])(?=\d)", " ", unit)

    aliases = {
        "kilogramme": "kg",
        "kilogrammes": "kg",
        "l": "litre",
        "litres": "litre",
        "bidon 20 litres": "bidon 20 l",
        "bidon 20 litre": "bidon 20 l",
    }

    return aliases.get(unit, unit)


def normalize_currency(value):
    """Standardise les devises autorisees."""

    currency = normalize_text(value).upper()

    currency = currency.replace(" ", "")

    if currency in ("", "XOF", "FCFA"):
        return "XOF"

    if currency == "EUR":
        return "EUR"

    return None


def parse_price(value):
    """Convertit un prix textuel en Decimal."""

    if value is None or not str(value).strip():
        return None

    text = str(value).strip().upper()

    # Supprime une mention de devise en fin de montant
    text = re.sub(
        r"\s*(FCFA|F\s*CFA|XOF|EUR|€)$",
        "",
        text
    )

    text = re.sub(r"\s+", "", text)

    text = text.replace(",", ".")

    try:
        price = Decimal(text)

        if not price.is_finite():
            return None

        return price

    except InvalidOperation:
        return None


FRENCH_MONTHS = {
    "janv": "01",
    "janvier": "01",
    "fevr": "02",
    "fevrier": "02",
    "mars": "03",
    "avr": "04",
    "avril": "04",
    "mai": "05",
    "juin": "06",
    "juil": "07",
    "juillet": "07",
    "aout": "08",
    "sept": "09",
    "septembre": "09",
    "oct": "10",
    "octobre": "10",
    "nov": "11",
    "novembre": "11",
    "dec": "12",
    "decembre": "12",
}


def parse_date(value):
    """Interprete plusieurs formats de dates."""

    if not value or not str(value).strip():
        return None

    text = normalize_text(value)

    formats = (
        "%Y-%m-%d",
        "%d/%m/%Y",
        "%d-%m-%Y",
        "%Y/%m/%d",
        "%d.%m.%Y",
    )

    for date_format in formats:
        try:
            return datetime.strptime(
                text, date_format
            ).date()

        except ValueError:
            continue

    # Dates avec mois en francais
    match = re.fullmatch(
        r"(\d{1,2})\s+([a-z]+)\.?\s+(\d{4})",
        text
    )

    if match:
        day, month, year = match.groups()

        month_number = FRENCH_MONTHS.get(month)

        if month_number:
            try:
                return datetime.strptime(
                    f"{day}/{month_number}/{year}",
                    "%d/%m/%Y"
                ).date()

            except ValueError:
                pass

    return None


def parse_datetime(value):
    """Interprete la date et l'heure de saisie."""

    if not value or not str(value).strip():
        return None

    text = str(value).strip()

    formats = (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%d/%m/%Y %H:%M:%S",
        "%d/%m/%Y %H:%M",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%dT%H:%M",
    )

    for date_format in formats:
        try:
            return datetime.strptime(
                text, date_format
            )

        except ValueError:
            continue

    return None


def convert_to_xof(price, currency):
    """Convertit un montant vers le XOF."""

    if currency == "EUR":
        return price * EUR_TO_XOF

    if currency == "XOF":
        return price

    raise ValueError("Devise non prise en charge")


def find_conversion(product, unit, conversions):
    """Recherche une conversion specifique ou generique."""

    conversion = conversions.get((product, unit))

    if conversion is not None:
        return conversion

    # L'huile de palme est vendue en volume.
    # Les conversions generiques concernent le poids.
    if product == "Huile de palme":
        return None

    return conversions.get(("*", unit))
