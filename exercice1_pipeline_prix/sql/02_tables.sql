
-- Journal des fichiers ingérés

CREATE TABLE IF NOT EXISTS staging.ingestion_fichiers (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nom_fichier TEXT NOT NULL,
    empreinte VARCHAR(64) NOT NULL UNIQUE,
    date_ingestion TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    lignes_lues INTEGER NOT NULL DEFAULT 0,
    lignes_acceptees INTEGER NOT NULL DEFAULT 0,
    lignes_rejetees INTEGER NOT NULL DEFAULT 0,
    doublons_ecartes INTEGER NOT NULL DEFAULT 0,
    lignes_inserees INTEGER NOT NULL DEFAULT 0,
    lignes_mises_a_jour INTEGER NOT NULL DEFAULT 0,

    statut VARCHAR(20) NOT NULL DEFAULT 'EN_COURS',
    message_erreur TEXT,

    CHECK (statut IN ('EN_COURS', 'SUCCES', 'ECHEC')),
    CHECK (
        lignes_lues >= 0
        AND lignes_acceptees >= 0
        AND lignes_rejetees >= 0
        AND doublons_ecartes >= 0
        AND lignes_inserees >= 0
        AND lignes_mises_a_jour >= 0
    )
);

-- Table des relevés bruts

CREATE TABLE IF NOT EXISTS staging.releves_bruts (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    fichier_id BIGINT NOT NULL
        REFERENCES staging.ingestion_fichiers(id),

    fichier_source TEXT NOT NULL,
    numero_ligne INTEGER NOT NULL CHECK (numero_ligne > 0),
    ligne_brute JSONB NOT NULL,

    date_chargement TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    UNIQUE (fichier_id, numero_ligne)
);

-- Référentiel des marchés

CREATE TABLE IF NOT EXISTS core.marches (
    code_marche TEXT PRIMARY KEY,
    nom_marche TEXT NOT NULL,
    prefecture TEXT NOT NULL,
    region TEXT NOT NULL
);


-- Référentiel des conversions

CREATE TABLE IF NOT EXISTS core.unites_conversion (
    produit TEXT NOT NULL,
    unite TEXT NOT NULL,

    quantite_equivalente NUMERIC NOT NULL
        CHECK (quantite_equivalente > 0),

    unite_reference TEXT NOT NULL
        CHECK (unite_reference IN ('kg', 'litre')),

    PRIMARY KEY (produit, unite)
);


-- Table principale des relevés validés

CREATE TABLE IF NOT EXISTS core.releves_prix (
    releve_id TEXT PRIMARY KEY,

    date_releve DATE NOT NULL,

    code_marche TEXT NOT NULL
        REFERENCES core.marches(code_marche),

    produit TEXT NOT NULL,
    unite TEXT NOT NULL,

    prix_original NUMERIC NOT NULL
        CHECK (prix_original > 0),

    devise_originale TEXT NOT NULL
        CHECK (devise_originale IN ('XOF', 'EUR')),

    prix_xof NUMERIC NOT NULL
        CHECK (prix_xof > 0),

    quantite_equivalente NUMERIC NOT NULL
        CHECK (quantite_equivalente > 0),

    unite_reference TEXT NOT NULL
        CHECK (unite_reference IN ('kg', 'litre')),

    prix_unitaire_xof NUMERIC NOT NULL
        CHECK (prix_unitaire_xof > 0),

    enqueteur TEXT,
    date_saisie TIMESTAMP NOT NULL,

    annee INTEGER NOT NULL,
    mois INTEGER NOT NULL CHECK (mois BETWEEN 1 AND 12),
    semaine_iso INTEGER NOT NULL
        CHECK (semaine_iso BETWEEN 1 AND 53),

    region TEXT NOT NULL,

    ligne_brute_id BIGINT NOT NULL
        REFERENCES staging.releves_bruts(id),

    date_chargement TIMESTAMPTZ NOT NULL DEFAULT NOW()
);


-- Table des relevés rejetés

CREATE TABLE IF NOT EXISTS quarantaine.releves_rejetes (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    ligne_brute_id BIGINT NOT NULL
        REFERENCES staging.releves_bruts(id),

    fichier_source TEXT NOT NULL,
    numero_ligne INTEGER NOT NULL,
    releve_id TEXT,

    ligne_brute JSONB NOT NULL,
    motif_rejet TEXT NOT NULL,

    date_rejet TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    UNIQUE (ligne_brute_id)
);

-- Création des index

CREATE INDEX IF NOT EXISTS idx_releves_analyse
ON core.releves_prix (region, produit, annee, mois);

CREATE INDEX IF NOT EXISTS idx_releves_date
ON core.releves_prix (date_releve);

CREATE INDEX IF NOT EXISTS idx_releves_marche
ON core.releves_prix (code_marche);

CREATE INDEX IF NOT EXISTS idx_rejets_motif
ON quarantaine.releves_rejetes (motif_rejet);