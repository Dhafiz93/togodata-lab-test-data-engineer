
-- Creation des tables et des index

BEGIN;

-- ==================================================
-- 1. SESSIONS DE REJEU
-- ==================================================

CREATE TABLE IF NOT EXISTS staging.sessions_rejeu (
    session_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    nom_fichier TEXT NOT NULL,
    empreinte_fichier VARCHAR(64) NOT NULL UNIQUE,

    date_debut TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    date_fin TIMESTAMPTZ,

    derniere_ligne BIGINT NOT NULL DEFAULT 0
        CHECK (derniere_ligne >= 0),

    statut VARCHAR(20) NOT NULL DEFAULT 'EN_COURS'
        CHECK (statut IN (
            'EN_COURS',
            'TERMINE',
            'ECHEC'
        ))
);


-- ==================================================
-- 2. FILE PERSISTANTE DES MESSAGES BRUTS
-- ==================================================

CREATE TABLE IF NOT EXISTS staging.messages_bruts (
    message_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    session_id BIGINT NOT NULL
        REFERENCES staging.sessions_rejeu(session_id),

    numero_ligne BIGINT NOT NULL
        CHECK (numero_ligne > 0),

    contenu_brut TEXT NOT NULL,

    date_reception TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    date_traitement TIMESTAMPTZ,

    statut VARCHAR(20) NOT NULL DEFAULT 'EN_ATTENTE'
        CHECK (statut IN (
            'EN_ATTENTE',
            'TRAITE',
            'DOUBLON',
            'REJETE'
        )),

    UNIQUE (session_id, numero_ligne),

    CHECK (
        (statut = 'EN_ATTENTE' AND date_traitement IS NULL)
        OR
        (statut <> 'EN_ATTENTE' AND date_traitement IS NOT NULL)
    )
);


-- ==================================================
-- 3. REFERENTIEL DES SERVICES
-- ==================================================

CREATE TABLE IF NOT EXISTS core.services (
    service_code VARCHAR(30) PRIMARY KEY,

    libelle TEXT NOT NULL,

    montant_reference_xof BIGINT NOT NULL
        CHECK (montant_reference_xof > 0)
);


-- ==================================================
-- 4. EVENEMENTS CANONIQUES
-- ==================================================

CREATE TABLE IF NOT EXISTS core.evenements (
    event_id UUID PRIMARY KEY,

    message_id BIGINT NOT NULL UNIQUE
        REFERENCES staging.messages_bruts(message_id),

    transaction_id VARCHAR(100) NOT NULL,

    type_evenement VARCHAR(20) NOT NULL
        CHECK (type_evenement IN (
            'INITIE',
            'REUSSI',
            'ECHOUE',
            'REMBOURSE'
        )),

    horodatage_utc TIMESTAMPTZ NOT NULL,

    montant_xof BIGINT NOT NULL
        CHECK (montant_xof > 0),

    devise VARCHAR(3) NOT NULL DEFAULT 'XOF'
        CHECK (devise = 'XOF'),

    service_code VARCHAR(30) NOT NULL
        REFERENCES core.services(service_code),

    canal VARCHAR(20) NOT NULL
        CHECK (canal IN (
            'TMONEY',
            'FLOOZ',
            'CARTE'
        )),

    region TEXT,

    motif_echec TEXT,

    schema_version SMALLINT NOT NULL
        CHECK (schema_version IN (1, 2)),

    date_traitement TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CHECK (
        type_evenement <> 'ECHOUE'
        OR NULLIF(BTRIM(motif_echec), '') IS NOT NULL
    )
);


-- ==================================================
-- 5. QUARANTAINE
-- ==================================================

CREATE TABLE IF NOT EXISTS quarantaine.messages_rejetes (
    message_id BIGINT PRIMARY KEY
        REFERENCES staging.messages_bruts(message_id),

    code_rejet VARCHAR(50) NOT NULL,

    motif_rejet TEXT NOT NULL,

    date_rejet TIMESTAMPTZ NOT NULL DEFAULT NOW()
);


-- ==================================================
-- 6. ALERTES
-- ==================================================

CREATE TABLE IF NOT EXISTS analytics.alertes (
    fenetre_debut TIMESTAMPTZ NOT NULL,
    fenetre_fin TIMESTAMPTZ NOT NULL,

    canal VARCHAR(20) NOT NULL
        CHECK (canal IN (
            'TMONEY',
            'FLOOZ',
            'CARTE'
        )),

    nombre_transactions BIGINT NOT NULL
        CHECK (nombre_transactions >= 0),

    nombre_echecs BIGINT NOT NULL
        CHECK (nombre_echecs >= 0),

    taux_echec NUMERIC(7,4)
        GENERATED ALWAYS AS (
            CASE
                WHEN nombre_transactions > 0
                THEN nombre_echecs * 100.0
                     / nombre_transactions
                ELSE 0
            END
        ) STORED,

    date_detection TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    date_actualisation TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    active BOOLEAN NOT NULL DEFAULT TRUE,

    PRIMARY KEY (fenetre_debut, canal),

    CHECK (nombre_echecs <= nombre_transactions),

    CHECK (
        fenetre_fin = fenetre_debut + INTERVAL '15 minutes'
    ),

    CHECK (
        NOT active
        OR (
            nombre_transactions >= 10
            AND nombre_echecs * 100::NUMERIC
                > nombre_transactions * 40::NUMERIC
        )
    )
);


-- ==================================================
-- 7. INDEX
-- ==================================================

-- Lecture rapide des messages en attente
CREATE INDEX IF NOT EXISTS idx_messages_en_attente
    ON staging.messages_bruts(message_id)
    WHERE statut = 'EN_ATTENTE';

-- Recherche et comptage par statut
CREATE INDEX IF NOT EXISTS idx_messages_statut
    ON staging.messages_bruts(statut);

-- Reconstruction chronologique des transactions
CREATE INDEX IF NOT EXISTS idx_evenements_transaction
    ON core.evenements(
        transaction_id,
        horodatage_utc DESC,
        event_id DESC
    );

-- Indicateurs temporels
CREATE INDEX IF NOT EXISTS idx_evenements_horodatage
    ON core.evenements(horodatage_utc);

-- Indicateurs par canal
CREATE INDEX IF NOT EXISTS idx_evenements_canal_date
    ON core.evenements(canal, horodatage_utc);

-- Indicateurs par service
CREATE INDEX IF NOT EXISTS idx_evenements_service_date
    ON core.evenements(service_code, horodatage_utc);

-- Calcul des taux d'echec
CREATE INDEX IF NOT EXISTS idx_evenements_terminaux
    ON core.evenements(horodatage_utc, canal)
    WHERE type_evenement IN ('REUSSI', 'ECHOUE');

-- Analyse des motifs de rejet
CREATE INDEX IF NOT EXISTS idx_rejets_code
    ON quarantaine.messages_rejetes(code_rejet);

COMMIT;