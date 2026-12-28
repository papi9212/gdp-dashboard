"""Contrôle parcelle par parcelle : part bâtie vue sur l'image, comparée au statut déclaré."""
import json

import numpy as np
import streamlit as st
from PIL import Image, ImageDraw

from commun import EXEMPLES, Exemple, analyser, coins_du_fichier, lire_image, png, pourcent, rapport, superposer
from outils import fichier_csv

MAXI = 2000
COULEUR = {"À contrôler": (214, 30, 40), "Cohérent": (20, 130, 70), "Incertain": (240, 150, 20), "Sans déclaration": (40, 90, 200)}


def _vers_pixels(coins, w, h):
    """Fonction (lon, lat) -> pixel, à partir des trois premiers coins (haut gauche, haut droit, bas gauche)."""
    (a, b), (c, d), (e, f) = coins[:3]
    m = np.linalg.inv(np.array([[d - b, f - b], [c - a, e - a]], float))
    return lambda p: (np.array([[q[0] - b, q[1] - a] for q in p], float) @ m.T) * [w, h]


def _polygones(g):
    return [] if not g else [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"] if g["type"] == "MultiPolygon" else []


def _lire(p, *noms):
    p = {str(k).lower(): v for k, v in (p or {}).items()}
    return next((str(p[n]).strip() for n in noms if p.get(n) not in (None, "")), "")


def _declare(t):
    t = t.lower().replace("â", "a").replace("_", " ")
    return "" if not t else "Non bâti" if t.startswith(("non", "nu", "vide")) else "Bâti" if t.startswith(("bati", "construit")) else ""


def controler(classes, geo, coins, statut):
    h, w = classes.shape
    px, lignes, formes = _vers_pixels(coins, w, h), [], []
    for k, f in enumerate(geo["features"][:MAXI], 1):
        polys = [[px(a) for a in p] for p in _polygones(f.get("geometry"))]
        if not polys:
            continue
        tous = np.concatenate([p[0] for p in polys])
        x0, y0 = np.floor(tous.min(0)).astype(int)
        x1, y1 = np.ceil(tous.max(0)).astype(int) + 1
        num, dec = _lire(f.get("properties"), "nicad", "numero", "id") or str(k), _declare(_lire(f.get("properties"), "statut", "declare", "usage"))
        ligne = {"NICAD ou numéro": num, "Déclaré": dec or "Inconnu"}
        if x0 < -2 or y0 < -2 or x1 > w + 3 or y1 > h + 3:
            lignes.append(ligne | {"Vu sur l'image": "", "Part bâtie": "", "Avis": "Hors de l'image", "Fiabilité": ""})
            formes.append(None)
            continue
        m = Image.new("1", (int(x1 - x0), int(y1 - y0)))
        d = ImageDraw.Draw(m)
        for p in polys:
            for i, a in enumerate(p):
                d.polygon([tuple(q) for q in a - [x0, y0]], fill=0 if i else 1)
        m = np.array(m)
        ys, xs = np.nonzero(m)
        ys, xs = np.clip(ys + y0, 0, h - 1), np.clip(xs + x0, 0, w - 1)
        if len(ys) < 30:
            lignes.append(ligne | {"Vu sur l'image": "", "Part bâtie": "", "Avis": "Trop petite sur l'image", "Fiabilité": ""})
            formes.append(None)
            continue
        part = float((classes[ys, xs] == 0).mean())
        vu = statut(part)
        avis = "Incertain" if vu == "Incertain" else "Sans déclaration" if not dec else "Cohérent" if vu == dec else "À contrôler"
        lignes.append(ligne | {"Vu sur l'image": vu, "Part bâtie": pourcent(part), "Avis": avis, "Fiabilité": {"Non bâti": "Bonne", "Bâti": "Moyenne"}.get(vu, "Faible")})
        formes.append((polys, avis))
    return lignes, formes


def page_parcelles(statut, limites):
    st.write("Pour une commune ou un agent du cadastre : comparez ce qui est **déclaré** avec ce qui est **visible** sur l'image, parcelle par parcelle.")
    a, b = st.columns(2)
    f1 = a.file_uploader("Orthophoto géoréférencée (GeoTIFF)", ["tif", "tiff"], key="parc_i")
    f2 = b.file_uploader("Parcelles (GeoJSON)", ["geojson", "json"], key="parc_g", help="Depuis QGIS : Exporter, format GeoJSON, projection EPSG:4326. "
                         "Champs lus : « nicad » (ou « numero », « id ») et « statut » (« bâti » ou « non bâti »).")
    S = st.session_state
    if f1 or f2:
        S.parc_exemple = False
    if S.get("parc_exemple"):
        c, d = st.columns([4, 1], vertical_alignment="center")
        c.caption("Exemple affiché : image d'Ouakam (Google Earth), avec des parcelles, des numéros, des statuts et des coordonnées **inventés**.")
        if d.button("Retirer l'exemple", key="parc_x", width="stretch"):
            S.parc_exemple = False
            st.rerun()
        f1, geo = Exemple("ouakam_2022.jpg"), json.loads((EXEMPLES / "parcelles_fictives.geojson").read_text("utf-8"))
        coins = geo["coins"]
    elif not (f1 and f2):
        if f1 or f2:
            st.info("Il faut les deux fichiers : l'orthophoto et les parcelles.")
        elif st.button("Essayer avec des parcelles fictives", type="primary", icon=":material/play_arrow:"):
            S.parc_exemple = True
            st.rerun()
        return
    else:
        coins = coins_du_fichier(f1)
        if not coins:
            st.error("Cette image n'a pas de coordonnées. Exportez un GeoTIFF géoréférencé.")
            return
        try:
            geo = json.loads(f2.getvalue().decode("utf-8-sig"))
            pts = [q for f in geo["features"] for p in _polygones(f.get("geometry")) for q in p[0]]
            if not pts:
                raise ValueError
        except (ValueError, KeyError, TypeError, IndexError, AttributeError):
            st.error("Ce fichier n'est pas un GeoJSON de parcelles (polygones).")
            return
        if any(abs(q[0]) > 180 or abs(q[1]) > 90 for q in pts[:200]):
            st.error("Les coordonnées ne sont pas en degrés. Exportez les parcelles en EPSG:4326.")
            return
        if len(geo["features"]) > MAXI:
            st.warning(f"Seules les {MAXI} premières parcelles sont lues.")
    image = lire_image(f1)
    classes = analyser("bati.onnx", image, False)
    lignes, formes = controler(classes, geo, coins, statut)
    if not any(formes):
        st.warning("Aucune parcelle ne tombe entièrement dans l'image. Vérifiez que les deux fichiers couvrent la même zone.")
        return
    rendu = Image.fromarray(superposer(image, classes, [[214, 40, 40], [225, 214, 180]], [0]))
    d, e = ImageDraw.Draw(rendu), max(3, rendu.width // 300)
    for f in formes:
        if f:
            for p in f[0]:
                d.line([tuple(q) for q in p[0]] + [tuple(p[0][0])], fill=COULEUR[f[1]], width=e, joint="curve")
    rendu = np.array(rendu)
    ordre = ["À contrôler", "Incertain", "Sans déclaration", "Cohérent"]
    lignes.sort(key=lambda l: ordre.index(l["Avis"]) if l["Avis"] in ordre else 9)
    n = lambda s: sum(l["Avis"] == s for l in lignes)
    c = st.columns(3)
    c[0].metric("Parcelles à contrôler", n("À contrôler"), border=True, help="Le statut déclaré et l'image ne disent pas la même chose.")
    c[1].metric("Incertaines", n("Incertain"), border=True)
    c[2].metric("Cohérentes", n("Cohérent"), border=True)
    st.image(rendu, "Contour rouge = à contrôler, orange = incertain, vert = cohérent, bleu = sans déclaration. En rouge clair : le bâti vu par le modèle.", width="stretch")
    st.dataframe(lignes, hide_index=True)
    a, b, c = st.columns(3)
    with a:
        rapport("controle_parcelles.pdf", "Contrôle des parcelles", [(rendu, "Parcelles et bâti vu par le modèle")],
                [(k, n(k)) for k in ordre] + [(l["NICAD ou numéro"], f"déclaré {l['Déclaré'].lower()}, vu {l["Vu sur l'image"].lower()}") for l in lignes[:14] if l["Avis"] == "À contrôler"],
                limites, "parc_pdf")
    b.download_button("Liste de visite (CSV)", fichier_csv([l | {"Constaté sur place": ""} for l in lignes]), "controle_parcelles.csv", "text/csv", on_click="ignore", width="stretch")
    c.download_button("Carte (PNG)", png(rendu), "controle_parcelles.png", "image/png", on_click="ignore", width="stretch")
    st.info("**Sur 100 terrains vraiment vides, le modèle peut en voir 25 à 40 comme bâtis** (mesuré sur une seule image de Yeumbeul). "
            "Une parcelle déclarée « non bâti » et vue « bâti » doit donc toujours être visitée. À l'inverse, « non bâti » est juste dans 96 % des cas.", icon=":material/lightbulb:")
    st.caption("Le modèle confond parfois le sable et les maisons : une parcelle « à contrôler » est une visite à prévoir, pas une fraude. " + limites)
