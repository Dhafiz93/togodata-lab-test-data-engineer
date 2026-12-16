
-- =====================================================
-- Vue 1 : statistiques mensuelles des prix
-- =====================================================

CREATE OR REPLACE VIEW core.v_prix_mensuels AS

WITH statistiques AS (
    SELECT
        annee,
        mois,
        region,
        produit,
        AVG(prix_unitaire_xof) AS prix_moyen,

        PERCENTILE_CONT(0.5) WITHIN GROUP (
            ORDER BY prix_unitaire_xof
        )::NUMERIC AS prix_median,

        COUNT(*) AS nb_releves

    FROM core.releves_prix

    GROUP BY
        annee,
        mois,
        region,
        produit
),

comparaison AS (
    SELECT
        *,
        LAG(prix_median) OVER fenetre AS mediane_precedente,

        LAG(MAKE_DATE(annee, mois, 1))
            OVER fenetre AS mois_precedent

    FROM statistiques

    WINDOW fenetre AS (
        PARTITION BY region, produit
        ORDER BY annee, mois
    )
)

SELECT
    annee,
    mois,
    region,
    produit,
    ROUND(prix_moyen, 2) AS prix_moyen,
    ROUND(prix_median, 2) AS prix_median,
    nb_releves,

    CASE
        WHEN mois_precedent =
             MAKE_DATE(annee, mois, 1) - INTERVAL '1 month'
        THEN
            (prix_median - mediane_precedente)
            * 100 / NULLIF(mediane_precedente, 0)
        ELSE NULL
    END AS variation_pct

FROM comparaison;


-- =====================================================
-- Vue 2 : alertes de hausse superieure a 15 %
-- =====================================================

CREATE OR REPLACE VIEW core.v_alertes_hausse AS

SELECT
    annee,
    mois,
    region,
    produit,
    prix_moyen,
    prix_median,
    nb_releves,
    variation_pct

FROM core.v_prix_mensuels

WHERE variation_pct > 15;
