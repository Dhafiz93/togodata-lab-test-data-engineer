# Décisions techniques — Exercice 1

## 1. Architecture du pipeline

**Choix retenu :** un pipeline batch Python associé à PostgreSQL, avec Docker Compose pour gérer les services.

**Alternative écartée :** utilisation d'Apache Airflow ou d'Apache Spark.

**Justification :** le volume des données et la simplicité du traitement ne nécessitent pas de moteur distribué ni d'orchestrateur dédié. Python et PostgreSQL suffisent pour répondre aux exigences du sujet tout en limitant les dépendances et les coûts de maintenance.

## 2. Conteneurisation et configuration

**Choix retenu :** séparer PostgreSQL et le pipeline d'ingestion dans deux services Docker. Utiliser un volume persistant, un contrôle de disponibilité de PostgreSQL et un fichier `.env` pour la configuration.

**Alternative écartée :** installation manuelle des dépendances sur la machine ou regroupement des composants dans un seul conteneur.

**Justification :** cette séparation facilite la reproductibilité, la persistance des données et le redémarrage indépendant des services. Le contrôle de disponibilité évite que le pipeline démarre avant PostgreSQL.

## 3. Lecture des fichiers CSV

**Choix retenu :** utiliser le module Python `csv`, avec détection de l'encodage et du séparateur.

**Alternative écartée :** imposer un encodage UTF-8 et un séparateur unique.

**Justification :** les fichiers fournis présentent des différences de format. Le fichier de décembre utilise notamment un encodage Windows-1252 et un séparateur point-virgule. Une lecture uniforme risquerait de provoquer des erreurs ou une mauvaise interprétation des données.

**Limite :** les fichiers sont actuellement chargés en mémoire. Une lecture par lots serait préférable pour des volumes plus importants.

## 4. Organisation des données

**Choix retenu :** organiser PostgreSQL en trois schémas : `staging`, `core` et `quarantaine`.

Les données brutes sont conservées au format JSONB, tandis que les données validées sont stockées dans des tables relationnelles typées.

**Alternative écartée :** charger directement les données nettoyées dans une seule table.

**Justification :** la séparation permet de conserver les données originales, d'assurer la traçabilité des transformations et d'isoler les anomalies sans polluer les données analytiques.

## 5. Idempotence des fichiers

**Choix retenu :** identifier chaque fichier par une empreinte SHA-256 de son contenu, enregistrée dans le journal d'ingestion.

**Alternative écartée :** identification par le nom, la taille ou la date de modification du fichier.

**Justification :** ces informations ne permettent pas de garantir l'identité du contenu. L'empreinte permet de reconnaître un fichier déjà traité, même lorsqu'il est renommé.

Seuls les fichiers précédemment traités avec succès sont ignorés.

**Limite :** deux fichiers contenant les mêmes données métier, mais présentant des différences d'encodage ou de présentation, peuvent avoir des empreintes différentes.

## 6. Gestion des doublons et des corrections

**Choix retenu :** utiliser `releve_id` comme clé primaire et conserver la version valide la plus récente selon `date_saisie`. Les insertions et corrections reposent sur `INSERT ... ON CONFLICT`.

**Alternative écartée :** conserver systématiquement la première occurrence ou écraser les données selon leur ordre d'arrivée.

**Justification :** l'ordre d'arrivée ne garantit pas que la dernière occurrence reçue soit la plus récente. La comparaison des dates de saisie permet de prendre en compte les corrections sans remplacer une version récente par une version ancienne.

**Limite :** lorsque deux versions présentent la même date de saisie, la version déjà retenue est conservée.

## 7. Gestion transactionnelle

**Choix retenu :** exécuter le traitement de chaque fichier dans une transaction PostgreSQL.

**Alternative écartée :** valider chaque insertion indépendamment ou utiliser une seule transaction pour l'ensemble des fichiers.

**Justification :** une transaction par fichier évite les chargements partiels tout en préservant les fichiers précédemment traités avec succès.

En cas d'erreur technique, les écritures du fichier sont annulées et l'échec est enregistré séparément dans le journal.

Un verrou transactionnel consultatif PostgreSQL permet également de sérialiser les traitements concurrents.

## 8. Normalisation des données

**Choix retenu :** normaliser les libellés à partir de règles explicites et d'un dictionnaire de correspondances.

**Alternative écartée :** utiliser une correspondance approximative des libellés.

**Justification :** une correspondance approximative pourrait associer un produit inconnu à un produit différent. Les règles explicites facilitent la compréhension, la reproductibilité et la vérification des transformations.

Les libellés non reconnus sont placés en quarantaine.

**Limite :** le dictionnaire doit être enrichi lorsque de nouvelles variantes légitimes sont identifiées.

## 9. Conversion des prix et des unités

**Choix retenu :** utiliser les référentiels fournis pour convertir les unités et ramener les prix en XOF/kg ou XOF/litre selon le produit. Les calculs monétaires utilisent le type `Decimal`.

**Alternative écartée :** conserver uniquement les prix et unités d'origine ou effectuer les calculs avec le type `float`.

**Justification :** les prix exprimés dans différentes unités ne sont pas directement comparables. La normalisation permet de produire des statistiques cohérentes. Le type `Decimal` limite les erreurs liées à la représentation binaire des nombres décimaux.

Les conversions inconnues ou incompatibles entraînent un rejet.

## 10. Détection des prix aberrants

**Choix retenu :** utiliser la médiane nationale des prix unitaires, calculée par produit, année, mois et unité de référence.

Un prix est considéré comme aberrant lorsqu'il est inférieur à un cinquième de la médiane ou supérieur à cinq fois celle-ci. Un minimum de dix observations est requis.

**Alternative écartée :** utiliser la moyenne et l'écart-type ou définir un prix maximal fixe pour chaque produit.

**Justification :** la médiane est moins sensible aux valeurs extrêmes que la moyenne. Un seuil relatif permet également de tenir compte des différences de prix entre produits.

**Limite :** les seuils sont empiriques. La méthode peut rejeter un véritable choc de prix et ne tient pas directement compte des particularités régionales. Une validation humaine et une analyse du contexte économique seraient nécessaires en production.

## 11. Gestion des rejets

**Choix retenu :** conserver chaque ligne rejetée avec son premier motif de rejet, son fichier source et son numéro de ligne.

**Alternative écartée :** supprimer les lignes invalides ou enregistrer simultanément toutes leurs anomalies.

**Justification :** la conservation des lignes facilite l'audit et les corrections ultérieures. L'utilisation d'un motif principal simplifie le suivi des rejets et évite de compter plusieurs fois une même ligne dans les statistiques.

La date de saisie est également contrôlée, car elle intervient dans la gestion des versions.

**Limite :** le premier motif enregistré ne représente pas nécessairement toutes les anomalies de la ligne.

## 12. Exposition analytique

**Choix retenu :** utiliser des vues PostgreSQL pour calculer les statistiques mensuelles et les alertes de hausse.

**Alternative écartée :** créer des tables d'agrégats alimentées après chaque ingestion ou calculer les statistiques uniquement en Python.

**Justification :** les vues reflètent directement l'état des données validées et évitent de maintenir des tables d'agrégats supplémentaires. Les fonctions SQL de fenêtrage permettent de calculer les variations mensuelles.

**Limite :** pour des volumes plus importants, des vues matérialisées ou des tables d'agrégats pourraient être envisagées après analyse des performances.

## 13. Journalisation

**Choix retenu :** combiner les logs Python avec un journal d'ingestion persistant dans PostgreSQL.

**Alternative écartée :** utiliser uniquement des messages affichés dans le terminal.

**Justification :** les logs facilitent le diagnostic technique, tandis que le journal PostgreSQL conserve les empreintes, les statuts et les compteurs nécessaires à l'idempotence et au suivi des traitements.

## 14. Évolution des règles et retraitement

L'analyse des premiers chargements a révélé que certaines variantes légitimes des noms de produits n'étaient pas couvertes par le dictionnaire initial.

**Choix retenu :** enrichir les correspondances après analyse des rejets, puis rejouer les fichiers dans un environnement de validation isolé.

**Alternative écartée :** modifier les fichiers sources ou corriger manuellement les données finales.

**Justification :** la correction des règles préserve les données originales et permet de reproduire les transformations.

**Limite :** l'empreinte SHA-256 ne tient pas compte de la version des règles de transformation. Une modification du code ne déclenche donc pas automatiquement le retraitement des fichiers déjà chargés.

En production, un mécanisme de retraitement contrôlé associé au versionnement des règles serait nécessaire.

## 15. Tests et validation

**Choix retenu :** combiner les tests unitaires Pytest, les contrôles SQL et les tests d'intégration.

**Alternative écartée :** se limiter à une vérification manuelle des résultats ou à l'examen des logs.

**Justification :** les tests unitaires vérifient les fonctions de transformation et de qualité. Les contrôles SQL vérifient la cohérence des données stockées. Les tests d'intégration permettent de vérifier l'idempotence, le chargement incrémental et le rollback transactionnel.

Les tests susceptibles de modifier les contraintes PostgreSQL sont réalisés dans un environnement isolé.

## 16. Interface de supervision (bonus)

**Choix retenu :** utiliser Streamlit dans un service Docker facultatif, activé par le profil `interface`.

**Alternative écartée :** développer une application Flask ou FastAPI avec une interface web indépendante.

**Justification :** Streamlit permet de réutiliser les composants Python, d'interroger PostgreSQL et de présenter les résultats sans introduire une API supplémentaire.

L'interface facilite la consultation des données, l'importation des fichiers CSV, le lancement du pipeline et l'exécution des tests.

Le dashboard dispose d'un accès en lecture et écriture au répertoire inbox, contrairement au service d'ingestion qui conserve un accès en lecture seule. Les fichiers existants ne sont pas écrasés.

La vérification anticipée des empreintes et l'affichage de statuts explicites complètent le contrôle d'idempotence du pipeline. Ils permettent d'informer l'utilisateur sans lui imposer la lecture des logs.

**Limites :** l'interface est destinée à un usage local sans authentification. La dernière amélioration de détection anticipée des doublons et du rapport d'ingestion reste à valider fonctionnellement. Le rapport suppose également l'absence d'une autre ingestion concurrente pendant la démonstration.