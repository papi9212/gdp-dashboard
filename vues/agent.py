import importlib
import time

import streamlit as st

import donnees as base
import gestion_comptes as comptes
import dossiers as sites
import evolution as suivis
import mesures
from commun import titre

importlib.reload(mesures)  # l'hébergeur garde l'ancien fichier en mémoire après une mise à jour
importlib.reload(suivis)
S = st.session_state
TITRES = {"admin": "Administration", "ministere": "Accès ministère", "brigade": "Accès brigade d'intervention"}


def sortir(message=None):
    for k in ("agent", "nouveaux_acces", "dossier", "clic_site"):
        S.pop(k, None)
    if message:
        S.message_agent = message
    st.rerun()


def connexion():
    titre("Espace agent", "Réservé aux agents du ministère et aux brigades d'intervention. Chaque agent a son propre compte.")
    if not base.secret("MOT_DE_PASSE_AGENT"):
        st.warning("L'espace agent est fermé : aucun mot de passe n'est encore configuré dans les secrets de l'application.", icon=":material/lock:")
        st.stop()
    if m := S.pop("message_agent", None):
        st.info(m)
    with st.columns([1, 2, 1])[1].form("connexion"):
        ident = st.text_input("Identifiant", max_chars=40, autocomplete="username")
        mdp = st.text_input("Mot de passe", type="password", max_chars=200, autocomplete="current-password")
        if st.form_submit_button("Se connecter", type="primary", width="stretch"):
            a, r = base.connecter(ident, mdp)
            if a:
                S.agent = {"id": a["id"], "jeton": a["jeton"], "t": time.time()}
                st.rerun()
            st.error("Trop d'erreurs. Réessayez dans cinq minutes." if r == "bloque" else "Identifiant ou mot de passe incorrect.")
        st.caption("Mot de passe oublié : demandez-en un nouveau à l'administrateur.")
    st.stop()


def choisir_mot_de_passe(moi, obligatoire):
    with st.form("mdp"):
        if obligatoire:
            st.write("**Première connexion.** Choisissez votre mot de passe personnel.")
            ancien = None
        else:
            ancien = st.text_input("Mot de passe actuel", type="password", max_chars=200)
        n1 = st.text_input("Nouveau mot de passe (12 caractères au moins)", type="password", max_chars=200, autocomplete="new-password")
        n2 = st.text_input("Le même, une deuxième fois", type="password", max_chars=200, autocomplete="new-password")
        if st.form_submit_button("Enregistrer", type="primary"):
            if not obligatoire and not base.connecter(moi["id"], ancien)[0]:
                st.error("Le mot de passe actuel est incorrect.")
            elif len(n1) < 12:
                st.error("Il faut au moins 12 caractères. Trois ou quatre mots sans rapport entre eux font un bon mot de passe.")
            elif n1 != n2:
                st.error("Les deux mots de passe sont différents.")
            elif base.verifier(moi, n1):
                st.error("Choisissez un mot de passe différent de l'actuel.")
            else:
                e = base.empreinte(n1)
                base.modifier_agent(moi["id"], moi["id"], "Mot de passe changé", empreinte=e, provisoire=False)
                S.agent["jeton"] = e
                st.toast("Mot de passe enregistré.")
                st.rerun()


try:
    if not S.get("agent"):
        connexion()
    if time.time() - S.agent["t"] > 1800:
        sortir("Session fermée après 30 minutes sans activité.")
    moi = base.agent(S.agent["id"])
    if not moi or moi["jeton"] != S.agent["jeton"]:
        sortir("Votre accès a été modifié ou fermé. Reconnectez-vous ou contactez l'administrateur.")
    S.agent["t"] = time.time()

    titre(TITRES[moi["role"]] + (f" : {moi['brigade']}" if moi["brigade"] else ""), {
        "admin": "Créez les comptes des agents et suivez tous les dossiers.",
        "ministere": "Suivez tous les sites, confiez-les aux brigades et rédigez vos rapports.",
        "brigade": "Consultez les sites confiés à votre brigade et rendez compte de vos interventions."}[moi["role"]])
    a, b = st.columns([4, 1], vertical_alignment="center")
    a.caption(f"Connecté : {moi['nom']} ({moi['id']}). " + ("Base permanente." if base.permanente() else
              "Base de démonstration : comptes et dossiers disparaissent au redémarrage de l'application."))
    if b.button("Se déconnecter", width="stretch", icon=":material/logout:"):
        sortir()
    if moi["provisoire"]:
        choisir_mot_de_passe(moi, True)
        st.stop()
    pages = ["Sites", "Lieux suivis", "Comptes", "Activité"] if moi["role"] == "admin" else ["Sites", "Lieux suivis", "Mon mot de passe"]
    page = st.segmented_control("Rubrique", pages, default="Sites", key="rubrique_" + moi["role"], label_visibility="collapsed") or "Sites"
    if page == "Sites":
        sites.afficher(moi)
    elif page == "Lieux suivis":
        suivis.page_agents(moi)
    elif page == "Comptes":
        comptes.gerer(moi)
    elif page == "Activité":
        comptes.activite()
    else:
        choisir_mot_de_passe(moi, False)
except base.sa.exc.SQLAlchemyError:
    st.error("La base de données ne répond pas. Réessayez dans quelques minutes.")
