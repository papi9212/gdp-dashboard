"""Application unique de la thèse. L'accueil oriente vers un espace : citoyen, agents de sécurité, ministère ou recherche."""
import streamlit as st

import decor

st.set_page_config(page_title="Drones et IA pour le territoire", page_icon="🛰️", layout="wide")

P = {n: st.Page(f"vues/{n}.py", title=t, icon=i, default=n == "accueil") for n, t, i in (
    ("accueil", "Accueil", ":material/home:"),
    ("signaler", "Signaler un site", ":material/add_location_alt:"),
    ("mon_signalement", "Suivre mon signalement", ":material/search:"),
    ("transparence", "Bilan et vos droits", ":material/balance:"),
    ("agent", "Sites signalés", ":material/map:"),
    ("lieux", "Lieux suivis", ":material/pin_drop:"),
    ("mot_de_passe", "Mon mot de passe", ":material/key:"),
    ("comptes", "Comptes des agents", ":material/group:"),
    ("activite", "Activité", ":material/list_alt:"),
    ("recherche", "Présentation", ":material/apps:"),
    ("suivi", "Suivi dans le temps", ":material/timeline:"),
    ("maisons", "Maisons et impôt foncier", ":material/holiday_village:"),
    ("mer", "Avancée de la mer", ":material/waves:"),
    ("inondations", "Inondations", ":material/flood:"),
    ("orpaillage_vue", "Orpaillage", ":material/landscape:"),
    ("bois", "Coupe de bois", ":material/forest:"),
    ("fiabilite", "Fiabilité des outils", ":material/query_stats:"),
    ("sol", "Occupation du sol (essai)", ":material/science:"))}
st.session_state.pages = P

import espaces  # noqa: E402  (après set_page_config)

decor.fond()
page = st.navigation(list(P.values()), position="hidden")
espaces.menu(next(n for n, p in P.items() if p == page))
page.run()
