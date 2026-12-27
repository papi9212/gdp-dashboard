import numpy as np
import streamlit as st

from outils import charger_modele, comparer, segmenter

st.set_page_config(page_title="Avancée de la mer", page_icon="🌊", layout="wide")
st.title("Détection de l'avancée de la mer")
st.write("Compare deux images satellitaires d'une même côte et montre où la limite entre la terre et la mer a changé.")
st.caption("Modèle U-Net (ResNet34) entraîné sur la Langue de Barbarie, à Saint-Louis. Prototype de recherche : "
           "les résultats ailleurs ne sont pas validés.")

NOMS = ["Terre", "Eau (mer, fleuve, lagune)"]
COULEURS = [[214, 178, 120], [0, 90, 200]]


def segmenteur(image):
    # Même normalisation min-max par canal qu'à l'entraînement
    x = image.astype("float32")
    mini, maxi = x.min((0, 1)), x.max((0, 1))
    return segmenter(charger_modele("mer.onnx"), (x - mini) / np.maximum(maxi - mini, 1), 256, 128, lot=4)


comparer(["Image la plus ancienne", "Image la plus récente"], segmenteur, NOMS, COULEURS, "mer")
