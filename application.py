"""Application unique de la thèse. L'accueil oriente vers un espace : citoyen, agents de sécurité, ministère ou recherche."""
import importlib
import sys
import threading
from pathlib import Path

import streamlit as st
from streamlit.runtime.scriptrunner import add_script_run_ctx, get_script_run_ctx


@st.cache_resource(show_spinner=False)
def _fichiers_lus():
    return {}


def _a_jour():
    """L'hébergeur garde les anciens fichiers en mémoire après une mise à jour : on les relit dès que l'un d'eux change."""
    ici, lus = Path(__file__).resolve().parent, _fichiers_lus()
    dates = {p.stem: p.stat().st_mtime for p in ici.glob("*.py") if p.stem != "application"}
    if lus != dates:
        for passage in range(2):  # deux passages : les fichiers qui en utilisent d'autres sont relus après eux
            for n in reversed([n for n in sys.modules if n in dates]):
                try:
                    importlib.reload(sys.modules[n])
                except ImportError:  # dépend d'un fichier pas encore relu : réussi au second passage
                    if passage:
                        raise
        lus.clear()
        lus.update(dates)


_a_jour()
import decor  # noqa: E402
import photos  # noqa: E402

photos.precharger()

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
    ("photo_lieu", "Photo satellite d'un lieu", ":material/satellite_alt:"),
    ("suivi", "Suivi dans le temps", ":material/timeline:"),
    ("maisons", "Maisons et impôt foncier", ":material/holiday_village:"),
    ("mer", "Avancée de la mer", ":material/waves:"),
    ("inondations", "Inondations", ":material/flood:"),
    ("orpaillage_vue", "Orpaillage", ":material/landscape:"),
    ("bois", "Coupe de bois", ":material/forest:"),
    ("fiabilite", "Fiabilité des outils", ":material/query_stats:"),
    ("sol", "Occupation du sol (essai)", ":material/science:"),
    ("extensions_vue", "Extensions", ":material/extension:"),
    ("plan_vol", "Plan de vol", ":material/flight_takeoff:"),
    ("orthophoto", "Orthophoto", ":material/auto_awesome_mosaic:"),
    ("surveillance", "Surveillance", ":material/satellite_alt:"),
    ("crues_radar", "Crues par radar", ":material/radar:"),
    ("demandes", "Demandes d'extension", ":material/approval:"))}
st.session_state.pages = P

import acces  # noqa: E402  (après set_page_config)

decor.fond()
page = st.navigation(list(P.values()), position="hidden")
acces.menu(next(n for n, p in P.items() if p == page))
page.run()


@st.cache_resource(show_spinner=False)
def _prechauffer():
    """Une fois la première page affichée, charge en arrière-plan les bibliothèques des autres pages."""
    t = threading.Thread(target=lambda: [importlib.import_module(n) for n in ("commun", "detection", "dossiers", "video")], daemon=True)
    add_script_run_ctx(t, get_script_run_ctx())  # sans ce lien, Streamlit n'enregistre pas les cartes et elles restent vides
    t.start()


_prechauffer()
