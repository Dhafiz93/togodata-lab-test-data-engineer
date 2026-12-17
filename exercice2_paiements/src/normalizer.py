"""Normalisation et validation des evenements de paiement."""

import json

from datetime import datetime, timezone, timedelta
from decimal import Decimal, InvalidOperation
from uuid import UUID

from config import CANAUX_AUTORISES, DEVISE_AUTORISEE


TYPE_MAPPING_V1 = {
    "PAIEMENT_INITIE": "INITIE",
    "PAIEMENT_REUSSI": "REUSSI",
    "PAIEMENT_ECHOUE": "ECHOUE",
    "PAIEMENT_REMBOURSE": "REMBOURSE",
}

TYPE_MAPPING_V2 = {
    "payment.initiated": "INITIE",
    "payment.succeeded": "REUSSI",
    "payment.failed": "ECHOUE",
    "payment.refunded": "REMBOURSE",
}

CANAL_MAPPING_V2 = {
    ("mobile_money", "tmoney"): "TMONEY",
    ("mobile_money", "flooz"): "FLOOZ",
    ("carte_bancaire", "visa"): "CARTE",
}

BIGINT_MAX = 9223372036854775807


class ValidationError(Exception):
    """Erreur metier entrainant une mise en quarantaine."""

    def __init__(self, code, message):
        self.code = code
        self.message = message
        super().__init__(message)


def required_text(value, field, max_length=None):
    """Valide un champ texte obligatoire."""

    if not isinstance(value, str) or not value.strip():
        raise ValidationError(
            "CHAMP_OBLIGATOIRE",
            f"Champ absent ou invalide : {field}",
        )

    value = value.strip()

    if "\x00" in value:
        raise ValidationError(
            "TEXTE_INVALIDE",
            f"Caractere interdit : {field}",
        )

    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise ValidationError(
            "TEXTE_INVALIDE",
            f"Encodage invalide : {field}",
        )

    if max_length is not None and len(value) > max_length:
        raise ValidationError(
            "CHAMP_TROP_LONG",
            f"Champ trop long : {field}",
        )

    return value


def optional_text(value, field):
    """Accepte une valeur textuelle facultative."""

    if value is None:
        return None

    if isinstance(value, str) and not value.strip():
        return None

    return required_text(value, field)


def get_object(data, field, optional=False):
    """Recupere un objet JSON imbrique."""

    value = data.get(field)

    if value is None and optional:
        return {}

    if not isinstance(value, dict):
        raise ValidationError(
            "STRUCTURE_INVALIDE",
            f"Objet JSON invalide : {field}",
        )

    return value


def normalize_event_id(value):
    """Convertit l'identifiant en UUID valide."""

    value = required_text(value, "event_id")

    try:
        return UUID(value)

    except ValueError:
        raise ValidationError(
            "EVENT_ID_INVALIDE",
            "Identifiant evenement UUID invalide",
        )


def normalize_amount(value):
    """Convertit le montant en entier XOF strictement positif."""

    if value is None or isinstance(value, bool):
        raise ValidationError(
            "MONTANT_INVALIDE",
            "Montant absent ou invalide",
        )

    try:
        amount = Decimal(str(value))

    except (InvalidOperation, ValueError):
        raise ValidationError(
            "MONTANT_INVALIDE",
            "Montant non numerique",
        )

    if not amount.is_finite():
        raise ValidationError(
            "MONTANT_INVALIDE",
            "Montant non fini",
        )

    if amount <= 0:
        raise ValidationError(
            "MONTANT_NON_POSITIF",
            "Le montant doit etre positif",
        )

    if amount > BIGINT_MAX:
        raise ValidationError(
            "MONTANT_TROP_GRAND",
            "Montant hors limites PostgreSQL BIGINT",
        )

    if amount != amount.to_integral_value():
        raise ValidationError(
            "MONTANT_NON_ENTIER",
            "Le montant XOF doit etre entier",
        )

    return int(amount)


def normalize_timestamp(value, version):
    """Convertit les horodatages en UTC."""

    try:
        if version == 1:

            if not isinstance(value, str):
                raise ValueError("Date textuelle attendue")

            timestamp = datetime.fromisoformat(
                value.replace("Z", "+00:00")
            )

            # Les dates sans fuseau sont supposees UTC.
            if timestamp.tzinfo is None:
                timestamp = timestamp.replace(
                    tzinfo=timezone.utc
                )

        elif version == 2:

            if isinstance(value, bool):
                raise ValueError("Timestamp invalide")

            if not isinstance(value, int):
                raise ValueError(
                    "Timestamp Unix entier attendu"
                )

            # Conversion exacte des millisecondes Unix.
            timestamp = (
                datetime(1970, 1, 1, tzinfo=timezone.utc)
                + timedelta(milliseconds=value)
            )

        else:
            raise ValueError("Version non supportee")

        return timestamp.astimezone(timezone.utc)

    except (ValueError, TypeError, OverflowError, OSError):
        raise ValidationError(
            "HORODATAGE_INVALIDE",
            "Horodatage absent ou invalide",
        )


def normalize_type(value, version):
    """Convertit le type source en type canonique."""

    value = required_text(value, "type_evenement")

    mapping = (
        TYPE_MAPPING_V1
        if version == 1
        else TYPE_MAPPING_V2
    )

    if value not in mapping:
        raise ValidationError(
            "TYPE_INCONNU",
            f"Type evenement inconnu : {value}",
        )

    return mapping[value]


def normalize_currency(value):
    """Verifie que la devise est XOF."""

    currency = required_text(value, "devise").upper()

    if currency != DEVISE_AUTORISEE:
        raise ValidationError(
            "DEVISE_INVALIDE",
            f"Devise non supportee : {currency}",
        )

    return currency


def normalize_channel_v1(value):
    """Valide le canal de paiement v1."""

    channel = required_text(value, "canal").upper()

    if channel not in CANAUX_AUTORISES:
        raise ValidationError(
            "CANAL_INCONNU",
            f"Canal inconnu : {channel}",
        )

    return channel


def normalize_channel_v2(payment):
    """Convertit le couple methode/fournisseur."""

    method = required_text(
        payment.get("method"), "payment.method"
    ).lower()

    provider = required_text(
        payment.get("provider"), "payment.provider"
    ).lower()

    key = (method, provider)

    if key not in CANAL_MAPPING_V2:
        raise ValidationError(
            "CANAL_INCONNU",
            f"Canal inconnu : {method}/{provider}",
        )

    return CANAL_MAPPING_V2[key]


def extract_v1(data):
    """Extrait les champs du format v1."""

    return {
        "event_id": data.get("event_id"),
        "transaction_id": data.get("transaction_id"),
        "type_evenement": data.get("type"),
        "horodatage_utc": data.get("ts"),
        "montant_xof": data.get("montant"),
        "devise": data.get("devise"),
        "service_code": data.get("service_code"),
        "canal": normalize_channel_v1(data.get("canal")),
        "region": data.get("region"),
        "motif_echec": data.get("motif_echec"),
        "schema_version": 1,
    }


def extract_v2(data):
    """Extrait les champs du format v2."""

    tx = get_object(data, "tx")
    service = get_object(data, "service")
    payment = get_object(data, "payment")
    geo = get_object(data, "geo", optional=True)
    failure = get_object(data, "failure", optional=True)

    return {
        "event_id": data.get("eventId"),
        "transaction_id": tx.get("id"),
        "type_evenement": data.get("eventType"),
        "horodatage_utc": data.get("occurredAt"),
        "montant_xof": tx.get("amount"),
        "devise": tx.get("currency"),
        "service_code": service.get("code"),
        "canal": normalize_channel_v2(payment),
        "region": geo.get("region"),
        "motif_echec": failure.get("reason"),
        "schema_version": 2,
    }


def normalize_event(raw_message, valid_services):
    """Transforme un message brut en evenement canonique."""

    try:
        data = json.loads(
            raw_message,
            parse_float=Decimal,
        )

    except (json.JSONDecodeError, RecursionError, ValueError):
        raise ValidationError(
            "JSON_INVALIDE",
            "Message JSON illisible",
        )

    if not isinstance(data, dict):
        raise ValidationError(
            "STRUCTURE_INVALIDE",
            "Un objet JSON est attendu",
        )

    version = data.get("schema_version", 1)

    if type(version) is not int or version not in (1, 2):
        raise ValidationError(
            "VERSION_INCONNUE",
            "Version de schema non supportee",
        )

    event = (
        extract_v1(data)
        if version == 1
        else extract_v2(data)
    )

    event["event_id"] = normalize_event_id(
        event["event_id"]
    )

    event["transaction_id"] = required_text(
        event["transaction_id"],
        "transaction_id",
        max_length=100,
    )

    event["type_evenement"] = normalize_type(
        event["type_evenement"],
        version,
    )

    event["horodatage_utc"] = normalize_timestamp(
        event["horodatage_utc"],
        version,
    )

    event["montant_xof"] = normalize_amount(
        event["montant_xof"]
    )

    event["devise"] = normalize_currency(
        event["devise"]
    )

    event["service_code"] = required_text(
        event["service_code"],
        "service_code",
        max_length=30,
    ).upper()

    if event["service_code"] not in valid_services:
        raise ValidationError(
            "SERVICE_INCONNU",
            f"Service inconnu : {event['service_code']}",
        )

    event["region"] = optional_text(
        event["region"],
        "region",
    )

    event["motif_echec"] = optional_text(
        event["motif_echec"],
        "motif_echec",
    )

    if (
        event["type_evenement"] == "ECHOUE"
        and not event["motif_echec"]
    ):
        raise ValidationError(
            "MOTIF_ECHEC_ABSENT",
            "Un paiement echoue doit avoir un motif",
        )

    return event