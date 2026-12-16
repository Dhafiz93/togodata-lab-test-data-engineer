from datetime import date
from decimal import Decimal
from statistics import median

from transform import (
    normalize_product,
    normalize_market,
    normalize_unit,
    normalize_currency,
    parse_price,
    parse_date,
    parse_datetime,
    convert_to_xof,
    find_conversion,
)


def validate_and_transform(
    row,
    markets,
    conversions,
    reference_date=None
):
    """Valide et transforme un releve brut."""

    reference_date = reference_date or date.today()

    releve_id = str(
        row.get("releve_id") or ""
    ).strip()

    if not releve_id:
        return None, "ID_ABSENT"

    # Controle de la date du releve
    raw_date = row.get("date_releve")

    if not raw_date or not str(raw_date).strip():
        return None, "DATE_ABSENTE"

    date_releve = parse_date(raw_date)

    if date_releve is None:
        return None, "DATE_INVALIDE"

    if date_releve > reference_date:
        return None, "DATE_FUTURE"

    # Controle du marche
    code_marche = normalize_market(
        row.get("code_marche")
    )

    if code_marche not in markets:
        return None, "MARCHE_INCONNU"

    # Controle du produit
    produit = normalize_product(
        row.get("produit")
    )

    if produit is None:
        return None, "PRODUIT_INCONNU"

    # Controle de l'unite
    unite = normalize_unit(row.get("unite"))

    conversion = find_conversion(
        produit,
        unite,
        conversions
    )

    if conversion is None:
        return None, "UNITE_NON_CONVERTIBLE"

    # Controle du prix
    raw_price = row.get("prix")

    if raw_price is None or not str(raw_price).strip():
        return None, "PRIX_ABSENT"

    prix = parse_price(raw_price)

    if prix is None:
        return None, "PRIX_NON_NUMERIQUE"

    if prix <= 0:
        return None, "PRIX_NON_POSITIF"

    # Controle de la devise
    devise = normalize_currency(
        row.get("devise")
    )

    if devise is None:
        return None, "DEVISE_INCONNUE"

    # Controle de la date de saisie
    date_saisie = parse_datetime(
        row.get("date_saisie")
    )

    if date_saisie is None:
        return None, "DATE_SAISIE_INVALIDE"

    # Conversion des prix
    prix_xof = convert_to_xof(prix, devise)

    quantite = Decimal(
        str(conversion["quantite_equivalente"])
    )

    prix_unitaire = prix_xof / quantite

    # Construction du releve standardise
    record = {
        "releve_id": releve_id,
        "date_releve": date_releve,
        "code_marche": code_marche,
        "produit": produit,
        "unite": unite,
        "prix_original": prix,
        "devise_originale": devise,
        "prix_xof": prix_xof,
        "quantite_equivalente": quantite,
        "unite_reference": conversion[
            "unite_reference"
        ],
        "prix_unitaire_xof": prix_unitaire,
        "enqueteur": (
            str(row.get("enqueteur") or "").strip()
            or None
        ),
        "date_saisie": date_saisie,
        "annee": date_releve.year,
        "mois": date_releve.month,
        "semaine_iso": date_releve.isocalendar().week,
        "region": markets[code_marche]["region"],
    }

    return record, None


# Parametres de la detection des valeurs aberrantes
OUTLIER_FACTOR = Decimal("5")
MIN_GROUP_SIZE = 10


def is_outlier(price, reference_prices):
    """Detecte un prix anormal par rapport a la mediane."""

    if len(reference_prices) < MIN_GROUP_SIZE:
        return False

    reference_median = median(reference_prices)

    if reference_median <= 0:
        return False

    lower_bound = reference_median / OUTLIER_FACTOR
    upper_bound = reference_median * OUTLIER_FACTOR

    return (
        price < lower_bound
        or price > upper_bound
    )