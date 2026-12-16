
import sys

from pathlib import Path
from datetime import date
from decimal import Decimal

import pytest


sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "src")
)

from quality import (
    validate_and_transform,
    is_outlier,
)


REFERENCE_DATE = date(2026, 12, 16)


@pytest.fixture
def markets():
    return {
        "LOM-01": {
            "region": "Grand Lomé"
        }
    }


@pytest.fixture
def conversions():
    return {
        ("*", "kg"): {
            "quantite_equivalente": Decimal("1"),
            "unite_reference": "kg",
        },
        ("Maïs", "bol"): {
            "quantite_equivalente": Decimal("2.5"),
            "unite_reference": "kg",
        },
    }


@pytest.fixture
def valid_row():
    return {
        "releve_id": "TEST001",
        "date_releve": "15/10/2026",
        "code_marche": "LOM01",
        "produit": "Maïs blanc",
        "unite": "bol",
        "prix": "1000",
        "devise": "FCFA",
        "enqueteur": "TEST",
        "date_saisie": "2026-10-16 10:00:00",
    }


def test_valid_record(valid_row, markets, conversions):

    record, reason = validate_and_transform(
        valid_row,
        markets,
        conversions,
        reference_date=REFERENCE_DATE,
    )

    assert reason is None
    assert record["produit"] == "Maïs"
    assert record["code_marche"] == "LOM-01"
    assert record["region"] == "Grand Lomé"
    assert record["prix_unitaire_xof"] == Decimal("400")
    assert record["annee"] == 2026
    assert record["mois"] == 10
    assert record["semaine_iso"] == 42


@pytest.mark.parametrize(
    "field, value, expected_reason",
    [
        ("releve_id", "", "ID_ABSENT"),
        ("date_releve", "", "DATE_ABSENTE"),
        ("date_releve", "31/11/2026", "DATE_INVALIDE"),
        ("date_releve", "2027-01-01", "DATE_FUTURE"),
        ("code_marche", "XXX-99", "MARCHE_INCONNU"),
        ("produit", "Soja", "PRODUIT_INCONNU"),
        ("unite", "panier", "UNITE_NON_CONVERTIBLE"),
        ("prix", "", "PRIX_ABSENT"),
        ("prix", "NA", "PRIX_NON_NUMERIQUE"),
        ("prix", "0", "PRIX_NON_POSITIF"),
        ("prix", "-100", "PRIX_NON_POSITIF"),
        ("devise", "USD", "DEVISE_INCONNUE"),
        ("date_saisie", "invalide", "DATE_SAISIE_INVALIDE"),
    ]
)
def test_rejected_record(
    valid_row,
    markets,
    conversions,
    field,
    value,
    expected_reason,
):

    valid_row[field] = value

    record, reason = validate_and_transform(
        valid_row,
        markets,
        conversions,
        reference_date=REFERENCE_DATE,
    )

    assert record is None
    assert reason == expected_reason


@pytest.mark.parametrize(
    "price, expected",
    [
        ("200", False),
        ("1000", False),
        ("40", False),
        ("1001", True),
        ("39", True),
    ]
)
def test_outlier_detection(price, expected):

    reference_prices = [Decimal("200")] * 10

    assert is_outlier(
        Decimal(price),
        reference_prices
    ) == expected


def test_insufficient_reference_prices():

    reference_prices = [Decimal("200")] * 3

    assert is_outlier(
        Decimal("5000"),
        reference_prices
    ) is False
