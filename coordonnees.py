"""Lire des coordonnées tapées à la main : degrés décimaux, degrés-minutes-secondes ou UTM (mètres)."""
import re

from rasterio.warp import transform

SENEGAL = (12.0, 17.0, -18.0, -11.0)
AIDE = "Exemples : 14.7930, -17.2830 ; 14°47'35\"N 17°16'59\"W ; 28N 254000 1636500 (UTM)."


def _dans(lat, lon):
    return SENEGAL[0] <= lat <= SENEGAL[1] and SENEGAL[2] <= lon <= SENEGAL[3]


def est_coordonnees(t):
    """Vrai si le texte ressemble à des coordonnées, pas à un nom de lieu."""
    return len(re.findall(r"\d+", t)) >= 2 and not re.search(r"[a-zà-ÿ]{3,}", re.sub(r"(?i)latitude|longitude|lat|lon|utm|nord|ouest|est|sud", "", t).lower())


def lire(texte):
    """(latitude, longitude), ou None si le texte n'est pas compris ou si le point est hors du Sénégal."""
    t = re.sub(r"(?i)latitude|longitude|lat\b|lon\b|utm|[:=]", " ", texte.strip())
    t = re.sub(r"(?i)nord", "N", re.sub(r"(?i)ouest", "W", re.sub(r"(?i)\best\b", "E", t))).replace("’", "'").replace("′", "'").replace("″", '"').replace("''", '"').replace("−", "-").replace("º", "°")
    t = re.sub(r"(?<=[\d\s\"'°])[oO]\b", "W", t)
    if "°" not in t and "," in t and "." not in t and len(re.findall(r"\d+,\d+", t)) == 2:
        t = re.sub(r"(\d),(\d)", r"\1.\2", t)  # virgule décimale : 14,793 ; -17,283
    if re.match(r"\s*[NSEWnsew]\s*\d", t):  # lettre devant : N14.793 W17.283
        t = re.sub(r"([NSEWnsew])\s*([^NSEWnsew]+)", r"\2\1 ", t)
    # UTM : zone facultative (28N par défaut), puis Est et Nord en mètres
    z = re.search(r"\b(28|29)\s*[NnPp]?\b", t)
    grands = [float(n) for n in re.findall(r"\d{6,7}(?:\.\d+)?", t)]
    if len(grands) == 2:
        est, nord = sorted(grands)
        if not (1e5 <= est <= 9e5 and 1.3e6 <= nord <= 1.9e6):
            return None
        (lon,), (lat,) = transform(f"EPSG:326{z.group(1) if z else 28}", "EPSG:4326", [est], [nord])
        return (lat, lon) if _dans(lat, lon) else None
    v = []
    for s, d, m, sec, c in re.findall(r"([-+]?)(\d{1,3}(?:\.\d+)?)\s*°?\s*(?:(\d{1,2}(?:\.\d+)?)\s*'\s*)?(?:(\d{1,2}(?:\.\d+)?)\s*\"\s*)?([NSEWnsew]?)", t):
        x = float(d) + float(m or 0) / 60 + float(sec or 0) / 3600
        v.append((-x if s == "-" or c.upper() in ("S", "W") else x, c.upper()))
    if len(v) != 2:
        return None
    (a, ca), (b, _) = v
    lat, lon = (b, a) if ca in ("E", "W") or abs(a) < 20 and not _dans(a, -abs(b)) and _dans(b, -abs(a)) else (a, b)
    lon = -abs(lon)  # tout le Sénégal est à l'ouest : un signe moins oublié est corrigé
    return (lat, lon) if _dans(lat, lon) else None


def utm(lat, lon):
    """« 28N 254000 1636500 »."""
    z = 29 if lon >= -12 else 28
    (x,), (y,) = transform("EPSG:4326", f"EPSG:326{z}", [lon], [lat])
    return f"{z}N {x:.0f} {y:.0f}"
