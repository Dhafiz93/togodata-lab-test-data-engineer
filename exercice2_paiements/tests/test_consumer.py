"""Tests des regles de deduplication."""

from datetime import datetime, timezone
from uuid import UUID

import pytest

from consumer import events_are_identical


@pytest.fixture
def event():

    return {
        "event_id": UUID(
            "6a0f4b55-fc6a-4e8e-9b82-5b113272a2ce"
        ),
        "transaction_id": "TX-TEST-001",
        "type_evenement": "INITIE",
        "horodatage_utc": datetime(
            2026, 11, 1, 10, 0,
            tzinfo=timezone.utc,
        ),
        "montant_xof": 5000,
        "devise": "XOF",
        "service_code": "CNI",
        "canal": "TMONEY",
        "region": "Maritime",
        "motif_echec": None,
        "schema_version": 1,
    }


def test_doublon_identique(event):

    assert events_are_identical(
        event,
        event.copy(),
    )


def test_versions_differentes(event):

    incoming = event.copy()

    incoming["schema_version"] = 2

    assert events_are_identical(
        event,
        incoming,
    )


def test_metadonnees_techniques(event):

    incoming = event.copy()

    incoming["message_id"] = 999

    assert events_are_identical(
        event,
        incoming,
    )


@pytest.mark.parametrize(
    "field,value",
    [
        ("transaction_id", "TX-DIFFERENT"),
        ("type_evenement", "REUSSI"),
        ("montant_xof", 6000),
        ("devise", "EUR"),
        ("service_code", "PASS"),
        ("canal", "FLOOZ"),
        ("region", "Kara"),
        ("motif_echec", "Motif different"),
        (
            "horodatage_utc",
            datetime(
                2026, 11, 1, 11, 0,
                tzinfo=timezone.utc,
            ),
        ),
        (
            "event_id",
            UUID(
                "11111111-1111-4111-8111-111111111111"
            ),
        ),
    ],
)
def test_doublon_conflictuel(event, field, value):

    incoming = event.copy()

    incoming[field] = value

    assert not events_are_identical(
        event,
        incoming,
    )