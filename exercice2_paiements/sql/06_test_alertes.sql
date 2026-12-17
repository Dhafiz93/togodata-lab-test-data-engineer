BEGIN;

-- Les donnees de test sont annulees a la fin.

CREATE TEMP TABLE test_contexte (
    session_id BIGINT
);

WITH session_test AS (

    INSERT INTO staging.sessions_rejeu (
        nom_fichier,
        empreinte_fichier
    )

    VALUES (
        'test_alertes.jsonl',
        repeat('f', 64)
    )

    RETURNING session_id

)

INSERT INTO test_contexte
SELECT session_id
FROM session_test;


-- Fonction temporaire d'insertion d'un evenement.

CREATE FUNCTION pg_temp.ajouter_evenement(
    p_numero INTEGER,
    p_type VARCHAR,
    p_date TIMESTAMPTZ
)
RETURNS VOID

LANGUAGE plpgsql

AS $$

DECLARE
    v_message_id BIGINT;

BEGIN

    INSERT INTO staging.messages_bruts (
        session_id,
        numero_ligne,
        contenu_brut,
        statut,
        date_traitement
    )

    SELECT
        session_id,
        p_numero,
        '{"test": true}',
        'TRAITE',
        clock_timestamp()

    FROM test_contexte

    RETURNING message_id
    INTO v_message_id;


    INSERT INTO core.evenements (
        event_id,
        message_id,
        transaction_id,
        type_evenement,
        horodatage_utc,
        montant_xof,
        devise,
        service_code,
        canal,
        region,
        motif_echec,
        schema_version
    )

    VALUES (
        gen_random_uuid(),
        v_message_id,
        'TEST-ALERTE-' || p_numero,
        p_type,
        p_date,
        5000,
        'XOF',
        'CNI',
        'CARTE',
        'Maritime',

        CASE
            WHEN p_type = 'ECHOUE'
                THEN 'Echec simule'
            ELSE NULL
        END,

        1
    );

END;

$$;


-- TEST 1 : moins de 10 transactions.

DO $$

BEGIN

    FOR i IN 1..9 LOOP

        PERFORM pg_temp.ajouter_evenement(
            i,
            'ECHOUE',
            '2099-01-01 10:01:00+00'
        );

    END LOOP;


    IF EXISTS (

        SELECT 1
        FROM analytics.alertes

        WHERE fenetre_debut =
            '2099-01-01 10:00:00+00'

          AND canal = 'CARTE'
          AND active

    ) THEN

        RAISE EXCEPTION
            'TEST 1 ECHEC : volume insuffisant';

    END IF;

    RAISE NOTICE
        'TEST 1 OK : volume insuffisant';

END;

$$;


-- TEST 2 : taux exactement egal a 40 %.

DO $$

BEGIN

    FOR i IN 10..19 LOOP

        PERFORM pg_temp.ajouter_evenement(
            i,

            CASE
                WHEN i <= 13 THEN 'ECHOUE'
                ELSE 'REUSSI'
            END,

            '2099-01-01 11:05:00+00'
        );

    END LOOP;


    IF EXISTS (

        SELECT 1
        FROM analytics.alertes

        WHERE fenetre_debut =
            '2099-01-01 11:00:00+00'

          AND canal = 'CARTE'
          AND active

    ) THEN

        RAISE EXCEPTION
            'TEST 2 ECHEC : seuil exact';

    END IF;

    RAISE NOTICE
        'TEST 2 OK : 40 pour cent sans alerte';

END;

$$;


-- TEST 3 : declenchement automatique.

DO $$

BEGIN

    PERFORM pg_temp.ajouter_evenement(
        20,
        'ECHOUE',
        '2099-01-01 11:06:00+00'
    );


    IF NOT EXISTS (

        SELECT 1
        FROM analytics.alertes

        WHERE fenetre_debut =
            '2099-01-01 11:00:00+00'

          AND canal = 'CARTE'
          AND nombre_transactions = 11
          AND nombre_echecs = 5
          AND active

    ) THEN

        RAISE EXCEPTION
            'TEST 3 ECHEC : alerte absente';

    END IF;

    RAISE NOTICE
        'TEST 3 OK : alerte automatique';

END;

$$;


-- TEST 4 : arrivee tardive de deux reussites.

DO $$

BEGIN

    PERFORM pg_temp.ajouter_evenement(
        21,
        'REUSSI',
        '2099-01-01 11:02:00+00'
    );

    PERFORM pg_temp.ajouter_evenement(
        22,
        'REUSSI',
        '2099-01-01 11:03:00+00'
    );


    IF NOT EXISTS (

        SELECT 1
        FROM analytics.alertes

        WHERE fenetre_debut =
            '2099-01-01 11:00:00+00'

          AND canal = 'CARTE'
          AND nombre_transactions = 13
          AND nombre_echecs = 5
          AND NOT active

    ) THEN

        RAISE EXCEPTION
            'TEST 4 ECHEC : desactivation';

    END IF;

    RAISE NOTICE
        'TEST 4 OK : evenement tardif pris en compte';

END;

$$;


-- TEST 5 : reactivation sans doublon.

DO $$

BEGIN

    PERFORM pg_temp.ajouter_evenement(
        23,
        'ECHOUE',
        '2099-01-01 11:07:00+00'
    );


    IF NOT EXISTS (

        SELECT 1
        FROM analytics.alertes

        WHERE fenetre_debut =
            '2099-01-01 11:00:00+00'

          AND canal = 'CARTE'
          AND nombre_transactions = 14
          AND nombre_echecs = 6
          AND active

    ) THEN

        RAISE EXCEPTION
            'TEST 5 ECHEC : reactivation';

    END IF;

    RAISE NOTICE
        'TEST 5 OK : alerte reactivee';

END;

$$;


SELECT
    fenetre_debut,
    canal,
    nombre_transactions,
    nombre_echecs,
    taux_echec,
    active

FROM analytics.alertes

WHERE fenetre_debut >= '2099-01-01 00:00:00+00';


-- Annulation de toutes les donnees fictives.

ROLLBACK;


-- Verification des donnees officielles.

SELECT COUNT(*) AS alertes_officielles
FROM analytics.v_alertes_actives;