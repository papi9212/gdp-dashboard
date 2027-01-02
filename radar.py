"""Crues vues par radar (Sentinel-1) : le radar traverse les nuages, avec un passage tous les 12 jours environ. Images gratuites du Planetary Computer.

Règle : l'eau lisse renvoie très peu de signal. Un endroit est « nouvellement en eau » s'il est sombre et bien plus sombre qu'en saison sèche.
Seuils réglés sur Bakel, Matam et Saint-Louis, par comparaison avec des images Sentinel-2 prises à deux jours près (voir mesures.py)."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone

import cv2
import numpy as np
import rasterio
import requests
import streamlit as st
from rasterio.transform import from_origin
from rasterio.vrt import WarpedVRT
from rasterio.warp import Resampling, transform

API = "https://planetarycomputer.microsoft.com/api/"
ENV = {"GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR", "GDAL_HTTP_TIMEOUT": "25", "GDAL_HTTP_CONNECTTIMEOUT": "10", "GDAL_HTTP_MAX_RETRY": "3"}
SOURCE = "Copernicus Sentinel-1, via Microsoft Planetary Computer"
VV, VH, BAISSE = -15, -19.5, 3  # décibels
MINI = 8  # pixels de 100 m²


@st.cache_data(ttl=1800, show_spinner=False)
def _jeton():
    r = requests.get(API + "sas/v1/token/sentinel-1-rtc", timeout=20)
    r.raise_for_status()
    return r.json()["token"]


def _passages(lat, lon, debut, fin):
    r = requests.get(API + "stac/v1/search", timeout=25, params={"collections": "sentinel-1-rtc", "bbox": f"{lon - .001},{lat - .001},{lon + .001},{lat + .001}",
                                                                 "datetime": f"{debut}T00:00:00Z/{fin}T23:59:59Z", "limit": 80})
    r.raise_for_status()
    return [(date.fromisoformat(f["properties"]["datetime"][:10]), f"{f['properties']['sat:orbit_state'][0]}{f['properties']['sat:relative_orbit']}", f["assets"]["vv"]["href"], f["assets"]["vh"]["href"])
            for f in r.json()["features"] if {"vv", "vh"} <= set(f["assets"])]


def _lire(url, jeton, lat, lon, metres):
    crs = "EPSG:32628" if lon < -12 else "EPSG:32629"
    n = round(metres / 10)
    (x,), (y,) = transform("EPSG:4326", crs, [lon], [lat])
    with rasterio.Env(**ENV), rasterio.open(f"{url}?{jeton}") as s, WarpedVRT(s, crs=crs, transform=from_origin(x - metres / 2, y + metres / 2, 10, 10), width=n, height=n, resampling=Resampling.bilinear) as d:
        a = d.read(1)
    a = cv2.medianBlur(cv2.boxFilter(np.nan_to_num(np.maximum(a, 0)).astype("float32"), -1, (3, 3)), 3)  # le radar est granuleux : on lisse un peu
    return 10 * np.log10(np.maximum(a, 1e-4)), float((a <= 0).mean())


def _propre(m):
    m = cv2.morphologyEx(m.astype("uint8"), cv2.MORPH_OPEN, np.ones((2, 2), "uint8"))
    n, num, s, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    return np.isin(num, [i for i in range(1, n) if s[i, cv2.CC_STAT_AREA] >= MINI])


def annees(jour=None):
    """Saisons des pluies à regarder : la plus récente d'abord."""
    j = jour or datetime.now(timezone.utc).date()
    return list(range(j.year if j >= date(j.year, 7, 15) else j.year - 1, 2016, -1))


def analyser(serie, secs):
    """serie, secs : [(date, vv, vh)] en décibels. Renvoie les masques « nouvelle eau » par date et l'eau habituelle."""
    ref = np.median(np.stack([np.stack(x[1:]) for x in secs]), 0)
    sombre = lambda a, b: (a < VV) & (b < VH)
    return {"dates": [x[0] for x in serie], "crue": [_propre(sombre(a, b) & (ref[0] - a > BAISSE)) for _, a, b in serie], "toujours": _propre(sombre(*ref))}


@st.cache_data(ttl=6 * 3600, max_entries=10, show_spinner=False)
def saison(lat, lon, metres, annee):
    """Crue d'une année, ou None s'il manque des images. Une seule orbite : le même angle de vue toute l'année."""
    sec, pluie = _passages(lat, lon, f"{annee}-02-10", f"{annee}-05-25"), _passages(lat, lon, f"{annee}-06-15", f"{annee}-12-15")
    communes = Counter(p[1] for p in pluie if p[1] in {q[1] for q in sec})
    if not communes:
        return None
    orbite = communes.most_common(1)[0][0]
    unique = lambda l: sorted({p[0]: p for p in l if p[1] == orbite}.values())
    sec, pluie = unique(sec)[-6:], unique(pluie)
    if len(sec) < 3 or len(pluie) < 3:
        return None
    j = _jeton()

    def un(p):
        try:
            (a, na), (b, nb) = _lire(p[2], j, lat, lon, metres), _lire(p[3], j, lat, lon, metres)
        except rasterio.errors.RasterioError:
            return None
        return (p[0], a, b) if max(na, nb) < .02 else None  # bord d'image : passage écarté
    with ThreadPoolExecutor(8) as e:
        tout = [x for x in e.map(un, sec + pluie) if x]
    sec, pluie = [x for x in tout if x[0].month < 6], [x for x in tout if x[0].month >= 6]
    return analyser(pluie, sec) if len(sec) >= 3 and len(pluie) >= 3 else None


def resume(r):
    """Arrivée, maximum et retrait de l'eau. Une crue : au moins 1 ha, et le quart du maximum."""
    ha = [float(m.sum() * .01) for m in r["crue"]]
    k = int(np.argmax(ha))
    if ha[k] < 1:
        return {"ha": ha, "max": None}
    fort = [i for i, h in enumerate(ha) if h >= max(1, ha[k] / 4)]
    d = r["dates"]
    a = b = k
    while a - 1 in fort:
        a -= 1
    while b + 1 in fort:
        b += 1
    return {"ha": ha, "max": k, "arrivee": (d[a - 1] if a else None, d[a]), "retrait": (d[b], d[b + 1] if b + 1 < len(d) else None), "autres": len(fort) > b - a + 1}


def duree(r):
    """Jours passés sous l'eau à chaque endroit, d'après l'écart entre les passages."""
    d = r["dates"]
    pas = [((d[min(i + 1, len(d) - 1)] - d[max(i - 1, 0)]).days / (2 if 0 < i < len(d) - 1 else 1)) for i in range(len(d))]
    return sum(m * p for m, p in zip(r["crue"], pas))
