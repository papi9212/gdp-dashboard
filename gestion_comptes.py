"""Gestion des comptes, réservée à l'administrateur."""
import re

import streamlit as st

import donnees as base
import services

S = st.session_state
DEMO = (("ministere1", "Agent du ministère (démo)", "ministere", None), ("kedougou1", "Agent de Kédougou (démo)", "brigade", "Kédougou"), ("tamba1", "Agent de Tambacounda (démo)", "brigade", "Tambacounda"),
        ("foret1", "Agent des Eaux et Forêts (démo)", "eaux_forets", None), ("cadastre1", "Agent du cadastre (démo)", "cadastre", None), ("inondation1", "Agent du service inondation (démo)", "inondation", None))


def _brigade(nom):
    """Reprend l'écriture d'une brigade existante : « kédougou » devient « Kédougou »."""
    nom = (nom or "").strip()
    return next((x for x in base.brigades() if services.simple(x) == services.simple(nom)), nom) or None


def _montrer_acces():
    if not S.get("nouveaux_acces"):
        return
    with st.container(border=True, key="bloc_acces"):
        st.write("**Mots de passe provisoires.** Ils ne seront plus affichés : notez-les et donnez-les à chaque agent. "
                 "Chacun choisira le sien à la première connexion.")
        st.dataframe([{"Identifiant": i, "Mot de passe provisoire": m} for i, m in S.nouveaux_acces], hide_index=True)
        if st.button("C'est noté, masquer"):
            del S["nouveaux_acces"]
            st.rerun()


def gerer(moi):
    _montrer_acces()
    tous = base.agents()
    if tous:
        st.dataframe([{"Identifiant": a["id"], "Nom": a["nom"], "Accès": base.ROLES[a["role"]], "Équipe": a["brigade"] or "",
                       "État": "Actif" if a["actif"] else "Désactivé", "Mot de passe": "À changer" if a["provisoire"] else "Personnel",
                       "Dernière connexion": a["vu"].strftime("%d/%m/%Y %H:%M") if a["vu"] else "Jamais"} for a in tous], hide_index=True)
    else:
        st.info("Aucun agent pour l'instant. Créez un premier compte ci-dessous.")
    manque = [d for d in DEMO if d[0] not in {a["id"] for a in tous}]
    if manque and not base.permanente() and st.button(f"Créer {'les ' + str(len(manque)) if len(manque) > 1 else 'le'} compte{'s' if len(manque) > 1 else ''} de démonstration : " + ", ".join(d[0] for d in manque), icon=":material/group_add:"):
        S.nouveaux_acces = [(i, base.creer_agent(i, n, r, services.equipe_de(r, b), moi["id"])) for i, n, r, b in manque]
        st.rerun()

    a, b = st.columns(2, gap="large")
    with a:
        st.subheader("Ajouter un agent", anchor=False)
        role = st.segmented_control("Accès", ["ministere", *services.TERRAIN], format_func=base.ROLES.get, default="brigade", key="c_role") or "brigade"
        with st.form("ajout", clear_on_submit=False):
            nom = st.text_input("Nom ou numéro de l'agent", max_chars=80)
            ident = st.text_input("Identifiant", max_chars=40, placeholder="agent.kedougou", help="Lettres sans accent, chiffres, point, tiret.")
            brig = st.text_input("Brigade", max_chars=60, placeholder="Kédougou", help="Les agents d'une même brigade voient les mêmes dossiers. "
                                 "Écrivez le nom toujours de la même façon.") if role == "brigade" else None
            if st.form_submit_button("Créer le compte", type="primary"):
                ident, brig = ident.strip().lower(), _brigade(brig)
                if not nom.strip() or not re.fullmatch(r"[a-z0-9][a-z0-9.\-]{2,39}", ident):
                    st.error("Il faut un nom et un identifiant d'au moins trois caractères : lettres sans accent, chiffres, point ou tiret.")
                elif role == "brigade" and not brig:
                    st.error("Indiquez la brigade de cet agent.")
                elif not (m := base.creer_agent(ident, nom.strip(), role, services.equipe_de(role, brig), moi["id"])):
                    st.error("Cet identifiant est déjà pris.")
                else:
                    S.nouveaux_acces = [(ident, m)]
                    st.rerun()
    with b:
        st.subheader("Modifier un compte", anchor=False)
        if not tous:
            st.caption("Les comptes créés apparaîtront ici.")
        else:
            c = st.selectbox("Compte", tous, format_func=lambda x: f"{x['id']} ({x['nom']})")
            if st.button("Nouveau mot de passe provisoire", icon=":material/key:", width="stretch"):
                m = base.provisoire()
                base.modifier_agent(c["id"], moi["id"], f"Mot de passe de {c['id']} réinitialisé", empreinte=base.empreinte(m), provisoire=True)
                S.nouveaux_acces = [(c["id"], m)]
                st.rerun()
            if st.button("Désactiver l'accès" if c["actif"] else "Réactiver l'accès", icon=":material/block:" if c["actif"] else ":material/check:", width="stretch"):
                base.modifier_agent(c["id"], moi["id"], f"Compte {c['id']} " + ("désactivé" if c["actif"] else "réactivé"), actif=not c["actif"])
                st.rerun()
            with st.form("modifier" + c["id"]):
                nom = st.text_input("Nom ou numéro", c["nom"], max_chars=80)
                roles = ["ministere", *services.TERRAIN]
                role2 = st.selectbox("Service", roles, index=roles.index(c["role"]), format_func=base.ROLES.get)
                brig = st.text_input("Brigade (agents de sécurité seulement)", c["brigade"] if c["role"] == "brigade" else "", max_chars=60)
                if st.form_submit_button("Enregistrer les changements"):
                    if not nom.strip():
                        st.error("Le nom ne peut pas être vide.")
                    elif role2 == "brigade" and not brig.strip():
                        st.error("Indiquez la brigade de cet agent de sécurité.")
                    else:
                        base.modifier_agent(c["id"], moi["id"], f"Compte {c['id']} modifié ({base.ROLES[role2]})", nom=nom.strip(), role=role2,
                                            brigade=services.equipe_de(role2, _brigade(brig) if role2 == "brigade" else None))
                        st.rerun()
            st.caption("Un compte désactivé perd l'accès tout de suite, même s'il est connecté. Son nom reste dans l'historique des dossiers.")


def activite():
    a, b = st.tabs(["Dossiers", "Comptes"])
    with a:
        st.caption("Qui a ouvert ou modifié quel dossier. Ces lignes restent même si le dossier est supprimé, et personne ne peut les effacer depuis l'application.")
        x, y = st.columns(2)
        code = x.text_input("Code du dossier", max_chars=12, placeholder="Tous")
        agent = y.selectbox("Compte", [None, base.ADMIN, *(z["id"] for z in base.agents())], format_func=lambda v: v or "Tous")
        if l := base.traces(code, agent):
            st.dataframe([{"Date (heure de Dakar)": z["quand"].strftime("%d/%m/%Y %H:%M"), "Compte": z["agent"], "Dossier": z["code"], "Action": z["action"]} for z in l], hide_index=True)
            if len(l) == 300:
                st.caption("Les 300 dernières lignes seulement. Cherchez un dossier ou un compte pour voir plus loin.")
        else:
            st.write("Aucune ligne." if code or agent else "Aucun dossier ouvert pour l'instant.")
    with b:
        st.caption("Les 100 dernières connexions et actions sur les comptes.")
        st.dataframe([{"Date (heure de Dakar)": z["quand"].strftime("%d/%m/%Y %H:%M"), "Compte": z["agent"], "Action": z["action"]} for z in base.acces()], hide_index=True)
