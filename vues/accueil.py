import streamlit as st

import acces
from decor import heros
from photos import credits, photo

S, P = st.session_state, st.session_state.pages
if S.get("agent"):
    st.switch_page(P["comptes" if S.agent["role"] == "admin" else "agent"])

def entrer(e, texte, page, type_="primary", largeur="stretch"):
    if st.button(texte, type=type_, width=largeur, key="entrer_" + e):
        S.porte = e
        st.switch_page(P[page])


st.html("<style>" + "".join(f".st-key-porte_{e} h3,.st-key-porte_{e} h3 *{{color:{v[1]}}}" for e, v in acces.ESPACES.items()) + "</style>")


def actions():
    entrer("citoyen", "Signaler un problème", "signaler")
    st.page_link(P["mon_signalement"], label="J'ai déjà un code de suivi", icon=":material/search:")


heros("Drones, satellites et IA au service du territoire sénégalais", "Orpaillage, arbres coupés, inondation, mer qui avance : signalez-le sans donner votre nom.", photo("heros", 1.5), actions)
ETAPES = (("photo_camera", "Vous signalez", "Une photo ou une vidéo, et l'emplacement."), ("fact_check", "Un service vérifie", "L'IA l'aide à repérer les indices. C'est l'agent qui décide."),
          ("sms", "Vous suivez", "Votre code vous montre la réponse, sans dire qui vous êtes."))
for c, (icone, nom, texte) in zip(st.container(key="etapes_accueil").columns(3), ETAPES):
    c.markdown(f":material/{icone}: **{nom}**  \n{texte}")

st.subheader("Vous êtes agent ?", anchor=False)
AGENTS = (("eaux_forets", "Coupes de bois et feux de brousse."), ("brigade", "Sites d'orpaillage."),
          ("cadastre", "Maisons, impôt foncier, inondations et mer."), ("inondation", "Inondations et avancée de la mer."))
for c, (e, texte) in zip(st.container(key="agents_accueil").columns(4), AGENTS):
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
