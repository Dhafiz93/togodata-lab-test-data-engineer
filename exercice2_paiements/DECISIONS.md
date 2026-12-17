# Choix techniques et décisions

## 1. Choix de l'architecture

J'ai retenu Python et PostgreSQL plutôt qu'une infrastructure distribuée complète.

Le volume actuel, de l'ordre de 80 000 événements par mois, ne justifie pas à lui seul le déploiement d'un cluster de streaming.

PostgreSQL fournit les transactions, les contraintes d'unicité, les mécanismes de verrouillage et les fonctions analytiques nécessaires au prototype.

Cette approche permet également de limiter les opérations de maintenance pour une équipe de deux personnes.

## 2. Architectures envisagées

Trois architectures ont été considérées.

### Python et PostgreSQL

Le simulateur publie les messages dans une table persistante. Un consommateur Python les traite par lots. PostgreSQL assure le stockage et les calculs analytiques.

### RabbitMQ, Python et PostgreSQL

RabbitMQ assure le transport des messages. Les consommateurs Python réalisent le traitement et PostgreSQL conserve les résultats.

Cette solution sépare la file d'attente du stockage métier, mais nécessite l'administration d'un service supplémentaire.

### Kafka, Flink et PostgreSQL

Kafka conserve les flux d'événements. Flink assure le traitement continu, les fenêtres temporelles et la gestion des états. PostgreSQL expose les résultats métier.

Cette architecture est adaptée aux volumes importants et aux traitements distribués, mais demande davantage de ressources et de compétences d'exploitation.

## 3. Comparaison selon les besoins

| Besoin | Python/PostgreSQL | RabbitMQ/Python/PostgreSQL | Kafka/Flink/PostgreSQL |
|---|---|---|---|
| B1 : encaissements rapides | Vues SQL après commit | Consommation asynchrone puis stockage | Traitement continu |
| B2 : alertes | Trigger et fenêtres SQL | Calcul dans le consommateur ou PostgreSQL | Fenêtres et états Flink |
| B3 : fiabilité | Transactions et unicité | Accusés de réception et idempotence | Offsets, checkpoints et écritures idempotentes |
| B4 : état courant | Reconstruction SQL | Reconstruction SQL ou état applicatif | État distribué ou stockage externe |
| B5 : audit et rejeu | Conservation brute et archivage à prévoir | Stockage brut externe nécessaire | Rétention Kafka et archivage |
| B6 : données invalides | Quarantaine PostgreSQL | File de rejet ou table dédiée | Flux de rejet ou stockage dédié |

Les trois architectures peuvent répondre aux besoins fonctionnels sous réserve d'une configuration adaptée.

Les garanties de latence, de conservation et de disponibilité ne découlent pas automatiquement du choix d'un outil.

## 4. Comparaison opérationnelle

| Critère | Python/PostgreSQL | RabbitMQ/Python/PostgreSQL | Kafka/Flink/PostgreSQL |
|---|---|---|---|
| Complexité d'exploitation | Faible | Intermédiaire | Élevée |
| Nombre de composants | Limité | Intermédiaire | Important |
| Consommation de ressources | Relativement faible | Intermédiaire | Plus importante |
| Reprise après panne | Transactions et checkpoints | Messages non acquittés et rejeu | Offsets et checkpoints |
| Montée en charge | Principalement verticale au départ | Consommateurs multiples | Distribution et partitionnement |
| Équipe de deux personnes | Maintenance plus accessible | Compétences broker nécessaires | Compétences distribuées nécessaires |

Cette comparaison est qualitative. Les architectures alternatives n'ont pas fait l'objet de benchmarks dans le cadre du projet.

## 5. Respect des besoins B1 à B6

### B1 — Visibilité des encaissements

Les vues PostgreSQL exposent les résultats dès la validation des transactions SQL.

Le dashboard actualise les données toutes les cinq secondes.

Les mesures obtenues montrent une latence réception-traitement inférieure à cinq minutes sur le jeu de données testé.

Le délai complet entre un paiement réel et sa visibilité n'a toutefois pas été mesuré.

### B2 — Détection des dégradations

Le trigger actualise les alertes sans attendre une exécution planifiée.

Les tests SQL vérifient les seuils et le comportement en présence d'événements tardifs.

Le rejeu complet a produit six fenêtres d'alerte actives.

L'objectif de détection en moins de cinq minutes après le début réel d'une dégradation reste à vérifier de bout en bout. Le délai dépend notamment du volume de transactions terminales et de leur délai d'arrivée.

### B3 — Absence de perte et de double comptage

Les checkpoints du simulateur, les transactions PostgreSQL et les contraintes d'unicité assurent la reprise du traitement.

Le scénario d'arrêt brutal et de redémarrage a produit les mêmes résultats métier que l'exécution sans incident.

Cette validation concerne les interruptions testées, et non la destruction du stockage.

### B4 — État courant des transactions

Les états sont reconstruits selon les horodatages métier.

Un événement ancien reçu après un événement récent ne remplace donc pas automatiquement l'état courant.

### B5 — Conservation et rejeu

Les lignes brutes sont conservées dans PostgreSQL, y compris les messages invalides.

Le fichier source peut être rejoué dans un environnement indépendant.

Une conservation effective sur cinq ans nécessite une politique d'archivage, de sauvegarde et de restauration. Cette politique n'est pas automatisée dans le prototype.

### B6 — Données non conformes

Les messages invalides sont isolés dans la quarantaine avec un code et un motif de rejet.

Le traitement des autres messages peut se poursuivre.

## 6. File persistante PostgreSQL

Une table PostgreSQL est utilisée comme file d'attente plutôt qu'une file Python en mémoire.

Une file en mémoire aurait été plus simple, mais son contenu aurait été perdu lors de l'arrêt du processus.

La table persistante permet de conserver les messages et leur statut indépendamment du cycle de vie du consommateur.

En contrepartie, la file d'attente partage les ressources de la base avec les traitements analytiques.

## 7. Traitement par lots

Le simulateur et le consommateur utilisent des lots configurables.

Un traitement ligne par ligne avec un commit systématique augmenterait le nombre d'échanges avec PostgreSQL.

Une transaction couvrant le fichier entier augmenterait le volume de travail à recommencer après une interruption.

Les lots constituent un compromis entre débit, latence et coût de reprise.

La taille retenue par défaut est de 100 messages. Elle pourra être ajustée après mesure des performances.

## 8. Normalisation des versions V1 et V2

Les deux formats sont convertis vers un schéma canonique avant stockage métier.

L'alternative consistant à conserver deux tables métier distinctes aurait compliqué les requêtes et les calculs d'indicateurs.

Le format source reste accessible dans la table des messages bruts.

L'ajout d'une nouvelle version nécessitera principalement une extension du normaliseur.

## 9. Montants et horodatages

Les montants sont stockés en entiers XOF afin d'éviter les erreurs d'arrondi liées aux nombres flottants.

Les horodatages sont convertis en UTC.

Pour les dates V1 dépourvues de fuseau horaire, l'hypothèse retenue est UTC. Cette hypothèse devra être confirmée avec le producteur des données dans un environnement réel.

## 10. Déduplication

La déduplication repose sur l'identifiant de l'événement et non sur celui de la transaction.

Une transaction peut en effet produire plusieurs événements légitimes.

Les contraintes d'unicité PostgreSQL sont préférées à un ensemble d'identifiants conservé uniquement en mémoire.

Elles restent applicables après redémarrage.

En cas de doublon conflictuel, la première version valide est conservée et le conflit est signalé.

## 11. Reconstruction de l'état courant

Le choix de l'événement le plus récent selon son horodatage métier permet de gérer les arrivées désordonnées.

Une mise à jour systématique selon l'ordre de réception aurait pu rétablir un état ancien.

En cas d'égalité des horodatages, l'identifiant de l'événement assure un résultat déterministe. Ce départage ne constitue pas une preuve de l'ordre métier réel.

Le prototype ne met pas en œuvre une machine à états exhaustive pour tous les cycles de paiement possibles.

## 12. Fenêtres temporelles

Les fenêtres fixes de 15 minutes ont été retenues pour leur simplicité de calcul et de consultation.

Les événements tardifs restent associés à leur fenêtre d'origine.

Une fenêtre glissante pourrait mieux détecter une dégradation située à cheval sur deux fenêtres fixes, mais elle augmenterait le nombre de calculs et nécessiterait une définition plus précise de la fréquence d'évaluation.

## 13. Détection des alertes

Les alertes sont actualisées par un trigger PostgreSQL.

Cette approche évite d'ajouter un ordonnanceur et permet de recalculer les résultats lors de l'insertion d'un événement terminal.

Une tâche planifiée aurait également été possible, mais elle aurait introduit un délai supplémentaire.

Le trigger augmente le coût des insertions. Dans l'implémentation actuelle, les événements sont insérés individuellement à l'intérieur des transactions par lots.

Si ce coût devient important, une actualisation groupée des fenêtres concernées sera préférable.

## 14. Vues analytiques

Les indicateurs sont exposés par des vues SQL plutôt que par des tables d'agrégats mises à jour séparément.

Cette approche limite les risques de désynchronisation et simplifie la prise en compte des événements tardifs.

Elle augmente cependant le coût de certaines consultations lorsque le volume de données devient important.

Des vues matérialisées ou des agrégats incrémentaux pourront être introduits si les mesures le justifient.

## 15. Interface de supervision

Streamlit a été retenu pour permettre une consultation rapide des résultats sans développer une API et une application frontend distinctes.

Le dashboard est facultatif et ne participe pas au traitement des événements.

Il utilise des transactions SQL en lecture seule.

Une application Flask ou FastAPI associée à un frontend dédié serait plus adaptée à un service multiutilisateur nécessitant une authentification et une gestion avancée des droits.

## 16. Garantie de livraison

La garantie retenue est un traitement au moins une fois avec des effets métier idempotents.

Le simulateur associe la publication des messages à l'enregistrement du checkpoint.

Le consommateur associe l'enregistrement des résultats à la modification du statut du message.

Ces opérations sont atomiques au niveau PostgreSQL.

Une architecture RabbitMQ nécessiterait également de gérer le cas où l'écriture en base réussit mais où l'accusé de réception du message échoue.

Avec Kafka et Flink, les checkpoints peuvent fournir des garanties fortes à l'intérieur du moteur de traitement, mais les écritures dans les systèmes externes doivent aussi être compatibles avec ces garanties.

## 17. Dimensionnement pour 2028

Le volume annoncé pourrait passer d'environ 80 000 à 4 millions d'événements par mois, avec des pics de 300 événements par seconde.

Le volume moyen mensuel ne suffit pas pour dimensionner l'infrastructure. Les pics, les événements tardifs, les index, les requêtes analytiques et la durée de conservation doivent également être considérés.

À titre indicatif, le fichier JSONL de novembre représente environ 25 Mo pour 81 126 lignes, soit environ 308 octets par ligne.

Avec une taille moyenne similaire, 4 millions de lignes représenteraient environ 1,23 Go de données brutes par mois.

Sur cinq ans à ce volume constant, cela représenterait environ 74 Go de données brutes, hors index, données normalisées, journaux PostgreSQL et sauvegardes.

Il s'agit d'une estimation et non d'une mesure de l'espace réellement occupé par PostgreSQL.

L'infrastructure cible de 8 vCPU et 32 Go de mémoire devra faire l'objet de tests représentatifs avant toute mise en production.

## 18. Conditions de changement d'architecture

Je ne fixe pas de limite maximale en nombre d'événements sans mesure de charge.

Une évolution sera nécessaire si l'un des problèmes suivants apparaît :

- Accumulation durable des messages en attente pendant les pics de 300 événements par seconde.
- Non-respect répété des objectifs de latence.
- Saturation des ressources PostgreSQL.
- Dégradation des requêtes analytiques avec la croissance du stockage.
- Besoin de plusieurs consommateurs indépendants du même flux.
- Exigence de haute disponibilité incompatible avec une instance PostgreSQL unique.

Les premières optimisations porteront sur les lots, les index, le partitionnement et les calculs d'agrégats.

RabbitMQ pourra être envisagé si la séparation de la file d'attente devient nécessaire.

Kafka et Flink seront à considérer si le besoin évolue vers plusieurs flux indépendants, des traitements distribués et des volumes durablement supérieurs à la capacité de l'architecture actuelle.

## 19. Limites et travaux complémentaires

Le prototype ne couvre pas encore la haute disponibilité, l'archivage automatisé sur cinq ans, le rapprochement opérateur TMoney et la supervision complète des ressources.

Les mesures de performance obtenues sont liées à l'environnement de test utilisé.

Avant une mise en production, il faudra vérifier la capacité soutenable, les délais de bout en bout, la restauration des sauvegardes et les droits d'accès aux données.