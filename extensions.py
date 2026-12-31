"""Extensions que chaque utilisateur active lui-même. Un agent garde son choix ; un visiteur le garde jusqu'à la fermeture de la page."""
import streamlit as st

import donnees as base

S = st.session_state
sa = base.sa
# page : (nom, icône, résumé, ce qu'elle fait)
CATALOGUE = {"plan_vol": ("Plan de vol automatique", ":material/flight_takeoff:", "Prépare un vol de drone à partir d'une zone dessinée sur la carte.",
                          ("Choisit la hauteur, la direction des lignes et la vitesse.", "Compte les photos, la durée et les batteries.",
                           "Vérifie les aérodromes, la hauteur permise et la distance au pilote.", "Donne les fichiers pour DJI Pilot 2, Litchi, Mission Planner et Google Earth."))}
_meta = sa.MetaData()
CHOIX = sa.Table("extensions", _meta, sa.Column("agent", sa.String(40), primary_key=True), sa.Column("nom", sa.String(40), primary_key=True))


@st.cache_resource(show_spinner=False)
def _creer_tables(adresse):
    _meta.create_all(base.moteur())
    return True


def actives():
    """Extensions activées. Lues une seule fois par connexion."""
    qui = S.agent["id"] if S.get("agent") else None
    if qui and S.get("extensions_de") != qui:
        try:
            _creer_tables(base.secret("DATABASE_URL"))
            with base.moteur().connect() as c:
                S.extensions = {n for n in c.scalars(sa.select(CHOIX.c.nom).where(CHOIX.c.agent == qui)) if n in CATALOGUE}
            S.extensions_de = qui
        except sa.exc.SQLAlchemyError:
            return set()
    elif not qui and S.get("extensions_de"):
        S.extensions, S.extensions_de = set(), None
    return S.setdefault("extensions", set())


def basculer(nom, oui):
    a = actives()
    if S.get("agent"):
        _creer_tables(base.secret("DATABASE_URL"))
        with base.moteur().begin() as c:
            c.execute(CHOIX.delete().where(CHOIX.c.agent == S.agent["id"], CHOIX.c.nom == nom))
            if oui:
                c.execute(CHOIX.insert().values(agent=S.agent["id"], nom=nom))
    (a.add if oui else a.discard)(nom)
