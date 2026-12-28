"""Application unique de la thèse : accueil, maisons et impôt, littoral, orpaillage, occupation du sol."""
import streamlit as st

st.set_page_config(page_title="Drones et IA pour le territoire", page_icon="🛰️", layout="wide")

P = {n: st.Page(f"vues/{n}.py", title=t, icon=i, default=n == "accueil") for n, t, i in (
    ("accueil", "Accueil", ":material/home:"),
    ("maisons", "Maisons et impôt foncier", ":material/holiday_village:"),
    ("mer", "Avancée de la mer", ":material/waves:"),
    ("orpaillage_vue", "Orpaillage", ":material/landscape:"),
    ("signaler", "Signaler un site", ":material/add_location_alt:"),
    ("agent", "Espace agent", ":material/lock:"),
    ("sol", "Occupation du sol", ":material/science:"))}
st.session_state.pages = P

# Streamlit n'a pas de traduction pour ce bouton
st.html("""<style>
[data-testid="stFileUploaderDropzone"] button [data-testid="stMarkdownContainer"] p{font-size:0}
[data-testid="stFileUploaderDropzone"] button [data-testid="stMarkdownContainer"] p::after{content:"Choisir un fichier";font-size:.875rem}
</style>""")

page = st.navigation({"": [P["accueil"]], "Applications": [P["maisons"], P["mer"], P["orpaillage_vue"]],
                      "Signalements": [P["signaler"], P["agent"]], "Expérimental": [P["sol"]]})
with st.sidebar:
    st.caption("Thèse de doctorat d'Ibrahima Diagne, École Supérieure Polytechnique, Université Cheikh Anta Diop, Dakar.")
    st.caption("Prototype de recherche : chaque résultat doit être vérifié par une personne.")
page.run()
