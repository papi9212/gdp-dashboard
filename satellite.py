"""Images satellite d'un lieu : la plus nette (fond Esri World Imagery, daté) et la plus récente (Sentinel-2, catalogue libre Earth Search)."""
from datetime import datetime, timedelta, timezone

import cv2
import folium
import numpy as np
import rasterio
import requests
import streamlit as st
from rasterio.warp import transform
from rasterio.windows import Window
from streamlit_folium import st_folium

from commun import avant_apres, jpeg

API = "https://earth-search.aws.element84.com/v1/search"
ENV = {"GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR", "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif", "GDAL_HTTP_TIMEOUT": "20", "GDAL_HTTP_MAX_RETRY": "2",
       "GDAL_HTTP_CONNECTTIMEOUT": "10", "AWS_NO_SIGN_REQUEST": "YES"}
ESRI = "https://services.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer"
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
    mieux, claires, vues, dates = None, [], 0, set()
    with rasterio.Env(**ENV):
        for f in r.json()["features"]:
            t, a = f["id"].split("_")[1], f["assets"]
            quand = datetime.fromisoformat(f["properties"]["datetime"].replace("Z", "+00:00"))
            if (tuile and t != tuile) or quand.date() in {c[2].date() for c in claires}:
                continue
            if claires and (claires[0][2] - quand).days > 25:
                break
            try:
                part = _nuages(_carre(a["scl"]["href"], lat, lon, metres)[0])
            except rasterio.errors.RasterioError:
                continue
            vues += 1
            dates.add(quand.date())
            c = (part, a["visual"]["href"], quand, t)
            if mieux is None or part < mieux[0] - 1e-9:
                mieux = c
            if part <= .03:
                claires.append(c)
            if len(claires) == 3 or vues >= 14:
                break
        if mieux is None or mieux[0] > .6:
            return None
        lire = lambda c: np.moveaxis(_carre(c[1], lat, lon, metres)[:3], 0, -1).astype("uint8")
        if claires:
            images = [lire(c) for c in claires]
            voile = [float(np.percentile(i[..., 2], 5)) for i in images]  # la brume éclaircit surtout le bleu
            k = next(n for n, v in enumerate(voile) if v <= min(voile) + 8)  # la plus récente parmi les plus nettes
            mieux, image = claires[k], images[k]
        else:
            image = lire(mieux)
    return {"image": image, "date": mieux[2], "nuages": mieux[0], "tuile": mieux[3], "url": mieux[1], "sautees": len({d for d in dates if d > mieux[2].date()})}


@st.cache_data(ttl=6 * 3600, max_entries=10, show_spinner=False)
def geotiff(url, lat, lon, metres):
    """Image Sentinel-2 (10 m par pixel) dans sa projection d'origine, UTM, prête pour QGIS."""
    with rasterio.Env(**ENV), rasterio.open(url) as d:
        (x,), (y,) = transform("EPSG:4326", d.crs, [lon], [lat])
        n, (l, c) = round(metres / d.res[0]), d.index(x, y)
        w = Window(c - n // 2, l - n // 2, n, n)
        im = d.read((1, 2, 3), window=w, boundless=True, fill_value=0)
        with rasterio.MemoryFile() as m:
            with m.open(driver="GTiff", height=n, width=n, count=3, dtype=im.dtype, crs=d.crs, transform=d.window_transform(w), compress="deflate", photometric="RGB") as t:
                t.write(im)
            return m.read()


def _dessiner(image, metres):
    """Agrandit, repère le point et ajoute une échelle."""
    c = 900
    v = cv2.resize(image, (c, c), interpolation=cv2.INTER_CUBIC)
    bas, haut = np.percentile(v, (1, 99.5))
    v = np.clip((v.astype(float) - bas) * 235 / max(40, haut - bas) + 10, 0, 255).astype("uint8")
    v = cv2.addWeighted(v, 1.6, cv2.GaussianBlur(v, (0, 0), 5), -.6, 0)  # contours plus lisibles, sans détail inventé
    for couleur, e in (((0, 0, 0), 5), ((255, 235, 59), 2)):
        cv2.circle(v, (c // 2, c // 2), 34, couleur, e, cv2.LINE_AA)
    m = 500 if metres <= 3000 else 1000
    n = round(c * m / metres)
    cv2.rectangle(v, (24, c - 62), (44 + n, c - 18), (0, 0, 0), -1)
    cv2.line(v, (34, c - 28), (34 + n, c - 28), (255, 255, 255), 4)
    cv2.putText(v, f"{m} m", (34, c - 38), cv2.FONT_HERSHEY_SIMPLEX, .55, (255, 255, 255), 1, cv2.LINE_AA)
    return v


@st.cache_data(ttl=24 * 3600, max_entries=200, show_spinner=False)
def _date_nette(lat, lon):
    """Date, taille d'un pixel (m) et zoom de l'image haute définition à cet endroit."""
    r = requests.get(f"{ESRI}/4/query", timeout=15, params={"geometry": f"{lon},{lat}", "geometryType": "esriGeometryPoint", "inSR": 4326,
                                                             "outFields": "SRC_DATE,SRC_RES,MaxMapLevel,NICE_DESC", "returnGeometry": "false", "f": "json"})
    r.raise_for_status()
    l = [f["attributes"] for f in r.json().get("features", []) if f["attributes"].get("SRC_DATE")]
    if not l:
        return None
    x = min(l, key=lambda a: a["SRC_RES"])
    return {"date": datetime.strptime(str(x["SRC_DATE"]), "%Y%m%d").date(), "pixel": x["SRC_RES"], "zoom": int(x["MaxMapLevel"]), "source": x.get("NICE_DESC") or ""}


def _age(d):
    j = (datetime.now(timezone.utc).date() - d).days
    return f"il y a {j} jour{'s' if j > 1 else ''}" if j < 60 else f"il y a {j // 30} mois" if j < 730 else f"il y a {j // 365} ans"


@st.fragment
def montrer(lat, lon, cle):
    """Bouton, puis image la plus nette ou la plus récente. Rien n'est demandé au satellite avant l'appui."""
    if st.button("Voir le lieu par satellite", icon=":material/satellite_alt:", key="sat" + cle, type="primary", width="stretch"):
        S["sat_ouvert"] = cle
    if S.get("sat_ouvert") != cle:
        return
    lat, lon = round(lat, 5), round(lon, 5)
    nette, recente = "La plus nette", "La plus récente"
    vue = st.segmented_control("Image", [nette, recente], default=nette, key="sat_v" + cle, label_visibility="collapsed", width="stretch") or nette
    (_nette if vue == nette else _recente)(lat, lon, cle)


def _nette(lat, lon, cle):
    try:
        d = _date_nette(lat, lon)
    except (requests.RequestException, KeyError, ValueError):
        d = None
    if d:
        st.markdown(f"**Image du {d['date']:%d/%m/%Y}**, {_age(d['date'])}. Un pixel mesure " + (f"{d['pixel'] * 100:.0f} cm." if d["pixel"] < 1 else f"{d['pixel']:.0f} m."))
    else:
        st.markdown("**Date de l'image inconnue à cet endroit.**")
    z = min(max(d["zoom"] if d else 17, 15), 19)
    m = folium.Map(location=(lat, lon), zoom_start=min(z, 17), max_zoom=20, tiles=None, control_scale=True)
    folium.TileLayer(ESRI + "/tile/{z}/{y}/{x}", attr="Source : Esri, Vantor, Earthstar Geographics", max_zoom=20, max_native_zoom=z).add_to(m)
    folium.CircleMarker((lat, lon), radius=16, color="#FFEB3B", weight=3, fill=False).add_to(m)
    st_folium(m, height=520, use_container_width=True, returned_objects=[], key="sat_n" + cle)
    st.caption("Cercle jaune : l'emplacement signalé. Zoomez pour chercher des trous, des bâches ou des machines. "
               "Pour savoir ce qui a changé depuis cette date, ouvrez « La plus récente ».")


def _recente(lat, lon, cle):
    largeur = st.segmented_control("Largeur de la zone", [1000, 2000, 5000], default=2000, key="sat_l" + cle, format_func=lambda m: f"{m // 1000} km") or 2000
    try:
        with st.spinner("Recherche de la dernière image sans nuages…"):
            r = chercher(lat, lon, largeur)
    except (requests.RequestException, rasterio.errors.RasterioError, KeyError, ValueError):
        st.error("Le service d'images satellite ne répond pas. Réessayez dans quelques minutes, ou regardez l'image la plus nette.")
        return
    if not r:
        st.warning("Le lieu est caché par les nuages sur toutes les images récentes.")
        return
    st.markdown(f"**Image du {r['date']:%d/%m/%Y}**, {_age(r['date'].date())}."
                + (f" {r['sautees']} image{'s' if r['sautees'] > 1 else ''} plus récente{'s' if r['sautees'] > 1 else ''} mais nuageuse{'s' if r['sautees'] > 1 else ''} ou voilée{'s' if r['sautees'] > 1 else ''}." if r["sautees"] else "")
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
