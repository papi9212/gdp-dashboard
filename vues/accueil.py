import streamlit as st

from commun import EXEMPLES, SOURCE

P = st.session_state.pages
st.title("Voir le territoire changer, depuis le ciel")
st.markdown("Trois outils qui lisent des images de drone et de satellite pour aider à suivre les constructions, "
            "la côte et l'orpaillage au Sénégal. Chacun propose un résultat ; une personne le vérifie.")
CARTES = (
    ("maisons", "vignette_maisons.jpg", "Maisons et impôt foncier",
     "Repérer le bâti, mesurer des terrains, comparer deux dates et estimer l'impôt."),
    ("mer", "vignette_mer.jpg", "Avancée de la mer",
     "Comparer deux images d'une côte et voir où la terre est devenue de l'eau."),
    ("orpaillage_vue", "vignette_orpaillage.jpg", "Orpaillage",
     "Chercher des indices sur une photo et préparer un signalement avec sa position."))
for c, (page, image, nom, texte) in zip(st.columns(3), CARTES):
    with c.container(border=True, height="stretch"):
        st.image(str(EXEMPLES / image), width="stretch")
        st.subheader(nom, anchor=False)
        st.write(texte)
        st.page_link(P[page], label="Ouvrir", icon=":material/arrow_forward:")
st.caption(f"{SOURCE} La vignette « Orpaillage » est un dessin.")

a, b = st.columns(2, gap="large")
with a:
    st.subheader("Pour commencer", anchor=False)
    st.markdown("1. Ouvrez un outil, puis cliquez sur l'exemple pour voir un résultat tout de suite.\n"
                "2. Ajoutez ensuite votre image (JPG, PNG ou TIFF, 50 Mo au plus).\n"
                "3. Téléchargez le rapport PDF, la carte ou la liste.")
with b:
    st.subheader("Ce qu'il faut savoir", anchor=False)
    st.markdown("- Les modèles ont appris sur peu d'images, surtout Dakar et Saint-Louis. Ailleurs, ils se trompent plus.\n"
                "- Une carte n'est ni un cadastre, ni une preuve, ni un avis d'imposition.\n"
                "- Seule la page « Signaler un site » enregistre une photo, après votre accord. Les autres outils ne gardent rien. "
                "N'envoyez pas de données fiscales nominatives.")
    st.page_link(P["signaler"], label="Signaler un site d'orpaillage", icon=":material/add_location_alt:")
