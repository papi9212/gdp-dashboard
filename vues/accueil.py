import streamlit as st

from commun import EXEMPLES, SOURCE
from decor import heros

P = st.session_state.pages
heros("Voir le Sénégal changer, depuis le ciel",
      "Des images de drone et de satellite pour suivre les constructions, la côte, les inondations, l'orpaillage et la forêt. "
      "Chaque outil propose un résultat ; une personne le vérifie.")
CARTES = (
    ("maisons", "vignette_maisons.jpg", "Maisons et impôt foncier",
     "Repérer le bâti, mesurer des terrains, comparer deux dates et estimer l'impôt."),
    ("mer", "vignette_mer.jpg", "Avancée de la mer",
     "Comparer deux images d'une côte et voir où la terre est devenue de l'eau."),
    ("inondations", "vignette_inondation.jpg", "Inondations",
     "Colorier l'eau sur une photo aérienne et voir les maisons touchées."),
    ("orpaillage_vue", "vignette_orpaillage.jpg", "Orpaillage",
     "Chercher des indices sur une photo et préparer une fiche avec sa position."),
    ("bois", "vignette_bois.jpg", "Coupe de bois",
     "Comparer deux images d'une forêt et voir où la végétation a disparu."))
with st.container(border=True, key="bloc_suivi"):
    a, b = st.columns([4, 1], vertical_alignment="center")
    a.markdown("**Suivre un lieu dans le temps.** Plusieurs dates, une courbe et une carte qui montre quand chaque zone a changé.")
    b.page_link(P["suivi"], label="Commencer", icon=":material/timeline:")

cases = [*st.columns(3), *st.columns(3)]
for c, (page, image, nom, texte) in zip(cases, CARTES):
    with c.container(border=True, height="stretch", key="bloc_" + page):
        st.image(str(EXEMPLES / image), width="stretch")
        st.markdown(f"#### {nom}")
        st.write(texte)
        st.page_link(P[page], label="Ouvrir", icon=":material/arrow_forward:")
with cases[5].container(border=True, height="stretch", key="bloc_aide"):
    st.markdown("#### Pour commencer")
    st.markdown("1. Ouvrez un outil. S'il y a un exemple, cliquez dessus pour voir un résultat tout de suite.\n"
                "2. Ajoutez ensuite votre image (JPG, PNG ou TIFF, 50 Mo au plus).\n"
                "3. Téléchargez le rapport PDF, la carte ou la liste.")
st.caption(f"{SOURCE} Forêt : Copernicus Sentinel-2, Inde. Les vignettes « Orpaillage » et « Inondations » sont des dessins.")

st.subheader("Du signalement à l'intervention", anchor=False)
for c, (page, nom, texte, lien, icone) in zip(st.columns(2), (
        ("signaler", "Vous avez vu un site d'orpaillage ou une coupe de bois ?", "Envoyez une photo et l'emplacement, sans donner votre nom. Un code permet de suivre le dossier.",
         "Signaler un site", ":material/add_location_alt:"),
        ("agent", "Vous êtes agent ?", "Le ministère confie chaque site à une brigade. La brigade ajoute ses photos, ses mesures et son rapport.",
         "Ouvrir l'espace agent", ":material/lock:"))):
    with c.container(border=True, height="stretch", key="bloc_" + page):
        st.markdown(f"**{nom}**")
        st.write(texte)
        st.page_link(P[page], label=lien, icon=icone)

st.subheader("Ce qu'il faut savoir", anchor=False)
st.markdown("- Les modèles ont appris sur peu d'images, surtout Dakar et Saint-Louis. Ailleurs, ils se trompent plus.\n"
            "- Une carte n'est ni un cadastre, ni une preuve, ni un avis d'imposition.\n"
            "- Seuls les signalements et l'espace agent enregistrent des photos. Les autres outils ne gardent rien. "
            "N'envoyez pas de données fiscales nominatives.")
