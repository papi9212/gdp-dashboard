import streamlit as st

import acces
import extensions
from commun import titre

S = st.session_state
moi = acces.exiger("admin")
titre("Demandes d'extension", "Acceptez une demande, choisissez la durée, puis envoyez le code à la personne.")
acces.note_base()


def message(x, code):
    duree = f"L'accès dure {x['mois']} mois à partir de l'activation. Utilisez ce code dans les {extensions.JOURS_CODE} jours." if x["statut"] == extensions.AUTORISEE else f"L'accès reste ouvert jusqu'au {x['fin']:%d/%m/%Y}."
    ou = "Connectez-vous à votre compte, ouvrez « Extensions » et saisissez le code." if x["agent"] else "Ouvrez « Outils de la thèse », puis « Extensions », et saisissez le code dans « J'ai un code »."
    return (f"Bonjour {x['nom']},\n\nVotre accès à l'extension « {extensions.CATALOGUE[x['extension']][0]} » est autorisé.\n\nCode : {code}\n\n{ou}\n{duree}\n\n"
            "https://these-drones-senegal.streamlit.app/extensions_vue\n\nCe code est personnel : ne le partagez pas.")


with acces.base_ouverte():
    l = extensions.toutes()
    if n := S.get("ext_nouveau"):
        if x := next((x for x in l if x["id"] == n[0]), None):
            with st.container(border=True, key="bloc_code"):
                st.text(f"Code pour {x['nom']}")
                st.markdown("**Il ne sera plus affiché : copiez-le maintenant.**")
                st.code(n[1], language=None)
                st.text("Message prêt à envoyer" + (f" à {x['contact']}" if x["contact"] else f" à l'agent {x['agent']}") + " (SMS, WhatsApp ou courriel) :")
                st.code(message(x, n[1]), language=None, wrap_lines=True)
                if st.button("J'ai copié le code", icon=":material/check:"):
                    S.pop("ext_nouveau")
                    st.rerun()
    attente = [x for x in l if x["statut"] == extensions.ATTENTE]
    st.subheader(f"En attente ({len(attente)})", anchor=False)
    if not attente:
        st.write("Aucune demande en attente.")
    for x in reversed(attente):
        with st.container(border=True, key=f"bloc_dem_{x['id']}"):
            st.markdown(f"**{extensions.CATALOGUE[x['extension']][0]}**, demandé le {x['quand']:%d/%m/%Y}")
            st.text(f"{x['nom']}" + (f", {x['organisme']}" if x["organisme"] else "") + (f" (compte {x['agent']})" if x["agent"] else " (sans compte)") + (f"\nContact : {x['contact']}" if x["contact"] else ""))
            st.text(f"Besoin : {x['motif']}")
            a, b, c = st.columns([2, 1, 1], vertical_alignment="bottom")
            mois = a.number_input("Durée de l'accès (mois)", 1, 60, 3, key=f"mois{x['id']}")
            if b.button("Autoriser", type="primary", icon=":material/check:", width="stretch", key=f"oui{x['id']}"):
                S.ext_nouveau = (x["id"], extensions.nouveau_code(x, moi, int(mois)))
                st.rerun()
            if c.button("Refuser", icon=":material/block:", width="stretch", key=f"non{x['id']}"):
                extensions.refuser(x, moi)
                st.rerun()
    autres = [x for x in l if x["statut"] != extensions.ATTENTE]
    if autres:
        st.subheader("Accès donnés", anchor=False)
        st.dataframe([{"N°": x["id"], "Nom": x["nom"], "Organisme": x["organisme"], "Compte": x["agent"] or "sans compte", "Contact": x["contact"], "Extension": extensions.CATALOGUE[x["extension"]][0], "Durée (mois)": x["mois"],
                       "État": extensions.etat(x), "Début": x["debut"], "Fin": x["fin"]} for x in autres], hide_index=True,
                     column_config={"Début": st.column_config.DateColumn(format="DD/MM/YYYY"), "Fin": st.column_config.DateColumn(format="DD/MM/YYYY")})
        par = {x["id"]: x for x in autres}
        ids = list(par)
        i = st.selectbox("Modifier un accès", ids, index=ids.index(S.ext_choix) if S.get("ext_choix") in par else 0, format_func=lambda i: f"N° {i}, {par[i]['nom']}, {extensions.CATALOGUE[par[i]['extension']][0]}, {extensions.etat(par[i]).lower()}")
        S.ext_choix = i  # la liste garde la même personne après une action
        st.markdown("**Personne choisie :**")
        st.text(f"{par[i]['nom']}, {extensions.CATALOGUE[par[i]['extension']][0]}")
        x, e = par[i], extensions.etat(par[i])
        with st.container(horizontal=True, vertical_alignment="bottom"):
            if e in (extensions.ACTIVE, "Terminée"):
                m = st.number_input("Mois à ajouter", 1, 60, 3, key=f"plus{i}", width=140)
                if st.button("Prolonger", icon=":material/update:", key=f"prol{i}"):
                    extensions.prolonger(x, moi, int(m))
                    st.rerun()
            if e in ("Code à saisir", "Code expiré") or e == extensions.ACTIVE and not x["agent"]:
                if st.button("Nouveau code", icon=":material/key:", key=f"code{i}", help="L'ancien code ne marchera plus."):
                    S.ext_nouveau = (i, extensions.nouveau_code(x, moi))
                    st.rerun()
            if e in (extensions.ACTIVE, "Code à saisir"):
                if st.button("Retirer l'accès", icon=":material/lock:", key=f"ret{i}"):
                    extensions.retirer(x, moi)
                    st.rerun()
            else:
                if st.button("Supprimer cette ligne", icon=":material/delete:", key=f"sup{i}", help="Efface aussi le nom et le contact."):
                    extensions.supprimer(x, moi)
                    st.rerun()
