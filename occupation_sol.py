import streamlit as st

from outils import charger_modele, colorer, comparer, geotiff, legende, lire_image, png, saisir_coins, segmenter

st.set_page_config(page_title="Occupation du sol", page_icon="🏘️", layout="wide")
st.title("Occupation du sol à partir d'orthophotos")
st.caption("Modèle U-Net à 5 classes, entraîné sur des images aériennes de villes allemandes (jeu de type OpenEarthMap). "
           "Prototype de recherche : à vérifier avant tout usage foncier ou fiscal.")

NOMS = ["Arrière-plan", "Bâti, routes et espaces aménagés", "Végétation et cultures", "Sol nu", "Eau"]
COULEURS = [[0, 0, 0], [222, 31, 7], [34, 140, 38], [200, 160, 90], [0, 69, 255]]


def segmenteur(image):
    return segmenter(charger_modele("sol.onnx"), image, 128, 96, lot=16)


onglet1, onglet2 = st.tabs(["Segmenter une image", "Comparer deux dates"])
with onglet1:
    fichier = st.file_uploader("Orthophoto", ["tif", "tiff", "png", "jpg", "jpeg"])
    with st.expander("Géoréférencement (facultatif)"):
        coins = saisir_coins("seg")
    if fichier:
        image = lire_image(fichier)
        classes = segmenteur(image)
        rendu = colorer(classes, COULEURS)
        a, b = st.columns(2)
        a.image(image, "Image d'origine")
        b.image(rendu, "Image segmentée")
        legende(NOMS, COULEURS)
        st.dataframe([{"Classe": n, "Part de l'image (%)": round(float((classes == i).mean() * 100), 1)}
                      for i, n in enumerate(NOMS)], hide_index=True)
        a, b = st.columns(2)
        a.download_button("Télécharger (PNG)", png(rendu), "segmentation.png", "image/png")
        if coins:
            b.download_button("Télécharger le GeoTIFF", geotiff(rendu, coins), "segmentation.tif", "image/tiff")
with onglet2:
    comparer(["Orthophoto la plus ancienne", "Orthophoto la plus récente"], segmenteur, NOMS, COULEURS, "sol")
