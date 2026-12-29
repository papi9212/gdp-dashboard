import numpy as np
import streamlit as st

from commun import (analyser, avant_apres, choisir, coins_du_fichier, colorer, geotiff, legende, lire_image, png, pourcent, saisir_coins,
                    titre)

NOMS = ["Bâtiments", "Routes et espaces aménagés", "Arbres", "Herbe et cultures", "Sol nu", "Eau"]
COULEURS = [[222, 31, 7], [235, 200, 130], [34, 120, 38], [160, 215, 90], [170, 110, 60], [0, 69, 255]]

titre("Occupation du sol", "Colorie une orthophoto en six classes : bâtiments, routes, arbres, herbe, sol nu et eau.",
      "- Modèle U-Net (ResNet34) réentraîné le 29 décembre 2026 sur 241 images de plusieurs pays, dont six villes africaines (données OpenEarthMap).\n"
      "- Test sur Accra, jamais vue par le modèle : 83 % des pixels justes en trois grands groupes (construit, végétation et sol, eau), contre 68 % pour l'ancien modèle.\n"
      "- IoU à Accra : bâtiments 0,50, eau 0,44, routes 0,38, herbe 0,36, arbres 0,36. **Le sol nu n'est presque jamais reconnu** : il est souvent classé en routes ou en herbe.\n"
      "- Pas encore de score au Sénégal. Sur une image de Médina Gounass, le résultat paraît bon à l'œil.\n"
      "- Pour l'impôt foncier, utilisez plutôt l'outil « Maisons ».")
f = choisir("sol", ["Orthophoto"], ["ouakam_2022.jpg"], ("Essayer avec Ouakam, 2022", "Ouakam, 2022"))
if f:
    image = lire_image(f[0])
    classes = analyser("sol6.onnx", image)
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
