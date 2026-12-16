import sys
import subprocess
from pathlib import Path
from PIL import Image

import pandas as pd
import streamlit as st

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR / "src"))

from database import get_connection
from extract import calculate_fingerprint

favicon = Image.new("RGBA", (32, 32), (0, 0, 0, 0))

st.set_page_config(
    page_title="Togo Data Lab | ETL Monitor",
    page_icon=favicon,
    layout="wide",
    initial_sidebar_state="expanded"
)

if "utm_source" in st.query_params:
    del st.query_params["utm_source"]

st.markdown("""
<style>
    #MainMenu, footer,
    [data-testid="stToolbar"],
    [data-testid="stDecoration"],
    [data-testid="stAppDeployButton"] {
        display: none !important;
    }
</style>
""", unsafe_allow_html=True)


def query(sql, params=None):
    """Exécute une requête et retourne un DataFrame."""
    with get_connection() as conn:
        rows = conn.execute(sql, params).fetchall()
        return pd.DataFrame(rows)


def run_command(command):
    """Exécute une commande et affiche son résultat réel."""
    with st.spinner("Exécution en cours..."):
        result = subprocess.run(
            command,
            cwd=BASE_DIR,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace"
        )

    if result.returncode == 0:
        st.success("Exécution réussie.")
    else:
        st.error(
            f"Échec : code de sortie {result.returncode}"
        )

    st.code(
        result.stdout + "\n" + result.stderr,
        language="text"
    )


st.sidebar.title("ETL Monitor")
st.sidebar.caption("Togo Data Lab — Exercice 1")

page = st.sidebar.radio(
    "Navigation",
    [
        "Tableau de bord",
        "Ingestion",
        "Historique",
        "Données brutes",
        "Données validées",
        "Quarantaine",
        "Analyse des prix",
        "Alertes",
        "Centre de tests"
    ]
)

st.sidebar.divider()

if st.sidebar.button("Actualiser les données"):
    st.rerun()

try:
    query("SELECT 1 AS connexion")
    st.sidebar.success("PostgreSQL connecté")
except Exception as exc:
    st.error(f"Connexion impossible : {exc}")
    st.stop()


if page == "Tableau de bord":

    st.title("Tableau de bord")
    st.caption("Supervision du pipeline des prix agricoles")

    stats = query("""
        SELECT
            (SELECT COUNT(*)
             FROM staging.releves_bruts) AS bruts,
            (SELECT COUNT(*)
             FROM core.releves_prix) AS valides,
            (SELECT COUNT(*)
             FROM quarantaine.releves_rejetes) AS rejets,
            (SELECT COALESCE(SUM(lignes_mises_a_jour), 0)
             FROM staging.ingestion_fichiers
             WHERE statut = 'SUCCES') AS corrections
    """).iloc[0]

    c1, c2, c3, c4 = st.columns(4)

    c1.metric("Lignes brutes", int(stats["bruts"]))
    c2.metric("Relevés valides", int(stats["valides"]))
    c3.metric("Rejets", int(stats["rejets"]))
    c4.metric("Corrections", int(stats["corrections"]))

    st.divider()

    left, right = st.columns(2)

    with left:
        st.subheader("Relevés par produit")

        df = query("""
            SELECT produit, COUNT(*) AS nombre
            FROM core.releves_prix
            GROUP BY produit
            ORDER BY nombre DESC
        """)

        if not df.empty:
            st.bar_chart(df.set_index("produit"))

    with right:
        st.subheader("Rejets par motif")

        df = query("""
            SELECT motif_rejet, COUNT(*) AS nombre
            FROM quarantaine.releves_rejetes
            GROUP BY motif_rejet
            ORDER BY nombre DESC
        """)

        if not df.empty:
            st.bar_chart(df.set_index("motif_rejet"))

    st.subheader("Évolution nationale du prix médian du maïs")

    df = query("""
        SELECT
            MAKE_DATE(annee, mois, 1) AS periode,
            PERCENTILE_CONT(0.5)
                WITHIN GROUP (
                    ORDER BY prix_unitaire_xof
                ) AS prix_median
        FROM core.releves_prix
        WHERE produit = 'Maïs'
        GROUP BY annee, mois
        ORDER BY annee, mois
    """)

    if not df.empty:
        st.line_chart(df.set_index("periode"))


elif page == "Ingestion":
    st.title("Ingestion des fichiers")
    inbox = BASE_DIR / "data" / "inbox"

    def journal():
        with get_connection() as conn:
            rows = conn.execute("""
                SELECT empreinte, nom_fichier, statut, date_ingestion,
                       lignes_acceptees, lignes_rejetees,
                       lignes_mises_a_jour, message_erreur
                FROM staging.ingestion_fichiers
            """).fetchall()
        return {row["empreinte"]: row for row in rows}

    def inventory():
        return {f.name: calculate_fingerprint(f.read_bytes())
                for f in sorted(inbox.glob("*.csv")) if f.is_file()}

    def status(name, fingerprint, history):
        row = history.get(fingerprint)
        if row and row["statut"] == "SUCCES":
            return "Déjà traité" if row["nom_fichier"] == name else "Doublon renommé"
        if row and row["statut"] == "ECHEC":
            return "Échec précédent"
        if row and row["statut"] == "EN_COURS":
            return "En cours"
        return "En attente"

    history = journal()
    existing = inventory()
    st.subheader("1. Importer des fichiers CSV")
    uploads = st.file_uploader("Sélectionnez vos fichiers CSV", type=["csv"], accept_multiple_files=True)
    candidates = []
    seen = dict(existing)
    for upload in uploads or []:
        name = Path(upload.name.replace("\\", "/")).name
        if not name or Path(name).suffix.lower() != ".csv":
            st.error("Nom de fichier CSV invalide.")
            continue
        name = Path(name).stem + ".csv"
        content = upload.getvalue()
        fingerprint = calculate_fingerprint(content)
        row = history.get(fingerprint)
        if row and row["statut"] == "SUCCES":
            st.warning(f"{name} — {status(name, fingerprint, history)}. "
                       f"Contenu identique à {row['nom_fichier']}. Importation ignorée.")
            st.caption(f"Traitement original : {row['date_ingestion']} | "
                       f"Acceptées : {row['lignes_acceptees']} | Rejetées : {row['lignes_rejetees']} | "
                       f"Corrections : {row['lignes_mises_a_jour']}")
        elif name in seen and seen[name] != fingerprint:
            st.error(f"{name} — conflit de nom : contenu différent. Original conservé.")
        elif fingerprint in seen.values():
            original = next(n for n, h in seen.items() if h == fingerprint)
            st.info(f"{name} — contenu déjà disponible sous {original}. Aucun nouvel enregistrement nécessaire.")
        elif row and row["statut"] == "EN_COURS":
            st.warning(f"{name} — traitement en cours selon le journal.")
        else:
            if row and row["statut"] == "ECHEC":
                st.warning(f"{name} — échec précédent. Nouvelle tentative autorisée.")
            else:
                st.success(f"{name} — nouvelle empreinte détectée. Prêt à enregistrer.")
            candidates.append((name, content))
            seen[name] = fingerprint

    if st.button("Enregistrer les fichiers admissibles", disabled=not candidates):
        for name, content in candidates:
            destination = inbox / name
            try:
                with destination.open("xb") as output:
                    output.write(content)
                st.success(f"{name} enregistré. En attente de traitement.")
            except FileExistsError:
                st.warning(f"{name} existe déjà : original conservé.")
            except OSError as exc:
                st.error(f"Enregistrement impossible : {exc}")

    st.divider()
    st.subheader("2. Fichiers disponibles")
    existing = inventory()
    history = journal()
    if existing:
        st.dataframe(pd.DataFrame([
            {"Fichier": name, "Taille (Ko)": round((inbox / name).stat().st_size / 1024, 2),
             "Statut": status(name, h, history),
             "Fichier original": history.get(h, {}).get("nom_fichier", "—")}
            for name, h in existing.items()
        ]), use_container_width=True, hide_index=True)
    else:
        st.info("Aucun fichier CSV disponible.")

    st.divider()
    st.subheader("3. Exécuter le pipeline ETL")
    if st.button("Lancer le pipeline ETL", type="primary", disabled=not existing):
        before = journal()
        with st.spinner("Traitement en cours..."):
            result = subprocess.run([sys.executable, str(BASE_DIR / "src" / "main.py")],
                                    cwd=BASE_DIR, capture_output=True, text=True,
                                    encoding="utf-8", errors="replace")
        after = journal()
        report = []
        for name, h in existing.items():
            old, new = before.get(h, {}), after.get(h, {})
            if old.get("statut") == "SUCCES":
                outcome = status(name, h, before) + " — ignoré"
            elif new.get("statut") == "SUCCES" and new.get("nom_fichier") == name:
                outcome = "Traité avec succès"
            elif new.get("statut") == "SUCCES":
                outcome = "Doublon renommé — ignoré"
            elif new.get("statut") == "ECHEC" and new != old:
                outcome = "Échec du traitement"
            else:
                outcome = "Non confirmé / en attente"
            report.append({"Fichier": name, "Résultat": outcome,
                           "Fichier de référence": new.get("nom_fichier", "—"),
                           "Acceptées": new.get("lignes_acceptees") if outcome == "Traité avec succès" else None,
                           "Rejetées": new.get("lignes_rejetees") if outcome == "Traité avec succès" else None,
                           "Corrections": new.get("lignes_mises_a_jour") if outcome == "Traité avec succès" else None})
        if result.returncode == 0:
            st.success("Pipeline terminé avec succès.")
        else:
            st.error(f"Pipeline interrompu (code {result.returncode}). Consultez le rapport et les logs.")
        a, b, c = st.columns(3)
        a.metric("Fichiers disponibles", len(report))
        b.metric("Traités", sum(r["Résultat"] == "Traité avec succès" for r in report))
        c.metric("Ignorés", sum(r["Résultat"].endswith("— ignoré") for r in report))
        st.dataframe(pd.DataFrame(report), use_container_width=True, hide_index=True)
        with st.expander("Consulter les logs techniques"):
            st.code(result.stdout + "\n" + result.stderr, language="text")
        st.caption("Actualisez les données pour rafraîchir les statuts de la liste ci-dessus.")


elif page == "Historique":

    st.title("Historique des ingestions")

    df = query("""
        SELECT
            nom_fichier,
            date_ingestion,
            statut,
            lignes_lues,
            lignes_acceptees,
            lignes_rejetees,
            doublons_ecartes,
            lignes_inserees,
            lignes_mises_a_jour,
            message_erreur
        FROM staging.ingestion_fichiers
        ORDER BY date_ingestion DESC
    """)

    st.dataframe(
        df,
        use_container_width=True,
        hide_index=True
    )


elif page == "Données brutes":

    st.title("Données brutes")

    df = query("""
        SELECT
            fichier_source,
            numero_ligne,
            ligne_brute::text AS contenu
        FROM staging.releves_bruts
        ORDER BY id
        LIMIT 500
    """)

    st.caption("Aperçu limité aux 500 premières lignes.")

    st.dataframe(df, use_container_width=True)


elif page == "Données validées":

    st.title("Relevés validés")

    df = query("""
        SELECT
            releve_id,
            date_releve,
            region,
            code_marche,
            produit,
            unite_reference,
            prix_unitaire_xof
        FROM core.releves_prix
        ORDER BY date_releve DESC
    """)

    if not df.empty:

        regions = st.multiselect(
            "Régions",
            sorted(df["region"].unique())
        )

        produits = st.multiselect(
            "Produits",
            sorted(df["produit"].unique())
        )

        if regions:
            df = df[df["region"].isin(regions)]

        if produits:
            df = df[df["produit"].isin(produits)]

        st.metric("Relevés sélectionnés", len(df))

        st.dataframe(df, use_container_width=True)

        st.download_button(
            "Exporter en CSV",
            df.to_csv(index=False).encode("utf-8-sig"),
            file_name="releves_valides.csv",
            mime="text/csv"
        )
    else:
        st.info("Aucun relevé disponible.")


elif page == "Quarantaine":

    st.title("Données rejetées")

    df = query("""
        SELECT
            fichier_source,
            numero_ligne,
            releve_id,
            motif_rejet,
            ligne_brute::text AS contenu
        FROM quarantaine.releves_rejetes
        ORDER BY id
    """)

    if not df.empty:

        motifs = st.multiselect(
            "Motifs de rejet",
            sorted(df["motif_rejet"].unique())
        )

        if motifs:
            df = df[df["motif_rejet"].isin(motifs)]

        st.metric("Rejets sélectionnés", len(df))

        st.dataframe(df, use_container_width=True)

        st.download_button(
            "Exporter les rejets",
            df.to_csv(index=False).encode("utf-8-sig"),
            file_name="rejets.csv",
            mime="text/csv"
        )
    else:
        st.info("Aucun rejet enregistré.")


elif page == "Analyse des prix":

    st.title("Analyse mensuelle des prix")

    df = query("""
        SELECT *
        FROM core.v_prix_mensuels
        ORDER BY annee, mois, region, produit
    """)

    if not df.empty:

        c1, c2 = st.columns(2)

        region = c1.selectbox(
            "Région",
            sorted(df["region"].unique())
        )

        produit = c2.selectbox(
            "Produit",
            sorted(df["produit"].unique())
        )

        df = df[
            (df["region"] == region)
            & (df["produit"] == produit)
        ].copy()

        df["periode"] = (
            df["annee"].astype(str)
            + "-"
            + df["mois"].astype(str).str.zfill(2)
        )

        df["prix_moyen"] = df["prix_moyen"].astype(float)
        df["prix_median"] = df["prix_median"].astype(float)

        st.line_chart(
            df.set_index("periode")[
                ["prix_moyen", "prix_median"]
            ]
        )

        st.dataframe(df, use_container_width=True)

    else:
        st.info("Aucune donnée analytique disponible.")


elif page == "Alertes":

    st.title("Alertes de hausse des prix")

    df = query("""
        SELECT *
        FROM core.v_alertes_hausse
        ORDER BY variation_pct DESC
    """)

    st.metric("Nombre d'alertes", len(df))

    if df.empty:
        st.success(
            "Aucune hausse mensuelle supérieure à 15 %."
        )
    else:
        st.dataframe(df, use_container_width=True)


elif page == "Centre de tests":

    st.title("Centre de tests")

    st.subheader("1. Tests unitaires")

    st.write(
        "Exécution réelle des tests Pytest de "
        "transformation et de qualité."
    )

    if st.button("Exécuter Pytest", type="primary"):
        run_command([
            sys.executable,
            "-m",
            "pytest",
            "/app/tests",
            "-v"
        ])

    st.divider()

    st.subheader("2. Contrôles d'intégrité SQL")

    if st.button("Vérifier l'intégrité"):

        checks = [
            (
                "Unicité des identifiants",
                """
                SELECT COUNT(*) = COUNT(DISTINCT releve_id)
                    AS valide
                FROM core.releves_prix
                """
            ),
            (
                "Prix unitaires strictement positifs",
                """
                SELECT COUNT(*) = 0 AS valide
                FROM core.releves_prix
                WHERE prix_unitaire_xof <= 0
                """
            ),
            (
                "Cohérence des compteurs d'ingestion",
                """
                SELECT COUNT(*) = 0 AS valide
                FROM staging.ingestion_fichiers
                WHERE statut = 'SUCCES'
                AND (
                    lignes_lues <>
                        lignes_acceptees
                        + lignes_rejetees
                        + doublons_ecartes
                    OR lignes_acceptees <>
                        lignes_inserees
                        + lignes_mises_a_jour
                )
                """
            ),
            (
                "Absence de marché inconnu dans core",
                """
                SELECT COUNT(*) = 0 AS valide
                FROM core.releves_prix r
                LEFT JOIN core.marches m
                    ON r.code_marche = m.code_marche
                WHERE m.code_marche IS NULL
                """
            )
        ]

        passed = 0

        for name, sql in checks:
            valid = bool(query(sql).iloc[0]["valide"])

            if valid:
                st.success(f"{name} : réussi")
                passed += 1
            else:
                st.error(f"{name} : échec")

        st.metric(
            "Contrôles réussis",
            f"{passed}/{len(checks)}"
        )

    st.divider()

    st.subheader("3. Test de relance du pipeline")

    st.warning(
        "Pour tester l'idempotence, assurez-vous que "
        "tous les fichiers présents ont déjà été traités."
    )

    if st.button("Tester la relance"):

        sql = """
            SELECT
                (SELECT COUNT(*)
                 FROM staging.ingestion_fichiers) AS fichiers,
                (SELECT COUNT(*)
                 FROM staging.releves_bruts) AS bruts,
                (SELECT COUNT(*)
                 FROM core.releves_prix) AS valides,
                (SELECT COUNT(*)
                 FROM quarantaine.releves_rejetes) AS rejets
        """

        before = query(sql)

        result = subprocess.run(
            [sys.executable, "/app/src/main.py"],
            cwd=BASE_DIR,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace"
        )

        after = query(sql)

        comparison = pd.concat(
            [before, after],
            ignore_index=True
        )

        comparison.index = ["Avant", "Après"]

        st.dataframe(comparison, use_container_width=True)

        if result.returncode == 0 and before.equals(after):
            st.success(
                "Relance réussie : compteurs inchangés."
            )
        else:
            st.warning(
                "Les compteurs ont changé ou "
                "le traitement a échoué."
            )

        st.code(
            result.stdout + "\n" + result.stderr,
            language="text"
        )
