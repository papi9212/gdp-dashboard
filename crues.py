"""Inondations dans le temps avec les images gratuites Sentinel-2 (10 m par pixel) : où l'eau est venue, où elle est partie, où elle est restée.

Pour chaque période, trois images claires au plus votent pixel par pixel. Règles réglées à l'œil sur huit lieux du Sénégal (2017 à 2026)."""
from datetime import datetime, timedelta, timezone

import cv2
import numpy as np

import veille

MINI = 5  # pixels de 100 m² : plus petite zone gardée
UTC = timezone.utc


def periodes(jour=None):
    """{nom: (début, fin)}, de la plus ancienne à la plus récente. Octobre : fin des pluies, quand le ciel redevient clair."""
    j = jour or datetime.now(UTC)
    r = []
    for a in range(2017, j.year + 1):
        r += [(f"Saison sèche {a}", datetime(a, 3, 1, tzinfo=UTC), datetime(a, 5, 31, tzinfo=UTC)), (f"Fin des pluies {a}", datetime(a, 9, 20, tzinfo=UTC), datetime(a, 10, 31, tzinfo=UTC))]
    r = [x for x in r if x[2] < j]
    return {n: (d, f) for n, d, f in r + [("Maintenant", j - timedelta(days=60), j)]}


def _eau(b):
    """Eau libre, claire, boueuse ou sombre. L'eau absorbe l'infrarouge moyen ; la ville et le sable le renvoient."""
    _, _, r, n, s1, s2 = b
    ville = np.median(s1[s1 > .15]) if (s1 > .15).any() else .3
    return ((s1 < min(.12, .4 * ville)) & ((n - r) / (n + r + 1e-4) < .35)) | ((n < .15) & (s1 < .13) & (s2 < .10) & (s1 < .45 * ville))


def resumer(images):
    """Réunit les images d'une période. images : [(date, bandes (6, n, n), visible)]."""
    voile = [float(np.percentile(b[0], 5)) for _, b, _ in images]  # la brume éclaircit surtout le bleu
    images = [i for i, v in zip(images, voile) if v <= min(voile) + .06]
    # l'eau boueuse est parfois prise pour un nuage par le satellite : un nuage est clair en infrarouge moyen, pas elle
    vus = np.stack([m | ((b[4] < .12) & (b[2] > .12)) for _, b, m in images])
    votes = np.stack([_eau(b) for _, b, _ in images]) & vus
    bandes = np.stack([np.where(v, b, np.nan) for (_, b, _), v in zip(images, vus)])
    vu = vus.any(0)
    bandes[:, :, ~vu] = np.stack([b for _, b, _ in images])[:, :, ~vu]
    b = np.nanmedian(bandes, 0)
    return {"eau": votes.sum(0) * 2 >= np.maximum(vus.sum(0), 1), "vu": vu, "ndvi": (b[3] - b[2]) / (b[3] + b[2] + 1e-4), "sombre": b[4] < .27,
            "rvb": np.stack([b[2], b[1], b[0]], -1), "dates": [i[0] for i in images]}


def telecharger(lat, lon, metres, debut, fin, tuile=None):
    """Résumé d'une période, ou None si aucune image claire."""
    i = veille.images_claires(lat, lon, metres, debut, fin, 3, tuile)
    return (resumer(veille.charger(i, lat, lon, metres)) | {"tuile": i[0][0]["id"].split("_")[1]}) if i else None


def _propre(m):
    m = cv2.morphologyEx(m.astype("uint8"), cv2.MORPH_OPEN, np.ones((2, 2), "uint8"))
    n, num, st, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    return np.isin(num, [k for k in range(1, n) if st[k, cv2.CC_STAT_AREA] >= MINI])


def comparer(a, b):
    """{« venue », « partie », « restee », « plantes »} : masques de 10 m par pixel. « plantes » : eau à une date, plantes à l'autre, donc impossible de conclure."""
    vu = a["vu"] & b["vu"]
    plantes = lambda p: (p["ndvi"] > .35) & p["sombre"]
    gagne, perdu = b["eau"] & ~a["eau"] & vu, a["eau"] & ~b["eau"] & vu
    return {"venue": _propre(gagne & ~plantes(a)), "partie": _propre(perdu & ~plantes(b)), "restee": _propre(a["eau"] & b["eau"]),
            "plantes": _propre((gagne & plantes(a)) | (perdu & plantes(b)))}


def suspect(a, b):
    """Vrai si presque toute l'eau disparaît d'un coup : souvent un reflet du soleil ou de la brume, pas un vrai retrait."""
    x, y = a["eau"].sum(), b["eau"].sum()
    return max(x, y) > 500 and min(x, y) < .15 * max(x, y)


def couleurs(*resumes):
    """Images en couleurs naturelles, avec le même contraste."""
    r = []
    for x in resumes:
        v = x["rvb"]
        bas, haut = np.percentile(v, 1), np.percentile(v, 99)
        r.append((np.clip((v - bas) / max(haut - bas, .02), 0, 1) ** .8 * 255).astype("uint8"))
    return r
