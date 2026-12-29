import streamlit as st

import acces
from decor import heros

S, P = st.session_state, st.session_state.pages
if S.get("agent"):
    st.switch_page(P["comptes" if S.agent["role"] == "admin" else "agent"])
heros("Voir le Sénégal changer, depuis le ciel", "Signaler, vérifier et suivre ce qui abîme le territoire : orpaillage, coupe de bois, inondations.")
st.subheader("Qui êtes-vous ?", anchor=False)
PORTES = (("citoyen", "Je suis un citoyen", "J'ai vu un site d'orpaillage, une coupe de bois ou une inondation. Je le signale sans donner mon nom.", "Signaler un site", "signaler"),
          ("brigade", "Je suis un agent de terrain", "Agent de sécurité, Eaux et Forêts, cadastre ou service inondation : je vois seulement les sujets de mon service.", "Me connecter", "agent"),
          ("ministere", "Je suis un agent du ministère", "Je vois tous les sites, je les confie aux services et j'analyse des images.", "Me connecter", "agent"))
st.html("<style>" + "".join(f".st-key-porte_{e}{{background:#FFFFFFF5;border-top:7px solid {acces.ESPACES[e][1]}!important}}.st-key-porte_{e} h3,.st-key-porte_{e} h3 *{{color:{acces.ESPACES[e][1]}}}"
                            for e, *_ in PORTES) + "</style>")
for c, (e, nom, texte, lien, page) in zip(st.columns(3), PORTES):
    with c.container(border=True, height="stretch", key="porte_" + e):
        st.markdown(f"### {acces.ESPACES[e][2]} {nom}")
        st.write(texte)
        if st.button(lien, type="primary", width="stretch", key="entrer_" + e):
            S.porte = "terrain" if e == "brigade" else e
            st.switch_page(P[page])
        if e == "citoyen":
            st.page_link(P["mon_signalement"], label="J'ai déjà un code de suivi")
with st.container(border=True, key="bloc_recherche"):
    a, b = st.columns([4, 1], vertical_alignment="center")
    a.markdown("**Découvrir les outils de la thèse.** Maisons et impôt, avancée de la mer, inondations, orpaillage, forêt. Ouvert à tous, sans compte.")
    b.page_link(P["recherche"], label="Ouvrir", icon=":material/science:")
with st.container(border=True, key="bloc_admin"):
    a, b = st.columns([4, 1], vertical_alignment="center")
    a.markdown("**Administrateur.** Créer les comptes des agents et donner les mots de passe provisoires.")
    if b.button("Me connecter", key="entrer_admin", icon=":material/admin_panel_settings:", width="stretch"):
        S.porte = "admin"
        st.switch_page(P["agent"])
st.caption("Prototype de recherche. Thèse de doctorat d'Ibrahima Diagne, École Supérieure Polytechnique, Université Cheikh Anta Diop, Dakar. En cas d'urgence : gendarmerie 123 ou 800 00 20 20, pompiers 18.")
