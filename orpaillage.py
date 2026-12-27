import folium
import numpy as np
import requests
import streamlit as st
from PIL import Image, ImageDraw
from streamlit_folium import st_folium
from streamlit_geolocation import streamlit_geolocation

from outils import charger_modele, coins_du_fichier, fichier_csv, lire_image, png, position, saisir_coins

st.set_page_config(page_title="Orpaillage illégal", page_icon="⛏️")
st.title("Repérer des indices d'orpaillage illégal")
st.caption("Modèle YOLOv9 (GELAN-C). En validation, il trouve environ 4 indices sur 10 : une image sans détection "
           "ne prouve pas l'absence d'orpaillage, et chaque détection doit être vérifiée. "
           "Rien n'est transmis aux autorités : vous téléchargez vous-même le résultat.")

CLASSES = ["Site (vu du sol)", "Site (vu du ciel)", "Matériel"]
TAILLE = 640


@st.cache_data(ttl=86400, show_spinner="Recherche du lieu…")
def chercher_lieu(nom):
    # Villes et villages d'abord : sinon « Kédougou » donne le centre de la région
    for filtre in ({"featureType": "city"}, {}):
        r = requests.get("https://nominatim.openstreetmap.org/search", timeout=10,
                         params={"q": nom, "format": "json", "limit": 1, "countrycodes": "sn", **filtre},
                         headers={"User-Agent": "these-esp-ucad-orpaillage/1.0"})
        r.raise_for_status()
        d = r.json()
        if d:
            return float(d[0]["lat"]), float(d[0]["lon"]), d[0]["display_name"]
    return None


def detecter(image, seuil, iou_max=0.45):
    """Prédiction YOLO : mise à l'échelle avec bandes grises, puis suppression des doublons."""
    h, w = image.shape[:2]
    r = TAILLE / max(h, w)
    nw, nh = round(w * r), round(h * r)
    fond = np.full((TAILLE, TAILLE, 3), 114, "uint8")
    dx, dy = (TAILLE - nw) // 2, (TAILLE - nh) // 2
    fond[dy:dy + nh, dx:dx + nw] = np.array(Image.fromarray(image).resize((nw, nh)))
    x = fond.transpose(2, 0, 1)[None].astype("float32") / 255
    p = charger_modele("orpaillage.onnx").run(None, {"x": x})[0][0].T
    scores, cls = p[:, 4:].max(1), p[:, 4:].argmax(1)
    ok = scores >= seuil
    p, scores, cls = p[ok], scores[ok], cls[ok]
    b = np.stack([p[:, 0] - p[:, 2] / 2, p[:, 1] - p[:, 3] / 2, p[:, 0] + p[:, 2] / 2, p[:, 1] + p[:, 3] / 2], 1)
    garde, ordre = [], scores.argsort()[::-1]
    while len(ordre):
        i, reste = ordre[0], ordre[1:]
        garde.append(i)
        lt, rb = np.maximum(b[i, :2], b[reste, :2]), np.minimum(b[i, 2:], b[reste, 2:])
        inter = np.clip(rb - lt, 0, None).prod(1)
        aire = lambda q: (q[..., 2] - q[..., 0]) * (q[..., 3] - q[..., 1])
        iou = inter / (aire(b[i]) + aire(b[reste]) - inter + 1e-9)
        ordre = reste[(iou < iou_max) | (cls[reste] != cls[i])]
    res = []
    for i in garde:
        q = (b[i] - [dx, dy, dx, dy]) / r
        q = np.clip(q, 0, [w, h, w, h]).round().astype(int).tolist()
        res.append((CLASSES[cls[i]], float(scores[i]), q))
    return res




def gps_photo(fichier):
    """Position GPS enregistrée dans la photo par le téléphone ou le drone."""
    try:
        g = Image.open(fichier).getexif().get_ifd(0x8825)
        deg = lambda v: float(v[0]) + float(v[1]) / 60 + float(v[2]) / 3600
        lat, lon = deg(g[2]) * (-1 if g[1] == "S" else 1), deg(g[4]) * (-1 if g[3] == "W" else 1)
        return (lat, lon) if (lat or lon) and abs(lat) <= 90 and abs(lon) <= 180 else None
    except Exception:
        return None


def placer(position, lieu):
    st.session_state.position, st.session_state.lieu = position, lieu


st.session_state.setdefault("position", None)
st.session_state.setdefault("lieu", "")

st.header("1. L'image")
fichier = st.file_uploader("Photo, image de drone ou de satellite", ["jpg", "jpeg", "png", "tif", "tiff"])
coins = None
if fichier:
    coins = coins_du_fichier(fichier)
    if st.session_state.get("fichier_vu") != fichier.file_id:
        st.session_state.fichier_vu = fichier.file_id
        if gps := gps_photo(fichier):
            placer(gps, "Position GPS de la photo")
    with st.expander("Image aérienne : coordonnées des quatre coins (facultatif)"):
        st.caption("Avec ces coordonnées, chaque indice détecté reçoit sa propre latitude et sa propre longitude.")
        coins = saisir_coins("orp") or coins

st.header("2. Le lieu")
with st.form("recherche"):
    nom = st.text_input("Nom du lieu, au Sénégal", placeholder="Kédougou")
    if st.form_submit_button("Chercher") and nom.strip():
        try:
            t = chercher_lieu(nom.strip())
        except requests.RequestException:
            t = None
            st.error("Le service de recherche ne répond pas. Cliquez sur la carte.")
        else:
            if t is None:
                st.warning("Lieu introuvable. Cliquez sur la carte.")
        if t:
            placer(t[:2], t[2])
if st.checkbox("Utiliser la position GPS de mon appareil", help="Votre navigateur vous demandera votre accord. "
               "Rien n'est enregistré, mais la position figure dans le CSV que vous téléchargez."):
    st.write("Cliquez sur la cible, puis acceptez :")
    g = streamlit_geolocation()
    if g and g.get("latitude") is not None:
        ici = (g["latitude"], g["longitude"])
        if st.session_state.get("gps_vu") != ici:
            st.session_state.gps_vu = ici
            placer(ici, "Position GPS de l'appareil")
st.write("Vous pouvez aussi cliquer sur la carte pour placer le point exact.")
zone_carte = st.container()

st.header("3. Les indices")
choix = st.multiselect("Indices à chercher", CLASSES, CLASSES)
seuil = st.slider("Seuil de confiance", 0.05, 0.95, 0.25, 0.05)
trouves, points = [], []
if fichier:
    image = lire_image(fichier)
    h, w = image.shape[:2]
    with st.spinner("Détection en cours…"):
        trouves = [d for d in detecter(image, seuil) if d[0] in choix]
    if coins:
        points = [position(coins, (q[0] + q[2]) / 2, (q[1] + q[3]) / 2, w, h) for _, _, q in trouves]

with zone_carte:
    pos = position(coins, 0.5, 0.5, 1, 1) if coins else st.session_state.position
    lieu = "Centre de l'image géoréférencée" if coins else st.session_state.lieu
    carte = folium.Map(location=pos or [14.4974, -14.4524], zoom_start=(15 if coins else 10) if pos else 6)
    for (n, s, _), p in zip(trouves, points):
        folium.CircleMarker(p, radius=7, color="red", fill=True, tooltip=f"{n} {s:.2f}").add_to(carte)
    if pos and not coins:
        folium.Marker(pos).add_to(carte)
    clic = (st_folium(carte, height=380, use_container_width=True, returned_objects=["last_clicked"], key="carte") or {}).get("last_clicked")
    if clic and not coins and clic != st.session_state.get("dernier_clic"):
        st.session_state.dernier_clic = clic
        placer((clic["lat"], clic["lng"]), "Point choisi sur la carte")
        st.rerun()
    if pos:
        st.success(f"{lieu} — latitude {pos[0]:.5f}, longitude {pos[1]:.5f}")

if not fichier:
    st.info("Ajoutez une image pour lancer la détection.")
else:
    rendu = Image.fromarray(image)
    dessin = ImageDraw.Draw(rendu)
    trait = max(2, max(image.shape) // 300)
    for n, s, q in trouves:
        dessin.rectangle(q, outline=(255, 0, 0), width=trait)
        # La police intégrée n'a pas les lettres accentuées
        texte, taille = f"{n} {s:.2f}".replace("é", "e"), max(13, max(image.shape) // 40)
        x, y = q[0], max(0, q[1] - taille - 6)
        x = max(0, min(x, rendu.width - int(dessin.textlength(texte, font_size=taille)) - 8))
        dessin.rectangle(dessin.textbbox((x + 4, y + 2), texte, font_size=taille), fill=(255, 0, 0), outline=(255, 0, 0), width=4)
        dessin.text((x + 4, y + 2), texte, fill=(255, 255, 255), font_size=taille)
    st.image(rendu, f"{len(trouves)} indice(s) détecté(s)")
    if trouves:
        if not pos:
            st.warning("Aucun lieu choisi : les colonnes de position seront vides.")
        lignes = []
        for k, (n, s, q) in enumerate(trouves):
            p = points[k] if coins else pos
            lignes.append({"Latitude": round(p[0], 6) if p else "", "Longitude": round(p[1], 6) if p else "",
                           "Position": "de l'indice" if coins else "du lieu signalé" if p else "", "Lieu": lieu if p else "",
                           "Indice": n, "Confiance": round(s, 2), "x1": q[0], "y1": q[1], "x2": q[2], "y2": q[3]}
                          | ({"Coins de l'image (lat lon)": " | ".join(f"{a:.6f} {b:.6f}" for a, b in coins), "SCR": "EPSG:4326"} if coins else {}))
        st.dataframe([{k: str(v) for k, v in l.items()} for l in lignes], hide_index=True)
        a, b = st.columns(2)
        a.download_button("Télécharger le CSV", fichier_csv(lignes), "detections.csv", "text/csv")
        b.download_button("Télécharger l'image", png(np.array(rendu)), "detections.png", "image/png")
