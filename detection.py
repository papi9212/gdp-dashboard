"""Détection d'indices d'orpaillage, recherche de lieu et position GPS d'une photo."""
import numpy as np
import coordonnees
import requests
import streamlit as st
from PIL import Image, ImageDraw

from outils import charger_modele

CLASSES = ["Site (vu du sol)", "Site (vu du ciel)", "Matériel"]
TAILLE = 640


@st.cache_data(ttl=86400, show_spinner="Recherche du lieu…")
def chercher_lieu(nom):
    if coordonnees.est_coordonnees(nom):
        c = coordonnees.lire(nom)
        return (*c, f"{c[0]:.5f}, {c[1]:.5f}") if c else None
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


@st.cache_resource(max_entries=1)
def _modeles():
    """Le tri (apprend aussi sur des images sans orpaillage) et le modèle d'origine, gardés ensemble en mémoire."""
    return tuple(charger_modele.__wrapped__(n) for n in ("orpaillage_tri.onnx", "orpaillage.onnx"))


def _boites(session, x, seuil):
    e = session.get_inputs()[0]
    p = session.run(None, {e.name: x.astype("float16" if "16" in e.type else "float32")})[0][0].T.astype("float32")
    p = p[p[:, 4:].max(1) >= seuil]
    b = np.stack([p[:, 0] - p[:, 2] / 2, p[:, 1] - p[:, 3] / 2, p[:, 0] + p[:, 2] / 2, p[:, 1] + p[:, 3] / 2], 1)
    return b, p[:, 4:].max(1), p[:, 4:].argmax(1)


def detecter(image, seuil, iou_max=0.45):
    """Deux modèles YOLO : le premier décide si l'image ressemble à un site, le second aide à placer les cadres."""
    h, w = image.shape[:2]
    r = TAILLE / max(h, w)
    nw, nh = max(1, round(w * r)), max(1, round(h * r))
    fond = np.full((TAILLE, TAILLE, 3), 114, "uint8")
    dx, dy = (TAILLE - nw) // 2, (TAILLE - nh) // 2
    fond[dy:dy + nh, dx:dx + nw] = np.array(Image.fromarray(image).resize((nw, nh)))
    x = fond.transpose(2, 0, 1)[None] / np.float32(255)
    tri, origine = _modeles()
    b, scores, cls = _boites(tri, x, 0.6 * seuil)
    if not len(b):  # rien qui ressemble à un site : le second modèle n'est pas consulté
        return []
    ok = scores >= min(seuil + 0.10, 0.95)
    lots = [(b[ok], scores[ok], cls[ok]), _boites(origine, x, seuil)]
    b, scores, cls = (np.concatenate(v) for v in zip(*lots))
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


def dessiner(image, trouves):
    """Image avec les indices encadrés en rouge."""
    rendu = Image.fromarray(image)
    d = ImageDraw.Draw(rendu)
    e, taille = max(2, max(image.shape) // 300), max(13, max(image.shape) // 45)
    for n, s, q in trouves:
        d.rectangle(q, outline=(230, 20, 20), width=e)
        texte = f"{n} {s * 100:.0f} %".replace("é", "e")
        x, y = max(0, min(q[0], rendu.width - int(d.textlength(texte, font_size=taille)) - 8)), max(0, q[1] - taille - 6)
        d.rectangle(d.textbbox((x + 4, y + 2), texte, font_size=taille), fill=(230, 20, 20), outline=(230, 20, 20), width=4)
        d.text((x + 4, y + 2), texte, fill="white", font_size=taille)
    return np.array(rendu)
