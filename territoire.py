"""Ce qui est propre au Sénégal : régions, natures des signalements, services et priorité."""
import json
from functools import lru_cache
from pathlib import Path

SECOURS = "gendarmerie **123** ou **800 00 20 20** (numéro vert), pompiers **18**."
_MINES, _ENV, _BOIS = "Gendarmerie, service des mines", "Environnement (DREEC)", "Eaux et Forêts"
NATURES = {"Puits ou trous": (":material/trip_origin:", _MINES), "Dragues ou machines": (":material/precision_manufacturing:", _MINES),
           "Eau trouble ou poissons morts": (":material/water_drop:", _ENV), "Produits chimiques": (":material/science:", _ENV),
           "Arbres coupés": (":material/forest:", _BOIS), "Feu de brousse": (":material/local_fire_department:", _BOIS), "Inondation": (":material/flood:", "Service inondation, cadastre"), "Avancée de la mer": (":material/waves:", "Service inondation, cadastre"), "Autre": (":material/more_horiz:", "À déterminer")}
_ANCIENNES = {"Machines ou matériel": _MINES, "Pollution de l'eau": _ENV}
ORPAILLAGE = ("Puits ou trous", "Dragues ou machines", "Autre")
TOUCHES = {"Eau de boisson": ":material/water_full:", "Jardins ou champs": ":material/potted_plant:", "Bétail": ":material/pets:", "Pêche": ":material/phishing:",
           "École ou poste de santé": ":material/local_hospital:", "Personnes en danger": ":material/emergency:"}
_GRAVES = ("Personnes en danger", "Eau de boisson", "École ou poste de santé")


def service(nature):
    return NATURES[nature][1] if nature in NATURES else _ANCIENNES.get(nature, "À déterminer")


def priorite(x):
    """Règle simple et visible : 2 points par enjeu grave, 1 par autre enjeu, 1 pour des machines ou des produits, 1 si d'autres signalements sont proches."""
    raisons = [t.lower() for t in x["touches"]]
    n = sum(2 if t in _GRAVES else 1 for t in x["touches"])
    if x["nature"] in ("Dragues ou machines", "Machines ou matériel", "Produits chimiques"):
        n += 1
        raisons.append(x["nature"].lower())
    if x["pres"]:
        n += 1
        raisons.append("autres signalements proches")
    return ("Haute" if n >= 3 or "Personnes en danger" in x["touches"] else "Moyenne" if n else "Normale"), raisons


@lru_cache
def _regions():
    return json.loads((Path(__file__).parent / "regions.json").read_text("utf-8"))


def _dedans(x, y, anneau):
    r, j = False, len(anneau) - 1
    for i in range(len(anneau)):
        (a, b), (c, d) = anneau[i], anneau[j]
        if (b > y) != (d > y) and x < (c - a) * (y - b) / (d - b) + a:
            r = not r
        j = i
    return r


def vue_depart(agent):
    """Carte au départ : la région de l'agent si on la connaît, sinon tout le Sénégal."""
    a = _regions().get((agent or {}).get("brigade") or "")
    if not a:
        return {"lat": 14.4974, "lon": -14.4524, "zoom": 7}
    pts = [p for b in a for p in b]
    x, y = [p[0] for p in pts], [p[1] for p in pts]
    return {"lat": (min(y) + max(y)) / 2, "lon": (min(x) + max(x)) / 2, "zoom": 9}


@lru_cache(4096)
def region(lat, lon):
    """Région administrative (limites simplifiées de Natural Earth), ou None hors du Sénégal."""
    return next((n for n, p in _regions().items() if any(_dedans(lon, lat, a) for a in p)), None)
