
-- =====================================================
-- 1. Journal des fichiers et coherence des compteurs
-- =====================================================

SELECT
    nom_fichier,
    lignes_lues,
    lignes_acceptees,
    lignes_rejetees,
    doublons_ecartes,
    lignes_inserees,
    lignes_mises_a_jour,
    statut,

    lignes_lues = (
        lignes_acceptees
        + lignes_rejetees
        + doublons_ecartes
    ) AS compteurs_coherents

FROM staging.ingestion_fichiers

ORDER BY id;


-- =====================================================
-- 2. Rejets par fichier et par motif
-- =====================================================

WITH rejets AS (
    SELECT
        b.fichier_id,
        q.motif_rejet,
        COUNT(*) AS nombre_rejets

    FROM quarantaine.releves_rejetes q

    JOIN staging.releves_bruts b
        ON b.id = q.ligne_brute_id

    GROUP BY b.fichier_id, q.motif_rejet
)

SELECT
    f.nom_fichier,
    f.lignes_lues,
    f.lignes_acceptees,
    f.lignes_rejetees,
    COALESCE(r.motif_rejet, 'AUCUN') AS motif_rejet,
    COALESCE(r.nombre_rejets, 0) AS nombre_rejets

FROM staging.ingestion_fichiers f

LEFT JOIN rejets r
    ON r.fichier_id = f.id

ORDER BY f.id, nombre_rejets DESC;


-- =====================================================
-- 3. Total des rejets par motif
-- =====================================================

SELECT
    motif_rejet,
    COUNT(*) AS nombre

FROM quarantaine.releves_rejetes

GROUP BY motif_rejet

ORDER BY nombre DESC;


-- =====================================================
-- 4. Bilan global des chargements reussis
-- =====================================================

SELECT
    SUM(lignes_lues) AS total_lignes_lues,
    SUM(lignes_acceptees) AS total_acceptees,
    SUM(lignes_rejetees) AS total_rejetees,
    SUM(doublons_ecartes) AS total_ecartees,
    SUM(lignes_inserees) AS total_insertions,
    SUM(lignes_mises_a_jour) AS total_mises_a_jour

FROM staging.ingestion_fichiers

WHERE statut = 'SUCCES';


-- =====================================================
-- 5. Nombre final de releves valides
-- =====================================================

SELECT
    COUNT(*) AS total_releves_valides

FROM core.releves_prix;


-- =====================================================
-- 6. Occurrences brutes strictement identiques
-- =====================================================

SELECT
    COUNT(*) AS groupes_identiques,
    COALESCE(SUM(occurrences - 1), 0)
        AS occurrences_identiques_supplementaires

FROM (
    SELECT
        ligne_brute,
        COUNT(*) AS occurrences

    FROM staging.releves_bruts

    GROUP BY ligne_brute

    HAVING COUNT(*) > 1
) doublons;


-- =====================================================
-- 7. Identifiants possedant plusieurs dates de saisie
-- =====================================================

SELECT
    COUNT(*) AS identifiants_multiversions

FROM (
    SELECT
        ligne_brute->>'releve_id' AS releve_id

    FROM staging.releves_bruts

    WHERE NULLIF(
        TRIM(ligne_brute->>'releve_id'), ''
    ) IS NOT NULL

    GROUP BY ligne_brute->>'releve_id'

    HAVING COUNT(
        DISTINCT ligne_brute->>'date_saisie'
    ) > 1
) versions;


-- =====================================================
-- 8. Prix median national du mais en XOF/kg
-- =====================================================

SELECT
    annee,
    mois,

    ROUND(
        PERCENTILE_CONT(0.5) WITHIN GROUP (
            ORDER BY prix_unitaire_xof
        )::NUMERIC,
        2
    ) AS prix_median_mais_xof_kg,

    COUNT(*) AS nb_releves

FROM core.releves_prix

WHERE produit = 'Maïs'
    AND unite_reference = 'kg'

GROUP BY annee, mois

ORDER BY annee, mois;


-- =====================================================
-- 9. Verification de l'unicite des identifiants
-- =====================================================

SELECT
    COUNT(*) AS total_releves,
    COUNT(DISTINCT releve_id) AS identifiants_uniques,

    COUNT(*) - COUNT(DISTINCT releve_id)
        AS doublons_restants

FROM core.releves_prix;


-- =====================================================
-- 10. Alertes de hausse des prix
-- =====================================================

SELECT
    annee,
    mois,
    region,
    produit,
    prix_median,
    ROUND(variation_pct, 2) AS variation_pct

FROM core.v_alertes_hausse

ORDER BY annee, mois, variation_pct DESC;
