"""Controle de la normalisation sur les donnees sources."""

import csv
import sys

from collections import Counter
from pathlib import Path


# ==================================================
# CONFIGURATION DES CHEMINS
# ==================================================

BASE_DIR = Path(__file__).resolve().parent.parent

sys.path.insert(0, str(BASE_DIR / "src"))

from normalizer import normalize_event, ValidationError


EVENTS_FILE = (
    BASE_DIR / "data" / "paiements_eservices_2026-11.jsonl"
)

SERVICES_FILE = (
    BASE_DIR / "data" / "services_ref.csv"
)


# ==================================================
# CHARGEMENT DES SERVICES DE REFERENCE
# ==================================================

with SERVICES_FILE.open(
    encoding="utf-8-sig",
    newline="",
) as fichier:

    dialect = csv.Sniffer().sniff(
        fichier.read(4096),
        delimiters=",;\t",
    )

    fichier.seek(0)

    valid_services = {
        row["service_code"].strip().upper()
        for row in csv.DictReader(fichier, dialect=dialect)
    }


# ==================================================
# INITIALISATION DES COMPTEURS
# ==================================================

total = 0
valides = 0
doublons = 0

rejets = Counter()
versions = Counter()
types = Counter()
canaux = Counter()

event_ids = set()


# ==================================================
# LECTURE ET NORMALISATION DES EVENEMENTS
# ==================================================

with EVENTS_FILE.open(
    encoding="utf-8",
) as fichier:

    for ligne in fichier:

        total += 1

        try:
            event = normalize_event(
                ligne,
                valid_services,
            )

        except ValidationError as erreur:

            rejets[erreur.code] += 1
            continue

        valides += 1

        versions[event["schema_version"]] += 1

        event_id = event["event_id"]

        # Detection des identifiants deja rencontres
        if event_id in event_ids:

            doublons += 1
            continue

        event_ids.add(event_id)

        types[event["type_evenement"]] += 1
        canaux[event["canal"]] += 1


# ==================================================
# CALCUL DES INDICATEURS
# ==================================================

nombre_rejets = sum(rejets.values())
nombre_uniques = len(event_ids)

taux_normalisation = (
    valides / total * 100 if total else 0
)

taux_rejet = (
    nombre_rejets / total * 100 if total else 0
)

taux_doublons = (
    doublons / total * 100 if total else 0
)


# ==================================================
# AFFICHAGE DES RESULTATS
# ==================================================

print("\n=== CONTROLE DE NORMALISATION ===")

print("Services de reference :", len(valid_services))
print("Messages lus :", total)
print("Messages normalises :", valides)
print("Messages rejetes :", nombre_rejets)
print("Doublons event_id :", doublons)
print("Evenements uniques :", nombre_uniques)


print("\n=== REPARTITION PAR VERSION ===")

for version, nombre in sorted(versions.items()):
    print(f"Version {version} : {nombre}")


print("\n=== MOTIFS DE REJET ===")

for motif, nombre in sorted(rejets.items()):
    print(f"{motif} : {nombre}")


print("\n=== TYPES D'EVENEMENTS UNIQUES ===")

for type_evenement, nombre in sorted(types.items()):
    print(f"{type_evenement} : {nombre}")


print("\n=== CANAUX DE PAIEMENT ===")

for canal, nombre in sorted(canaux.items()):
    print(f"{canal} : {nombre}")


print("\n=== INDICATEURS DE QUALITE ===")

print(f"Taux de normalisation : {taux_normalisation:.2f} %")
print(f"Taux de rejet : {taux_rejet:.2f} %")
print(f"Taux de doublons : {taux_doublons:.2f} %")


# ==================================================
# CONTROLES AUTOMATISES
# ==================================================

print("\n=== VERIFICATION DES CONTROLES ===")


# Controle 1 : services de reference

assert len(valid_services) == 8, (
    "Nombre de services incorrect"
)

print("[OK] Services de reference")


# Controle 2 : volumes de messages

assert total == 81126, (
    "Nombre de messages lus incorrect"
)

assert valides == 80803, (
    "Nombre de messages normalises incorrect"
)

assert nombre_rejets == 323, (
    "Nombre de messages rejetes incorrect"
)

print("[OK] Volumes de messages")


# Controle 3 : motifs de rejet

assert rejets["JSON_INVALIDE"] == 263, (
    "Nombre de JSON invalides incorrect"
)

assert rejets["STRUCTURE_INVALIDE"] == 60, (
    "Nombre de structures invalides incorrect"
)

assert dict(rejets) == {
    "JSON_INVALIDE": 263,
    "STRUCTURE_INVALIDE": 60,
}, "Repartition des rejets incorrecte"

print("[OK] Motifs de rejet")


# Controle 4 : doublons et evenements uniques

assert doublons == 2353, (
    "Nombre de doublons incorrect"
)

assert nombre_uniques == 78450, (
    "Nombre d'evenements uniques incorrect"
)

print("[OK] Doublons et evenements uniques")


# Controle 5 : versions des evenements

assert dict(versions) == {
    1: 44265,
    2: 36538,
}, "Repartition des versions incorrecte"

print("[OK] Versions des evenements")


# Controle 6 : types d'evenements uniques

assert dict(types) == {
    "INITIE": 40047,
    "REUSSI": 34747,
    "ECHOUE": 3270,
    "REMBOURSE": 386,
}, "Repartition des types incorrecte"

print("[OK] Types d'evenements")


# Controle 7 : canaux de paiement

assert dict(canaux) == {
    "TMONEY": 36572,
    "FLOOZ": 29955,
    "CARTE": 11923,
}, "Repartition des canaux incorrecte"

print("[OK] Canaux de paiement")


# Controle 8 : conservation des messages

assert total == (
    nombre_uniques
    + doublons
    + nombre_rejets
), "Incoherence dans la conservation des messages"

print("[OK] Conservation des messages")


# Controle 9 : coherence de la normalisation

assert valides == nombre_uniques + doublons, (
    "Incoherence des messages normalises"
)

print("[OK] Coherence de la normalisation")


# Controle 10 : coherence des compteurs

assert sum(versions.values()) == valides, (
    "Incoherence du compteur des versions"
)

assert sum(types.values()) == nombre_uniques, (
    "Incoherence du compteur des types"
)

assert sum(canaux.values()) == nombre_uniques, (
    "Incoherence du compteur des canaux"
)

print("[OK] Coherence des compteurs")


# ==================================================
# RESULTAT FINAL
# ==================================================

print("\n" + "=" * 50)
print("Tous les controles sont reussis.")
print("10/10 controles valides.")
print("=" * 50)