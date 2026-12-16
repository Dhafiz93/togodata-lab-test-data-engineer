# Exercice 1 — Pipeline batch incrémental

**Candidat :** DAOUDA SAIBOU Abdoul-Hafiz

Pipeline d'ingestion des relevés de prix agricoles avec Python, PostgreSQL et Docker Compose.

## 1. Démarrage

Prérequis : Docker et Docker Compose.

Depuis le dossier `exercice1_pipeline_prix`, créer le fichier `.env` :

```bash
cp .env.example .env
```

Sous PowerShell :

```powershell
Copy-Item .env.example .env
```

Renseigner `POSTGRES_PASSWORD` dans le fichier `.env`, puis démarrer les services :

```bash
docker compose up --build
```

Les scripts SQL sont exécutés automatiquement lors de la première initialisation de PostgreSQL. Le service d'ingestion attend que la base soit disponible avant de démarrer.

Pour traiter de nouveaux fichiers, les déposer dans `data/inbox`, puis exécuter :

```bash
docker compose run --rm ingestion
```

Pour arrêter les services sans supprimer les données :

```bash
docker compose down
```

## 2. Architecture

```text
data/inbox (CSV)
       |
       v
Pipeline Python
       |
       v
PostgreSQL
  |-- staging
  |-- core
  |-- quarantaine
       |
       v
Vues SQL / Streamlit
```

Organisation du projet :

```text
exercice1_pipeline_prix/
├── data/
│   ├── inbox/
│   └── reference/
├── src/
├── sql/
├── tests/
├── dashboard/
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── .env.example
├── DECISIONS.md
└── README.md
```

Le service `db` héberge PostgreSQL 18 avec un volume persistant. Le service `ingestion` exécute le pipeline Python 3.11. Le service `dashboard` est facultatif.

La base est organisée en trois schémas :

| Schéma | Contenu |
|---|---|
| staging | Données brutes et journal d'ingestion |
| core | Référentiels, relevés validés et vues analytiques |
| quarantaine | Lignes rejetées et motifs de rejet |

## 3. Choix techniques

- Python pour la lecture et la normalisation des fichiers CSV.
- Psycopg pour les échanges avec PostgreSQL.
- SHA-256 pour identifier les fichiers indépendamment de leur nom.
- JSONB pour conserver les données brutes et rejetées.
- Une transaction PostgreSQL par fichier pour garantir l'annulation des écritures en cas d'échec.
- `INSERT ... ON CONFLICT` pour gérer les corrections selon `date_saisie`.
- `Decimal` pour les calculs monétaires et les conversions.

Les prix sont convertis en XOF/kg ou XOF/litre selon le produit. Le taux EUR/XOF utilisé est de 655,957.

Les vues `core.v_prix_mensuels` et `core.v_alertes_hausse` permettent respectivement de suivre les statistiques mensuelles et les hausses du prix médian supérieures à 15 %. La comparaison mensuelle utilise la fonction SQL `LAG()`.

Les justifications et alternatives sont détaillées dans [DECISIONS.md](./DECISIONS.md).

### Règle de détection des prix aberrants

La médiane des prix unitaires est calculée par produit, année, mois et unité de référence.

Un prix est rejeté lorsqu'il est inférieur à `médiane / 5` ou supérieur à `médiane × 5`.

Cette règle s'applique aux groupes contenant au moins dix observations. La médiane a été retenue pour sa moindre sensibilité aux valeurs extrêmes.

## 4. Chiffres de contrôle

Résultats obtenus le 16 décembre 2026 sur une base de validation initialement vide, avec les trois fichiers sources.

### Résultats par fichier

| Indicateur | Octobre | Novembre | Décembre | Total |
|---|---:|---:|---:|---:|
| Lignes lues | 1284 | 1230 | 694 | 3208 |
| Lignes acceptées | 1222 | 1172 | 666 | 3060 |
| Doublons et versions écartés | 33 | 17 | 9 | 59 |
| Rejets | 29 | 41 | 19 | 89 |
| Insertions | 1222 | 1172 | 606 | 3000 |
| Mises à jour | 0 | 0 | 60 | 60 |

Nombre final de relevés valides : **3000**.

Nombre de corrections appliquées : **60**.

Aucun identifiant dupliqué dans `core.releves_prix`.

Les données brutes contiennent 45 occurrences identiques supplémentaires et 75 identifiants présentant plusieurs versions distinctes. Les 59 occurrences écartées correspondent aux doublons et versions non retenues pendant le traitement.

Vérification des compteurs :

```text
3208 = 3060 + 89 + 59
3060 = 3000 + 60
```

### Rejets par motif

| Motif | Nombre |
|---|---:|
| DATE_INVALIDE | 17 |
| MARCHE_INCONNU | 17 |
| PRIX_ABERRANT | 14 |
| PRIX_NON_POSITIF | 9 |
| PRODUIT_INCONNU | 9 |
| DATE_FUTURE | 7 |
| PRIX_NON_NUMERIQUE | 6 |
| PRIX_ABSENT | 5 |
| UNITE_NON_CONVERTIBLE | 4 |
| DATE_ABSENTE | 1 |
| **Total** | **89** |

### Prix médian national du maïs

| Mois | Prix médian (XOF/kg) | Nombre de relevés |
|---|---:|---:|
| Octobre 2026 | 238,00 | 129 |
| Novembre 2026 | 222,05 | 124 |
| Décembre 2026 | 216,00 | 58 |

Aucune hausse mensuelle du prix médian supérieure à 15 % n'a été observée dans les groupes région-produit.

Les chiffres peuvent être vérifiés avec le script `sql/04_controles.sql`.

Sous Linux :

```bash
docker compose exec -T db psql -U data_engineer -d prix_marches -P pager=off -v ON_ERROR_STOP=1 < sql/04_controles.sql
```

Sous PowerShell :

```powershell
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Get-Content .\sql\04_controles.sql -Raw -Encoding UTF8 |
docker compose exec -T db psql -U data_engineer -d prix_marches -P pager=off -v ON_ERROR_STOP=1
```

Adapter les identifiants aux variables du fichier `.env` si nécessaire.

## 5. Tests et validation

### Tests unitaires

```bash
docker compose run --rm --no-deps -v "${PWD}/tests:/app/tests:ro" ingestion python -m pytest /app/tests -v
```

Résultat : 76 tests réussis, dont 56 tests de transformation et 20 tests de qualité.

### Tests d'intégration

| Test | Résultat observé |
|---|---|
| Dépôt progressif des fichiers | Chargement incrémental validé |
| Relance sur trois fichiers traités | 0 traité, 3 ignorés |
| Ajout d'une copie renommée | 0 traité, 4 ignorés |
| Unicité des identifiants | Aucun doublon dans core |
| Contrôles d'intégrité SQL | 4/4 réussis |
| Rollback transactionnel | Écritures annulées après violation de contrainte |
| Reprise après correction | Traitement réussi |

Le test de rollback a été effectué dans une base isolée. Une contrainte incompatible avec les données a provoqué un échec volontaire. Après vérification de l'annulation des écritures et suppression de cette contrainte, le pipeline a été relancé avec succès.

## 6. Questions de réflexion

### Pourquoi utiliser l'empreinte du contenu plutôt que le nom du fichier ?

Un fichier peut être renommé sans modification de son contenu. SHA-256 permet de reconnaître ce fichier et d'éviter son retraitement. Cette méthode ne détecte toutefois pas l'équivalence métier de deux fichiers dont l'encodage, le séparateur ou l'ordre des lignes diffère. La déduplication par `releve_id` complète donc ce contrôle.

### Comment adapter l'architecture à plusieurs millions de lignes par heure ?

Je remplacerais la lecture complète en mémoire par une lecture par lots et les insertions individuelles par des chargements PostgreSQL COPY. Les transformations et la déduplication pourraient être réalisées ensemblistement dans PostgreSQL. Le partitionnement et la parallélisation seraient envisagés après mesure des performances.

### La règle d'aberrance peut-elle rejeter un véritable choc de prix ?

Oui. Une pénurie ou une période festive peut provoquer une variation réelle dépassant les seuils retenus. En production, je prévoirais une validation des anomalies, une comparaison historique et une analyse des variations sur plusieurs marchés avant de confirmer ou de réintégrer les relevés concernés.

## 7. Interface de supervision (bonus)

Une interface Streamlit permet de consulter les indicateurs, les données brutes, les données validées, les rejets, l'historique et les vues analytiques.

Elle permet également d'importer des fichiers CSV, de lancer le pipeline et d'exécuter les tests.

Démarrage :

```bash
docker compose --profile interface up -d --build db dashboard
```

Adresse :

```text
http://localhost:8501/
```

Sur une base vide, lancer une première ingestion depuis l'interface.

L'importation d'une copie renommée depuis le navigateur a été testée avec succès. La détection anticipée des doublons et le rapport d'ingestion détaillé constituent une dernière amélioration dont la validation fonctionnelle reste à confirmer.

Le dashboard n'est pas nécessaire au fonctionnement du pipeline.

## 8. Limites connues

- Les fichiers CSV sont chargés intégralement en mémoire.
- La validation des dates futures dépend de la date d'exécution.
- La règle d'aberrance peut rejeter des variations réelles de prix.
- Seul le premier motif de rejet est enregistré pour chaque ligne.
- À date de saisie identique, la version déjà retenue est conservée.
- Les référentiels existants ne sont pas automatiquement actualisés.
- L'empreinte des fichiers ne tient pas compte des changements de règles de transformation.
- Le dashboard est destiné à une utilisation locale, sans authentification.
- Le test d'idempotence intégré compare les compteurs, pas l'intégralité du contenu des tables.