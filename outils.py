"""Fonctions communes aux trois applications."""
import csv
import io
from pathlib import Path

import numpy as np
import onnxruntime as ort
import rasterio
import streamlit as st
from PIL import Image, ImageDraw, ImageOps
from rasterio.control import GroundControlPoint
from rasterio.transform import from_gcps
from rasterio.warp import transform as transformer
from scipy import ndimage

MODELES = Path(__file__).parent / "modeles"
COTE_MAX = 2000  # au-delà, l'image est réduite (mémoire de l'hébergement gratuit)
Image.MAX_IMAGE_PIXELS = 120_000_000


@st.cache_resource(max_entries=1)
def charger_modele(nom):
    o = ort.SessionOptions()
    o.enable_cpu_mem_arena = False  # rend la mémoire après chaque calcul (hébergement gratuit)
    o.enable_mem_pattern = False
    o.log_severity_level = 3
    return ort.InferenceSession(str(MODELES / nom), o, providers=["CPUExecutionProvider"])


def _lire_geotiff(fichier):
    """GeoTIFF 16 bits, flottant ou multibande : 3 premières bandes, contraste ramené sur 8 bits."""
    with rasterio.MemoryFile(fichier.getvalue()) as mem, mem.open() as src:
        k = min(1, COTE_MAX / max(src.width, src.height))
        bandes = [1, 2, 3] if src.count >= 3 else [1, 1, 1]
        x = src.read(bandes, out_shape=(3, max(1, round(src.height * k)), max(1, round(src.width * k))), masked=True)
        x = x.astype("float32").filled(np.nan)
    if np.isnan(x).all():
        raise ValueError("image vide")
    bas, haut = np.nanpercentile(x, 1), np.nanpercentile(x, 99)
    x = np.clip((x - bas) / max(haut - bas, 1e-6), 0, 1) * 255
    return np.nan_to_num(x).astype("uint8").transpose(1, 2, 0)


def lire_image(fichier):
    """Ouvre l'image en RGB (gris, transparence, 16 bits et multibande compris)."""
    try:
        img = Image.open(fichier)
        if img.mode.startswith(("I", "F")):
            raise ValueError("pas en 8 bits")
        img = ImageOps.exif_transpose(img).convert("RGB")
        if max(img.size) > COTE_MAX:
            img.thumbnail((COTE_MAX, COTE_MAX))
            st.info(f"Image réduite à {img.width} × {img.height} pixels pour aller plus vite.")
        return np.array(img)
    except Exception:
        try:
            return _lire_geotiff(fichier)
        except Exception:
            st.error("Impossible de lire cette image. Essayez un fichier JPG, PNG ou TIFF.")
            st.stop()


def coins_du_fichier(fichier):
    """Coins (latitude, longitude) déjà enregistrés dans un GeoTIFF, sinon None."""
    if not fichier.name.lower().endswith((".tif", ".tiff")):
        return None
    try:
        with rasterio.MemoryFile(fichier.getvalue()) as mem, mem.open() as src:
            if not src.crs or src.transform.is_identity:
                return None
            pts = [src.transform * p for p in ((0, 0), (src.width, 0), (0, src.height), (src.width, src.height))]
            lon, lat = transformer(src.crs, "EPSG:4326", [p[0] for p in pts], [p[1] for p in pts])
            return list(zip(lat, lon))
    except Exception:
        return None


def largeur_metres(coins):
    """Longueur du bord supérieur de l'image."""
    (a, b), (c, d) = coins[0], coins[1]
    m = 111_320
    return float(np.hypot((c - a) * m, (d - b) * m * np.cos(np.radians(a))))


def segmenter(session, image, taille, pas, lot=8, classe=None):
    """Découpe l'image en tuiles, prédit, puis fait la moyenne des recouvrements."""
    h, w = image.shape[:2]
    H, W = max(h, taille), max(w, taille)
    im = np.pad(image, ((0, H - h), (0, W - w), (0, 0)), mode="reflect" if min(h, w) > taille // 2 else "edge")
    im = im.astype("float32")
    ys = sorted({*range(0, H - taille + 1, pas), H - taille})
    xs = sorted({*range(0, W - taille + 1, pas), W - taille})
    pos = [(y, x) for y in ys for x in xs]
    n = session.get_outputs()[0].shape[-1]
    somme = np.zeros((H, W, n), "float32")
    poids = np.zeros((H, W, 1), "float32")
    barre = st.progress(0.0, "Segmentation en cours…")
    for k in range(0, len(pos), lot):
        bloc = pos[k:k + lot]
        x = np.stack([im[a:a + taille, b:b + taille] for a, b in bloc])
        for (a, b), p in zip(bloc, session.run(None, {"x": x})[0]):
            somme[a:a + taille, b:b + taille] += p
            poids[a:a + taille, b:b + taille] += 1
        barre.progress(min(1.0, (k + lot) / len(pos)), "Segmentation en cours…")
    barre.empty()
    return (somme / poids).argmax(-1)[:h, :w] if classe is None else (somme[..., classe] / poids[..., 0])[:h, :w]


def colorer(classes, couleurs):
    return np.array(couleurs, dtype="uint8")[classes]


def legende(noms, couleurs):
    st.markdown(" &nbsp; ".join(
        f"<span style='display:inline-block;width:14px;height:14px;border:1px solid #888;"
        f"background:rgb{tuple(c)}'></span> {n}" for n, c in zip(noms, couleurs)),
        unsafe_allow_html=True)


def png(image):
    tampon = io.BytesIO()
    Image.fromarray(image).save(tampon, "PNG")
    return tampon.getvalue()


def saisir_coins(cle):
    """Coordonnées des quatre coins, conservées d'une action à l'autre."""
    noms = ["supérieur gauche", "supérieur droit", "inférieur gauche", "inférieur droit"]
    coins = []
    for i, nom in enumerate(noms):
        a, b = st.columns(2)
        lat = a.number_input(f"Latitude, coin {nom}", -90.0, 90.0, None, format="%.6f", key=f"{cle}_lat{i}")
        lon = b.number_input(f"Longitude, coin {nom}", -180.0, 180.0, None, format="%.6f", key=f"{cle}_lon{i}")
        coins.append((lat, lon))
    if any(v is None for c in coins for v in c):
        return None
    if len(set(coins)) < 4:
        st.warning("Les quatre coins doivent être différents.")
        return None
    return coins


def geotiff(image, coins):
    """GeoTIFF (EPSG:4326) calé sur les quatre coins."""
    h, w = image.shape[:2]
    pts = [(0, 0), (0, w), (h, 0), (h, w)]
    gcps = [GroundControlPoint(row=r, col=c, x=lon, y=lat) for (r, c), (lat, lon) in zip(pts, coins)]
    with rasterio.MemoryFile() as mem:
        with mem.open(driver="GTiff", height=h, width=w, count=3, dtype="uint8",
                      crs="EPSG:4326", transform=from_gcps(gcps)) as dst:
            dst.write(image.transpose(2, 0, 1))
        return mem.read()


def position(coins, x, y, w, h):
    """Latitude et longitude d'un pixel, par interpolation entre les quatre coins."""
    c = np.array(coins)
    u, v = x / w, y / h
    lat, lon = (1 - v) * ((1 - u) * c[0] + u * c[1]) + v * ((1 - u) * c[2] + u * c[3])
    return float(lat), float(lon)


def surface_pixel(coins, w, h):
    """Surface d'un pixel, en m²."""
    return largeur_metres(coins) * largeur_metres([coins[0], coins[2]]) / (w * h)


def fichier_csv(lignes):
    sur = lambda v: "'" + v if isinstance(v, str) and v[:1] in ("=", "+", "-", "@") else v  # jamais lu comme une formule par Excel
    t = io.StringIO()
    e = csv.DictWriter(t, lignes[0].keys())
    e.writeheader()
    e.writerows({k: sur(v) for k, v in l.items()} for l in lignes)
    return t.getvalue().encode("utf-8-sig")


def zones_changees(s1, s2, minimum):
    """Groupes de pixels voisins qui changent de la même façon (bâti = 0, non bâti = 1)."""
    zones = []
    for avant, apres, nom in ((1, 0, "Construction possible"), (0, 1, "Démolition possible")):
        m = ndimage.binary_opening((s1 == avant) & (s2 == apres), iterations=2)
        num, n = ndimage.label(m)
        if not n:
            continue
        tailles = np.bincount(num.ravel())
        for i in np.flatnonzero(tailles >= minimum):
            if i:
                y, x = _centre(num, i)
                zones.append((int(tailles[i]), nom, avant, apres, x, y))
    return sorted(zones, reverse=True)


def _centre(num, i):
    b = ndimage.find_objects(num, max_label=i)[i - 1]
    y, x = ndimage.center_of_mass(num[b] == i)
    return y + b[0].start, x + b[1].start


def liste_terrains(s1, s2, image, coins, noms, cle):
    """Liste des terrains à vérifier : position, statut à chaque date et changement."""
    h, w = s1.shape
    st.subheader("Terrains à vérifier")
    mini = st.slider("Ignorer les zones plus petites que (% de l'image)", 0.02, 2.0, 0.1, 0.02, key=cle + "_mini")
    zones = zones_changees(s1, s2, mini / 100 * h * w)
    if not zones:
        st.info("Aucune zone de cette taille n'a changé.")
        return
    aire = surface_pixel(coins, w, h) if coins else None
    im = Image.fromarray(image)
    d = ImageDraw.Draw(im)
    taille = max(14, w // 60)
    lignes = []
    for k, (n, nom, avant, apres, x, y) in enumerate(zones[:200], 1):
        d.ellipse([x - taille, y - taille, x + taille, y + taille], fill=(214, 40, 40) if apres == 0 else (30, 90, 200))
        d.text((x, y), str(k), fill="white", anchor="mm", font_size=taille)
        lat, lon = position(coins, x, y, w, h) if coins else ("", "")
        lignes.append({"N°": k, "Latitude": round(lat, 6) if coins else "", "Longitude": round(lon, 6) if coins else "",
                       "Statut avant": noms[avant], "Statut après": noms[apres], "Changement": nom,
                       "Surface (m²)": round(n * aire) if coins else "", "Part de l'image (%)": round(n / (h * w) * 100, 2)})
    st.image(im, f"{len(lignes)} zone(s) : rouge = construction possible, bleu = démolition possible")
    if not coins:
        st.warning("Remplissez « Géoréférencement » pour obtenir la latitude, la longitude et la surface de chaque zone.")
    st.dataframe([{a: str(b) for a, b in l.items()} for l in lignes], hide_index=True)
    st.caption("Une zone n'est pas une parcelle du cadastre. La position vient des coins de l'image : elle est approchée. "
               "Chaque ligne doit être vérifiée sur place ou dans le plan cadastral avant toute décision fiscale.")
    st.download_button("Télécharger la liste (CSV)", fichier_csv(lignes), "terrains_a_verifier.csv", "text/csv")


def comparer(titres, segmenteur, noms, couleurs, cle, terrains=False):
    """Page commune : segmenter deux dates et montrer les changements."""
    a, b = st.columns(2)
    f1 = a.file_uploader(titres[0], ["tif", "tiff", "png", "jpg", "jpeg"], key=cle + "1")
    f2 = b.file_uploader(titres[1], ["tif", "tiff", "png", "jpg", "jpeg"], key=cle + "2")
    with st.expander("Géoréférencement (facultatif)"):
        coins = saisir_coins(cle)
    if not (f1 and f2):
        st.info("Ajoutez deux images de la même zone, prises à deux dates.")
        return
    coins = coins or coins_du_fichier(f2)
    i1, i2 = lire_image(f1), lire_image(f2)
    if i1.shape != i2.shape:
        r1, r2 = i1.shape[1] / i1.shape[0], i2.shape[1] / i2.shape[0]
        if abs(r1 - r2) / r1 > 0.03:
            st.error("Les deux images n'ont pas le même cadrage : la comparaison serait fausse.")
            return
        i2 = np.array(Image.fromarray(i2).resize((i1.shape[1], i1.shape[0])))
    s1, s2 = segmenteur(i1), segmenteur(i2)
    c1, c2 = colorer(s1, couleurs), colorer(s2, couleurs)
    a, b = st.columns(2)
    a.image(i1, "Première date")
    b.image(i2, "Deuxième date")
    a.image(c1, "Première date, segmentée")
    b.image(c2, "Deuxième date, segmentée")
    legende(noms, couleurs)
    diff = s1 != s2
    carte = (i2 * 0.35).astype("uint8")
    carte[diff] = c2[diff]
    st.subheader(f"Pixels qui changent de classe : {diff.mean() * 100:.1f} %")
    st.image(carte, "Changements, dans la couleur de la nouvelle classe")
    hectares = surface_pixel(coins, s1.shape[1], s1.shape[0]) * s1.size / 10_000 if coins else None
    lignes = [{"De": noms[i], "Vers": noms[j], "Part de l'image (%)": round(float(((s1 == i) & (s2 == j)).mean() * 100), 2)}
              | ({"Surface (ha)": round(float(((s1 == i) & (s2 == j)).mean() * hectares), 2)} if coins else {})
              for i in range(len(noms)) for j in range(len(noms)) if i != j and ((s1 == i) & (s2 == j)).any()]
    st.dataframe(sorted(lignes, key=lambda x: -x["Part de l'image (%)"]), hide_index=True)
    st.caption("Une partie des changements peut venir d'erreurs du modèle ou d'un décalage entre les images.")
    a, b = st.columns(2)
    a.download_button("Télécharger les changements (PNG)", png(carte), "changements.png", "image/png")
    if coins:
        b.download_button("Télécharger le GeoTIFF", geotiff(carte, coins), "changements.tif", "image/tiff")
    a.download_button("Première date segmentée (PNG)", png(c1), "date_1_segmentee.png", "image/png")
    b.download_button("Deuxième date segmentée (PNG)", png(c2), "date_2_segmentee.png", "image/png")
    if terrains:
        liste_terrains(s1, s2, i2, coins, noms, cle)
