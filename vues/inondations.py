import numpy as np
import streamlit as st

import eau_dates
import orthophoto_calcul
from PIL import Image, ImageDraw
from scipy import ndimage

from commun import (FORMATS, analyser, apercu, avant_apres, coins_du_fichier, deux_images, geotiff, legende, lire_image, png, pourcent, rapport,
                    saisir_coins, surface_pixel, titre)
from mesures import MARGE_INONDATION
from outils import fichier_csv, position

BLEU, ROUGE, CIEL = (20, 90, 220), (214, 30, 40), (120, 200, 230)
LIMITES = ("Outil non fiable à Dakar pour l'instant. Le modèle confond parfois l'eau avec du sable lisse, un toit clair ou une ombre. Il ne mesure ni la profondeur, ni le danger, et ne prévoit pas la crue. "
           "Une personne doit vérifier chaque zone avant toute décision.")
S = st.session_state

titre("Inondations", "Ajoutez une photo aérienne prise pendant l'inondation. L'outil colorie l'eau et, vue d'en haut, les maisons touchées. Il montre aussi où l'eau est venue ou partie avec le temps.",
      "- Modèle U-Net (ResNet34) : le modèle « Avancée de la mer » de la thèse, réentraîné sur des photos d'inondations et sur une partie de Yeumbeul. Une version pour les vues d'en haut, une pour les photos inclinées.\n"
      "- Sur 66 photos jamais vues (plusieurs pays) : IoU de 0,72 (marge à 95 % : 0,67 à 0,76). Une photo sur cinq est mal analysée. La version pour les vues d'en haut obtient 0,70 sur 59 photos de la même source. Le modèle « mer » d'origine n'obtenait que 0,12.\n"
      "- À Yeumbeul, sur la partie gardée pour le test, en vue d'en haut : 55 % de l'eau annoncée est vraie, et 61 % de l'eau libre est trouvée. Une seule image, et l'eau sous les plantes est manquée.\n"
      "- À Médina Gounass (Dakar), sur une orthophoto jamais vue : environ 6 % de la terre est encore prise pour de l'eau (11 % avant le réentraînement du 29 décembre), surtout une route sèche, et un étang sur deux est presque entièrement manqué.\n"
      "- **Vues très rapprochées** (quelques toits seulement) : résultats faux. Utilisez une image qui montre au moins un pâté de maisons.\n"
      "- Les maisons viennent du modèle « Maisons » de la thèse, qui se trompe aussi.\n"
      f"- {LIMITES}")
mode = st.segmented_control("Que voulez-vous faire ?", ["Voir l'eau sur une image", "Changements dans le temps"], default="Voir l'eau sur une image", key="ino_mode", label_visibility="collapsed",
                            width="stretch") or "Voir l'eau sur une image"
if mode == "Changements dans le temps":
    eau_dates.page()
    st.stop()
a, b = st.columns(2)
f1 = a.file_uploader("Image pendant l'inondation", FORMATS, key="ino_f1")
f1 = f1 or orthophoto_calcul.recue("inondations")
f0 = b.file_uploader("Même zone avant l'inondation (facultatif)", FORMATS, key="ino_f0", help="Permet de ne pas compter l'eau déjà là : mer, fleuve, bassin.")
if not f1:
    apercu("inondation")
    st.stop()
if f0:
    i0, i1 = deux_images(f0, f1)
else:
    i0, i1 = None, lire_image(f1)
    st.info("Ajoutez aussi une image d'avant si vous en avez une : le sable lisse, souvent pris pour de l'eau boueuse, sera en grande partie écarté.", icon=":material/lightbulb:")
vue = st.segmented_control("Prise de vue", ["Vue d'en haut", "Photo inclinée"], default="Vue d'en haut", key="ino_vue",
                           help="Sur une photo inclinée, les surfaces et les maisons ne sont pas comptées : la perspective fausserait le résultat.") or "Vue d'en haut"
dessus = vue == "Vue d'en haut"
h, w = i1.shape[:2]


def nettoyer(m):
    num, n = ndimage.label(m)
    t = np.bincount(num.ravel(), minlength=n + 1)
    t[0] = 0
    return (t >= m.size * 0.0005)[num]


def voir_eau(image):
    """Le modèle a appris à cette échelle : au-delà de 1000 pixels, l'image est réduite."""
    k = min(1, 1000 / max(h, w))
    c = analyser("inondation_haut.onnx" if dessus else "inondation.onnx", np.array(Image.fromarray(image).resize((round(w * k), round(h * k)), Image.BILINEAR)) if k < 1 else image)
    return np.array(Image.fromarray(c).resize((w, h), 0)) == 1


def bord_noir(image):
    """Grandes zones noires autour d'une orthophoto : hors de l'image, donc jamais de l'eau."""
    num, n = ndimage.label(ndimage.binary_opening(image.max(-1) <= 5, iterations=2))
    t = np.bincount(num.ravel(), minlength=n + 1)
    t[0] = 0
    return ndimage.binary_dilation((t > num.size * 0.005)[num], iterations=5)


eau = nettoyer(voir_eau(i1) & ~bord_noir(i1))
avant = voir_eau(i0) if i0 is not None else np.zeros_like(eau)
crue = nettoyer(eau & ~avant)
touche = bati = np.zeros_like(eau)
if dessus:
    bati = (analyser("bati.onnx", i1 if i0 is None else i0) == 0) & ~crue
    d = max(3, round(max(h, w) * 0.01))
    # Bâti situé à moins de 1 % de la largeur de l'image du bord de l'eau
    touche = bati & (ndimage.distance_transform_edt(~crue) <= d) if crue.any() else touche
haut = st.container()
coins = None
if dessus:
    with st.expander("Ajouter les coordonnées pour obtenir des hectares", icon=":material/pin_drop:"):
        coins = saisir_coins("ino") or coins_du_fichier(f1)
ha = surface_pixel(coins, w, h) / 10_000 if coins else None
hectares = lambda n: f"{n * ha:,.1f} ha".replace(",", " ").replace(".", ",") if ha else None

carte = i1.astype("float32")
for m, c in ((eau & ~crue, CIEL), (crue, BLEU), (touche, ROUGE)):
    carte[m] = carte[m] * 0.45 + np.array(c) * 0.55
carte = Image.fromarray(carte.astype("uint8"))
num, n = ndimage.label(crue)
taille = np.bincount(num.ravel(), minlength=n + 1)[1:]
lignes, t, dessin = [], max(8, w // 55), ImageDraw.Draw(carte)
for k, i in enumerate(np.argsort(-taille)[:20], 1):
    dist = ndimage.distance_transform_edt(np.pad(num == i + 1, 1))[1:-1, 1:-1]  # point le plus au milieu de l'eau
    y, x = np.unravel_index(dist.argmax(), dist.shape)
    dessin.ellipse([x - t, y - t, x + t, y + t], fill="white", outline=(23, 48, 45), width=max(1, t // 8))
    dessin.text((x, y), str(k), fill=(23, 48, 45), anchor="mm", font_size=t * 1.2)
    p = position(coins, x, y, w, h) if coins else None
    lignes.append({"N°": k, "Part de l'image": pourcent(taille[i] / crue.size)}
                  | ({"Surface (ha)": round(taille[i] * ha, 2), "Latitude": round(p[0], 6), "Longitude": round(p[1], 6)} if coins else {}))
carte = np.array(carte)
part = float(touche.sum() / bati.sum()) if bati.any() else 0.0
with haut:
    c = st.columns(3 if dessus else 2)
    c[0].metric("Zone inondée", pourcent(float(crue.mean())), hectares(crue.sum()), delta_color="off", delta_arrow="off", border=True,
                help="Part de l'image entière." + ("" if f0 else " Sans image « avant », l'eau habituelle est comptée aussi."))
    c[1].metric("Zones d'eau séparées", int(n), border=True)
    if dessus:
        c[2].metric("Bâti au bord de l'eau", pourcent(part), border=True, help="Part du bâti visible située tout près de l'eau. Ordre de grandeur seulement.")
    st.caption(f"Marge d'erreur de la zone inondée : environ {MARGE_INONDATION} points en plus ou en moins, dans 9 cas sur 10 (66 photos de test, plusieurs pays). L'erreur peut être plus grande à Dakar. C'est un ordre de grandeur, pas une mesure.")
    avant_apres(i1, carte, "Image", "Eau repérée", "ino_g")
    legende(["Inondé"] + (["Eau déjà là avant"] if f0 else []) + (["Bâti au bord de l'eau"] if dessus else []),
            [BLEU] + ([CIEL] if f0 else []) + ([ROUGE] if dessus else []))
    if lignes:
        st.dataframe(lignes, hide_index=True)
    else:
        st.info("Aucune eau repérée. Cela ne prouve pas que la zone est sèche.")
    a, b, c = st.columns(3)
    with a:
        rapport("rapport_inondation.pdf", "Zones inondées", ([(i0, "Avant")] if f0 else []) + [(i1, "Pendant"), (carte, "Bleu = inondé" + (", rouge = bâti proche" if dessus else ""))],
                [("Zone inondée", pourcent(float(crue.mean())) + (f" ({hectares(crue.sum())})" if ha else "")), ("Marge d'erreur", f"environ {MARGE_INONDATION} points, peut-être plus à Dakar"), ("Zones d'eau séparées", int(n))]
                + ([("Bâti au bord de l'eau", pourcent(part))] if dessus else [])
                + [(f"Zone {x['N°']}", x["Part de l'image"] + (f", {x['Latitude']:.5f}, {x['Longitude']:.5f}" if coins else "")) for x in lignes[:9]], LIMITES, "ino_pdf")
    b.download_button("Carte (PNG)", png(carte), "inondation.png", "image/png", on_click="ignore", width="stretch")
    if lignes:
        c.download_button("Liste des zones (CSV)", fichier_csv(lignes), "zones_inondees.csv", "text/csv", on_click="ignore", width="stretch")
    if coins:
        b.download_button("Carte pour SIG (GeoTIFF)", geotiff(carte, coins), "inondation.tif", "image/tiff", on_click="ignore", width="stretch")
    if not st.session_state.get("agent"):
        st.page_link(S.pages["signaler"], label="Envoyer un signalement aux agents", icon=":material/add_location_alt:")
