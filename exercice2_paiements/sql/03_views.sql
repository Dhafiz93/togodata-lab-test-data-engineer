BEGIN;

-- ==================================================
-- 1. ETAT COURANT DES TRANSACTIONS
-- ==================================================

CREATE OR REPLACE VIEW core.transactions AS

SELECT DISTINCT ON (transaction_id)
    transaction_id,
    event_id AS dernier_event_id,
    type_evenement AS statut,
    horodatage_utc AS derniere_evolution_utc,
    montant_xof,
    devise,
    service_code,
    canal,
    region,
    motif_echec

FROM core.evenements

ORDER BY
    transaction_id,
    horodatage_utc DESC,
    event_id DESC;


-- ==================================================
-- 2. REPARTITION DES TRANSACTIONS PAR STATUT
-- ==================================================

CREATE OR REPLACE VIEW analytics.v_transactions_statut AS

SELECT
    statut,
    COUNT(*) AS nombre_transactions

FROM core.transactions

GROUP BY statut;


-- ==================================================
-- 3. ENCAISSEMENTS NETS
-- ==================================================

CREATE OR REPLACE VIEW analytics.v_encaissements_nets AS

SELECT
    COUNT(*) AS nombre_transactions,
    COALESCE(SUM(montant_xof), 0) AS montant_net_xof

FROM core.transactions

WHERE statut = 'REUSSI';


-- ==================================================
-- 4. ENCAISSEMENTS NETS PAR CANAL
-- ==================================================

CREATE OR REPLACE VIEW analytics.v_encaissements_canal AS

SELECT
    canal,
    COUNT(*) AS nombre_transactions,
    SUM(montant_xof) AS montant_net_xof

FROM core.transactions

WHERE statut = 'REUSSI'

GROUP BY canal;


-- ==================================================
-- 5. ENCAISSEMENTS NETS PAR SERVICE
-- ==================================================

CREATE OR REPLACE VIEW analytics.v_encaissements_service AS

SELECT
    t.service_code,
    s.libelle,
    COUNT(*) AS nombre_transactions,
    SUM(t.montant_xof) AS montant_net_xof

FROM core.transactions t

JOIN core.services s
    ON s.service_code = t.service_code

WHERE t.statut = 'REUSSI'

GROUP BY
    t.service_code,
    s.libelle;


-- ==================================================
-- 6. INCOHERENCES DES MONTANTS
-- ==================================================

CREATE OR REPLACE VIEW analytics.v_incoherences_montants AS

WITH initialisations AS (

    SELECT DISTINCT ON (transaction_id)
        transaction_id,
        montant_xof,
        horodatage_utc

    FROM core.evenements

    WHERE type_evenement = 'INITIE'

    ORDER BY
        transaction_id,
        horodatage_utc DESC,
        event_id DESC

),

reussites AS (

    SELECT DISTINCT ON (transaction_id)
        transaction_id,
        montant_xof,
        horodatage_utc,
        canal,
        service_code

    FROM core.evenements

    WHERE type_evenement = 'REUSSI'

    ORDER BY
        transaction_id,
        horodatage_utc DESC,
        event_id DESC

)

SELECT
    i.transaction_id,
    r.canal,
    r.service_code,
    i.horodatage_utc AS date_initialisation,
    r.horodatage_utc AS date_reussite,
    i.montant_xof AS montant_initie_xof,
    r.montant_xof AS montant_reussi_xof,

    r.montant_xof - i.montant_xof AS ecart_xof,

    CASE
        WHEN r.montant_xof > i.montant_xof
            THEN 'SUPERIEUR'
        ELSE 'INFERIEUR'
    END AS type_incoherence

FROM initialisations i

JOIN reussites r
    ON r.transaction_id = i.transaction_id

WHERE r.montant_xof <> i.montant_xof;


-- ==================================================
-- 7. INDICATEURS DE QUALITE DU PIPELINE
-- ==================================================

CREATE OR REPLACE VIEW analytics.v_qualite_pipeline AS

SELECT
    COUNT(*) AS total_messages,

    COUNT(*) FILTER (
        WHERE statut = 'TRAITE'
    ) AS messages_traites,

    COUNT(*) FILTER (
        WHERE statut = 'DOUBLON'
    ) AS messages_doublons,

    COUNT(*) FILTER (
        WHERE statut = 'REJETE'
    ) AS messages_rejetes,

    COUNT(*) FILTER (
        WHERE statut = 'EN_ATTENTE'
    ) AS messages_en_attente,

    COALESCE(
        ROUND(
            COUNT(*) FILTER (
                WHERE statut = 'REJETE'
            ) * 100.0 / NULLIF(COUNT(*), 0),
            4
        ),
        0
    ) AS taux_rejet_pct

FROM staging.messages_bruts;


-- ==================================================
-- 8. REPARTITION DES REJETS
-- ==================================================

CREATE OR REPLACE VIEW analytics.v_rejets_motifs AS

SELECT
    code_rejet,
    COUNT(*) AS nombre_rejets

FROM quarantaine.messages_rejetes

GROUP BY code_rejet;


COMMIT;