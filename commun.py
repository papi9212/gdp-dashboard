"""Éléments partagés par les pages : exemples, analyse, curseur avant/après, rapport PDF."""
import base64
import ctypes
import io
from datetime import date
from pathlib import Path

import cv2
import numpy as np
import streamlit as st
from fpdf import FPDF
from PIL import Image

from outils import (charger_modele, coins_du_fichier, colorer, geotiff, legende, lire_image, png, saisir_coins, segmenter,
                    surface_pixel)

EXEMPLES = Path(__file__).parent / "exemples"
FORMATS = ["tif", "tiff", "png", "jpg", "jpeg"]
SOURCE = "Images d'exemple : Google Earth."


class Exemple(io.BytesIO):
    """Image fournie avec l'application, utilisable comme un fichier importé."""

    def __init__(self, nom):
        super().__init__((EXEMPLES / nom).read_bytes())
        self.name = self.file_id = nom


def titre(texte, resume, details=None):
    st.title(texte)
    st.markdown(resume)
    if details:
        with st.expander("Fiabilité et limites du modèle", icon=":material/info:"):
            st.markdown(details)


APERCUS = {"bati1": ("vignette_maisons.jpg", "Le bâti repéré apparaît en rouge."), "mer": ("vignette_mer.jpg", "L'eau apparaît en bleu, à chaque date."),
           "sol": ("vignette_sol.jpg", "Chaque couleur est une classe : bâtiment, route, arbre, herbe, sol nu ou eau."),
           "bois": ("vignette_bois.jpg", "La végétation disparue apparaît en rouge."), "suivi": ("vignette_suivi.jpg", "Chaque couleur indique quand la zone a changé."),
           "inondation": ("vignette_inondation.jpg", "Dessin : l'eau en bleu, les maisons touchées en rouge."), "orpaillage": ("vignette_orpaillage.jpg", "Dessin : chaque indice possible est encadré.")}


def apercu(cle, bouton=None, cle_bouton=None, action=None):
    """Avant la première image : ce que l'outil va montrer, et un exemple en un clic s'il y en a un."""
    clic, (nom, texte) = False, APERCUS.get(cle, (None, ""))
    if not nom:
        return st.button(bouton, key=cle_bouton, type="primary", icon=":material/play_arrow:", on_click=action)
    with st.container(border=True, key="bloc_apercu"):
        a, b = st.columns([3, 2], gap="medium", vertical_alignment="center")
        a.image(str(EXEMPLES / nom), width="stretch")
        with b:
            st.markdown("### Ce que vous obtiendrez")
            st.write(texte)
            if bouton:
                clic = st.button(bouton, key=cle_bouton, type="primary", icon=":material/play_arrow:", on_click=action)
            else:
                st.write("Ajoutez votre image ci-dessus pour commencer.")
    return clic


def choisir(cle, etiquettes, exemples, bouton):
    """Import d'une ou plusieurs images, ou exemple en un clic. Renvoie None s'il en manque une."""
    e = cle + "_exemple"
    fichiers = [c.file_uploader(t, FORMATS, key=f"{cle}_f{i}")
                for i, (c, t) in enumerate(zip(st.columns(len(etiquettes)), etiquettes))]
    if any(fichiers):
        st.session_state[e] = False
    elif st.session_state.get(e):
        a, b = st.columns([4, 1], vertical_alignment="center")
        a.caption(f"Exemple affiché : {bouton[1]}. {SOURCE}")
        if b.button("Retirer l'exemple", key=e + "_x", width="stretch"):
            st.session_state[e] = False
            st.rerun()
        return [Exemple(n) for n in exemples]
    elif not exemples:
        st.info("Ajoutez deux images de la même zone, prises à deux dates.")
        return None
    else:
        if apercu(cle, bouton[0], e + "_b"):
            st.session_state[e] = True
            st.rerun()
        return None
    if not all(fichiers):
        st.info("Ajoutez la deuxième image de la même zone.")
        return None
    return fichiers


def _liberer():
    """Rend au système la mémoire libérée (Linux seulement)."""
    try:
        ctypes.CDLL("libc.so.6").mallopt(-3, 131072)  # gros blocs rendus dès leur libération
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except (OSError, AttributeError):
        pass


_liberer()


@st.cache_data(max_entries=4, show_spinner=False)
def analyser(modele, image, drone=False):
    """Classe de chaque pixel. En mode drone, l'image est agrandie 1,5 fois avant l'analyse des maisons."""
    if modele == "sol.onnx":
        return segmenter(charger_modele(modele), image, 128, 96, lot=16)
    h, w = image.shape[:2]
    k = min(1.5, 2400 / max(h, w)) if drone else 1
    x = image if k <= 1 else np.array(Image.fromarray(image).resize((round(w * k), round(h * k)), Image.BICUBIC))
    x = x.astype("float32")
    mini, maxi = x.min((0, 1)), x.max((0, 1))
    del image
    c = segmenter(charger_modele(modele), (x - mini) / np.maximum(maxi - mini, 1), 256, 128, lot=1)
    _liberer()
    return cv2.resize(c.astype("uint8"), (w, h), interpolation=cv2.INTER_NEAREST) if k > 1 else c.astype("uint8")


def superposer(image, classes, couleurs, visibles=None, force=0.55):
    """Couleurs des classes posées sur l'image ; les classes non visibles gardent l'image d'origine."""
    y = image.copy()
    m = np.isin(classes, visibles) if visibles is not None else np.ones(classes.shape, bool)
    y[m] = (image[m] * (1 - force) + colorer(classes, couleurs)[m] * force).astype("uint8")
    return y


def deux_images(f1, f2):
    """Lit deux dates et vérifie qu'elles ont le même cadrage."""
    i1, i2 = lire_image(f1), lire_image(f2)
    if i1.shape != i2.shape:
        r1, r2 = i1.shape[1] / i1.shape[0], i2.shape[1] / i2.shape[0]
        if abs(r1 - r2) / r1 > 0.03:
            st.error("Les deux images n'ont pas le même cadrage : la comparaison serait fausse. Recadrez-les sur la même zone.")
            st.stop()
        i2 = np.array(Image.fromarray(i2).resize((i1.shape[1], i1.shape[0])))
    return i1, i2


def jpeg(image, cote=1600):
    """Nouvelle image sans données cachées (ni GPS, ni appareil, ni date)."""
    im = Image.fromarray(image)
    im.thumbnail((cote, cote))
    t = io.BytesIO()
    im.save(t, "JPEG", quality=85)
    return t.getvalue()


def _jpg(image):
    im = Image.fromarray(image)
    im.thumbnail((1400, 1400))
    t = io.BytesIO()
    im.save(t, "JPEG", quality=85)
    return "data:image/jpeg;base64," + base64.b64encode(t.getvalue()).decode()


_glisser = st.components.v2.component(
    "glisser",
    html="""<figure class="g"><img class="b" alt=""><div class="d"><img class="a" alt=""></div><i></i>
<span class="ta"></span><span class="tb"></span>
<input type="range" min="0" max="100" value="50" aria-label="Glisser pour comparer les deux images"></figure>""",
    css="""
.g{position:relative;margin:0;--x:50%;border-radius:8px;overflow:hidden;line-height:0;background:#17302D}
.g img{display:block;width:100%;height:auto;user-select:none}
.g .d{position:absolute;inset:0;clip-path:inset(0 calc(100% - var(--x)) 0 0)}
.g i{position:absolute;top:0;bottom:0;left:var(--x);width:3px;margin-left:-1.5px;background:#fff;pointer-events:none}
.g i::after{content:"\\2194";position:absolute;top:50%;left:50%;width:38px;height:38px;margin:-19px;border-radius:50%;
 background:#fff;color:#0E6B62;font:700 20px/38px sans-serif;text-align:center;box-shadow:0 1px 5px #0006}
.g span{position:absolute;bottom:10px;padding:5px 10px;border-radius:5px;background:#17302DD9;color:#fff;
 font:600 14px/1.3 sans-serif;pointer-events:none;max-width:45%}
.g .ta{left:10px}.g .tb{right:10px}
.g input{position:absolute;inset:0;width:100%;height:100%;margin:0;opacity:0;cursor:ew-resize;touch-action:pan-y}
.g:focus-within{outline:3px solid #0E6B62;outline-offset:2px}""",
    js="""export default function({parentElement:p,data:d}){
 const g=p.querySelector('.g'),r=p.querySelector('input');
 p.querySelector('.a').src=d.a;p.querySelector('.b').src=d.b;
 p.querySelector('.ta').textContent=d.ta;p.querySelector('.tb').textContent=d.tb;
 r.oninput=()=>g.style.setProperty('--x',r.value+'%');}""")


def avant_apres(gauche, droite, texte_gauche, texte_droite, cle):
    _glisser(data={"a": _jpg(gauche), "b": _jpg(droite), "ta": texte_gauche, "tb": texte_droite}, key=cle)


def nombre(x, unite=""):
    return f"{x:,.0f}".replace(",", " ") + unite


def pourcent(x):
    return f"{x * 100:.1f}".replace(".", ",") + " %"


def rapport(nom_fichier, titre_rapport, images, chiffres, limites, cle, textes=()):
    """Bouton de téléchargement d'un rapport PDF : une page, ou plus s'il y a des textes longs."""
    def t(x):
        for a, b in (("’", "'"), ("…", "..."), ("–", "-"), ("—", "-"), ("→", "->"), ("œ", "oe"), ("\u202f", " "), ("\xa0", " ")):
            x = str(x).replace(a, b)
        return x.encode("latin-1", "replace").decode("latin-1")

    p = FPDF(format="A4")
    p.set_auto_page_break(False)
    p.set_image_filter("DCTDecode")
    p.set_margins(15, 14)
    p.add_page()
    p.set_text_color(14, 107, 98)
    p.set_font("helvetica", "B", 17)
    p.multi_cell(180, 8, t(titre_rapport), new_x="LMARGIN", new_y="NEXT")
    p.set_text_color(80)
    p.set_font("helvetica", "", 9)
    p.multi_cell(180, 5, t(f"Établi le {date.today():%d/%m/%Y}. Prototype de recherche, thèse d'Ibrahima Diagne, ESP / UCAD, Dakar."),
                 new_x="LMARGIN", new_y="NEXT")
    y, larg = p.get_y() + 3, (180 - 4 * (len(images) - 1)) / len(images)
    bas = y
    for i, (im, legende_image) in enumerate(images):
        v = Image.fromarray(im) if isinstance(im, np.ndarray) else im.convert("RGB")
        v.thumbnail((1100, 1100))
        k = min(larg / v.width, 105 / v.height)
        x = 15 + i * (larg + 4)
        p.image(v, x, y, v.width * k, v.height * k)
        p.set_xy(x, y + v.height * k + 1)
        p.multi_cell(larg, 4, t(legende_image))
        bas = max(bas, p.get_y())
    p.set_xy(15, bas + 5)
    p.set_text_color(23, 48, 45)
    p.set_draw_color(207, 220, 218)
    for a, b in chiffres[:14]:
        p.set_font("helvetica", "", 10)
        p.cell(115, 7, t(a)[:70], border="B")
        p.set_font("helvetica", "B", 10)
        p.cell(65, 7, t(b)[:36], border="B", align="R", new_x="LMARGIN", new_y="NEXT")
    p.ln(4)
    p.set_auto_page_break(bool(textes), 14)
    for a, b in textes:
        p.set_font("helvetica", "B", 10)
        p.cell(180, 6, t(a), new_x="LMARGIN", new_y="NEXT")
        p.set_font("helvetica", "", 9)
        p.multi_cell(180, 4.6, t(b), new_x="LMARGIN", new_y="NEXT")
        p.ln(3)
    p.set_font("helvetica", "B", 10)
    p.cell(180, 6, t("À vérifier avant toute décision"), new_x="LMARGIN", new_y="NEXT")
    p.set_font("helvetica", "", 9)
    p.multi_cell(180, 4.6, t(limites))
    st.download_button("Rapport PDF", bytes(p.output()), nom_fichier, "application/pdf", key=cle, type="primary",
                       icon=":material/picture_as_pdf:", on_click="ignore", width="stretch")


def carte_changements(i2, s1, s2, couleurs, visibles=None):
    diff = s1 != s2
    carte = (i2 * 0.4).astype("uint8")
    carte[diff] = colorer(s2, couleurs)[diff]
    return carte
