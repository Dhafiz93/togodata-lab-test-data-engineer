-- Signature des resultats metier du pipeline.
-- Les identifiants techniques et dates de traitement
-- sont volontairement exclus de la comparaison.

SELECT
    'messages_bruts' AS indicateur,
    COUNT(*)::TEXT AS valeur
FROM staging.messages_bruts

UNION ALL

SELECT
    'messages_traites',
    COUNT(*)::TEXT
FROM staging.messages_bruts
WHERE statut = 'TRAITE'

UNION ALL

SELECT
    'messages_doublons',
    COUNT(*)::TEXT
FROM staging.messages_bruts
WHERE statut = 'DOUBLON'

UNION ALL

SELECT
    'messages_rejetes',
    COUNT(*)::TEXT
FROM staging.messages_bruts
WHERE statut = 'REJETE'

UNION ALL

SELECT
    'messages_en_attente',
    COUNT(*)::TEXT
FROM staging.messages_bruts
WHERE statut = 'EN_ATTENTE'

UNION ALL

SELECT
    'evenements_uniques',
    COUNT(DISTINCT event_id)::TEXT
FROM core.evenements

UNION ALL

SELECT
    'transactions_uniques',
    COUNT(DISTINCT transaction_id)::TEXT
FROM core.evenements

UNION ALL

SELECT
    'statut_' || statut,
    nombre_transactions::TEXT
FROM analytics.v_transactions_statut

UNION ALL

SELECT
    'encaissements_nets_xof',
    montant_net_xof::TEXT
FROM analytics.v_encaissements_nets

UNION ALL

SELECT
    'encaissements_' || canal,
    montant_net_xof::TEXT
FROM analytics.v_encaissements_canal

UNION ALL

SELECT
    'incoherences_montants',
    COUNT(*)::TEXT
FROM analytics.v_incoherences_montants

UNION ALL

SELECT
    'alertes_actives',
    COUNT(*)::TEXT
FROM analytics.v_alertes_actives

UNION ALL

SELECT
    'signature_evenements',
    md5(
        string_agg(
            jsonb_build_array(
                event_id,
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
            )::TEXT,
            E'\n'
            ORDER BY event_id
        )
    )
FROM core.evenements

UNION ALL

SELECT
    'signature_messages_bruts',
    md5(
        string_agg(
            jsonb_build_array(
                numero_ligne,
                contenu_brut,
                statut
            )::TEXT,
            E'\n'
            ORDER BY numero_ligne
        )
    )
FROM staging.messages_bruts

UNION ALL

SELECT
    'signature_rejets',
    md5(
        string_agg(
            jsonb_build_array(
                m.numero_ligne,
                r.code_rejet,
                r.motif_rejet
            )::TEXT,
            E'\n'
            ORDER BY m.numero_ligne
        )
    )
FROM quarantaine.messages_rejetes r
JOIN staging.messages_bruts m
    ON m.message_id = r.message_id

UNION ALL

SELECT
    'signature_alertes',
    md5(
        string_agg(
            jsonb_build_array(
                fenetre_debut,
                fenetre_fin,
                canal,
                nombre_transactions,
                nombre_echecs,
                taux_echec
            )::TEXT,
            E'\n'
            ORDER BY fenetre_debut, canal
        )
    )
FROM analytics.v_alertes_actives

ORDER BY indicateur;