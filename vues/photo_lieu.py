import cv2
import numpy as np
import rasterio
import requests
import streamlit as st

import acces
import archives
import choix_zone
import coordonnees
import orthophoto_calcul
import satellite
import services
from commun import jpeg, rapport, titre
from territoire import vue_depart

S = st.session_state
moi = acces.exiger(*services.TERRAIN, "ministere", "admin")
titre("Photo satellite d'un lieu", "Tapez des coordonnées ou placez le cadre rouge : vous obtenez la photo de l'endroit, placée sur la carte.")
ERREURS = (requests.RequestException, rasterio.errors.RasterioError, KeyError, ValueError)
S.setdefault("pl_vue", vue_depart(moi))
S.setdefault("pl_tour", 0)

# ---------- 1. Où ? ----------
if not S.get("pl_lieu"):
    t = choix_zone.rechercher("pl", 16)
    if t and t["precis"]:
        S.pl_lieu = (t["lat"], t["lon"], 600, t["nom"], True)
        st.rerun()
    if t:
        S.pl_vue, S.pl_tour, S.pl_nom = t["vue"], S.pl_tour + 1, t["nom"]
    st.caption("Avec des coordonnées, la photo s'ouvre directement. Sinon, placez l'endroit dans le cadre rouge.")
    r = choix_zone.choisir(S.pl_vue, S.pl_tour, f"pl_zone{S.get('pl_visite', 0)}", {"mini": .2, "maxi": 1.3, "zoom": 16}, "✓ Voir la photo")
    if r and r["t"] != S.get("pl_t"):
        z = np.array(r["zone"], float)
        c, m = z.mean(0), (z[:, 0].max() - z[:, 0].min()) * 111_195
        S.update(pl_t=r["t"], pl_vue=r["vue"], pl_visite=S.get("pl_visite", 0) + 1,
                 pl_lieu=(float(c[0]), float(c[1]), min((300, 600, 1000, 1200), key=lambda k: abs(k - m)), S.get("pl_nom", ""), False))
        st.rerun()
    st.stop()

# ---------- 2. La photo ----------
lat, lon, metres, nom, precis = S.pl_lieu
if st.button("Autre lieu", icon=":material/arrow_back:"):
    S.pop("pl_lieu")
    st.rerun()
lat, lon = round(lat, 6), round(lon, 6)
st.subheader(nom if nom and not precis else f"{lat:.5f}, {lon:.5f}", anchor=False)
st.caption(f"Latitude, longitude : **{lat:.6f}, {lon:.6f}** (WGS 84). UTM : **{coordonnees.utm(lat, lon)}**.")
a, b = st.columns(2)
metres = a.selectbox("Largeur de la photo", [300, 600, 1000, 1200], index=[300, 600, 1000, 1200].index(metres), format_func=lambda m: f"{m} m", key="pl_largeur")
try:
    with st.spinner("Recherche des photos de cet endroit…"):
        dates = archives.dates(round(lat, 5), round(lon, 5))
except ERREURS:
    dates = None
im = None
if dates:
    d = b.selectbox("Date de la photo", dates[::-1], format_func=lambda x: x[0], key="pl_date")
    try:
        with st.spinner("Téléchargement de la photo…"):
            im, coins = archives.image(d[1], lat, lon, metres)
            fin = archives.niveau(lat, lon) == archives.FIN
    except ERREURS:
        pass
if im is None:
    st.warning("La photo précise ne s'affiche pas pour cet endroit ou cette date. Essayez une autre date ou une autre largeur." if dates else "Les photos précises ne répondent pas, ou n'existent pas ici. Réessayez dans quelques minutes.")
else:
    h, w = im.shape[:2]
    v = im.copy()
    for couleur, e in (((0, 0, 0), 5), ((255, 235, 59), 2)):
        cv2.circle(v, (w // 2, h // 2), max(14, w // 50), couleur, e * max(1, w // 900), cv2.LINE_AA)
    n = 50 if metres <= 300 else 100 if metres <= 600 else 200
    k, y = round(w * n / metres), h - h // 40
    cv2.rectangle(v, (w // 50, y - h // 22), (w // 50 + k + w // 50, h - h // 90), (0, 0, 0), -1)
    cv2.line(v, (w // 33, y), (w // 33 + k, y), (255, 255, 255), max(3, h // 250))
    cv2.putText(v, f"{n} m", (w // 33, y - h // 90), cv2.FONT_HERSHEY_SIMPLEX, w / 1500, (255, 255, 255), max(1, w // 700), cv2.LINE_AA)
    st.image(v, width="stretch")
    st.caption(f"Cercle jaune : {'vos coordonnées' if precis else 'le centre du cadre'}. Photo : {d[0]}, {'58 cm' if fin else '1,15 m'} par pixel. Le nord est en haut. Source : {archives.SOURCE}.")

    outils = [(p, t, i) for p, t, i in (("maisons", "Repérer les maisons", ":material/holiday_village:"), ("orpaillage_vue", "Chercher des indices d'orpaillage", ":material/landscape:"))
              if moi["role"] not in services.SERVICES or p in services.SERVICES[moi["role"]][2]]
    if outils:
        st.write("**Analyser cette photo**")
        for c, (p, t, i) in zip(st.columns(len(outils)), outils):
            if c.button(t, icon=i, type="primary", width="stretch", key="pl_" + p):
                orthophoto_calcul.donner(p, orthophoto_calcul.geotiff(im, coins), satellite=True)
                st.switch_page(S.pages[p])
    with st.expander("Coordonnées des quatre coins", icon=":material/crop_free:"):
        st.dataframe([{"Coin": t, "Latitude": round(p[0], 6), "Longitude": round(p[1], 6), "UTM": coordonnees.utm(*p)} for t, p in zip(("Haut gauche", "Haut droit", "Bas gauche", "Bas droit"), coins)], hide_index=True)
    rapport(f"photo_{lat:.5f}_{lon:.5f}.pdf", f"Photo satellite : {nom or f'{lat:.5f}, {lon:.5f}'}", [(v, f"Photo de {d[0]}, {metres} m de large")],
            [("Latitude, longitude (WGS 84)", f"{lat:.6f}, {lon:.6f}"), ("UTM", coordonnees.utm(lat, lon)), ("Détail", "58 cm par pixel" if fin else "1,15 m par pixel"), ("Source", archives.SOURCE)],
            "Position juste à quelques mètres près. Ce document ne remplace pas un levé topographique et ne fixe pas de limite de parcelle.", "pl_pdf")

# ---------- 3. Image pour QGIS ----------
st.subheader("Image géoréférencée pour QGIS", anchor=False)
st.write("Image gratuite, réutilisable et plus récente, mais moins détaillée : 10 m par pixel, sur 5 km de large.")
if st.button("Préparer le GeoTIFF", icon=":material/map:", key="pl_geo") or S.get("pl_geo_de") == (lat, lon):
    S.pl_geo_de = (lat, lon)
    try:
        with st.spinner("Recherche de la dernière image sans nuages…"):
            r = satellite.chercher(round(lat, 5), round(lon, 5), 5000)
            g = satellite.geotiff(r["url"], lat, lon, 5000) if r else None
    except ERREURS:
        st.error("Le service d'images ne répond pas. Réessayez dans quelques minutes.")
    else:
        if not r:
            st.warning("Le lieu est caché par les nuages sur toutes les images récentes.")
        else:
            a, b = st.columns(2)
            a.download_button("Télécharger le GeoTIFF", g, f"sentinel2_{r['date']:%Y-%m-%d}_{lat:.4f}_{lon:.4f}.tif", "image/tiff", type="primary", on_click="ignore", width="stretch", key="pl_tif")
            b.download_button("Télécharger en JPG", jpeg(satellite._dessiner(r["image"], 5000)), f"sentinel2_{r['date']:%Y-%m-%d}.jpg", "image/jpeg", on_click="ignore", width="stretch", key="pl_jpg")
            st.caption(f"Image du {r['date']:%d/%m/%Y}, projection UTM. Source : Copernicus Sentinel-2.")
st.caption("La photo précise appartient à Esri et à ses fournisseurs : vous pouvez la regarder, l'analyser ici et la mettre dans le rapport, mais l'application ne donne pas son fichier GeoTIFF. "
           "Pour une vraie orthophoto précise à télécharger, faites voler un drone puis utilisez l'extension Orthophoto.")
