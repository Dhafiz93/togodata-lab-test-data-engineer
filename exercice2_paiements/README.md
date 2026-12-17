# Suivi en quasi temps réel des paiements des e-services

## Présentation

Ce projet traite les événements de paiement des services publics numériques. Il permet de suivre les encaissements, de reconstruire l'état des transactions, de détecter les dégradations des canaux de paiement et d'isoler les données non conformes.

La solution repose sur Python 3.11, PostgreSQL 18 et Docker Compose. Une interface Streamlit permet de consulter les résultats.

## Organisation du projet

```text
exercice2_paiements/
├── data/
├── src/
│   ├── config.py
│   ├── database.py
│   ├── simulator.py
│   ├── normalizer.py
│   └── consumer.py
├── sql/
├── scripts/
├── tests/
├── dashboard/
│   └── app.py
├── .env.example
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── ARCHITECTURE.md
├── DECISIONS.md
└── README.md
```

## 1. Démarrage

### Prérequis

- Docker
- Docker Compose

Aucune installation locale de Python ou de PostgreSQL n'est nécessaire.

Depuis le dossier `exercice2_paiements`, créer le fichier de configuration :

```bash
cp .env.example .env
```

Sous PowerShell :

```powershell
Copy-Item .env.example .env
```

Renseigner le mot de passe PostgreSQL dans le fichier `.env`.

Construire et démarrer les services :

```bash
docker compose up -d --build
```

Vérifier leur état :

```bash
docker compose ps -a
```

Le simulateur s'arrête normalement après la publication de toutes les lignes. Le consommateur reste actif pour traiter les messages disponibles.

Consulter les journaux :

```bash
docker compose logs -f simulator consumer
```

## 2. Simulation

Le simulateur accepte un débit configurable.

```bash
docker compose run --rm simulator python src/simulator.py --rate 500
```

Autres débits possibles :

```bash
docker compose run --rm simulator python src/simulator.py --rate 50
```

```bash
docker compose run --rm simulator python src/simulator.py --rate 5000
```

Ces valeurs représentent des débits cibles. Le débit réellement atteint dépend des ressources disponibles.

Le fichier source est identifié par son empreinte SHA-256. Lorsqu'une session est terminée, une nouvelle exécution du même fichier ne republie pas les messages.

Pour comparer plusieurs débits, utiliser des environnements Docker distincts disposant chacun d'un volume PostgreSQL neuf.

## 3. Traitement des données

Le simulateur enregistre les lignes brutes dans PostgreSQL, y compris les lignes JSON invalides.

Le consommateur récupère les messages en attente et effectue les opérations suivantes :

- Validation et normalisation des formats V1 et V2.
- Vérification des types d'événements et du référentiel des services.
- Conversion des horodatages en UTC.
- Validation des montants entiers en XOF.
- Déduplication par identifiant d'événement.
- Mise en quarantaine des messages invalides.
- Enregistrement transactionnel des résultats.

Les états des transactions sont reconstruits selon l'horodatage métier, indépendamment de l'ordre de réception.

Les détails du schéma canonique figurent dans `ARCHITECTURE.md`.

## 4. Chiffres de contrôle

Les résultats suivants ont été obtenus après traitement complet du fichier de novembre 2026.

### Qualité des données

| Indicateur | Nombre |
|---|---:|
| Messages reçus | 81 126 |
| Événements uniques | 78 450 |
| Doublons écartés | 2 353 |
| Messages rejetés | 323 |
| Messages en attente | 0 |
| Transactions distinctes | 40 047 |

Le taux de rejet est de 0,3981 %.

Répartition des rejets :

| Motif | Nombre |
|---|---:|
| JSON_INVALIDE | 263 |
| STRUCTURE_INVALIDE | 60 |
| Total | 323 |

Requêtes :

```sql
SELECT * FROM analytics.v_qualite_pipeline;

SELECT * FROM analytics.v_rejets_motifs;
```

Le contrôle de conservation donne :

```text
81 126 = 78 450 + 2 353 + 323
```

### État final des transactions

| État | Nombre |
|---|---:|
| INITIE | 2 030 |
| REUSSI | 34 361 |
| ECHOUE | 3 270 |
| REMBOURSE | 386 |
| Total | 40 047 |

```sql
SELECT *
FROM analytics.v_transactions_statut
ORDER BY statut;
```

### Encaissements nets

Les encaissements nets correspondent aux transactions dont l'état final est REUSSI. Les transactions remboursées sont exclues.

| Canal | Transactions | Montant XOF |
|---|---:|---:|
| TMONEY | 16 022 | 132 704 500 |
| FLOOZ | 13 120 | 112 900 500 |
| CARTE | 5 219 | 43 278 000 |
| Total | 34 361 | 288 883 000 |

```sql
SELECT * FROM analytics.v_encaissements_nets;

SELECT * FROM analytics.v_encaissements_canal;

SELECT * FROM analytics.v_encaissements_service;
```

### Incohérences de montant

159 transactions présentent un montant réussi différent du montant initié.

- 110 montants réussis sont supérieurs au montant initié.
- 49 sont inférieurs.
- La somme algébrique des écarts est de 56 500 XOF.

Ces écarts sont signalés sans correction automatique. Ils ne constituent pas, à eux seuls, une preuve de fraude.

```sql
SELECT *
FROM analytics.v_incoherences_montants;
```

### Alertes

Une alerte est active lorsqu'une fenêtre de 15 minutes contient au moins 10 transactions terminales pour un canal et que le taux d'échec dépasse strictement 40 %.

| Date UTC | Début | Canal | Transactions | Échecs | Taux |
|---|---|---|---:|---:|---:|
| 18/11/2026 | 14:00 | FLOOZ | 12 | 8 | 66,67 % |
| 18/11/2026 | 14:15 | FLOOZ | 14 | 11 | 78,57 % |
| 18/11/2026 | 14:30 | FLOOZ | 19 | 12 | 63,16 % |
| 18/11/2026 | 15:00 | FLOOZ | 19 | 11 | 57,89 % |
| 18/11/2026 | 15:15 | FLOOZ | 20 | 13 | 65,00 % |
| 24/11/2026 | 11:00 | TMONEY | 14 | 6 | 42,86 % |

Les résultats montrent plusieurs fenêtres de dégradation du canal FLOOZ le 18 novembre et une fenêtre concernant TMONEY le 24 novembre.

Aucune fenêtre active n'est relevée pour CARTE.

Les six fenêtres ne correspondent pas nécessairement à six incidents indépendants. Les données disponibles ne permettent pas d'établir la cause des dégradations.

```sql
SELECT *
FROM analytics.v_alertes_actives
ORDER BY fenetre_debut, canal;
```

### Exécution des requêtes

Ouvrir une session PostgreSQL :

```bash
docker compose exec db psql -U data_engineer -d paiements_eservices
```

Exécuter les requêtes précédentes ou utiliser les scripts SQL du dossier `sql/`.

Quitter avec `\q`.

## 5. Tests

### Tests unitaires

```bash
docker compose run --rm --build app python -m pytest tests/ -q
```

Résultat obtenu : 74 tests réussis.

Les tests couvrent notamment la normalisation, les champs obligatoires, les formats de données, les montants, les horodatages et la comparaison des événements dupliqués.

### Tests SQL

Sous PowerShell :

```powershell
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)

Get-Content .\sql\06_test_alertes.sql -Raw -Encoding UTF8 |
    docker compose exec -T db psql -U data_engineer -d paiements_eservices -v ON_ERROR_STOP=1
```

Les cinq scénarios SQL vérifient les conditions de déclenchement, la désactivation et la réactivation des alertes.

Les données de test sont annulées en fin de transaction.

## 6. Démonstration de reprise après incident

La procédure suivante utilise deux projets Docker indépendants. Les noms doivent correspondre à des environnements neufs.

### Exécution de référence

Sous PowerShell :

```powershell
docker compose -p demo_reference up -d --build db consumer

docker compose -p demo_reference run --rm simulator python src/simulator.py --rate 500
```

Attendre que le nombre de messages en attente soit nul :

```powershell
docker compose -p demo_reference exec -T db psql -U data_engineer -d paiements_eservices -c "SELECT * FROM analytics.v_qualite_pipeline;"
```

Enregistrer les signatures de référence :

```powershell
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)

$reference = Get-Content .\sql\07_signature_resultats.sql -Raw -Encoding UTF8 |
    docker compose -p demo_reference exec -T db psql -U data_engineer -d paiements_eservices -At -v ON_ERROR_STOP=1

if ($LASTEXITCODE -ne 0 -or @($reference).Count -ne 21) {
    throw "Signature de référence incomplète"
}
```

### Exécution avec incident

```powershell
docker compose -p demo_incident up -d --build db consumer

docker compose -p demo_incident build simulator
```

Exécuter le bloc suivant sans interruption manuelle :

```powershell
docker compose -p demo_incident run -d --name demo_simulateur simulator python src/simulator.py --rate 500

Start-Sleep -Seconds 20

docker compose -p demo_incident exec -T db psql -U data_engineer -d paiements_eservices -c "SELECT * FROM analytics.v_qualite_pipeline;"

docker compose -p demo_incident kill -s SIGKILL consumer

Start-Sleep -Seconds 15

docker compose -p demo_incident exec -T db psql -U data_engineer -d paiements_eservices -c "SELECT * FROM analytics.v_qualite_pipeline;"

docker kill --signal=SIGKILL demo_simulateur

docker compose -p demo_incident exec -T db psql -U data_engineer -d paiements_eservices -c "SELECT session_id, derniere_ligne, statut FROM staging.sessions_rejeu;"
```

Vérifier que le checkpoint est inférieur au nombre total de lignes et que l'interruption a effectivement eu lieu pendant la publication.

Redémarrer le consommateur et reprendre la simulation :

```powershell
docker compose -p demo_incident up -d consumer

docker rm demo_simulateur

docker compose -p demo_incident run --rm simulator python src/simulator.py --rate 500
```

Attendre que tous les messages soient traités :

```powershell
docker compose -p demo_incident exec -T db psql -U data_engineer -d paiements_eservices -c "SELECT * FROM analytics.v_qualite_pipeline;"
```

### Comparaison

```powershell
$reprise = Get-Content .\sql\07_signature_resultats.sql -Raw -Encoding UTF8 |
    docker compose -p demo_incident exec -T db psql -U data_engineer -d paiements_eservices -At -v ON_ERROR_STOP=1

if ($LASTEXITCODE -ne 0 -or @($reprise).Count -ne 21) {
    throw "Signature après reprise incomplète"
}

$differences = Compare-Object -ReferenceObject $reference -DifferenceObject $reprise

if ($differences) {
    $differences
} else {
    Write-Host "Résultats identiques"
}
```

Les signatures comparent les résultats métier et le contenu des données, sans inclure les identifiants techniques ni les dates de traitement.

Lors de la validation du prototype, les résultats finaux du scénario avec interruption étaient identiques à ceux de l'exécution de référence.

## 7. Performances observées

Le scénario de reprise exécuté avec un débit cible de 500 événements par seconde a donné les mesures suivantes :

| Indicateur | Valeur |
|---|---:|
| Messages analysés | 81 126 |
| Latence moyenne | 1,838 s |
| Latence P95 | 14,623 s |
| Latence maximale | 18,425 s |

La latence correspond à la différence entre la date de réception du message et sa date de traitement enregistrée.

Elle inclut le temps d'attente dans la file, mais ne mesure pas le délai complet entre le paiement réel et sa visibilité, ni le délai complet de détection d'une dégradation.

Le débit maximal soutenable n'a pas été déterminé.

## 8. Interface de supervision

Activer le dashboard :

```bash
docker compose --profile interface up -d --build dashboard
```

Adresse : http://localhost:8502

L'interface comprend neuf pages :

- Tableau de bord.
- Supervision du flux.
- Transactions.
- Encaissements.
- Indicateurs temporels.
- Alertes.
- Qualité des données.
- Incohérences.
- Tests et performances.

Elle consulte directement les données PostgreSQL et s'actualise toutes les cinq secondes.

Les tableaux peuvent être exportés au format CSV.

Les regroupements horaires et journaliers sont des agrégations de visualisation. La règle des alertes reste basée sur les fenêtres de 15 minutes.

## 9. Arrêt des services

```bash
docker compose --profile interface down
```

Les données sont conservées dans le volume PostgreSQL.

L'option `-v` supprime les volumes. Elle ne doit être utilisée que pour réinitialiser volontairement un environnement de test.

## 10. Limites connues

- PostgreSQL constitue un point unique de défaillance.
- La conservation effective sur cinq ans nécessite une politique de sauvegarde et d'archivage.
- La capacité maximale et les performances sur l'infrastructure cible restent à mesurer.
- Le délai de détection inférieur à cinq minutes n'a pas été validé de bout en bout.
- Les fenêtres fixes peuvent séparer une dégradation située à cheval sur deux fenêtres.
- Le rapprochement avec le relevé opérateur TMoney n'est pas implémenté.
- Le dashboard est destiné à un usage local, sans authentification ni compte PostgreSQL dédié à la consultation.

Les choix techniques et les possibilités d'évolution sont détaillés dans `DECISIONS.md`.