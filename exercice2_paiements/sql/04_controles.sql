-- ==================================================
-- MESURE DES PERFORMANCES DU PIPELINE
-- ==================================================

SELECT
    COUNT(*) AS messages,

    ROUND(
        AVG(EXTRACT(EPOCH FROM
            (date_traitement - date_reception)
        ))::NUMERIC,
        3
    ) AS latence_moyenne_secondes,

    ROUND(
        PERCENTILE_CONT(0.95) WITHIN GROUP (
            ORDER BY EXTRACT(EPOCH FROM
                (date_traitement - date_reception)
            )
        )::NUMERIC,
        3
    ) AS latence_p95_secondes,

    ROUND(
        MAX(EXTRACT(EPOCH FROM
            (date_traitement - date_reception)
        ))::NUMERIC,
        3
    ) AS latence_max_secondes

FROM staging.messages_bruts

WHERE date_traitement IS NOT NULL;