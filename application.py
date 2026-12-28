"""Application unique de la thèse : accueil, maisons et impôt, littoral, inondations, orpaillage, forêt, occupation du sol."""
import streamlit as st

import decor

st.set_page_config(page_title="Drones et IA pour le territoire", page_icon="🛰️", layout="wide")

P = {n: st.Page(f"vues/{n}.py", title=t, icon=i, default=n == "accueil") for n, t, i in (
    ("accueil", "Accueil", ":material/home:"),
    ("suivi", "Suivi dans le temps", ":material/timeline:"),
    ("maisons", "Maisons et impôt foncier", ":material/holiday_village:"),
    ("mer", "Avancée de la mer", ":material/waves:"),
    ("inondations", "Inondations", ":material/flood:"),
    ("orpaillage_vue", "Orpaillage", ":material/landscape:"),
    ("bois", "Coupe de bois", ":material/forest:"),
    ("signaler", "Signaler un site", ":material/add_location_alt:"),
    ("agent", "Espace agent", ":material/lock:"),
    ("fiabilite", "Fiabilité des outils", ":material/query_stats:"),
    ("transparence", "Bilan et vos droits", ":material/balance:"),
    ("sol", "Occupation du sol", ":material/science:"))}
st.session_state.pages = P

decor.fond()

page = st.navigation({"": [P["accueil"]], "Suivre un lieu": [P["suivi"]], "Applications": [P["maisons"], P["mer"], P["inondations"], P["orpaillage_vue"], P["bois"]],
                      "Signalements": [P["signaler"], P["agent"], P["transparence"]], "Comprendre": [P["fiabilite"]], "Expérimental": [P["sol"]]})
with st.sidebar:
    st.caption("Thèse de doctorat d'Ibrahima Diagne, École Supérieure Polytechnique, Université Cheikh Anta Diop, Dakar.")
    st.caption("Prototype de recherche : chaque résultat doit être vérifié par une personne.")
page.run()
