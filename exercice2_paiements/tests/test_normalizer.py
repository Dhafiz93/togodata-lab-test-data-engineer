"""Tests unitaires de normalisation des paiements."""

import json

from datetime import datetime, timezone
from uuid import UUID

import pytest

from normalizer import normalize_event, ValidationError


SERVICES = {
    "ACTE-N", "CJ-B3", "CNAT", "CNI",
    "EVISA", "PASS", "PERMIS", "VIGN",
}

EVENT_ID = "6a0f4b55-fc6a-4e8e-9b82-5b113272a2ce"


@pytest.fixture
def event_v1():
    return {
        "event_id": EVENT_ID,
        "transaction_id": "TX-TEST-001",
        "type": "PAIEMENT_INITIE",
        "ts": "2026-11-01T00:08:53Z",
        "montant": 5000,
        "devise": "XOF",
        "service_code": "CNI",
        "canal": "TMONEY",
        "region": "Maritime",
    }


@pytest.fixture
def event_v2():
    return {
        "schema_version": 2,
        "eventId": EVENT_ID,
        "eventType": "payment.initiated",
        "occurredAt": 1793496666499,
        "tx": {
            "id": "TX-TEST-002",
            "amount": "2000.00",
            "currency": "XOF",
        },
        "service": {
            "code": "CJ-B3",
        },
        "payment": {
            "method": "mobile_money",
            "provider": "flooz",
        },
        "geo": {
            "region": "Grand Lome",
        },
    }


def normalize(data):
    return normalize_event(
        json.dumps(data),
        SERVICES,
    )


def test_normalisation_v1(event_v1):

    result = normalize(event_v1)

    assert result["event_id"] == UUID(EVENT_ID)
    assert result["transaction_id"] == "TX-TEST-001"
    assert result["type_evenement"] == "INITIE"
    assert result["montant_xof"] == 5000
    assert result["devise"] == "XOF"
    assert result["service_code"] == "CNI"
    assert result["canal"] == "TMONEY"
    assert result["region"] == "Maritime"
    assert result["schema_version"] == 1

    assert result["horodatage_utc"] == datetime(
        2026, 11, 1, 0, 8, 53,
        tzinfo=timezone.utc,
    )


def test_normalisation_v2(event_v2):

    result = normalize(event_v2)

    assert result["event_id"] == UUID(EVENT_ID)
    assert result["transaction_id"] == "TX-TEST-002"
    assert result["type_evenement"] == "INITIE"
    assert result["montant_xof"] == 2000
    assert result["devise"] == "XOF"
    assert result["service_code"] == "CJ-B3"
    assert result["canal"] == "FLOOZ"
    assert result["schema_version"] == 2

    expected = datetime.fromtimestamp(
        1793496666499 / 1000,
        tz=timezone.utc,
    )

    assert result["horodatage_utc"] == expected


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "{",
        '{"event_id":',
        '{"montant": 5000,}',
    ],
)
def test_json_invalide(raw):

    with pytest.raises(ValidationError) as erreur:

        normalize_event(raw, SERVICES)

    assert erreur.value.code == "JSON_INVALIDE"


@pytest.mark.parametrize(
    "raw",
    ["[]", "null", "123", '"texte"', "true"],
)
def test_structure_invalide(raw):

    with pytest.raises(ValidationError) as erreur:

        normalize_event(raw, SERVICES)

    assert erreur.value.code == "STRUCTURE_INVALIDE"


@pytest.mark.parametrize(
    "field,value",
    [
        ("event_id", "uuid-invalide"),
        ("event_id", None),
        ("transaction_id", ""),
        ("transaction_id", "   "),
        ("transaction_id", 123),
        ("type", "INCONNU"),
        ("ts", "date-invalide"),
        ("montant", 0),
        ("montant", -1000),
        ("montant", "abc"),
        ("montant", "1000.50"),
        ("montant", None),
        ("montant", True),
        ("montant", "NaN"),
        ("montant", "Infinity"),
        ("montant", 9223372036854775808),
        ("devise", "EUR"),
        ("service_code", "INCONNU"),
        ("canal", "INCONNU"),
        ("schema_version", 3),
        ("schema_version", True),
    ],
)
def test_champs_invalides(event_v1, field, value):

    event_v1[field] = value

    with pytest.raises(ValidationError):

        normalize(event_v1)


@pytest.mark.parametrize(
    "field",
    [
        "event_id",
        "transaction_id",
        "type",
        "ts",
        "montant",
        "devise",
        "service_code",
        "canal",
    ],
)
def test_champs_obligatoires(event_v1, field):

    del event_v1[field]

    with pytest.raises(ValidationError):

        normalize(event_v1)


@pytest.mark.parametrize(
    "source,expected",
    [
        ("PAIEMENT_INITIE", "INITIE"),
        ("PAIEMENT_REUSSI", "REUSSI"),
        ("PAIEMENT_REMBOURSE", "REMBOURSE"),
    ],
)
def test_types_v1(event_v1, source, expected):

    event_v1["type"] = source

    assert normalize(event_v1)[
        "type_evenement"
    ] == expected


@pytest.mark.parametrize(
    "source,expected",
    [
        ("payment.initiated", "INITIE"),
        ("payment.succeeded", "REUSSI"),
        ("payment.refunded", "REMBOURSE"),
    ],
)
def test_types_v2(event_v2, source, expected):

    event_v2["eventType"] = source

    assert normalize(event_v2)[
        "type_evenement"
    ] == expected


@pytest.mark.parametrize(
    "method,provider,expected",
    [
        ("mobile_money", "tmoney", "TMONEY"),
        ("mobile_money", "flooz", "FLOOZ"),
        ("carte_bancaire", "visa", "CARTE"),
    ],
)
def test_canaux_v2(
    event_v2, method, provider, expected
):

    event_v2["payment"] = {
        "method": method,
        "provider": provider,
    }

    assert normalize(event_v2)["canal"] == expected


def test_canal_v2_invalide(event_v2):

    event_v2["payment"]["provider"] = "inconnu"

    with pytest.raises(ValidationError):

        normalize(event_v2)


def test_region_absente_v1(event_v1):

    del event_v1["region"]

    assert normalize(event_v1)["region"] is None


def test_region_absente_v2(event_v2):

    event_v2["geo"] = {}

    assert normalize(event_v2)["region"] is None


def test_region_vide(event_v1):

    event_v1["region"] = "   "

    assert normalize(event_v1)["region"] is None


def test_timestamp_sans_timezone(event_v1):

    event_v1["ts"] = "2026-11-01 00:08:53"

    result = normalize(event_v1)

    assert result["horodatage_utc"] == datetime(
        2026, 11, 1, 0, 8, 53,
        tzinfo=timezone.utc,
    )


def test_timestamp_avec_decalage(event_v1):

    event_v1["ts"] = "2026-11-01T02:08:53+02:00"

    result = normalize(event_v1)

    assert result["horodatage_utc"] == datetime(
        2026, 11, 1, 0, 8, 53,
        tzinfo=timezone.utc,
    )


def test_montant_entier(event_v1):

    event_v1["montant"] = "5000.00"

    result = normalize(event_v1)

    assert result["montant_xof"] == 5000
    assert type(result["montant_xof"]) is int


def test_echec_sans_motif(event_v1):

    event_v1["type"] = "PAIEMENT_ECHOUE"

    with pytest.raises(ValidationError):

        normalize(event_v1)


def test_echec_v2_avec_motif(event_v2):

    event_v2["eventType"] = "payment.failed"

    event_v2["failure"] = {
        "code": "TEST",
        "reason": "Solde insuffisant",
    }

    result = normalize(event_v2)

    assert result["type_evenement"] == "ECHOUE"

    assert result["motif_echec"] == (
        "Solde insuffisant"
    )


@pytest.mark.parametrize(
    "field",
    ["tx", "payment", "service"],
)
def test_objets_v2_invalides(event_v2, field):

    event_v2[field] = []

    with pytest.raises(ValidationError) as erreur:

        normalize(event_v2)

    assert erreur.value.code == "STRUCTURE_INVALIDE"