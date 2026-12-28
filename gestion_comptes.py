"""Gestion des comptes, réservée à l'administrateur."""
import re

import streamlit as st

import donnees as base

S = st.session_state


def _brigade(nom):
    """Reprend l'écriture d'une brigade existante : « kédougou » devient « Kédougou »."""
    nom = (nom or "").strip()
    return next((x for x in base.brigades() if x.lower() == nom.lower()), nom) or None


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
        st.dataframe([{"Identifiant": a["id"], "Nom": a["nom"], "Accès": base.ROLES[a["role"]], "Brigade": a["brigade"] or "",
                       "État": "Actif" if a["actif"] else "Désactivé", "Mot de passe": "À changer" if a["provisoire"] else "Personnel",
                       "Dernière connexion": a["vu"].strftime("%d/%m/%Y %H:%M") if a["vu"] else "Jamais"} for a in tous], hide_index=True)
    else:
        st.info("Aucun agent pour l'instant. Créez un premier compte ci-dessous.")
        if not base.permanente() and st.button("Créer trois comptes de démonstration", icon=":material/group_add:"):
            S.nouveaux_acces = [(i, base.creer_agent(i, n, r, b, moi["id"])) for i, n, r, b in (
                ("ministere1", "Agent du ministère (démo)", "ministere", None), ("kedougou1", "Agent de Kédougou (démo)", "brigade", "Kédougou"),
                ("tamba1", "Agent de Tambacounda (démo)", "brigade", "Tambacounda"))]
            st.rerun()

    a, b = st.columns(2, gap="large")
    with a:
        st.subheader("Ajouter un agent", anchor=False)
        role = st.segmented_control("Accès", ["ministere", "brigade"], format_func=base.ROLES.get, default="brigade", key="c_role") or "brigade"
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
                elif not (m := base.creer_agent(ident, nom.strip(), role, brig, moi["id"])):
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
                brig = st.text_input("Brigade", c["brigade"], max_chars=60) if c["role"] == "brigade" else None
                if st.form_submit_button("Enregistrer les changements"):
                    if not nom.strip() or (c["role"] == "brigade" and not brig.strip()):
                        st.error("Le nom et la brigade ne peuvent pas être vides.")
                    else:
                        base.modifier_agent(c["id"], moi["id"], f"Compte {c['id']} modifié", nom=nom.strip(), brigade=_brigade(brig))
                        st.rerun()
            st.caption("Un compte désactivé perd l'accès tout de suite, même s'il est connecté. Son nom reste dans l'historique des dossiers.")


def activite():
    l = base.acces()
    st.caption("Les 100 dernières connexions et actions sur les comptes.")
    st.dataframe([{"Date (heure de Dakar)": x["quand"].strftime("%d/%m/%Y %H:%M"), "Compte": x["agent"], "Action": x["action"]} for x in l], hide_index=True)
