BEGIN;

-- ==================================================
-- 1. EVENEMENTS TERMINAUX PAR FENETRE
-- ==================================================

CREATE OR REPLACE VIEW analytics.v_evenements_terminaux_15min AS

SELECT DISTINCT ON (
    fenetre_debut,
    canal,
    transaction_id
)
    fenetre_debut,
    fenetre_debut + INTERVAL '15 minutes' AS fenetre_fin,
    transaction_id,
    event_id,
    canal,
    service_code,
    type_evenement,
    montant_xof,
    horodatage_utc

FROM (
    SELECT
        e.*,
        date_bin(
            INTERVAL '15 minutes',
            horodatage_utc,
            TIMESTAMPTZ '2000-01-01 00:00:00+00'
        ) AS fenetre_debut

    FROM core.evenements e

    WHERE type_evenement IN ('REUSSI', 'ECHOUE')
) AS terminaux

ORDER BY
    fenetre_debut,
    canal,
    transaction_id,
    horodatage_utc DESC,
    event_id DESC;


-- ==================================================
-- 2. INDICATEURS PAR CANAL ET SERVICE
-- ==================================================

CREATE OR REPLACE VIEW analytics.v_indicateurs_15min AS

SELECT
    fenetre_debut,
    fenetre_fin,
    canal,
    service_code,

    COUNT(*) AS nombre_transactions,

    COUNT(*) FILTER (
        WHERE type_evenement = 'REUSSI'
    ) AS nombre_reussites,

    COUNT(*) FILTER (
        WHERE type_evenement = 'ECHOUE'
    ) AS nombre_echecs,

    ROUND(
        COUNT(*) FILTER (
            WHERE type_evenement = 'ECHOUE'
        ) * 100.0 / COUNT(*),
        4
    ) AS taux_echec_pct,

    COALESCE(
        SUM(montant_xof) FILTER (
            WHERE type_evenement = 'REUSSI'
        ),
        0
    ) AS montant_reussi_brut_xof

FROM analytics.v_evenements_terminaux_15min

GROUP BY
    fenetre_debut,
    fenetre_fin,
    canal,
    service_code;


-- ==================================================
-- 3. INDICATEURS PAR CANAL
-- ==================================================

CREATE OR REPLACE VIEW analytics.v_indicateurs_canal_15min AS

SELECT
    fenetre_debut,
    fenetre_fin,
    canal,

    SUM(nombre_transactions)::BIGINT
        AS nombre_transactions,

    SUM(nombre_reussites)::BIGINT
        AS nombre_reussites,

    SUM(nombre_echecs)::BIGINT
        AS nombre_echecs,

    ROUND(
        SUM(nombre_echecs) * 100.0
        / NULLIF(SUM(nombre_transactions), 0),
        4
    ) AS taux_echec_pct,

    SUM(montant_reussi_brut_xof)
        AS montant_reussi_brut_xof

FROM analytics.v_indicateurs_15min

GROUP BY
    fenetre_debut,
    fenetre_fin,
    canal;


-- ==================================================
-- 4. INDICATEURS PAR SERVICE
-- ==================================================

CREATE OR REPLACE VIEW analytics.v_indicateurs_service_15min AS

SELECT
    fenetre_debut,
    fenetre_fin,
    service_code,

    SUM(nombre_transactions)::BIGINT
        AS nombre_transactions,

    SUM(nombre_reussites)::BIGINT
        AS nombre_reussites,

    SUM(nombre_echecs)::BIGINT
        AS nombre_echecs,

    ROUND(
        SUM(nombre_echecs) * 100.0
        / NULLIF(SUM(nombre_transactions), 0),
        4
    ) AS taux_echec_pct,

    SUM(montant_reussi_brut_xof)
        AS montant_reussi_brut_xof

FROM analytics.v_indicateurs_15min

GROUP BY
    fenetre_debut,
    fenetre_fin,
    service_code;


-- ==================================================
-- 5. FONCTION D'ACTUALISATION D'UNE ALERTE
-- ==================================================

CREATE OR REPLACE FUNCTION analytics.actualiser_alerte(
    p_debut TIMESTAMPTZ,
    p_canal VARCHAR
)
RETURNS VOID

LANGUAGE plpgsql

AS $$

DECLARE
    v_total BIGINT;
    v_echecs BIGINT;
    v_active BOOLEAN;

BEGIN

    SELECT
        COUNT(*),

        COUNT(*) FILTER (
            WHERE type_evenement = 'ECHOUE'
        )

    INTO v_total, v_echecs

    FROM (
        SELECT DISTINCT ON (transaction_id)
            transaction_id,
            type_evenement

        FROM core.evenements

        WHERE canal = p_canal

          AND horodatage_utc >= p_debut

          AND horodatage_utc <
              p_debut + INTERVAL '15 minutes'

          AND type_evenement IN (
              'REUSSI',
              'ECHOUE'
          )

        ORDER BY
            transaction_id,
            horodatage_utc DESC,
            event_id DESC

    ) AS transactions_terminees;


    v_active := (
        v_total >= 10

        AND v_echecs * 100::NUMERIC
            > v_total * 40::NUMERIC
    );


    IF v_active THEN

        INSERT INTO analytics.alertes (
            fenetre_debut,
            fenetre_fin,
            canal,
            nombre_transactions,
            nombre_echecs,
            date_detection,
            date_actualisation,
            active
        )

        VALUES (
            p_debut,
            p_debut + INTERVAL '15 minutes',
            p_canal,
            v_total,
            v_echecs,
            clock_timestamp(),
            clock_timestamp(),
            TRUE
        )

        ON CONFLICT (fenetre_debut, canal)

        DO UPDATE SET
            nombre_transactions =
                EXCLUDED.nombre_transactions,

            nombre_echecs =
                EXCLUDED.nombre_echecs,

            date_actualisation =
                clock_timestamp(),

            active = TRUE;


    ELSE

        UPDATE analytics.alertes

        SET
            nombre_transactions = v_total,
            nombre_echecs = v_echecs,
            date_actualisation = clock_timestamp(),
            active = FALSE

        WHERE fenetre_debut = p_debut
          AND canal = p_canal;

    END IF;

END;

$$;


-- ==================================================
-- 6. TRIGGER D'ACTUALISATION AUTOMATIQUE
-- ==================================================

CREATE OR REPLACE FUNCTION analytics.detecter_alertes()
RETURNS TRIGGER

LANGUAGE plpgsql

AS $$

DECLARE
    v_fenetre RECORD;

BEGIN

    FOR v_fenetre IN

        SELECT DISTINCT
            date_bin(
                INTERVAL '15 minutes',
                horodatage_utc,
                TIMESTAMPTZ '2000-01-01 00:00:00+00'
            ) AS fenetre_debut,

            canal

        FROM nouveaux_evenements

        WHERE type_evenement IN (
            'REUSSI',
            'ECHOUE'
        )

        ORDER BY fenetre_debut, canal

    LOOP

        PERFORM analytics.actualiser_alerte(
            v_fenetre.fenetre_debut,
            v_fenetre.canal
        );

    END LOOP;

    RETURN NULL;

END;

$$;


DROP TRIGGER IF EXISTS trg_detection_alertes
ON core.evenements;

CREATE TRIGGER trg_detection_alertes

AFTER INSERT ON core.evenements

REFERENCING NEW TABLE AS nouveaux_evenements

FOR EACH STATEMENT

EXECUTE FUNCTION analytics.detecter_alertes();


-- ==================================================
-- 7. INITIALISATION SUR LES DONNEES EXISTANTES
-- ==================================================

SELECT analytics.actualiser_alerte(
    fenetre_debut,
    canal
)

FROM analytics.v_indicateurs_canal_15min

WHERE (
    nombre_transactions >= 10
    AND nombre_echecs * 100::NUMERIC
        > nombre_transactions * 40::NUMERIC
)

OR EXISTS (
    SELECT 1

    FROM analytics.alertes a

    WHERE a.fenetre_debut =
        v_indicateurs_canal_15min.fenetre_debut

      AND a.canal =
        v_indicateurs_canal_15min.canal
);


-- ==================================================
-- 8. VUE DES ALERTES ACTIVES
-- ==================================================

CREATE OR REPLACE VIEW analytics.v_alertes_actives AS

SELECT
    fenetre_debut,
    fenetre_fin,
    canal,
    nombre_transactions,
    nombre_echecs,
    taux_echec,
    date_detection,
    date_actualisation

FROM analytics.alertes

WHERE active = TRUE;


COMMIT;