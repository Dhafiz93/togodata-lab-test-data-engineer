
import sys

from pathlib import Path
from datetime import date, datetime
from decimal import Decimal

import pytest


sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "src")
)

from transform import (
    normalize_text,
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


def test_normalize_text():
    assert normalize_text("  MAÏS   BLANC ") == "mais blanc"


@pytest.mark.parametrize(
    "value, expected",
    [
        ("MAÏS", "Maïs"),
        ("Maïs blanc", "Maïs"),
        ("Riz importe", "Riz importé"),
        ("Petit mil", "Mil"),
        ("Haricot niébé", "Haricot (niébé)"),
        ("Ignames", "Igname"),
        ("Gari blanc", "Gari"),
        ("Huile palme", "Huile de palme"),
        ("Tomate fraiche", "Tomate fraîche"),
        ("Soja", None),
        ("Manioc frais", None),
        ("Arachide", None),
    ]
)
def test_normalize_product(value, expected):
    assert normalize_product(value) == expected


@pytest.mark.parametrize(
    "value, expected",
    [
        ("LOM03", "LOM-03"),
        (" lom-03 ", "LOM-03"),
        ("KAR 02", "KAR-02"),
    ]
)
def test_normalize_market(value, expected):
    assert normalize_market(value) == expected


@pytest.mark.parametrize(
    "value, expected",
    [
        ("KG", "kg"),
        ("sac50kg", "sac 50 kg"),
        ("sac100kg", "sac 100 kg"),
        ("Kilogramme", "kg"),
        ("L", "litre"),
        ("bidon20l", "bidon 20 l"),
    ]
)
def test_normalize_unit(value, expected):
    assert normalize_unit(value) == expected


@pytest.mark.parametrize(
    "value, expected",
    [
        ("XOF", "XOF"),
        ("FCFA", "XOF"),
        ("F CFA", "XOF"),
        ("", "XOF"),
        (None, "XOF"),
        ("eur", "EUR"),
        ("USD", None),
    ]
)
def test_normalize_currency(value, expected):
    assert normalize_currency(value) == expected


@pytest.mark.parametrize(
    "value, expected",
    [
        ("1 250", Decimal("1250")),
        ("250,50", Decimal("250.50")),
        ("610 FCFA", Decimal("610")),
        ("100 EUR", Decimal("100")),
        ("0", Decimal("0")),
        ("-500", Decimal("-500")),
        ("NA", None),
        ("", None),
        (None, None),
        ("NaN", None),
        ("Infinity", None),
    ]
)
def test_parse_price(value, expected):
    assert parse_price(value) == expected


@pytest.mark.parametrize(
    "value, expected",
    [
        ("2026-10-15", date(2026, 10, 15)),
        ("15/10/2026", date(2026, 10, 15)),
        ("15-10-2026", date(2026, 10, 15)),
        ("6 nov. 2026", date(2026, 11, 6)),
        ("31/11/2026", None),
        ("2026-13-02", None),
        ("00/00/0000", None),
        ("", None),
    ]
)
def test_parse_date(value, expected):
    assert parse_date(value) == expected


def test_parse_datetime():
    assert parse_datetime(
        "2026-10-15 14:30:00"
    ) == datetime(2026, 10, 15, 14, 30)


def test_invalid_datetime():
    assert parse_datetime("date invalide") is None


def test_convert_eur_to_xof():
    assert convert_to_xof(
        Decimal("10"), "EUR"
    ) == Decimal("6559.570")


def test_convert_xof():
    assert convert_to_xof(
        Decimal("500"), "XOF"
    ) == Decimal("500")


def test_invalid_currency():
    with pytest.raises(ValueError):
        convert_to_xof(Decimal("100"), "USD")


def test_specific_conversion():
    conversions = {
        ("Maïs", "bol"): {
            "quantite_equivalente": Decimal("2.5"),
            "unite_reference": "kg",
        }
    }

    result = find_conversion(
        "Maïs", "bol", conversions
    )

    assert result["quantite_equivalente"] == Decimal("2.5")


def test_generic_conversion():
    conversions = {
        ("*", "kg"): {
            "quantite_equivalente": Decimal("1"),
            "unite_reference": "kg",
        }
    }

    assert find_conversion(
        "Maïs", "kg", conversions
    ) is not None


def test_incompatible_conversion():
    conversions = {
        ("*", "kg"): {
            "quantite_equivalente": Decimal("1"),
            "unite_reference": "kg",
        }
    }

    assert find_conversion(
        "Huile de palme", "kg", conversions
    ) is None
