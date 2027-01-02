"""Lance le calcul de l'orthophoto dans un programme séparé, un seul à la fois, et prépare les fichiers à télécharger."""
import io
import json
import os
import pickle
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import numpy as np
import rasterio
import streamlit as st
from PIL import Image
from rasterio.transform import from_bounds

LIMITE = 900  # secondes


@st.cache_resource(show_spinner=False)
def _verrou():
    return threading.Lock()


class Occupe(Exception):
    pass


class Echec(Exception):
    pass


def lancer(photos, avance):
    """photos : {nom: octets}. avance(part, texte) est appelé pendant le calcul."""
    v = _verrou()
    if not v.acquire(blocking=False):
        raise Occupe
    p = None
    try:
        with tempfile.TemporaryDirectory(prefix="ortho_") as d:
            for i, o in enumerate(photos.values()):
                (Path(d) / f"{i}.jpg").write_bytes(o)
            (Path(d) / "noms.json").write_text(json.dumps(list(photos)))
            erreurs = open(Path(d) / "erreurs.txt", "w+")
            p = subprocess.Popen([sys.executable, str(Path(__file__).parent / "mosaique.py"), d], stdout=subprocess.PIPE, stderr=erreurs, text=True,
                                 env={**os.environ, "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1", "MALLOC_ARENA_MAX": "2"})
            minuteur = threading.Timer(LIMITE, p.kill)
            minuteur.start()
            try:
                for ligne in p.stdout:
                    x = json.loads(ligne)
                    if "echec" in x:
                        raise Echec(x["echec"])
                    if "part" in x:
                        avance(x["part"], x["texte"])
            finally:
                minuteur.cancel()
            p.wait(timeout=20)
            f = Path(d) / "resultat.pkl"
            if not f.exists():
                erreurs.seek(0)
                print("orthophoto :", p.returncode, erreurs.read()[-1500:], file=sys.stderr)
                raise Echec("Le calcul s'est arrêté : il y a sans doute trop de photos pour ce serveur. Essayez avec moins de photos.")
            return pickle.loads(f.read_bytes())  # écrit par notre propre programme
    finally:
        if p and p.poll() is None:
            p.kill()
        v.release()


def geotiff(image, coins, vide=False):
    """GeoTIFF compressé (EPSG:4326). coins : haut gauche, haut droit, bas gauche, bas droit."""
    h, w = image.shape[:2]
    (n, o), (_, e), (s, _) = coins[0], coins[1], coins[2]
    with rasterio.MemoryFile() as mem:
        with mem.open(driver="GTiff", height=h, width=w, count=3, dtype="uint8", crs="EPSG:4326", transform=from_bounds(o, s, e, n, w, h),
                      compress="JPEG", photometric="YCBCR", tiled=True, jpeg_quality=88, **({"nodata": 0} if vide else {})) as t:
            t.write(image.transpose(2, 0, 1))
        return mem.read()


def rectangle(plein):
    """Plus grand rectangle sans bord noir : (ligne 0, ligne 1, colonne 0, colonne 1)."""
    k = max(1, max(plein.shape) // 400)
    p = plein[:plein.shape[0] // k * k, :plein.shape[1] // k * k].reshape(plein.shape[0] // k, k, plein.shape[1] // k, k).min((1, 3))
    haut, mieux = np.zeros(p.shape[1], int), (0, 0, 0, 0, 0)
    for l in range(p.shape[0]):
        haut = np.where(p[l] > 0, haut + 1, 0)
        pile = []
        for c in range(p.shape[1] + 1):
            h, deb = (haut[c] if c < p.shape[1] else 0), c
            while pile and pile[-1][1] >= h:
                deb, hh = pile.pop()
                if hh * (c - deb) > mieux[0]:
                    mieux = (hh * (c - deb), l - hh + 1, l + 1, deb, c)
            pile.append((deb, h))
    return tuple(int(x * k) for x in mieux[1:])


def coins_coupes(r, l0, l1, c0, c1):
    h, w = r["plein"].shape
    (n, o), (_, e), (s, _) = r["coins"][0], r["coins"][1], r["coins"][2]
    la, lo = (lambda l: n + (s - n) * l / h), (lambda c: o + (e - o) * c / w)
    return [(la(l), lo(c)) for l in (l0, l1) for c in (c0, c1)]


def jpg(image, cote=1800):
    f, im = io.BytesIO(), Image.fromarray(image)
    im.thumbnail((cote, cote))
    im.save(f, "JPEG", quality=86)
    return f.getvalue()


# ---------- Passage vers les outils d'analyse ----------
def recue(outil):
    """L'orthophoto envoyée à cet outil, sous la forme d'un fichier importé, ou None."""
    o = st.session_state.get("ortho_prete")
    if not o or o[0] != outil:
        return None
    a, b = st.columns([4, 1], vertical_alignment="center")
    a.caption("Image utilisée : la photo satellite du lieu choisi." if o[3] else "Image utilisée : votre orthophoto.")
    if b.button("Retirer", key="ortho_retirer", width="stretch"):
        st.session_state.pop("ortho_prete")
        st.rerun()
    f = io.BytesIO(o[1])
    f.name, f.file_id = "photo_satellite.tif" if o[3] else "orthophoto.tif", o[2]
    return f


def donner(outil, octets, satellite=False):
    st.session_state.ortho_prete = (outil, octets, f"ortho{time.time()}", satellite)
