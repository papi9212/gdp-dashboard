import streamlit as st

import acces
from decor import heros
from photos import credits, photo

S, P = st.session_state, st.session_state.pages
if S.get("agent"):
    st.switch_page(P["comptes" if S.agent["role"] == "admin" else "agent"])
heros("Voir le Sénégal changer, depuis le ciel", "Signaler, vérifier et suivre l'orpaillage, la coupe de bois, les inondations et la mer qui avance.", photo("heros", 1.5))


def entrer(e, texte, page, type_="primary", largeur="stretch"):
    if st.button(texte, type=type_, width=largeur, key="entrer_" + e):
        S.porte = e
        st.switch_page(P[page])


st.html("<style>" + "".join(f".st-key-porte_{e} h3,.st-key-porte_{e} h3 *{{color:{v[1]}}}" for e, v in acces.ESPACES.items()) + "</style>")
with st.container(border=True, key="porte_citoyen"):
    a, b = st.columns([1, 1], gap="medium", vertical_alignment="center")
    a.image(photo("citoyen", 1.75), width="stretch")
    with b:
        st.markdown("### Vous avez vu quelque chose ?")
        st.write("Orpaillage, arbres coupés, inondation, mer qui avance : envoyez une photo et l'emplacement, sans donner votre nom.")
        entrer("citoyen", "Signaler un site", "signaler")
        st.page_link(P["mon_signalement"], label="J'ai déjà un code de suivi", icon=":material/search:")

st.subheader("Vous êtes agent ?", anchor=False)
AGENTS = (("eaux_forets", "Coupes de bois et feux de brousse."), ("brigade", "Sites d'orpaillage."),
          ("cadastre", "Maisons, impôt foncier, inondations et mer."), ("inondation", "Inondations et avancée de la mer."))
for c, (e, texte) in zip(st.columns(4), AGENTS):
    with c.container(border=True, height="stretch", key="porte_" + e):
        st.image(photo(e), width="stretch")
        st.markdown(f"### {acces.ESPACES[e][0]}")
        st.write(texte)
        entrer(e, "Me connecter", "agent")

a, b = st.columns(2)
with a.container(border=True, height="stretch", key="porte_ministere"):
    c, d = st.columns([2, 3])
    c.image(photo("ministere", 1.05), width="stretch")
    with d:
        st.markdown("### Ministère")
        st.write("Voir tous les sites et les confier aux services.")
        entrer("ministere", "Me connecter", "agent")
with b.container(border=True, height="stretch", key="porte_recherche"):
    st.markdown("### Les outils de la thèse")
    st.write("Maisons, mer, inondations, orpaillage, forêt : essayez les modèles avec un exemple, sans compte.")
    if st.button("Découvrir les outils", width="stretch", key="entrer_recherche"):
        st.switch_page(P["recherche"])

st.caption("Prototype de recherche. Thèse de doctorat d'Ibrahima Diagne, École Supérieure Polytechnique, Université Cheikh Anta Diop, Dakar. En cas d'urgence : gendarmerie 123 ou 800 00 20 20, pompiers 18.")
entrer("admin", "Accès administrateur", "agent", "secondary", "content")
with st.expander("Crédits des photos", icon=":material/photo_camera:"):
    st.markdown(credits())
