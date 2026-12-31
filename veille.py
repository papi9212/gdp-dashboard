"""Surveillance par satellite : compare les dernières images Sentinel-2 claires avec la même saison un an plus tôt et signale ce qui a changé.
Un changement n'est gardé que s'il est visible sur les deux dernières images claires."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import cv2
import numpy as np
import rasterio
import requests
from rasterio.warp import transform
from rasterio.windows import Window

API = "https://earth-search.aws.element84.com/v1/search"
ENV = {"GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR", "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif", "GDAL_HTTP_TIMEOUT": "25", "GDAL_HTTP_MAX_RETRY": "3",
       "GDAL_HTTP_CONNECTTIMEOUT": "10", "AWS_NO_SIGN_REQUEST": "YES"}
BANDES = ("blue", "green", "red", "nir", "swir16", "swir22")
CACHE = (0, 1, 3, 8, 9, 10)  # sans donnée, défectueux, ombre, nuages, cirrus


def _lire(url, lat, lon, metres, n):
    """Carré centré sur le point, ramené à n × n pixels de 10 m."""
    with rasterio.Env(**ENV), rasterio.open(url) as d:
        (x,), (y,) = transform("EPSG:4326", d.crs, [lon], [lat])
        c, l = ~d.transform * (x, y)
        k = metres / d.res[0]
        w = Window(round(c - k / 2), round(l - k / 2), round(k), round(k))
        a = d.read(1, window=w, boundless=True, fill_value=0)
    return a if a.shape[0] == n else cv2.resize(a, (n, n), interpolation=cv2.INTER_NEAREST)


def images_claires(lat, lon, metres, debut, fin, nb, tuile=None):
    """Les nb images les plus récentes où la zone est dégagée (nuages sur moins de 10 % de la zone), une seule tuile satellite."""
    q = {"collections": "sentinel-2-l2a", "bbox": f"{lon - 1e-4},{lat - 1e-4},{lon + 1e-4},{lat + 1e-4}", "limit": 60, "sortby": "-properties.datetime",
         "datetime": f"{debut:%Y-%m-%dT00:00:00Z}/{fin:%Y-%m-%dT23:59:59Z}"}
    r = requests.get(API, params=q, timeout=25)
    r.raise_for_status()
    f = [x for x in r.json()["features"] if x["properties"].get("eo:cloud_cover", 0) < 80 and (not tuile or x["id"].split("_")[1] == tuile)]
    vus, liste = set(), []
    for x in f:  # une tuile peut avoir deux versions de la même image
        c = (x["id"].split("_")[1], x["properties"]["datetime"][:10])
        if c not in vus:
            vus.add(c)
            liste.append(x)
    n, r = round(metres / 10), []

    def essai(x):
        try:
            s = _lire(x["assets"]["scl"]["href"], lat, lon, metres, n)
            return x, s, float(np.isin(s, CACHE).mean())
        except (rasterio.errors.RasterioError, KeyError):
            return None
    with ThreadPoolExecutor(6) as p:
        for i in range(0, len(liste), 6):
            for e in p.map(essai, liste[i:i + 6]):
                if e and e[2] <= .10 and (not r or e[0]["id"].split("_")[1] == r[0][0]["id"].split("_")[1]) and len(r) < nb:
                    r.append(e)
            if len(r) >= nb:
                break
    return r


def charger(images, lat, lon, metres):
    """[(date, bandes (6, n, n) en réflectance, masque visible)]"""
    n = round(metres / 10)

    def une(a):
        (x, s, _), b = a
        v = _lire(x["assets"][b]["href"], lat, lon, metres, n).astype("float32")
        decal = 0 if x["properties"].get("earthsearch:boa_offset_applied", True) else 1000 * (float(x["properties"].get("s2:processing_baseline") or 0) >= 4)
        return np.clip((v - decal) / 10000, 0, 1.6)
    with ThreadPoolExecutor(8) as p:
        t = list(p.map(une, [(i, b) for i in images for b in BANDES]))
    r = []
    for k, (x, s, _) in enumerate(images):
        flou = cv2.dilate(np.isin(s, CACHE).astype("uint8"), np.ones((5, 5), "uint8")) > 0  # marge autour des nuages
        r.append((datetime.fromisoformat(x["properties"]["datetime"].replace("Z", "+00:00")).date(), np.stack(t[k * 6:k * 6 + 6]), ~flou))
    return r


def telecharger(lat, lon, metres, jour=None):
    """Images récentes et images de la même saison un an plus tôt."""
    jour = jour or datetime.now(timezone.utc)
    neuf = images_claires(lat, lon, metres, jour - timedelta(days=75), jour, 2)
    if len(neuf) < 2:
        return None
    d = datetime.fromisoformat(neuf[0][0]["properties"]["datetime"].replace("Z", "+00:00"))
    an = d - timedelta(days=365)
    vieux = images_claires(lat, lon, metres, an - timedelta(days=30), an + timedelta(days=20), 3, neuf[0][0]["id"].split("_")[1])
    if len(vieux) < 1:
        return None
    return charger(neuf, lat, lon, metres), charger(vieux, lat, lon, metres)
