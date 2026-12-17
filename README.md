# Test pratique Data Engineer 2026

Ce dépôt contient les solutions proposées pour les deux exercices du test pratique Data Engineer de Togo Data Lab.

## Exercice 1 : Pipeline de traitement des prix des marchés

Mise en place d'un pipeline ETL pour l'intégration, la normalisation et l'analyse des relevés de prix des marchés.

Principales fonctionnalités :

- Ingestion de fichiers CSV hétérogènes.
- Normalisation des données.
- Conversion des devises et des unités.
- Contrôles de qualité et quarantaine.
- Déduplication et gestion des mises à jour.
- Calcul des indicateurs mensuels.
- Interface de consultation.

Technologies : Python, PostgreSQL, Docker Compose et Streamlit.

[Documentation de l'exercice 1](./exercice1_pipeline_prix/README.md)

## Exercice 2 — Suivi des paiements des e-services

Mise en place d'un pipeline de traitement continu des événements de paiement.

Principales fonctionnalités :

- Simulation d'un flux d'événements.
- Normalisation des formats V1 et V2.
- Déduplication et reprise après interruption.
- Reconstruction des états des transactions.
- Calcul des encaissements.
- Indicateurs temporels et détection des dégradations.
- Interface de supervision.

Technologies : Python, PostgreSQL, Docker Compose et Streamlit.

[Documentation de l'exercice 2](./exercice2_paiements/README.md)

[Architecture](./exercice2_paiements/ARCHITECTURE.md)

[Choix techniques](./exercice2_paiements/DECISIONS.md)

## Résultats de validation

| Indicateur | Exercice 1 | Exercice 2 |
|---|---:|---:|
| Lignes ou messages sources | 3 208 | 81 126 |
| Enregistrements métier finaux | 3 000 | 78 450 |
| Rejets | 89 | 323 |
| Tests unitaires réussis | 76 | 74 |

Pour l'exercice 1, les enregistrements métier correspondent aux relevés de prix consolidés.

Pour l'exercice 2, ils correspondent aux événements de paiement uniques associés à 40 047 transactions.

Les procédures de reproduction des résultats figurent dans les README respectifs.

## Installation

Les deux exercices sont indépendants.

Docker et Docker Compose sont nécessaires pour construire et exécuter les services.

Chaque exercice possède son propre fichier de configuration `.env.example`, son Dockerfile et son fichier `docker-compose.yml`.

Les interfaces facultatives sont accessibles localement :

| Interface | Adresse |
|---|---|
| Exercice 1 | http://localhost:8501 |
| Exercice 2 | http://localhost:8502 |

Les fichiers contenant les paramètres confidentiels de connexion ne sont pas versionnés.

## Auteur

DAOUDA SAIBOU Abdoul-Hafiz