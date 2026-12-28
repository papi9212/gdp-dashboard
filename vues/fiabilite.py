import importlib

import streamlit as st

import mesures

from commun import titre

importlib.reload(mesures)  # l'hébergeur garde l'ancien fichier en mémoire après une mise à jour
BRUIT, FIABILITE, IMAGES_BRUIT, MARGE_INONDATION = mesures.BRUIT, mesures.FIABILITE, mesures.IMAGES_BRUIT, mesures.MARGE_INONDATION

titre("Fiabilité des outils", "Ce qui a été mesuré, sur combien d'images, et ce qu'on peut vraiment conclure.")
st.subheader("Que valent les modèles ?", anchor=False)
st.table({k: [l[k] for l in FIABILITE] for k in FIABILITE[0]}, hide_index=True)
st.caption("IoU : part commune entre la zone trouvée et la vraie zone. 1 = parfait, 0 = rien en commun. La marge de l'outil Inondations est calculée par rééchantillonnage des photos (bootstrap).")
a, b = st.columns(2, gap="large")
with a:
    st.subheader("Quel changement est prouvé ?", anchor=False)
    st.write("Nous avons pris la même image et changé un peu la lumière, la teinte et le cadrage. Rien n'a changé sur le terrain, mais la mesure bouge. "
             "Un changement plus petit que ce bruit ne prouve rien.")
    st.dataframe([{"Thème": t, "Écart minimal (points)": v, "Images utilisées": IMAGES_BRUIT[t]} for t, v in BRUIT.items()], hide_index=True)
    st.caption("Ordre de grandeur : peu d'images, et des variations de lumière artificielles.")
with b:
    st.subheader("Comment lire un résultat", anchor=False)
    st.markdown(f"- **Zone inondée :** environ {MARGE_INONDATION} points d'erreur possible, dans 9 cas sur 10, et davantage à Dakar.\n"
                "- **Terrain « non bâti » :** assez fiable. **Terrain « bâti » :** à vérifier.\n"
                "- **Score d'orpaillage :** il classe les indices, ce n'est pas une probabilité.\n"
                "- **Aucune détection :** cela ne prouve jamais qu'il n'y a rien.\n"
                "- **Avant / après :** deux dates montrent une différence, pas une tendance ni une cause.")
st.subheader("Ce qu'il manque pour conclure", anchor=False)
st.markdown("1. Au moins 30 images du Sénégal jamais vues, tirées au hasard dans plusieurs quartiers et annotées par deux personnes.\n"
            "2. Des parcelles visitées sur place, pour compter les vraies et les fausses alertes.\n"
            "3. Un seul essai final sur ces images, sans changer les réglages après.")
