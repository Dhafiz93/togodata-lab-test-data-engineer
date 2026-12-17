import sys
from pathlib import Path
from datetime import datetime, timezone
from uuid import UUID

import pandas as pd
import plotly.express as px
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from database import get_connection

st.set_page_config(
    page_title='Supervision des paiements e-services',
    page_icon=None,
    layout='wide',
)

# Masquer les liens d’ancrage décoratifs des titres.
st.markdown(
    '<style>[data-testid="stHeaderActionElements"] {display: none !important;}</style>',
    unsafe_allow_html=True,
)

@st.cache_data(ttl=5, show_spinner=False)
def query(sql, params=()):
    with get_connection() as conn:
        with conn.transaction():
            conn.execute('SET TRANSACTION READ ONLY')
            conn.execute("SET LOCAL statement_timeout = '15s'")
            cur = conn.execute(sql, params)
            rows = [{k: str(v) if isinstance(v, UUID) else v for k, v in row.items()} for row in cur.fetchall()]
            return pd.DataFrame(rows, columns=[c.name for c in cur.description])

LABELS = {
    'transaction_id': 'Transaction', 'event_id': 'Événement',
    'dernier_event_id': 'Dernier événement', 'statut': 'Statut',
    'canal': 'Canal', 'service_code': 'Service', 'nombre_transactions': 'Transactions',
    'nombre_echecs': 'Échecs', 'nombre_reussites': 'Réussites',
    'montant_net_xof': 'Montant net (XOF)', 'montant_xof': 'Montant (XOF)',
    'montant_initie_xof': 'Montant initié (XOF)', 'montant_reussi_xof': 'Montant réussi (XOF)',
    'ecart_xof': 'Écart (XOF)', 'type_incoherence': 'Type d’écart',
    'fenetre_debut': 'Début UTC', 'fenetre_fin': 'Fin UTC',
    'taux_echec_pct': 'Taux d’échec (%)', 'taux_echec': 'Taux d’échec (%)',
    'montant_reussi_brut_xof': 'Montant réussi brut (XOF)',
    'date_detection': 'Détection UTC', 'date_actualisation': 'Actualisation UTC',
    'derniere_evolution_utc': 'Dernière évolution UTC', 'horodatage_utc': 'Horodatage UTC',
    'session_id': 'Session', 'nom_fichier': 'Fichier', 'derniere_ligne': 'Checkpoint',
    'date_debut': 'Début UTC', 'date_fin': 'Fin UTC', 'code_rejet': 'Code de rejet',
    'nombre_rejets': 'Rejets', 'motif_rejet': 'Motif', 'contenu_brut': 'Message brut',
    'numero_ligne': 'Ligne', 'messages': 'Messages', 'moyenne_s': 'Moyenne (s)',
    'p95_s': 'P95 (s)', 'maximum_s': 'Maximum (s)', 'active': 'Active',
    'conservation_evenements': 'Conservation des événements', 'conservation_rejets': 'Conservation des rejets',
}

def table(df, name):
    st.dataframe(df.rename(columns=LABELS), use_container_width=True, hide_index=True)
    st.download_button('Exporter CSV', df.to_csv(index=False).encode('utf-8-sig'), name+'.csv', 'text/csv', key=name)

def number(v):
    return f'{int(v or 0):,}'.replace(',', ' ')

def metrics(items):
    for col, (label, value) in zip(st.columns(len(items)), items):
        col.metric(label, value)

pages = ['Tableau de bord', 'Supervision du flux', 'Transactions', 'Encaissements', 'Indicateurs temporels', 'Alertes', 'Qualité des données', 'Incohérences', 'Tests et performances']
st.sidebar.title('Paiements e-services')
st.sidebar.caption('Supervision du pipeline')
page = st.sidebar.radio('Navigation', pages)
if st.sidebar.button('Actualiser'):
    query.clear()
st.sidebar.caption('Consultation en lecture seule · UTC')

@st.fragment(run_every=5)
def render():
    st.title(page)
    st.caption('Actualisation toutes les 5 secondes · '+datetime.now(timezone.utc).strftime('%H:%M:%S UTC'))
    try:
        q = query('SELECT * FROM analytics.v_qualite_pipeline').iloc[0]
        if page == pages[0]:
            states = query('SELECT * FROM analytics.v_transactions_statut')
            net = query('SELECT * FROM analytics.v_encaissements_nets').iloc[0]
            alerts = query('SELECT COUNT(*) AS n FROM analytics.v_alertes_actives').iloc[0].n
            metrics([('Messages reçus',number(q.total_messages)),('Événements uniques',number(q.messages_traites)),('Transactions',number(states.nombre_transactions.sum())),('Alertes actives',number(alerts))])
            metrics([('Encaissements nets',number(net.montant_net_xof)+' XOF'),('En attente',number(q.messages_en_attente)),('Rejets',number(q.messages_rejetes))])
            a,b=st.columns(2)
            if not states.empty:
                display = states.assign(etat=states.statut.map({'REUSSI':'Réussies','ECHOUE':'Échouées','INITIE':'Initiées','REMBOURSE':'Remboursées'}))
                fig = px.pie(display,names='etat',values='nombre_transactions',hole=.55,title='État courant des transactions',color='etat',color_discrete_map={'Réussies':'#16a34a','Échouées':'#dc2626','Initiées':'#d97706','Remboursées':'#94a3b8'})
                fig.update_layout(legend=dict(orientation='h', y=-.15, x=0), margin=dict(b=80))
                a.plotly_chart(fig,use_container_width=True)
            channels=query('SELECT * FROM analytics.v_encaissements_canal')
            if not channels.empty:
                b.plotly_chart(px.bar(channels,x='canal',y='montant_net_xof',title='Encaissements nets par canal',labels=LABELS),use_container_width=True)
        elif page == pages[1]:
            metrics([('Reçus',number(q.total_messages)),('Événements uniques',number(q.messages_traites)),('En attente',number(q.messages_en_attente))])
            if q.total_messages:
                st.progress(float((q.total_messages-q.messages_en_attente)/q.total_messages),text='Part des messages dont le traitement est terminé')
            table(query('SELECT session_id, nom_fichier, derniere_ligne, statut, date_debut, date_fin FROM staging.sessions_rejeu ORDER BY session_id DESC'),'sessions')
        elif page == pages[2]:
            tx=st.text_input('Identifiant de transaction (recherche exacte)',key='tx')
            status=st.selectbox('Statut',['Tous','INITIE','REUSSI','ECHOUE','REMBOURSE'],key='status')
            df=query('SELECT * FROM core.transactions WHERE (%s = \'\' OR transaction_id = %s) AND (%s = \'Tous\' OR statut = %s) ORDER BY derniere_evolution_utc DESC LIMIT 500',(tx,tx,status,status))
            st.caption('500 transactions au maximum, export de la sélection affichée.')
            table(df,'transactions')
            if tx:
                st.subheader('Historique des événements')
                table(query('SELECT * FROM core.evenements WHERE transaction_id = %s ORDER BY horodatage_utc,event_id',(tx,)),'historique')
        elif page == pages[3]:
            for view,label,axis in [('v_encaissements_canal','Canaux','canal'),('v_encaissements_service','Services','service_code')]:
                st.subheader(label)
                df=query('SELECT * FROM analytics.'+view)
                if not df.empty:
                    st.plotly_chart(px.bar(df,x=axis,y='montant_net_xof',labels=LABELS),use_container_width=True)
                table(df,view)
        elif page == pages[4]:
            group=st.radio('Regroupement',['Canal','Service'],horizontal=True,key='group')
            view,axis=('v_indicateurs_canal_15min','canal') if group=='Canal' else ('v_indicateurs_service_15min','service_code')
            df=query('SELECT * FROM analytics.'+view+' ORDER BY fenetre_debut')
            if not df.empty:
                df['fenetre_debut'] = pd.to_datetime(df['fenetre_debut'], utc=True)
                choices = sorted(df[axis].unique())
                selected = st.multiselect('Filtrer', choices, default=choices, key='filter_'+axis)
                first, last = df.fenetre_debut.min().date(), df.fenetre_debut.max().date()
                left, right = st.columns(2)
                start = left.date_input('Date de début (UTC)', first, min_value=first, max_value=last, key='start_'+axis)
                end = right.date_input('Date de fin (UTC)', last, min_value=first, max_value=last, key='end_'+axis)
                granularity = st.radio('Granularité', ['15 minutes','Heure','Journée'], horizontal=True)
                enough = st.checkbox('Au moins 10 transactions par période affichée', value=False)
                if start > end:
                    st.warning('La date de début doit précéder la date de fin.')
                    return
                df = df[df[axis].isin(selected) & (df.fenetre_debut.dt.date >= start) & (df.fenetre_debut.dt.date <= end)].copy()
                if granularity != '15 minutes':
                    freq = 'h' if granularity == 'Heure' else 'D'
                    df['fenetre_debut'] = df.fenetre_debut.dt.floor(freq)
                    cols = ['nombre_transactions','nombre_echecs','nombre_reussites','montant_reussi_brut_xof']
                    df = df.groupby(['fenetre_debut',axis],as_index=False)[cols].sum()
                    df['fenetre_fin'] = df.fenetre_debut + pd.Timedelta(hours=1 if freq=='h' else 24)
                    df['taux_echec_pct'] = 100 * df.nombre_echecs / df.nombre_transactions.replace(0,float('nan'))
                    st.caption('Agrégation des fenêtres de 15 minutes : taux pondéré par les volumes, sans nouvelle déduplication entre fenêtres.')
                if enough:
                    df = df[df.nombre_transactions >= 10]
                df = df.sort_values(['fenetre_debut',axis])
                if not df.empty:
                    fig = px.line(df,x='fenetre_debut',y='taux_echec_pct',color=axis,labels=LABELS,title='Taux d’échec (%)',hover_data=['nombre_transactions','nombre_echecs'])
                    fig.update_yaxes(range=[0,105])
                    fig.update_xaxes(rangeslider_visible=True)
                    if granularity == '15 minutes' and group == 'Canal':
                        fig.add_hline(y=40,line_dash='dash',line_color='#dc2626',annotation_text='Seuil 40 %')
                        flagged = df[(df.nombre_transactions >= 10) & (df.nombre_echecs*100 > df.nombre_transactions*40)]
                        if not flagged.empty:
                            fig.add_scatter(x=flagged.fenetre_debut,y=flagged.taux_echec_pct,mode='markers',name='Fenêtres en alerte',marker=dict(color='#dc2626',size=9,symbol='diamond'),text=flagged[axis],hovertemplate='%{text}<br>%{x}<br>%{y:.2f}%<extra></extra>')
                        st.caption('Une alerte exige aussi au moins 10 transactions terminales. Un taux élevé seul ne suffit pas.')
                    st.plotly_chart(fig,use_container_width=True)
                    st.plotly_chart(px.line(df,x='fenetre_debut',y='montant_reussi_brut_xof',color=axis,title='Montants réussis bruts (XOF)',labels=LABELS),use_container_width=True)
                else:
                    st.info('Aucune donnée pour cette sélection.')
            table(df,'indicateurs')
        elif page == pages[5]:
            st.info('Fenêtres UTC de 15 minutes : au moins 10 transactions terminales et taux d’échec strictement supérieur à 40 %.')
            active=st.checkbox('Alertes actives uniquement',value=True,key='active')
            df=query('SELECT * FROM analytics.alertes WHERE (NOT %s OR active) ORDER BY fenetre_debut DESC,canal',(active,))
            table(df,'alertes')
        elif page == pages[6]:
            metrics([('Doublons',number(q.messages_doublons)),('Rejets',number(q.messages_rejetes)),('Taux de rejet',f'{float(q.taux_rejet_pct or 0):.4f} %')])
            table(query('SELECT * FROM analytics.v_rejets_motifs'),'motifs')
            st.caption('500 rejets les plus récents.')
            table(query('SELECT m.numero_ligne,r.code_rejet,r.motif_rejet,m.contenu_brut FROM quarantaine.messages_rejetes r JOIN staging.messages_bruts m USING(message_id) ORDER BY m.message_id DESC LIMIT 500'),'quarantaine')
        elif page == pages[7]:
            df=query('SELECT * FROM analytics.v_incoherences_montants ORDER BY transaction_id')
            st.metric('Transactions avec écart',len(df))
            st.caption('Écarts signalés sans correction automatique ni qualification de fraude.')
            table(df,'incoherences')
        else:
            df=query('''SELECT COUNT(*) AS messages, ROUND(AVG(EXTRACT(EPOCH FROM date_traitement-date_reception))::numeric,3) AS moyenne_s, ROUND(PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY EXTRACT(EPOCH FROM date_traitement-date_reception))::numeric,3) AS p95_s, ROUND(MAX(EXTRACT(EPOCH FROM date_traitement-date_reception))::numeric,3) AS maximum_s FROM staging.messages_bruts WHERE date_traitement IS NOT NULL''')
            row = df.iloc[0]
            def seconds(v):
                return '—' if pd.isna(v) else f'{float(v):.3f} s'.replace('.', ',')
            metrics([('Messages analysés',number(row.messages)),('Latence moyenne',seconds(row.moyenne_s)),('Latence P95',seconds(row.p95_s)),('Latence maximale',seconds(row.maximum_s))])
            table(df,'latences')
            st.caption('Latence réception-traitement, attente comprise ; pas le délai complet de détection des alertes.')
            checks=query('''SELECT (SELECT COUNT(*) FROM core.evenements) = (SELECT COUNT(*) FROM staging.messages_bruts WHERE statut='TRAITE') AS conservation_evenements, (SELECT COUNT(*) FROM quarantaine.messages_rejetes) = (SELECT COUNT(*) FROM staging.messages_bruts WHERE statut='REJETE') AS conservation_rejets''')
            for col in checks.columns:
                if bool(checks.iloc[0][col]):
                    st.success(LABELS.get(col,col) + ' : conforme')
                else:
                    st.error(LABELS.get(col,col) + ' : non conforme')
            table(checks,'controles')
            st.caption('Contrôles SQL courants. Les tests pytest et les scénarios de reprise restent exécutables depuis le terminal.')
    except Exception as exc:
        st.error('Impossible de charger cette page. Vérifier PostgreSQL et les journaux du dashboard.')
        st.code(str(exc))

render()
