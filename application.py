"""Application unique de la thèse. L'accueil oriente vers un espace : citoyen, agents de sécurité, ministère ou recherche."""
import importlib
import sys
from pathlib import Path

import streamlit as st


@st.cache_resource(show_spinner=False)
def _fichiers_lus():
    return {}


def _a_jour():
    """L'hébergeur garde les anciens fichiers en mémoire après une mise à jour : on les relit dès que l'un d'eux change."""
    ici, lus = Path(__file__).resolve().parent, _fichiers_lus()
    dates = {p.stem: p.stat().st_mtime for p in ici.glob("*.py") if p.stem != "application"}
    if lus != dates:
        for _ in range(2):  # deux passages : les fichiers qui en utilisent d'autres sont relus après eux
            for n in reversed([n for n in sys.modules if n in dates]):
                importlib.reload(sys.modules[n])
        lus.clear()
        lus.update(dates)


_a_jour()
import decor  # noqa: E402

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

import acces  # noqa: E402  (après set_page_config)

decor.fond()
page = st.navigation(list(P.values()), position="hidden")
acces.menu(next(n for n, p in P.items() if p == page))
page.run()
