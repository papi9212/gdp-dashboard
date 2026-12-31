"""Surveillance par satellite : compare les dernières images Sentinel-2 claires avec la même saison un an plus tôt et signale ce qui a changé.
Un changement n'est gardé que s'il est visible sur les deux dernières images claires."""
import warnings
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


# ---------- Règles d'alerte ----------
# clé : nom, symbole, couleur, surface minimale (ha), explication
TYPES = {"sol": ("Terrain mis à nu", "🟠", (255, 120, 0), .7, "Creusement, chantier, piste ou terrain dégagé."),
         "vegetation": ("Végétation disparue", "🔴", (255, 0, 60), .7, "Défrichement, coupe ou récolte."),
         "feu": ("Zone brûlée", "🟣", (160, 60, 255), 3., "Feu de brousse récent."),
         "eau": ("Eau nouvelle", "🔵", (0, 150, 255), .5, "Inondation, bassin ou rivage qui recule.")}


def _indices(b):
    B, G, R, N, S1, S2 = b
    f = lambda a, c: (a - c) / (a + c + 1e-4)
    return {"ndvi": f(N, R), "mndwi": f(G, S1), "ndwi": f(G, N), "nbr": f(N, S2), "clair": (R + G + B) / 3, "nir": N, "rouge": R}


def _reference(images):
    v = np.stack([np.where(m, b, np.nan) for _, b, m in images])
    with np.errstate(all="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore")
        r = np.nanmedian(v, 0)
    return np.nan_to_num(r), np.isfinite(r[0])


def comparer(neuf, vieux, sec=None):
    """Masques de changement par type. La couleur générale de la scène (saison, brume) est retirée avant de comparer."""
    ref, vu = _reference(vieux)
    a, r = _indices(ref), {k: np.ones(vu.shape, bool) for k in TYPES}
    eau_avant = (a["mndwi"] > 0) | (a["ndwi"] > 0)
    base, vu_sec = (_reference(sec) if sec else (ref, vu))
    s = _indices(base)
    seche = vu_sec & (s["mndwi"] < -.12) & (s["ndwi"] < 0)  # terre à la saison sèche
    for q, (_, b, m) in enumerate(neuf):
        ok, x = vu & m, _indices(b)
        if ok.mean() < .3:
            return {k: np.zeros(vu.shape, bool) for k in TYPES}
        d = {k: x[k] - a[k] for k in x}
        dn, dr = (d[k] - np.median(d[k][ok]) for k in ("ndvi", "nbr"))
        rap = lambda k: x[k] / (a[k] + .01)
        rr, rc = rap("rouge") / np.median(rap("rouge")[ok]), rap("clair") / np.median(rap("clair")[ok])
        eau = (x["mndwi"] > .05) & (x["nir"] < .2)
        t = {"eau": eau & seche,
             "sol": (rr > 1.3) & (x["ndvi"] < .22) & (x["rouge"] > .145) & (d["rouge"] - np.median(d["rouge"][ok]) > .045) & ~eau & (a["mndwi"] < -.2) & (dn < -.025)}
        feu = (rap("nir") < .72) & (rc < .80) & (dr < -.10) & (x["nbr"] < 0) & (x["nir"] < .19) & (x["clair"] < .10) & ~eau & ~eau_avant & (x["mndwi"] < -.2)
        t["vegetation"] = (a["ndvi"] > .42) & (dn < -.17) & (x["ndvi"] < .36) & ~eau & ~feu & ~t["sol"]
        for k in t:
            r[k] &= t[k] & ok
        if q == 0:  # un feu récent n'est visible que sur la dernière image
            r["feu"] &= feu & ok
    return r


def zones(masques, types, maxi=12):
    """Regroupe les pixels proches (moins de 150 m) du même type : [{type, ha, x, y, boite}], les plus grandes d'abord."""
    l = []
    for k in types:
        m = cv2.morphologyEx(masques[k].astype("uint8"), cv2.MORPH_OPEN, np.ones((2, 2), "uint8"))
        num, petits, st, _ = cv2.connectedComponentsWithStats(cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((5, 5), "uint8")), connectivity=8)
        garde = np.zeros_like(m)
        for i in range(1, num):  # chaque tache doit déjà être assez grande : pas d'alerte faite de points isolés
            t = petits == i
            if m[t].sum() * .01 >= TYPES[k][3]:
                garde[t] = m[t]
        num, g = cv2.connectedComponents(cv2.dilate(garde, np.ones((15, 15), "uint8")))
        for i in range(1, num):
            t = (g == i) & (garde > 0)
            y, x = np.nonzero(t)
            # point le plus au cœur de la plus grande tache, pour tomber dessus et pas entre deux
            d = cv2.distanceTransform(np.pad(t.astype("uint8"), 1), cv2.DIST_L2, 3)[1:-1, 1:-1]
            cy, cx = np.unravel_index(d.argmax(), d.shape)
            l.append({"type": k, "ha": float(t.sum() * .01), "x": int(cx), "y": int(cy), "boite": (int(x.min()), int(y.min()), int(x.max()), int(y.max())), "masque": t})
    return sorted(l, key=lambda z: -z["ha"] / TYPES[z["type"]][3])[:maxi]


def _couleurs(ref, *images):
    """Vues en couleurs naturelles, avec le même contraste avant et après."""
    v = [np.stack([b[2], b[1], b[0]], -1) for b in images]
    p = np.stack([ref[2], ref[1], ref[0]], -1)
    bas, haut = np.percentile(p[p.sum(-1) > 0], 1), np.percentile(p[p.sum(-1) > 0], 99.3)
    return [(np.clip((i - bas) / max(haut - bas, .02), 0, 1) ** .8 * 255).astype("uint8") for i in v]


def vignettes(avant, apres, z, cote=460):
    """Avant et après autour de l'alerte, contour en blanc et noir sur l'image récente."""
    x0, y0, x1, y1 = z["boite"]
    n = avant.shape[0]
    c = int(min(n, max(80, 1.7 * max(x1 - x0, y1 - y0))))
    l, h = min(max((x0 + x1 - c) // 2, 0), n - c), min(max((y0 + y1 - c) // 2, 0), n - c)
    r = [cv2.resize(i[h:h + c, l:l + c], (cote, cote), interpolation=cv2.INTER_CUBIC) for i in (avant, apres)]
    m = cv2.resize(z["masque"][h:h + c, l:l + c].astype("uint8"), (cote, cote), interpolation=cv2.INTER_NEAREST)
    t, _ = cv2.findContours(cv2.dilate(m, np.ones((9, 9), "uint8")), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    for couleur, e in ((0, 0, 0), 5), ((255, 235, 59), 2):
        cv2.drawContours(r[1], t, -1, couleur, e, cv2.LINE_AA)
    return r


def surveiller(lat, lon, metres, types, jour=None):
    """Une vérification complète. None s'il n'y a pas assez d'images claires."""
    r = telecharger(lat, lon, metres, jour)
    if not r:
        return None
    neuf, vieux = r
    sec = None
    if "eau" in types:  # la référence de l'eau est la dernière saison sèche : l'an dernier aussi, il a pu y avoir une inondation
        f = neuf[0][0]
        an = f.year if f.month > 5 else f.year - 1
        deb = datetime(an, 3, 1, tzinfo=timezone.utc)
        i = images_claires(lat, lon, metres, deb, deb + timedelta(days=91), 1)
        sec = charger(i, lat, lon, metres) if i else None
    masques = comparer(neuf, vieux, sec)
    ref, _ = _reference(vieux)
    avant, apres = _couleurs(ref, ref, neuf[0][1])
    m_lat = 111_194.93
    l = []
    for z in zones(masques, types):
        z["lat"] = lat - (z["y"] + .5 - avant.shape[0] / 2) * 10 / m_lat
        z["lon"] = lon + (z["x"] + .5 - avant.shape[0] / 2) * 10 / (m_lat * np.cos(np.radians(lat)))
        z["avant"], z["apres"] = vignettes(avant, apres, z)
        del z["masque"]
        l.append(z)
    return {"alertes": l, "date": neuf[0][0], "confirme": neuf[1][0], "reference": sorted(d for d, _, _ in vieux), "avant": avant, "apres": apres, "vu": float(np.mean(neuf[0][2]))}
