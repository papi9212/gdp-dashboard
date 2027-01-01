"""Maisons nouvelles et maisons enlevées (redevenues terrain) entre deux images du même endroit.

Le modèle « Maisons » est appliqué aux deux dates. Un bâtiment de la deuxième image est gardé si le modèle ne voyait rien à la première,
si l'endroit a vraiment changé d'aspect, et si l'image montre plus de contours qu'avant. Règles choisies sur deux quartiers, vérifiées sur deux autres."""
import cv2
import numpy as np
import streamlit as st
from scipy import ndimage

from outils import charger_modele, segmenter

MINI = 50  # m², plus petit changement signalé


@st.cache_data(max_entries=4, show_spinner=False)
def _proba(image):
    x = image.astype("float32")
    a, b = x.min((0, 1)), x.max((0, 1))
    return segmenter(charger_modele("bati.onnx"), (x - a) / np.maximum(b - a, 1), 256, 128, lot=1, classe=0)


def _gris(im):
    return cv2.GaussianBlur(cv2.cvtColor(im, cv2.COLOR_RGB2GRAY).astype("float32"), (0, 0), 1.5)


def _contours(im):
    a, b = np.percentile(im.reshape(-1, 3), [1, 99], axis=0)
    g = _gris((np.clip((im - a) / np.maximum(b - a, 1), 0, 1) * 255).astype("uint8"))
    return np.hypot(cv2.Sobel(g, 5, 1, 0), cv2.Sobel(g, 5, 0, 1))


def _ressemblance(i1, i2, r=9):
    """Ressemblance locale entre les deux dates, de -1 à 1, sans tenir compte de la lumière ni d'un décalage de quelques pixels."""
    a, b = _gris(i1), _gris(i2)
    m = lambda x: cv2.blur(x, (2 * r + 1, 2 * r + 1))
    ma = m(a)
    sa = np.sqrt(np.maximum(m(a * a) - ma * ma, 4))
    mieux = np.full(a.shape, -1, "float32")
    for dy in (-5, -2, 0, 2, 5):
        for dx in (-5, -2, 0, 2, 5):
            c = np.roll(b, (dy, dx), (0, 1))
            mc = m(c)
            mieux = np.maximum(mieux, (m(a * c) - ma * mc) / (sa * np.sqrt(np.maximum(m(c * c) - mc * mc, 4))))
    return mieux


def _objets(pa, pb, ca, cb, res, m2, mini, seuil, rapport):
    """Bâtiments vus dans b et pas dans a."""
    num, _ = ndimage.label(ndimage.binary_opening(pb > .55, iterations=2))
    deja, sortie = ndimage.binary_dilation(pa > .3, iterations=3), []
    h, w = pa.shape
    for i, s in enumerate(ndimage.find_objects(num), 1):
        if s is None:
            continue
        o = num[s] == i
        if o.sum() * m2 < mini or deja[s][o].mean() >= .25 or res[s][o].mean() >= seuil:
            continue
        y0, x0 = max(0, s[0].start - 6), max(0, s[1].start - 6)
        y1, x1 = min(h, s[0].stop + 6), min(w, s[1].stop + 6)
        autour = ndimage.binary_dilation(num[y0:y1, x0:x1] == i, iterations=5)
        if cb[y0:y1, x0:x1][autour].mean() <= rapport * ca[y0:y1, x0:x1][autour].mean():
            continue
        y, x = ndimage.center_of_mass(o)
        c, _ = cv2.findContours(o.astype("uint8"), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        sortie.append({"x": x + s[1].start, "y": y + s[0].start, "m2": float(o.sum() * m2), "contour": [k + [[s[1].start, s[0].start]] for k in c]})
    return sortie


def _redevenu_terrain(o, i2, p2, c1, c2, sol):
    """Maison avant, sol nu ou herbe maintenant : plus de toit, plus de murs, une surface unie. Un toit repeint ou des murs restés debout sont écartés."""
    m = np.zeros(p2.shape, "uint8")
    cv2.drawContours(m, o["contour"], -1, 1, -1)
    m = m > 0
    avant, apres = np.median(c1[m]) / sol, np.median(c2[m]) / sol
    return apres < 1.8 and avant > max(2.3, 2.3 * apres) and np.subtract(*np.percentile(i2[m].mean(1), [75, 25])) < 28 and p2[m].mean() < .2


@st.cache_data(max_entries=4, show_spinner=False)
def comparer(i1, i2, metre_pixel, regles=2):
    """Liste des changements, du plus grand au plus petit. metre_pixel : taille d'un pixel au sol.
    regles : à augmenter quand les règles ci-dessus changent, pour ne pas garder un ancien résultat en mémoire."""
    k = metre_pixel / .58  # l'outil a été réglé sur des images à 58 cm par pixel
    if not .85 < k < 1.2:
        h, w = i1.shape[:2]
        t = (max(64, round(w * k)), max(64, round(h * k)))
        i1, i2 = (cv2.resize(i, t, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC) for i in (i1, i2))
        metre_pixel = .58
    else:
        k = 1
    p1, p2, c1, c2, res = _proba(i1), _proba(i2), _contours(i1), _contours(i2), _ressemblance(i1, i2)
    m2 = metre_pixel ** 2
    neuf = _objets(p1, p2, c1, c2, res, m2, MINI, .6, 1.2)
    vide = ndimage.gaussian_filter(p2.astype("float32"), 8) < .03
    sol = max(float(np.median(c2[vide]) if vide.sum() > 5000 else np.percentile(c2, 25)), 1e-3)
    parti = [o for o in _objets(p2, p1, c2, c1, res, m2, 60, .6, 1.1) if _redevenu_terrain(o, i2, p2, c1, c2, sol)]
    r = sorted([o | {"type": "Nouvelle"} for o in neuf], key=lambda o: -o["m2"]) + sorted([o | {"type": "Enlevée"} for o in parti], key=lambda o: -o["m2"])
    for o in r:
        o.update(x=o["x"] / k, y=o["y"] / k, contour=[np.round(c / k).astype("int32") for c in o["contour"]])
    return r, float((p1 > .5).mean()), float((p2 > .5).mean())
