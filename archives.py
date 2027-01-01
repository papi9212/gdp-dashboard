"""Anciennes images satellite d'un quartier : archives « World Imagery Wayback » d'Esri, depuis 2014. Peu de requêtes : une version par année."""
import hashlib
import io
import math
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import cv2
import numpy as np
import requests
import streamlit as st
from PIL import Image

CONFIG = "https://s3-us-west-2.amazonaws.com/config.maptiles.arcgis.com/waybackconfig.json"
ENTETE = {"User-Agent": "these-drones-senegal/1.0 (https://github.com/papi9212/gdp-dashboard)"}
FIN, LARGE, SOURCE = 18, 17, "Esri World Imagery Wayback, Vantor"


@st.cache_data(ttl=86400, show_spinner=False)
def _versions():
    """Toutes les versions publiées : (date de publication, adresse des images, adresse des dates), de la plus ancienne à la plus récente."""
    r = requests.get(CONFIG, headers=ENTETE, timeout=20)
    r.raise_for_status()
    return sorted((v["itemTitle"].split("Wayback ")[-1].strip(" )"), v["itemURL"], v["metadataLayerUrl"]) for v in r.json().values())


def _tuile(adresse, x, y, z):
    u = adresse.replace("{level}", str(z)).replace("{row}", str(y)).replace("{col}", str(x))
    for _ in range(2):
        try:
            r = requests.get(u, headers=ENTETE, timeout=15)
            return r.content if r.ok and len(r.content) > 1500 else None
        except requests.RequestException:
            pass


def _case(lat, lon, z):
    n = 2 ** z
    return (lon + 180) / 360 * n, (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n


@st.cache_data(ttl=86400, max_entries=200, show_spinner=False)
def niveau(lat, lon):
    """18 (58 cm par pixel) autour de Dakar ; ailleurs, les photos s'arrêtent souvent à 17 (1,15 m par pixel)."""
    x, y = (int(c) for c in _case(lat, lon, FIN))
    return FIN if _tuile(_versions()[-1][1], x, y, FIN) else LARGE


def _prise(adresse, lat, lon, z):
    """Jour de la prise de vue, ou None si l'archive ne le donne pas."""
    try:
        r = requests.get(f"{adresse}/{23 - z}/query", headers=ENTETE, timeout=12, params={
            "geometry": f"{lon},{lat}", "geometryType": "esriGeometryPoint", "inSR": 4326, "outFields": "SRC_DATE2", "returnGeometry": "false", "f": "json"})
        return datetime.fromtimestamp(r.json()["features"][0]["attributes"]["SRC_DATE2"] / 1000, timezone.utc).date()
    except (requests.RequestException, ValueError, KeyError, IndexError, TypeError):
        return None


@st.cache_data(ttl=86400, max_entries=40, show_spinner=False)
def dates(lat, lon):
    """Images vraiment différentes à cet endroit : [(nom, adresse)], de la plus ancienne à la plus récente."""
    an = {}
    for v in _versions():
        an[v[0][:4]] = v  # dernière version de chaque année
    z = niveau(lat, lon)
    x, y = (int(c) for c in _case(lat, lon, z))
    with ThreadPoolExecutor(4) as p:
        t = list(p.map(lambda v: _tuile(v[1], x, y, z), an.values()))
    vues, garde = set(), []
    for v, o in zip(an.values(), t):
        h = hashlib.md5(o).digest() if o else None
        if h and h not in vues:
            vues.add(h)
            garde.append(v)
    with ThreadPoolExecutor(4) as p:
        jours = list(p.map(lambda v: _prise(v[2], lat, lon, z), garde))
    r, noms = [], set()
    for v, j in zip(garde, jours):
        nom = f"{j:%m/%Y}" if j else f"avant {v[0][5:7]}/{v[0][:4]}"
        if nom not in noms:
            noms.add(nom)
            r.append((nom, v[1], f"{j:%Y%m%d}" if j else v[0].replace("-", "")))
    return [(a, b) for a, b, _ in sorted(r, key=lambda q: q[2])]


@st.cache_data(ttl=86400, max_entries=8, show_spinner=False)
def image(adresse, lat, lon, metres):
    """(image à 58 cm par pixel, quatre coins) d'un carré centré sur le point, ou (None, None) si une partie manque. Une photo moins fine est agrandie."""
    z = niveau(lat, lon)
    n = 2 ** z
    mpx = 156543.034 * math.cos(math.radians(lat)) / n
    x, y = _case(lat, lon, z)
    d = metres / mpx / 512
    x0, x1, y0, y1 = math.floor(x - d), math.floor(x + d), math.floor(y - d), math.floor(y + d)
    cases = [(a, b) for b in range(y0, y1 + 1) for a in range(x0, x1 + 1)]
    with ThreadPoolExecutor(4) as p:
        t = list(p.map(lambda c: _tuile(adresse, *c, z), cases))
    if not all(t):
        return None, None
    im = Image.new("RGB", ((x1 - x0 + 1) * 256, (y1 - y0 + 1) * 256))
    for (a, b), o in zip(cases, t):
        im.paste(Image.open(io.BytesIO(o)).convert("RGB"), ((a - x0) * 256, (b - y0) * 256))
    g, h, c = round((x - d - x0) * 256), round((y - d - y0) * 256), round(2 * d * 256)
    im = im.crop((g, h, g + c, h + c))
    if z < FIN:
        im = im.resize((2 * c, 2 * c), Image.BICUBIC)
    im = np.array(im)
    if z < FIN:  # contours plus nets : le modèle « Maisons » retrouve alors la bonne surface de toits (IoU avec la photo fine : 0,65 au lieu de 0,52)
        im = np.clip(2 * im.astype("float32") - cv2.GaussianBlur(im.astype("float32"), (0, 0), 2), 0, 255).astype("uint8")
    if (im.max(2) < 8).mean() > .03:  # morceau noir : zone non photographiée
        return None, None
    lo = lambda a: a / n * 360 - 180
    la = lambda b: math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * b / n))))
    return im, [(la(y - d), lo(x - d)), (la(y - d), lo(x + d)), (la(y + d), lo(x - d)), (la(y + d), lo(x + d))]
