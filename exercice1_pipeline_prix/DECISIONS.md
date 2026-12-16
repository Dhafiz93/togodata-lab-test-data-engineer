## Normalisation des données

Les libellés des produits sont normalisés à partir
d'un dictionnaire de correspondances explicites.

Cette approche est privilégiée par rapport à une
correspondance approximative afin de limiter les
erreurs de classification et de garantir la
reproductibilité.

Les libellés inconnus sont rejetés en quarantaine.

## Détection des prix aberrants

La méthode retenue repose sur la médiane mensuelle
nationale des prix normalisés par produit.

Un prix est considéré comme aberrant lorsqu'il est
inférieur à un cinquième de la médiane ou supérieur
à cinq fois cette médiane.

Un minimum de dix observations est requis.

La médiane est privilégiée par rapport à la moyenne
pour sa résistance aux valeurs extrêmes.

Le seuil retenu est empirique et devra être évalué
sur les données réelles.

Cette méthode peut rejeter un véritable choc de prix.
En production, une validation humaine et une analyse
du contexte économique seraient nécessaires.

## Gestion des rejets

Chaque relevé rejeté reçoit un motif principal
correspondant au premier contrôle non satisfait.

La ligne brute est conservée pour permettre
son audit et sa correction ultérieure.

La date de saisie est également contrôlée, car
elle est indispensable à la gestion des versions.