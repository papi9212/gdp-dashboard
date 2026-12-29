"""Dernière image satellite Sentinel-2 sans nuages autour d'un point (Copernicus, catalogue libre Earth Search)."""
from datetime import datetime, timedelta, timezone

import cv2
import numpy as np
import rasterio
import requests
import streamlit as st
from rasterio.warp import transform
from rasterio.windows import Window

from commun import avant_apres, jpeg

API = "https://earth-search.aws.element84.com/v1/search"
ENV = {"GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR", "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif", "GDAL_HTTP_TIMEOUT": "20", "GDAL_HTTP_MAX_RETRY": "2",
       "GDAL_HTTP_CONNECTTIMEOUT": "10", "AWS_NO_SIGN_REQUEST": "YES"}
S = st.session_state


def _carre(url, lat, lon, metres):
    """Carré centré sur le point. Hors de l'image : zéros."""
    with rasterio.open(url) as d:
        (x,), (y,) = transform("EPSG:4326", d.crs, [lon], [lat])
        n = round(metres / d.res[0])
        l, c = d.index(x, y)
        return d.read(window=Window(c - n // 2, l - n // 2, n, n), boundless=True, fill_value=0)


def _nuages(scl):
    """Part du carré cachée par un nuage ou son ombre, ou sans image."""
    return float(np.isin(scl, (0, 1, 3, 8, 9, 10)).mean())


@st.cache_data(ttl=6 * 3600, max_entries=60, show_spinner=False)
def chercher(lat, lon, metres, avant=None, tuile=None):
    """Image la plus récente où le lieu est visible (ou la moins nuageuse), sinon None."""
    q = {"collections": "sentinel-2-l2a", "bbox": f"{lon - 1e-4},{lat - 1e-4},{lon + 1e-4},{lat + 1e-4}", "limit": 40, "sortby": "-properties.datetime"}
    if avant:
        q["datetime"] = f"{avant - timedelta(days=120):%Y-%m-%dT00:00:00Z}/{avant:%Y-%m-%dT23:59:59Z}"
    r = requests.get(API, params=q, timeout=20)
    r.raise_for_status()
    mieux, vues, dates = None, 0, set()
    with rasterio.Env(**ENV):
        for f in r.json()["features"]:
            t, a = f["id"].split("_")[1], f["assets"]
            if tuile and t != tuile:
                continue
            quand = datetime.fromisoformat(f["properties"]["datetime"].replace("Z", "+00:00"))
            try:
                part = _nuages(_carre(a["scl"]["href"], lat, lon, metres)[0])
            except rasterio.errors.RasterioError:
                continue
            vues += 1
            if mieux is None or part < mieux[0] - 1e-9:
                mieux = (part, a["visual"]["href"], quand, t)
            if part <= .1 or vues >= 14:
                break
            dates.add(quand.date())
        if mieux is None or mieux[0] > .6:
            return None
        image = np.moveaxis(_carre(mieux[1], lat, lon, metres)[:3], 0, -1).astype("uint8")
    return {"image": image, "date": mieux[2], "nuages": mieux[0], "tuile": mieux[3], "sautees": len({d for d in dates if d > mieux[2].date()})}


def _dessiner(image, metres):
    """Agrandit, repère le point et ajoute une échelle."""
    c = 900
    v = cv2.resize(image, (c, c), interpolation=cv2.INTER_CUBIC)
    bas, haut = np.percentile(v, (1, 99.5))
    v = np.clip((v.astype(float) - bas) * 235 / max(40, haut - bas) + 10, 0, 255).astype("uint8")
    for couleur, e in (((0, 0, 0), 5), ((255, 235, 59), 2)):
        cv2.circle(v, (c // 2, c // 2), 34, couleur, e, cv2.LINE_AA)
    m = 500 if metres <= 3000 else 1000
    n = round(c * m / metres)
    cv2.rectangle(v, (24, c - 62), (44 + n, c - 18), (0, 0, 0), -1)
    cv2.line(v, (34, c - 28), (34 + n, c - 28), (255, 255, 255), 4)
    cv2.putText(v, f"{m} m", (34, c - 38), cv2.FONT_HERSHEY_SIMPLEX, .55, (255, 255, 255), 1, cv2.LINE_AA)
    return v


def montrer(lat, lon, cle):
    """Bouton, puis image récente et comparaison avec l'année d'avant. Rien n'est demandé au satellite avant l'appui."""
    if st.button("Voir l'image satellite la plus récente", icon=":material/satellite_alt:", key="sat" + cle, type="primary", width="stretch"):
        S["sat_ouvert"] = cle
    if S.get("sat_ouvert") != cle:
        return
    lat, lon = round(lat, 5), round(lon, 5)
    largeur = st.segmented_control("Largeur de la zone", [1000, 2000, 5000], default=2000, key="sat_l" + cle, format_func=lambda m: f"{m // 1000} km") or 2000
    try:
        with st.spinner("Recherche de la dernière image sans nuages…"):
            r = chercher(lat, lon, largeur)
    except (requests.RequestException, rasterio.errors.RasterioError, KeyError, ValueError):
        st.error("Le service d'images satellite ne répond pas. Réessayez dans quelques minutes, ou ouvrez Google Maps.")
        return
    if not r:
        st.warning("Le lieu est caché par les nuages sur toutes les images récentes.")
        return
    jours = (datetime.now(timezone.utc).date() - r["date"].date()).days
    st.markdown(f"**Image du {r['date']:%d/%m/%Y}**, il y a {jours} jour{'s' if jours > 1 else ''}."
                + (f" {r['sautees']} image{'s' if r['sautees'] > 1 else ''} plus récente{'s' if r['sautees'] > 1 else ''} mais nuageuse{'s' if r['sautees'] > 1 else ''}." if r["sautees"] else "")
                + (f" Nuages sur {r['nuages'] * 100:.0f} % de la zone." if r["nuages"] > .1 else ""))
    v = _dessiner(r["image"], largeur)
    if st.toggle("Comparer avec l'année d'avant", key="sat_c" + cle):
        try:
            with st.spinner("Recherche de l'image d'il y a un an…"):
                o = chercher(lat, lon, largeur, (r["date"] - timedelta(days=355)).replace(hour=0, minute=0, second=0, microsecond=0), r["tuile"])
        except (requests.RequestException, rasterio.errors.RasterioError, KeyError, ValueError):
            o = None
        if o:
            avant_apres(_dessiner(o["image"], largeur), v, f"{o['date']:%d/%m/%Y}", f"{r['date']:%d/%m/%Y}", "sat_g" + cle)
        else:
            st.info("Pas d'image claire à cette période l'année d'avant.")
            st.image(v, width="stretch")
    else:
        st.image(v, width="stretch")
    st.caption("Cercle jaune : l'emplacement signalé. Un pixel mesure 10 m : on voit un terrain mis à nu, une piste ou une eau trouble, mais pas un petit trou ni une personne. "
               "Source : Copernicus Sentinel-2.")
    st.download_button("Télécharger l'image", jpeg(v), f"satellite_{r['date']:%Y-%m-%d}.jpg", "image/jpeg", on_click="ignore", icon=":material/download:", key="sat_d" + cle)
