import csv
import io

import folium
import numpy as np
import requests
import streamlit as st
from PIL import Image, ImageDraw
from streamlit_folium import st_folium

from outils import charger_modele, lire_image, png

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


st.header("1. Le lieu")
st.session_state.setdefault("position", None)
st.session_state.setdefault("lieu", "")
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
            st.session_state.position, st.session_state.lieu = t[:2], t[2]
st.write("Vous pouvez aussi cliquer sur la carte pour placer le point exact.")
pos = st.session_state.position
carte = folium.Map(location=pos or [14.4974, -14.4524], zoom_start=10 if pos else 6)
if pos:
    folium.Marker(pos).add_to(carte)
clic = (st_folium(carte, height=380, use_container_width=True, returned_objects=["last_clicked"], key="carte") or {}).get("last_clicked")
if clic and clic != st.session_state.get("dernier_clic"):
    st.session_state.dernier_clic = clic
    st.session_state.position = (clic["lat"], clic["lng"])
    st.session_state.lieu = "Point choisi sur la carte"
    st.rerun()
if pos:
    st.success(f"{st.session_state.lieu} — latitude {pos[0]:.5f}, longitude {pos[1]:.5f}")

st.header("2. L'image")
fichier = st.file_uploader("Photo, image de drone ou de satellite", ["jpg", "jpeg", "png"])
choix = st.multiselect("Indices à chercher", CLASSES, CLASSES)
seuil = st.slider("Seuil de confiance", 0.05, 0.95, 0.25, 0.05)
if fichier:
    image = lire_image(fichier)
    with st.spinner("Détection en cours…"):
        trouves = [d for d in detecter(image, seuil) if d[0] in choix]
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
        lignes = [{"Latitude": pos[0] if pos else "", "Longitude": pos[1] if pos else "", "Lieu": st.session_state.lieu,
                   "Indice": n, "Confiance": round(s, 2), "x1": q[0], "y1": q[1], "x2": q[2], "y2": q[3]}
                  for n, s, q in trouves]
        st.dataframe([{k: str(v) for k, v in l.items()} for l in lignes], hide_index=True)
        t = io.StringIO()
        e = csv.DictWriter(t, lignes[0].keys())
        e.writeheader()
        e.writerows(lignes)
        a, b = st.columns(2)
        a.download_button("Télécharger le CSV", t.getvalue().encode("utf-8-sig"), "detections.csv", "text/csv")
        b.download_button("Télécharger l'image", png(np.array(rendu)), "detections.png", "image/png")
