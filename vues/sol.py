import numpy as np
import streamlit as st

from commun import (analyser, avant_apres, choisir, coins_du_fichier, colorer, geotiff, legende, lire_image, png, pourcent, saisir_coins,
                    titre)

NOMS = ["Arrière-plan", "Bâti, routes et espaces aménagés", "Arbres, cultures et sol nu", "Herbe et pâturages", "Eau"]
COULEURS = [[0, 0, 0], [222, 31, 7], [34, 140, 38], [160, 215, 90], [0, 69, 255]]

titre("Occupation du sol", "Colorie une orthophoto en cinq classes.",
      "- Modèle appris sur des villes allemandes, pas encore validé au Sénégal.\n"
      "- À Dakar, il peut confondre des rues avec de la végétation, et la mer avec de l'herbe.\n"
      "- Pour les maisons ou l'eau, utilisez plutôt les deux autres outils.")
f = choisir("sol", ["Orthophoto"], ["ouakam_2022.jpg"], ("Essayer avec Ouakam, 2022", "Ouakam, 2022"))
if f:
    image = lire_image(f[0])
    classes = analyser("sol.onnx", image)
    rendu = colorer(classes, COULEURS)
    avant_apres(image, rendu, "Image", "Classes prédites", "sol_g")
    legende(NOMS, COULEURS)
    st.dataframe([{"Classe": n, "Part de l'image": pourcent(float((classes == i).mean()))} for i, n in enumerate(NOMS)], hide_index=True)
    with st.expander("Coordonnées (facultatif)", icon=":material/pin_drop:"):
        coins = saisir_coins("sol") or coins_du_fichier(f[0])
    a, b = st.columns(2)
    a.download_button("Carte (PNG)", png(rendu), "segmentation.png", "image/png", on_click="ignore", width="stretch")
    if coins:
        b.download_button("Carte pour SIG (GeoTIFF)", geotiff(rendu, coins), "segmentation.tif", "image/tiff", on_click="ignore", width="stretch")
