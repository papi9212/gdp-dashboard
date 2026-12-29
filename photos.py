"""Vraies photos du Sénégal (Wikimedia Commons, licences libres). Le serveur les télécharge une fois : le visiteur ne contacte pas d'autre site."""
import io
from urllib.parse import quote

import requests
import streamlit as st
from PIL import Image

from commun import EXEMPLES

# clé : fichier, auteur, licence, légende, image de secours
PHOTOS = {
    "heros": ("Le nouveau embouchure de Saint-Louis situant au Parc National de la Langue de Barbarie (PNLB) 09.jpg", "6artphotographie", "CC BY-SA 4.0", "Embouchure de la Langue de Barbarie", "vignette_mer.jpg"),
    "citoyen": ("Pirogue al bourakh sur la baie de Hann, Dakar Sénégal.jpg", "Tbo47", "CC BY 4.0", "Pirogue peinte, baie de Hann", "vignette_mer.jpg"),
    "eaux_forets": ("Baobab forest senegal.JPG", "Manuel.flury", "CC BY-SA 3.0", "Forêt de baobabs", "vignette_bois.jpg"),
    "brigade": ("DindefeloView.jpg", "Dorothy Voorhees", "CC BY-SA 2.0", "Dindéfélo, région de Kédougou", "vignette_orpaillage.jpg"),
    "cadastre": ("Dakar Roofs - Close (5651034997).jpg", "Jeff Attaway", "CC BY 2.0", "Toits de Dakar vus du ciel", "vignette_maisons.jpg"),
    "inondation": ("Dakar-Beach.jpg", "Jeff Attaway", "CC BY 2.0", "Plage de Dakar vue du ciel", "vignette_inondation.jpg"),
    "ministere": ("Dakar Senegal - Looking North (5274051599).jpg", "Jeff Attaway", "CC BY 2.0", "La corniche de Dakar", "ouakam_2022.jpg")}
LICENCES = {"CC BY-SA 4.0": "by-sa/4.0", "CC BY 4.0": "by/4.0", "CC BY-SA 3.0": "by-sa/3.0", "CC BY-SA 2.0": "by-sa/2.0", "CC BY 2.0": "by/2.0"}


@st.cache_data(show_spinner=False, max_entries=20)
def _telecharger(nom, largeur, rapport):
    r = requests.get(f"https://commons.wikimedia.org/wiki/Special:FilePath/{quote(nom)}", params={"width": largeur}, timeout=12,
                     headers={"User-Agent": "these-drones-senegal/1.0 (https://github.com/papi9212/gdp-dashboard)"})
    r.raise_for_status()
    return _cadrer(Image.open(io.BytesIO(r.content)), rapport, largeur)


def _cadrer(im, rapport, largeur=1280, haut=.5):
    im = im.convert("RGB")
    w, h = im.size
    if w / h > rapport:
        n = round(h * rapport)
        im = im.crop(((w - n) // 2, 0, (w - n) // 2 + n, h))
    else:
        n = round(w / rapport)
        im = im.crop((0, round((h - n) * haut), w, round((h - n) * haut) + n))
    im.thumbnail((1280, 1280) if rapport >= 1.5 and largeur > 1000 else (640, 640))
    b = io.BytesIO()
    im.save(b, "WEBP", quality=80, method=6)
    return b.getvalue()


def photo(cle, rapport=1.5):
    """Octets WebP. Sans réseau : un dessin de l'application."""
    nom, *_, secours = PHOTOS[cle]
    try:
        return _telecharger(nom, 1280 if cle in ("heros", "citoyen") else 960, rapport)
    except (requests.RequestException, OSError):
        return _cadrer(Image.open(EXEMPLES / secours), rapport)


def credits():
    return " · ".join(f"[{legende}](https://commons.wikimedia.org/wiki/File:{quote(nom.replace(' ', '_'))}), {auteur}, [{lic}](https://creativecommons.org/licenses/{LICENCES[lic]}/)"
                      for nom, auteur, lic, legende, _ in PHOTOS.values()) + ". Photos recadrées."
