# Architecture du pipeline de paiements

## 1. Architecture retenue

J'ai retenu une architecture composée d'un simulateur Python, d'une file persistante PostgreSQL et d'un consommateur Python.

PostgreSQL assure également le stockage des événements normalisés, la reconstruction des états métier et le calcul des indicateurs.

Ce choix limite le nombre de services à administrer tout en permettant un traitement continu des événements.

```mermaid
flowchart TD
    A[Fichier JSONL] --> B[Simulateur Python]
    B --> C[Messages bruts PostgreSQL]
    B --> D[Checkpoint]
    C --> E[Consommateur Python]
    R[Référentiel des services] --> E
    E --> F[Normalisation et validation]
    F --> G{Message valide}
    G -->|Non| H[Quarantaine]
    G -->|Oui| I{Événement déjà connu}
    I -->|Non| J[Événements canoniques]
    I -->|Identique| K[Statut DOUBLON]
    I -->|Conflictuel| H
    J --> L[Vues métier]
    J --> M[Détection des alertes]
    M --> N[Table des alertes]
    L --> O[Dashboard Streamlit]
    N --> O
    H --> O
    C --> O
    D --> O
```

## 2. Composants

| Composant | Rôle |
|---|---|
| simulator.py | Publication des lignes JSONL à débit configurable |
| normalizer.py | Validation et conversion des formats V1 et V2 |
| consumer.py | Traitement transactionnel et déduplication |
| config.py | Centralisation des paramètres |
| database.py | Connexion PostgreSQL |
| PostgreSQL | File persistante, stockage et analyses |
| Streamlit | Consultation des résultats |
| Docker Compose | Construction et démarrage des services |

## 3. Organisation de la base

La base est divisée en quatre schémas.

| Table | Fonction |
|---|---|
| staging.sessions_rejeu | Sessions de publication et checkpoints |
| staging.messages_bruts | Conservation des lignes sources et file d'attente |
| core.services | Référentiel des services |
| core.evenements | Événements normalisés et uniques |
| quarantaine.messages_rejetes | Messages invalides et motifs |
| analytics.alertes | Alertes et historique de leur actualisation |

Les relations entre les tables permettent de retrouver le message source associé à un événement normalisé ou à un rejet.

Les index portent principalement sur les messages en attente, les identifiants de transaction, les horodatages, les canaux et les services.

## 4. Schéma canonique

Les deux versions de l'API sont converties vers une représentation commune.

| Champ canonique | Type | Source V1 | Source V2 |
|---|---|---|---|
| event_id | UUID | event_id | eventId |
| transaction_id | VARCHAR | transaction_id | tx.id |
| type_evenement | VARCHAR | type | eventType |
| horodatage_utc | TIMESTAMPTZ | ts | occurredAt |
| montant_xof | BIGINT | montant | tx.amount |
| devise | VARCHAR | devise | tx.currency |
| service_code | VARCHAR | service_code | service.code |
| canal | VARCHAR | canal | payment.method et payment.provider |
| region | TEXT | region | geo.region |
| motif_echec | TEXT | Motif source si présent | failure.reason |
| schema_version | SMALLINT | 1 par défaut | schema_version |

### Correspondance des événements

| V1 | V2 | Type canonique |
|---|---|---|
| PAIEMENT_INITIE | payment.initiated | INITIE |
| PAIEMENT_REUSSI | payment.succeeded | REUSSI |
| PAIEMENT_ECHOUE | payment.failed | ECHOUE |
| PAIEMENT_REMBOURSE | payment.refunded | REMBOURSE |

### Correspondance des canaux V2

| Méthode | Fournisseur | Canal canonique |
|---|---|---|
| mobile_money | tmoney | TMONEY |
| mobile_money | flooz | FLOOZ |
| carte_bancaire | visa | CARTE |

Les horodatages ISO de la version V1 et les timestamps en millisecondes de la version V2 sont convertis en UTC.

Les montants sont validés avant conversion en entiers. Seule la devise XOF est acceptée.

La région peut être absente. Un motif d'échec est obligatoire pour un événement ECHOUE.

## 5. Publication et reprise du simulateur

Le simulateur calcule l'empreinte SHA-256 du fichier source et recherche une session correspondante.

Les lignes sont publiées par lots dans `staging.messages_bruts`.

Chaque lot et son checkpoint sont enregistrés dans une même transaction.

La contrainte d'unicité sur le couple `(session_id, numero_ligne)` empêche la republication d'une ligne déjà enregistrée dans la même session.

Un verrou consultatif PostgreSQL empêche deux simulateurs de publier simultanément le même fichier.

En cas d'arrêt brutal, la reprise s'effectue après la dernière ligne dont la publication a été validée.

Les lignes malformées ne sont pas supprimées par le simulateur.

## 6. Traitement du consommateur

Le consommateur sélectionne les messages ayant le statut EN_ATTENTE.

La sélection utilise `FOR UPDATE SKIP LOCKED` afin de verrouiller les messages pendant leur traitement.

Chaque message reçoit l'un des statuts suivants :

| Statut | Signification |
|---|---|
| EN_ATTENTE | Message enregistré mais non traité |
| TRAITE | Événement valide inséré |
| DOUBLON | Événement déjà connu et identique |
| REJETE | Message invalide ou doublon conflictuel |

L'insertion de l'événement ou du rejet et la mise à jour du statut sont effectuées dans une même transaction.

Si le consommateur est interrompu avant le commit, PostgreSQL annule les modifications non validées. Les messages concernés restent disponibles pour une nouvelle tentative.

## 7. Déduplication

La déduplication intervient à deux niveaux.

Le premier concerne la publication des lignes du fichier. Le second concerne les événements métier.

La clé primaire `event_id` empêche l'insertion multiple d'un même événement canonique.

Lorsqu'un identifiant existe déjà, les champs métier sont comparés.

Un événement identique est classé comme doublon. Un événement présentant le même identifiant mais un contenu métier différent est placé en quarantaine.

La première version valide enregistrée est conservée.

## 8. Reconstruction des transactions

La vue `core.transactions` sélectionne l'événement le plus récent de chaque transaction selon son horodatage métier.

L'identifiant de l'événement sert de critère de départage lorsque deux horodatages sont identiques.

Cette méthode permet de reconstruire les états sans dépendre de l'ordre de réception.

Les transactions dont l'état final est REUSSI alimentent les encaissements nets. Les transactions remboursées en sont exclues.

Les écarts entre le montant initié et le montant réussi sont exposés dans une vue distincte.

## 9. Indicateurs temporels

Les événements REUSSI et ECHOUE sont regroupés dans des fenêtres fixes de 15 minutes en UTC.

Pour une fenêtre et un canal donnés, une transaction terminale est comptée une seule fois. En présence de plusieurs événements terminaux, le plus récent est retenu.

Les vues analytiques fournissent :

- Le nombre de transactions terminales.
- Le nombre de réussites et d'échecs.
- Le taux d'échec.
- Le montant brut des paiements réussis.

Ces indicateurs sont disponibles par canal et par service.

Le taux d'échec est calculé en divisant le nombre d'échecs par le nombre de transactions terminales.

Les montants bruts par fenêtre ne doivent pas être confondus avec les encaissements nets reconstruits à partir des états finaux.

## 10. Détection des alertes

Une alerte est active si les deux conditions suivantes sont réunies :

- Au moins 10 transactions terminales dans la fenêtre.
- Un taux d'échec strictement supérieur à 40 %.

Un trigger PostgreSQL actualise les alertes lors de l'insertion des événements terminaux.

La clé composée du début de fenêtre et du canal empêche la création de plusieurs alertes pour une même fenêtre.

L'actualisation est réalisée dans la transaction d'insertion. Les résultats deviennent visibles après le commit.

## 11. Événements tardifs

Les fenêtres sont déterminées à partir de l'horodatage métier et non de la date de réception.

Un événement reçu tardivement est donc affecté à sa fenêtre d'origine.

Les vues tiennent compte des événements nouvellement enregistrés et le trigger actualise les alertes concernées.

Une alerte peut être désactivée si des réussites tardives font descendre le taux d'échec sous le seuil. Elle peut également être réactivée.

Aucune fenêtre n'est définitivement fermée dans le prototype.

## 12. Garantie de livraison

La solution repose sur un traitement au moins une fois associé à des opérations idempotentes.

La persistance des messages, les checkpoints, les transactions PostgreSQL et les contraintes d'unicité permettent de reprendre le traitement sans reproduire les effets métier déjà validés.

Il ne s'agit pas d'une garantie exactement une fois de bout en bout applicable à toutes les situations.

La perte du disque, la corruption du stockage ou la disparition du fichier source nécessitent des mécanismes supplémentaires.

## 13. Déploiement

Les services sont définis dans `docker-compose.yml`.

| Service | Fonction |
|---|---|
| db | Base PostgreSQL |
| simulator | Publication du fichier source |
| consumer | Traitement continu |
| app | Diagnostic et tests |
| dashboard | Interface facultative |

Le volume PostgreSQL assure la persistance des données.

Les fichiers sources sont montés en lecture seule dans les conteneurs de traitement.

Le dashboard utilise des transactions SQL en lecture seule et un accès réseau limité à la machine locale.

## 14. Exploitation et évolution

Les principaux indicateurs de supervision sont le nombre de messages en attente, le taux de rejet, les checkpoints, les latences et les journaux des services.

Pour une utilisation en production, il faudra compléter le prototype par des sauvegardes, des tests de restauration, une supervision des ressources et une politique de conservation des données brutes.

Le partitionnement des grandes tables et la séparation des charges analytiques pourront être envisagés si la croissance du volume dégrade les performances.

Le recours à un broker spécialisé deviendra pertinent si PostgreSQL ne permet plus de respecter les objectifs de débit, de disponibilité ou de latence.