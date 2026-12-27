import numpy as np
import streamlit as st
from PIL import Image, ImageDraw

from outils import (charger_modele, coins_du_fichier, colorer, comparer, geotiff, largeur_metres, legende, lire_image, png,
                    segmenter)

st.set_page_config(page_title="Bâti et impôt foncier", page_icon="🏠", layout="wide")
st.title("Maisons, terrains non bâtis et impôt foncier")
st.write("Repère les constructions sur une image, mesure la part bâtie d'un terrain, puis estime l'impôt foncier au Sénégal.")
st.caption("Modèle U-Net (ResNet34) entraîné sur quelques images annotées, surtout de Dakar : IoU moyen d'environ 0,75 en validation. "
           "Prototype de recherche : ce n'est ni un avis d'imposition ni un conseil fiscal. Seule la DGID fixe les valeurs et l'impôt dû.")

NOMS = ["Bâti", "Non bâti"]
COULEURS = [[214, 40, 40], [225, 214, 180]]

# Surtaxe, article 307 du CGI (loi 2012-31, version annotée de janvier 2023) :
# début de la 1re tranche, fin de la tranche à 1 %, fin de la tranche à 2 % ; 3 % au-delà
SURTAXE = {
    "Communes de la région de Dakar": (1_000_000, 10_000_000, 20_000_000),
    "Saint-Louis": (1_000_000, 4_000_000, 10_000_000),
    "Diourbel, Kaolack, Louga, Thiès, Ziguinchor": (1_000_000, 3_000_000, 5_000_000),
    "Fatick, Kolda, Tambacounda, Matam, Sédhiou, Kédougou, Kaffrine": (500_000, 2_000_000, 4_000_000),
    "Autre localité (vérifier si la surtaxe s'applique)": None,
}


def calcul_surtaxe(valeur, zone):
    t = SURTAXE[zone]
    if t is None:
        return 0.0
    a, b, c = t
    return (max(0, min(valeur, b) - a) + 2 * max(0, min(valeur, c) - b) + 3 * max(0, valeur - c)) / 100


def fcfa(x):
    return f"{x:,.0f}".replace(",", " ") + " FCFA"


@st.cache_data(max_entries=4, show_spinner=False)
def _segmenter(image):
    x = image.astype("float32")
    mini, maxi = x.min((0, 1)), x.max((0, 1))
    return segmenter(charger_modele("bati.onnx"), (x - mini) / np.maximum(maxi - mini, 1), 256, 128, lot=4)


onglet1, onglet2, onglet3 = st.tabs(["Repérer le bâti", "Comparer deux dates", "Estimer l'impôt"])

with onglet1:
    fichier = st.file_uploader("Image de drone ou de satellite", ["tif", "tiff", "png", "jpg", "jpeg"])
    if fichier:
        coins = coins_du_fichier(fichier)
        image = lire_image(fichier)
        h, w = image.shape[:2]
        classes = _segmenter(image)
        st.write("**Délimitez le terrain** (cadre jaune). Sans réglage, toute l'image est prise en compte.")
        a, b = st.columns(2)
        gx = a.slider("De gauche à droite (%)", 0, 100, (0, 100))
        gy = b.slider("De haut en bas (%)", 0, 100, (0, 100))
        x0, x1 = (round(v * w / 100) for v in gx)
        y0, y1 = (round(v * h / 100) for v in gy)
        if x1 - x0 < 5 or y1 - y0 < 5:
            st.warning("Le cadre est trop petit.")
        else:
            rendu = colorer(classes, COULEURS)
            melange = (image * 0.5 + rendu * 0.5).astype("uint8")
            vues = []
            for v in (image, melange):
                im = Image.fromarray(v)
                ImageDraw.Draw(im).rectangle([x0, y0, x1 - 1, y1 - 1], outline=(255, 220, 0), width=max(2, w // 250))
                vues.append(im)
            a, b = st.columns(2)
            a.image(vues[0], "Image d'origine")
            b.image(vues[1], "Bâti et non bâti")
            legende(NOMS, COULEURS)
            part = float((classes[y0:y1, x0:x1] == 0).mean())
            largeur = st.number_input("Largeur réelle de toute l'image, en mètres (facultatif)", 0.0, 50000.0,
                                      min(50000.0, round(largeur_metres(coins), 1)) if coins else 0.0,
                                      help="Sur Google Earth, utilisez la barre d'échelle ou l'outil règle.")
            c = st.columns(3)
            c[0].metric("Part bâtie du terrain", f"{part * 100:.0f} %")
            if largeur:
                s = (x1 - x0) * (y1 - y0) * (largeur / w) ** 2
                c[1].metric("Surface du terrain", f"{s:,.0f} m²".replace(",", " "))
                c[2].metric("Surface bâtie au sol", f"{s * part:,.0f} m²".replace(",", " "))
            st.caption("La mesure suit le cadre, pas les limites du cadastre. Vérifiez le résultat à l'œil.")
            a, b = st.columns(2)
            a.download_button("Télécharger la carte (PNG)", png(rendu), "bati.png", "image/png")
            if coins:
                b.download_button("Télécharger le GeoTIFF", geotiff(rendu, coins), "bati.tif", "image/tiff")

with onglet2:
    comparer(["Image la plus ancienne", "Image la plus récente"], _segmenter, NOMS, COULEURS, "bati", terrains=True)

with onglet3:
    st.write("Le modèle voit si un terrain est bâti, mais il ne connaît pas sa valeur : c'est à vous de la saisir.")
    statut = st.radio("Situation du terrain", ["Bâti", "Non bâti", "Insuffisamment bâti"], horizontal=True,
                      help="Insuffisamment bâti (art. 304) : la valeur des constructions est inférieure à celle du terrain.")
    zone = st.selectbox("Localité", list(SURTAXE))
    lignes = []
    if statut != "Non bâti":
        loc = st.number_input("Valeur locative annuelle (FCFA)", 0, None, 0, 100_000)
        principale = st.checkbox("Résidence principale occupée par son propriétaire")
        neuf = st.checkbox("Construction achevée depuis moins de 5 ans et déclarée dans les délais")
        base = 0 if neuf else max(0, loc - 1_500_000) if principale else loc
        lignes.append(("Contribution foncière des propriétés bâties", "5 % de la valeur locative", base, base * 0.05))
    if statut != "Bâti":
        ven = st.number_input("Valeur vénale du terrain (FCFA)", 0, None, 0, 500_000)
        exo = st.checkbox("Terrain exonéré (art. 298, 299 ou 306 : terrain agricole, sportif, interdit de construire…)")
        v = 0 if exo else ven
        if statut == "Non bâti":
            lignes.append(("Contribution foncière des propriétés non bâties", "5 % de la valeur vénale", v, v * 0.05))
        else:
            bat = st.number_input("Valeur vénale des constructions (FCFA)", 0, None, 0, 500_000)
            if bat >= ven > 0:
                st.info("Les constructions valent au moins autant que le terrain : il n'est pas « insuffisamment bâti », donc pas de surtaxe.")
                v = 0
        lignes.append(("Surtaxe", "1 %, 2 % puis 3 % par tranches", v, calcul_surtaxe(v, zone)))
    st.dataframe([{"Impôt": n, "Règle": r, "Base": fcfa(b), "Montant": fcfa(m)} for n, r, b, m in lignes], hide_index=True)
    st.metric("Estimation annuelle", fcfa(sum(l[3] for l in lignes)))
    with st.expander("Règles utilisées et limites"):
        st.markdown(
            "- Source : [Code général des impôts annoté, janvier 2023](https://kof-experts.sn/wp-content/uploads/2024/04/CGI-annote-Janvier-2023.pdf), articles 283 à 319.\n"
            "- La surtaxe est calculée par tranches ; la loi l'applique au **total** des terrains d'un même propriétaire dans une localité.\n"
            "- Les autres exonérations (retraités, lieux de culte, écoles…) ne sont pas calculées.\n"
            "- Au 27 décembre 2026, un projet de nouveau Code est en discussion à l'Assemblée nationale : ces taux peuvent changer.")
