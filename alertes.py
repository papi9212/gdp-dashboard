"""Aide à la détection des fausses alertes : des règles simples et expliquées. L'agent décide toujours."""
import io
import json
import math

import numpy as np
import sqlalchemy as sa
import streamlit as st
from PIL import Image

import donnees as base

MOTIFS = ("Photo sans rapport", "Photo déjà utilisée ailleurs", "Mauvais emplacement", "Rien sur place", "Activité autorisée", "Déjà signalé", "Autre raison")
SITUATION = {"Douteux": ("🔴", "Au moins une raison sérieuse de penser à une fausse alerte."), "À vérifier": ("🟠", "Quelques points à contrôler avant de se déplacer."),
             "Rien d'anormal": ("🟢", "Aucun point suspect repéré. Cela ne prouve pas que l'alerte est vraie.")}
_meta = sa.MetaData()
ORIGINE = sa.Table("origine_photo", _meta, sa.Column("code", sa.String(12), primary_key=True), sa.Column("donnees", sa.Text, nullable=False))


@st.cache_resource(show_spinner=False)
def _creer_tables(adresse):
    """Une fois par base : si l'adresse change dans les secrets, les tables sont créées dans la nouvelle base."""
    _meta.create_all(base.moteur())
    return True


def _preparer():
    _creer_tables(base.secret("DATABASE_URL"))


def metres(a, b):
    dy, dx = (a[0] - b[0]) * 111_320, (a[1] - b[1]) * 111_320 * math.cos(math.radians(a[0]))
    return math.hypot(dx, dy)


def lire_origine(fichier, prise):
    """Avant que les données cachées soient effacées : photo prise dans l'application ou non, et son âge en jours."""
    o = {"prise": bool(prise), "age": None}
    if not prise:
        try:
            fichier.seek(0)
            e = Image.open(fichier).getexif()
            d = str(e.get_ifd(0x8769).get(36867) or "")[:10].replace(":", "-")
            o["age"] = max(0, int((np.datetime64(base._maintenant().date()) - np.datetime64(d)).astype(int))) if len(d) == 10 else None
        except Exception:
            pass
        fichier.seek(0)
    return o


def garder_origine(code, origine):
    """Rien ici ne désigne la personne : ni date exacte, ni appareil, ni deuxième position."""
    _preparer()
    with base.moteur().begin() as c:
        c.execute(ORIGINE.insert().values(code=code, donnees=json.dumps(origine)))


def oublier(code):
    _preparer()
    with base.moteur().begin() as c:
        c.execute(ORIGINE.delete().where(ORIGINE.c.code == code))


def _origines():
    _preparer()
    with base.moteur().connect() as c:
        return {l.code: json.loads(l.donnees) for l in c.execute(sa.select(ORIGINE))}


def mesurer(octets):
    """Empreinte visuelle de la photo, netteté, lumière et bandes unies au bord."""
    im = Image.open(io.BytesIO(octets)).convert("L")
    p = np.asarray(im.resize((17, 16), Image.BILINEAR), float)
    im.thumbnail((800, 800))
    g = np.asarray(im, float)
    lap = g[1:-1, 1:-1] * 4 - g[:-2, 1:-1] - g[2:, 1:-1] - g[1:-1, :-2] - g[1:-1, 2:]
    n = max(2, min(g.shape) // 100)
    # bande unie, puis changement net juste après : marge d'une capture d'écran, pas un ciel ou la mer
    bandes = sum(t[:n].std() < 3 and abs(t[:6 * n].mean(1) - t[:n].mean()).max() > 25 for t in (g, g[::-1], g.T, g.T[::-1]))
    return {"empreinte": (p[:, 1:] > p[:, :-1]).ravel(), "relief": float(p.std()), "nettete": float(lap.var()), "lumiere": float(g.mean()), "bandes": int(bandes)}


@st.cache_data(show_spinner=False, max_entries=2000)
def _mesures(code, _photo=None):
    return mesurer(_photo or base.photos(code).photo)


def meme_photo(a, b):
    return min(a["relief"], b["relief"]) > 8 and int((a["empreinte"] != b["empreinte"]).sum()) <= 26  # sur 256


def analyser(tous, miniers):
    """Ajoute à chaque signalement x["avis"], x["contre"] (points suspects) et x["pour"] (points rassurants)."""
    o, m = _origines(), {}
    for x in tous:
        try:
            m[x["code"]] = _mesures(x["code"])
        except Exception:  # dossier supprimé entre-temps ou photo illisible
            m[x["code"]] = None
    for x in tous:
        fort, moyen, pour, q, k = [], [], [], o.get(x["code"], {}), m[x["code"]]
        jumeaux = [y for y in tous if y is not x and k and m[y["code"]] and not (x["fictif"] and y["fictif"]) and meme_photo(k, m[y["code"]])]
        nom = "Vidéo" if q.get("video") else "Photo"
        if jumeaux:
            fort.append("Même photo que " + ", ".join(y["code"] for y in jumeaux[:4]) + ".")
        if x["region"].startswith("Hors"):
            fort.append("Emplacement hors du Sénégal.")
        if (d := q.get("ecart")) is not None:
            (fort if d > 5000 else moyen if d > 1000 else pour).append(
                f"La photo a été prise à {d / 1000:.0f} km de l'emplacement indiqué." if d > 1000 else "La position contenue dans la photo correspond à l'emplacement indiqué.")
        if q.get("satellite"):
            pour.append("Changement vu sur deux images satellite récentes. À confirmer sur place.")
        elif q.get("prise"):
            pour.append("Photo prise dans l'application, au moment du signalement.")
        elif q.get("age") is not None:
            (moyen if q["age"] > 30 else pour).append(f"{nom} prise il y a {q['age']} jours." if q["age"] > 1 else f"{nom} prise la veille ou le jour même.")
        elif q:
            moyen.append(f"{nom} importée, sans date : elle peut venir d'internet ou d'une messagerie.")
        if q.get("precision", 0) > 1000:
            moyen.append(f"Position peu précise : à {q['precision'] / 1000:.0f} km près.")
        if k and k["bandes"]:
            moyen.append("Bande unie au bord de l'image : il peut s'agir d'une capture d'écran.")
        if k and k["lumiere"] < 30:
            moyen.append("Photo très sombre.")
        elif k and k["nettete"] < 15 and not q.get("satellite"):
            moyen.append("Photo floue ou presque vide.")
        pres = [y for y in tous if y is not x and y not in jumeaux and metres((x["lat"], x["lon"]), (y["lat"], y["lon"])) <= 1000]
        if sum(abs((x["recu"] - y["recu"]).total_seconds()) <= 1800 for y in pres) >= 2:
            moyen.append("Plusieurs signalements au même endroit en moins de 30 minutes : peut-être la même personne.")
        elif pres:
            pour.append(f"{len(pres)} autre{'s' if len(pres) > 1 else ''} signalement{'s' if len(pres) > 1 else ''} à moins de 1 km, avec une photo différente.")
        s = max((v for _, v in x["indices"]), default=0)
        if x["nature"] in miniers:
            if not s:
                if not q.get("satellite"):
                    moyen.append("Le modèle n'a trouvé aucun indice. Il en manque souvent : regardez la photo.")
            elif s >= .5:
                pour.append(f"Le modèle a trouvé un indice (score {s * 100:.0f} / 100).")
        x["contre"], x["pour"] = fort + moyen, pour
        x["avis"] = "Douteux" if fort else "À vérifier" if moyen else "Rien d'anormal"
