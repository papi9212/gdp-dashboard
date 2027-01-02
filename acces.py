"""Espaces séparés : citoyen, un par service de terrain, ministère et recherche. Chacun a son propre menu."""
import time
from contextlib import contextmanager

import streamlit as st

import donnees as base
import extensions
import services
from decor import titre

S = st.session_state
# espace : (nom, couleur, icône)
ESPACES = {"citoyen": ("Espace citoyen", "#00703C", ":material/groups:"), "brigade": ("Agents de sécurité", "#1F4E79", ":material/shield_person:"),
           "eaux_forets": ("Eaux et Forêts", "#2F6B1E", ":material/forest:"), "cadastre": ("Cadastre", "#9A3412", ":material/holiday_village:"),
           "inondation": ("Service inondation", "#0369A1", ":material/flood:"),
           "ministere": ("Ministère", "#8A5A00", ":material/account_balance:"), "admin": ("Administration", "#5B3A8C", ":material/admin_panel_settings:"),
           "connexion": ("Accès réservé", "#4A5568", ":material/lock:"), "recherche": ("Outils de la thèse", "#0E6B62", ":material/science:")}
_ANALYSE = ["suivi", "maisons", "mer", "inondations", "orpaillage_vue", "bois"]
MENUS = {"citoyen": {"": ["signaler", "mon_signalement", "transparence"]},
         **{k: {"Mon travail": ["agent", "lieux"] if s[3] else ["agent"], "Analyser une image": ["photo_lieu", *s[2]], "Mon compte": ["mot_de_passe"]} for k, s in services.SERVICES.items()},
         "ministere": {"Mon travail": ["agent", "lieux"], "Analyser une image": ["photo_lieu", *_ANALYSE], "Comprendre": ["fiabilite"], "Mon compte": ["mot_de_passe"]},
         "admin": {"Accès": ["comptes", "demandes", "activite"], "Dossiers": ["agent", "lieux"], "Analyser une image": ["photo_lieu", *_ANALYSE]},
         "connexion": {},
         "recherche": {"": ["recherche"], "Analyser une image": _ANALYSE, "Comprendre": ["fiabilite", "sol"]}}
BARRE = {"citoyen": ["signaler", "mon_signalement", "transparence"], "ministere": ["agent", "lieux", "suivi", "mot_de_passe"], "admin": ["comptes", "agent", "lieux", "activite"],
         "recherche": ["recherche", "maisons", "mer", "suivi"], **{k: ["agent", s[2][-1] if k != "cadastre" else "maisons", "extensions_vue", "mot_de_passe"] for k, s in services.SERVICES.items()}}
COURTS = {"signaler": "Signaler", "mon_signalement": "Suivre", "transparence": "Droits", "agent": "Sites", "lieux": "Lieux", "suivi": "Suivi", "mot_de_passe": "Compte", "comptes": "Comptes",
          "activite": "Activité", "recherche": "Outils", "maisons": "Maisons", "mer": "Mer", "orpaillage_vue": "Orpaillage", "bois": "Forêt", "extensions_vue": "Extensions"}
PAGES_AGENT = ("agent", "lieux", "comptes", "activite", "mot_de_passe", "demandes", "photo_lieu")


def espace(page):
    """Un agent connecté garde toujours son menu. Sinon, l'espace dépend de la page ouverte."""
    if S.get("agent"):
        return S.agent["role"]
    return None if page == "accueil" else "connexion" if page in PAGES_AGENT else "citoyen" if page in MENUS["citoyen"][""] else "recherche"


def _nom_menu(p):
    """Nom de la page, avec le nombre de demandes à traiter pour l'administrateur."""
    if p == "demandes":
        try:
            if n := extensions.en_attente():
                return f"Demandes d'extension ({n})"
        except base.sa.exc.SQLAlchemyError:
            pass
    return None


def menu(page):
    """Menu de l'espace et rappel de l'espace en haut de la page."""
    e = espace(page)
    if not e:
        st.html("<style>[data-testid=stSidebar],[data-testid=stExpandSidebarButton]{display:none}</style>")
        return
    nom, couleur, icone = ESPACES[e]
    st.html(f"<style>.st-key-tete_menu,.st-key-tete_page{{border-left:6px solid {couleur};padding-left:.7rem}}.st-key-tete_menu p,.st-key-tete_page p{{color:{couleur}}}"
            "[data-testid=stSidebar] [data-testid=stPageLink-NavLink]{padding-top:.35rem;padding-bottom:.35rem}</style>")
    with st.sidebar:
        with st.container(key="tete_menu"):
            st.markdown(f"**{icone} {nom}**")
        if S.get("agent"):
            st.caption(S.agent["nom"] + (f", brigade de {S.agent['brigade']}" if S.agent["role"] == "brigade" else ""))
        for section, pages in MENUS[e].items():
            if section:
                st.caption(section)
            for p in pages:
                st.page_link(S.pages[p], label=_nom_menu(p))
        if e not in ("citoyen", "connexion"):
            st.caption("En plus")
            for p in [*sorted(extensions.actives()), "extensions_vue"]:
                st.page_link(S.pages[p])
        st.divider()
        if S.get("agent"):
            if st.button("Se déconnecter", icon=":material/logout:", width="stretch"):
                sortir()
        else:
            st.page_link(S.pages["accueil"], label="Changer d'espace", icon=":material/arrow_back:")
        if e == "citoyen":
            st.caption("**Urgence :** gendarmerie 123 ou 800 00 20 20, pompiers 18.")
        st.caption("Prototype de recherche. Thèse d'Ibrahima Diagne, ESP, UCAD, Dakar.")
    if e in BARRE:
        with st.container(key="barre_bas", horizontal=True, horizontal_alignment="distribute", gap=None):
            for p in BARRE[e]:
                st.page_link(S.pages[p], label=COURTS[p])
    with st.container(key="tete_page", horizontal=True, vertical_alignment="center", horizontal_alignment="distribute"):
        st.markdown(f"**{icone} {nom}**", width="content")
        if not S.get("agent"):
            st.page_link(S.pages["accueil"], label="Changer d'espace", icon=":material/arrow_back:", width="content")


def sortir(message=None):
    for k in ("agent", "nouveaux_acces", "dossier", "clic_site", "porte"):
        S.pop(k, None)
    if message:
        S.message_agent = message
        st.switch_page(S.pages["agent"])
    st.switch_page(S.pages["accueil"])


@contextmanager
def base_ouverte():
    try:
        yield
    except base.sa.exc.SQLAlchemyError:
        st.error("La base de données ne répond pas. Réessayez dans quelques minutes.")
        st.stop()


def _connexion():
    t, d = {**{k: (v[0], f"Accès réservé. Sujets suivis : {', '.join(v[1][:4]).lower()}.") for k, v in services.SERVICES.items()},
            "ministere": ("Ministère", "Accès réservé aux agents du ministère. Vous suivez tous les sites et les confiez aux services."),
            "admin": ("Administration", "Identifiant : **admin**. Le mot de passe est celui enregistré dans les Secrets de l'application.")}.get(
        S.get("porte"), ("Espace agent", "Réservé aux agents du ministère et des services de terrain. Chaque agent a son propre compte."))
    titre(t, d)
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
                S.agent = {"id": a["id"], "jeton": a["jeton"], "t": time.time(), "role": a["role"], "nom": a["nom"], "brigade": a["brigade"]}
                if S.get("porte") in services.SERVICES and a["role"] != S.porte:
                    st.toast(f"Ce compte appartient à un autre espace : {ESPACES[a['role']][0]}.")
                st.switch_page(S.pages["comptes" if a["role"] == "admin" else "agent"])
            st.error("Trop d'erreurs. Réessayez dans cinq minutes." if r == "bloque" else "Identifiant ou mot de passe incorrect.")
        st.caption("Mot de passe oublié : demandez-en un nouveau à l'administrateur.")
    st.stop()


def choisir_mot_de_passe(moi, obligatoire):
    with st.form("mdp"):
        ancien = None if obligatoire else st.text_input("Mot de passe actuel", type="password", max_chars=200)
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


def exiger(*roles):
    """Compte de l'agent connecté s'il a le bon rôle. Sinon, page de connexion ou refus. Le compte est relu à chaque page."""
    with base_ouverte():
        if not S.get("agent"):
            _connexion()
        if time.time() - S.agent["t"] > 1800:
            sortir("Session fermée après 30 minutes sans activité.")
        moi = base.agent(S.agent["id"])
        if not moi or moi["jeton"] != S.agent["jeton"]:
            sortir("Votre accès a été modifié ou fermé. Reconnectez-vous ou contactez l'administrateur.")
        S.agent.update(t=time.time(), role=moi["role"], nom=moi["nom"], brigade=moi["brigade"])
        if moi["provisoire"]:
            titre("Première connexion", "Choisissez votre mot de passe personnel avant de continuer.")
            choisir_mot_de_passe(moi, True)
            st.stop()
        if moi["role"] not in roles:
            st.error("Cette page n'est pas ouverte à votre compte.")
            st.stop()
        return moi


def note_base():
    if not base.permanente():
        st.caption("Base de démonstration : comptes et dossiers disparaissent au redémarrage de l'application.")
