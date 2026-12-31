"""Calcul d'un plan de vol photo : lignes parallèles, photos, batteries, contrôles et fichiers pour les applications de pilotage."""
import csv
import io
import re
import time
import zipfile
from math import asin, atan2, ceil, cos, degrees, floor, radians, sin, sqrt
from xml.sax.saxutils import escape

import numpy as np

# largeur et longueur au sol (m) pour 1 m de hauteur, pixels en largeur, secondes entre deux photos, autonomie annoncée (min)
DRONES = {"Phantom 4 Pro": (13.2 / 8.8, 8.8 / 8.8, 5472, 2.5, 30),
          "Mavic 3 Enterprise": (17.3 / 12.29, 13 / 12.29, 5280, 0.7, 45),
          "Matrice 300 et capteur P1 (35 mm)": (35.9 / 35, 24 / 35, 8192, 0.7, 45),
          "Mini 4 Pro": (1.393, 1.045, 4032, 3, 34), "Mini 5 Pro": (1.44, 1.08, 4032, 3, 36), "Air 3 ou Air 3S": (1.391, 1.043, 4032, 3, 45),
          "Mavic 3, Classic ou Pro": (17.3 / 12.29, 13 / 12.29, 5280, 3, 43)}
# Pilotés par DJI Fly : la photo est minutée (3 s), la vitesse est donc réglée pour garder le recouvrement
DJI_FLY = ("Mini 4 Pro", "Mini 5 Pro", "Air 3 ou Air 3S", "Mavic 3, Classic ou Pro")
MINUTERIE = 3
# détail voulu (cm par pixel), recouvrement avant et latéral (%), conseil
BUTS = {"Maisons et parcelles": (2.0, 80, 70, "Volez en milieu de journée : les ombres courtes gênent moins le modèle."),
        "Orpaillage": (2.0, 80, 70, "Gardez vos distances : ne posez pas le drone près du site et ne volez pas seul."),
        "Inondation": (2.7, 80, 70, "Sur une grande étendue d'eau, les photos s'assemblent mal : gardez toujours un peu de terre dans l'image."),
        "Côte et avancée de la mer": (2.7, 80, 75, "Volez à marée basse, et notez l'heure : comparez toujours deux dates à la même marée."),
        "Forêt": (2.7, 85, 80, "Les arbres bougent avec le vent : attendez un moment calme.")}
H_MIN, H_MAX = 50, 100  # règlement RAS 06, annexe 5 : 300 pieds au plus, 50 m au moins au-dessus d'une agglomération
UTILE = 0.60            # part de l'autonomie annoncée utilisée : montée, retour et réserve
POINTS_MAX = 98         # Litchi refuse les missions de 100 points
# nom, latitude, longitude, piste (m, None si inconnue). Source : OurAirports (domaine public)
AERODROMES = (("Blaise Diagne (Diass)", 14.6709, -17.0728, 3500), ("Dakar-Yoff", 14.7423, -17.4792, 3489), ("Saint-Louis", 16.0498, -16.461, 1898),
              ("Ziguinchor", 12.5556, -16.2833, 1545), ("Cap Skirring", 12.3953, -16.748, 2003), ("Kolda", 12.8986, -14.9683, 1501), ("Kédougou", 12.5723, -12.2203, 1800),
              ("Tambacounda", 13.7368, -13.6531, 2000), ("Bakel", 14.8473, -12.4683, 1749), ("Ouro Sogui", 15.5936, -13.3228, 1919), ("Podor", 16.6782, -14.965, None),
              ("Richard-Toll", 16.4378, -15.6564, 1549), ("Kaolack", 14.1469, -16.0513, 1599), ("Linguère", 15.4021, -15.0806, None), ("Dodji", 15.5439, -14.9583, 1594),
              ("Thiès", 14.8094, -16.9507, 1889), ("Simenti", 13.0468, -13.2954, None), ("Niokolo-Koba", 13.052, -12.7272, 1450), ("Saly-Joseph", 14.4646, -17.0136, None),
              ("Djilor", 14.0866, -16.6659, None), ("Banjul", 13.338, -16.6522, 3599))


def distance(a, b):
    """Mètres entre deux points (lat, lon)."""
    la, lb = radians(a[0]), radians(b[0])
    return 2 * 6371008 * asin(sqrt(sin((lb - la) / 2) ** 2 + cos(la) * cos(lb) * sin(radians(b[1] - a[1]) / 2) ** 2))


def cap(a, b):
    """Direction de a vers b, en degrés depuis le nord."""
    dx, dy = (b[1] - a[1]) * cos(radians((a[0] + b[0]) / 2)), b[0] - a[0]
    return degrees(atan2(dx, dy)) % 360


def carre(lat, lon, cote):
    """Zone carrée centrée sur un point."""
    dy, dx = degrees(cote / 2 / 6371008), degrees(cote / 2 / 6371008) / cos(radians(lat))
    return [(lat - dy, lon - dx), (lat - dy, lon + dx), (lat + dy, lon + dx), (lat + dy, lon - dx)]


def _plan(zone):
    """Zone en mètres autour de son centre, et la fonction de retour vers (lat, lon)."""
    z = np.array(zone, float)
    c = z.mean(0)
    k = np.array([radians(1) * 6371008, radians(1) * 6371008 * cos(radians(c[0]))])
    m = (z - c) * k
    return m[:, ::-1], lambda p: (float(p[1] / k[0] + c[0]), float(p[0] / k[1] + c[1]))


def surface(zone):
    """Hectares."""
    x, y = _plan(zone)[0].T
    return abs(float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))) / 2 / 1e4


def _croise(zone):
    """Vrai si le contour se coupe lui-même."""
    p = _plan(zone)[0]
    n, s = len(p), lambda a, b, c: np.sign((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]))
    return any(s(p[i], p[i + 1], p[j]) != s(p[i], p[i + 1], p[(j + 1) % n]) and s(p[j], p[(j + 1) % n], p[i]) != s(p[j], p[(j + 1) % n], p[i + 1])
               for i in range(n - 1) for j in range(i + 2, n) if (j + 1) % n != i)


def _tourner(p, angle):
    a = radians(angle)
    return p @ np.array([[cos(a), -sin(a)], [sin(a), cos(a)]])


def _etendue(p, bas, haut):
    """Début et fin (x) de la partie du contour comprise entre deux ordonnées."""
    xs = [x for x, y in p if bas <= y <= haut]
    for (x1, y1), (x2, y2) in zip(p, np.roll(p, -1, 0)):
        for y in (bas, haut):
            if min(y1, y2) <= y <= max(y1, y2) and y1 != y2:
                xs.append(x1 + (y - y1) / (y2 - y1) * (x2 - x1))
    return (min(xs), max(xs)) if xs else None


def _lignes(p, ecart, pas, marge=1.5):
    """Lignes de vol parallèles à l'axe x, une ligne sur chaque bord, avec une marge à chaque bout. Longueur : un nombre entier de photos."""
    bas, haut = p[:, 1].min(), p[:, 1].max()
    n = ceil((haut - bas) / ecart - 1e-9) + 1
    debut = (haut + bas - (n - 1) * ecart) / 2
    r = []
    for i in range(n):
        y = debut + i * ecart
        if e := _etendue(p, max(y - ecart / 2, bas), min(y + ecart / 2, haut)):
            long = ceil((e[1] - e[0]) / pas + 2 * marge - 1e-9) * pas
            r.append(((e[0] + e[1] - long) / 2, (e[0] + e[1] + long) / 2, y))
    return r


def hauteur_pour(drone, cm):
    """Hauteur (m, par pas de 5) qui donne ce détail au sol, dans les limites du règlement."""
    larg, _, px = drone[:3]
    return int(min(max(5 * round(cm / 100 * px / larg / 5), H_MIN), H_MAX))


def calculer(zone, drone, hauteur, avant, cote, depart=None):
    """Plan complet : direction la plus économique, lignes, vols séparés par batterie."""
    larg, long, px, intervalle, autonomie = drone
    l_sol, L_sol = larg * hauteur, long * hauteur
    ecart, pas = l_sol * (1 - cote / 100), L_sol * (1 - avant / 100)
    vitesse = min(10.0, floor(pas / intervalle / (1 if intervalle == MINUTERIE else 1.15) * 10) / 10)
    p, retour = _plan(zone)
    marge = 2 if intervalle == MINUTERIE else 1.5  # avec la minuterie, la première photo ne tombe pas au début de la ligne

    def cout(a):
        l = _lignes(_tourner(p, a), ecart, pas, marge)
        return sum(x2 - x1 for x1, x2, _ in l) + 60 * len(l)

    angle = min(range(0, 180, 4), key=cout)
    angle = min(range(angle - 3, angle + 4), key=cout)
    lignes = _lignes(_tourner(p, angle), ecart, pas, marge)
    geo = lambda x, y: retour(_tourner(np.array([[x, y]]), -angle)[0])
    segs = [(geo(x1, y), geo(x2, y)) for x1, x2, y in lignes]
    if depart is None:  # coin ou milieu d'un côté : l'endroit d'où le drone s'éloigne le moins
        milieux = [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in zip(zone, [*zone[1:], zone[0]])]
        depart = min([*zone, *milieux], key=lambda s: max(distance(s, q) for l in segs for q in l))
    if distance(depart, segs[-1][0]) < distance(depart, segs[0][0]):
        segs = segs[::-1]
    if distance(depart, segs[0][1]) < distance(depart, segs[0][0]):
        segs = [(b, a) for a, b in segs]
    segs = [(a, b) if i % 2 == 0 else (b, a) for i, (a, b) in enumerate(segs)]
    utile, vols, courant = autonomie * 60 * UTILE, [], []

    def duree(v):
        t = 2 * hauteur / 2.5 + (distance(depart, v[0][0]) + distance(v[-1][1], depart)) / 10
        for i, (a, b) in enumerate(v):
            t += distance(a, b) / vitesse + 6 + (distance(v[i - 1][1], a) / vitesse if i else 0)
        return t

    trop_long = False
    for s in segs:
        if courant and (duree(courant + [s]) > utile or 2 * len(courant) + 2 > POINTS_MAX):
            vols.append(courant)
            courant = []
        courant.append(s)
        trop_long |= duree(courant) > utile
    vols.append(courant)
    photos = sum(floor(distance(a, b) / pas) + 1 for a, b in segs)
    return {"zone": zone, "depart": tuple(depart), "hauteur": hauteur, "ecart": ecart, "pas": pas, "vitesse": vitesse, "cm": larg * hauteur / px * 100, "angle": cap(*segs[0]) % 180,
            "avant": avant, "cote": cote, "vols": vols, "durees": [duree(v) / 60 for v in vols], "photos": photos, "hectares": surface(zone), "trop_long": trop_long,
            "longueur": sum(distance(a, b) for a, b in segs), "loin": max(distance(depart, q) for s in segs for q in s)}


def controles(plan, dans_pays):
    """[(gravité, texte)] : « stop » ou « attention »."""
    r, pts = [], [q for v in plan["vols"] for s in v for q in s] + [plan["depart"]]
    if not dans_pays:
        r.append(("stop", "La zone est hors du Sénégal : les règles vérifiées ici ne s'y appliquent pas."))
    for nom, la, lo, piste in AERODROMES:
        rayon = 3 if piste is None else 1.5 if piste < 1200 else 3 if piste <= 2000 else 10
        d = min(distance(q, (la, lo)) for q in pts) / 1000
        if d < rayon:
            r.append(("stop", f"À {d:.1f} km de l'aérodrome {nom}. Vol interdit à moins de {rayon:g} km sans accord formel de l'ANACIM.".replace(".", ",", 1)))
        elif d < rayon + 2:
            r.append(("attention", f"À {d:.1f} km de l'aérodrome {nom}, juste au-delà de la limite de {rayon:g} km. Contactez l'ANACIM avant le vol.".replace(".", ",", 1)))
    if plan["trop_long"]:
        r.append(("stop", "Une ligne est trop longue pour une seule batterie. Réduisez la zone ou rapprochez le point de départ."))
    if plan["loin"] > 500:
        r.append(("attention", f"Le drone s'éloigne jusqu'à {plan['loin']:.0f} m du départ. Vous devez toujours le voir : rapprochez le départ, placez un observateur ou divisez la zone."))
    return r


# ---------- Fichiers ----------
def codes_dji(kmz):
    """Codes du drone lus dans un trajet créé par DJI Fly : (drone, variante, version du format). None si ce n'est pas un trajet DJI."""
    try:
        with zipfile.ZipFile(io.BytesIO(kmz)) as z:
            i = next(i for i in z.infolist() if i.filename.endswith("waylines.wpml"))
            if i.file_size > 5_000_000:
                return None
            t = z.read(i).decode("utf-8", "replace")
    except (zipfile.BadZipFile, StopIteration, OSError, RuntimeError):
        return None
    lire = lambda m: (re.search(rf"<wpml:{m}>\s*(\d+)\s*</wpml:{m}>", t) or [None, None])[1]
    ns = re.search(r'xmlns:wpml="(http://www\.(?:uav|dji)\.com/wpmz/\d+\.\d+\.\d+)"', t)
    return (lire("droneEnumValue"), lire("droneSubEnumValue") or "0", ns[1]) if lire("droneEnumValue") and ns else None


def dji_fly(vol, plan, codes=None):
    """Trajet DJI Fly (KMZ), sur le modèle d'un fichier écrit par DJI Fly. Les photos sont lancées par la minuterie du pilote."""
    drone, variante, ns = codes or ("68", "0", "http://www.uav.com/wpmz/1.0.2")
    v, h, ms = plan["vitesse"], plan["hauteur"], int(time.time() * 1000)
    config = ("<wpml:missionConfig><wpml:flyToWaylineMode>safely</wpml:flyToWaylineMode><wpml:finishAction>goHome</wpml:finishAction><wpml:exitOnRCLost>executeLostAction</wpml:exitOnRCLost>"
              f"<wpml:executeRCLostAction>goBack</wpml:executeRCLostAction><wpml:globalTransitionalSpeed>{v}</wpml:globalTransitionalSpeed>"
              f"<wpml:droneInfo><wpml:droneEnumValue>{drone}</wpml:droneEnumValue><wpml:droneSubEnumValue>{variante}</wpml:droneSubEnumValue></wpml:droneInfo></wpml:missionConfig>")
    points = "".join(
        f"<Placemark><Point><coordinates>{lo:.7f},{la:.7f}</coordinates></Point><wpml:index>{i}</wpml:index><wpml:executeHeight>{h}</wpml:executeHeight><wpml:waypointSpeed>{v}</wpml:waypointSpeed>"
        "<wpml:waypointHeadingParam><wpml:waypointHeadingMode>followWayline</wpml:waypointHeadingMode><wpml:waypointHeadingAngle>0</wpml:waypointHeadingAngle><wpml:waypointPoiPoint>0.000000,0.000000,0.000000</wpml:waypointPoiPoint>"
        "<wpml:waypointHeadingAngleEnable>1</wpml:waypointHeadingAngleEnable><wpml:waypointHeadingPathMode>followBadArc</wpml:waypointHeadingPathMode><wpml:waypointHeadingPoiIndex>0</wpml:waypointHeadingPoiIndex></wpml:waypointHeadingParam>"
        "<wpml:waypointTurnParam><wpml:waypointTurnMode>toPointAndStopWithDiscontinuityCurvature</wpml:waypointTurnMode><wpml:waypointTurnDampingDist>0</wpml:waypointTurnDampingDist></wpml:waypointTurnParam>"
        f"<wpml:useStraightLine>1</wpml:useStraightLine><wpml:actionGroup><wpml:actionGroupId>{i + 1}</wpml:actionGroupId><wpml:actionGroupStartIndex>{i}</wpml:actionGroupStartIndex><wpml:actionGroupEndIndex>{i}</wpml:actionGroupEndIndex>"
        "<wpml:actionGroupMode>parallel</wpml:actionGroupMode><wpml:actionTrigger><wpml:actionTriggerType>reachPoint</wpml:actionTriggerType></wpml:actionTrigger>"
        f"<wpml:action><wpml:actionId>{i + 1}</wpml:actionId><wpml:actionActuatorFunc>gimbalRotate</wpml:actionActuatorFunc><wpml:actionActuatorFuncParam><wpml:gimbalHeadingYawBase>aircraft</wpml:gimbalHeadingYawBase>"
        "<wpml:gimbalRotateMode>absoluteAngle</wpml:gimbalRotateMode><wpml:gimbalPitchRotateEnable>1</wpml:gimbalPitchRotateEnable><wpml:gimbalPitchRotateAngle>-90</wpml:gimbalPitchRotateAngle>"
        "<wpml:gimbalRollRotateEnable>0</wpml:gimbalRollRotateEnable><wpml:gimbalRollRotateAngle>0</wpml:gimbalRollRotateAngle><wpml:gimbalYawRotateEnable>0</wpml:gimbalYawRotateEnable><wpml:gimbalYawRotateAngle>0</wpml:gimbalYawRotateAngle>"
        "<wpml:gimbalRotateTimeEnable>0</wpml:gimbalRotateTimeEnable><wpml:gimbalRotateTime>0</wpml:gimbalRotateTime><wpml:payloadPositionIndex>0</wpml:payloadPositionIndex></wpml:actionActuatorFuncParam></wpml:action></wpml:actionGroup>"
        "<wpml:waypointGimbalHeadingParam><wpml:waypointGimbalPitchAngle>-90</wpml:waypointGimbalPitchAngle><wpml:waypointGimbalYawAngle>0</wpml:waypointGimbalYawAngle></wpml:waypointGimbalHeadingParam></Placemark>\n"
        for i, (la, lo) in enumerate(q for s in vol for q in s))
    tete = f'<?xml version="1.0" encoding="UTF-8"?>\n<kml xmlns="http://www.opengis.net/kml/2.2" xmlns:wpml="{ns}"><Document>'
    f = io.BytesIO()
    with zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("wpmz/template.kml", f"{tete}<wpml:author>fly</wpml:author><wpml:createTime>{ms}</wpml:createTime><wpml:updateTime>{ms}</wpml:updateTime>{config}</Document></kml>\n")
        z.writestr("wpmz/waylines.wpml", f"{tete}{config}<Folder><wpml:templateId>0</wpml:templateId><wpml:executeHeightMode>relativeToStartPoint</wpml:executeHeightMode><wpml:waylineId>0</wpml:waylineId>"
                   f"<wpml:distance>0</wpml:distance><wpml:duration>0</wpml:duration><wpml:autoFlightSpeed>{v}</wpml:autoFlightSpeed>\n{points}</Folder></Document></kml>\n")
    return f.getvalue()


def litchi(vol, plan):
    """Mission Litchi (CSV) : une photo tous les « pas » mètres, caméra vers le bas."""
    f = io.StringIO()
    w = csv.writer(f, lineterminator="\n")
    actions = [c for i in range(1, 16) for c in (f"actiontype{i}", f"actionparam{i}")]
    w.writerow(["latitude", "longitude", "altitude(m)", "heading(deg)", "curvesize(m)", "rotationdir", "gimbalmode", "gimbalpitchangle", *actions,
                "altitudemode", "speed(m/s)", "poi_latitude", "poi_longitude", "poi_altitude(m)", "poi_altitudemode", "photo_timeinterval", "photo_distinterval"])
    for a, b in vol:
        for (la, lo), photo in ((a, round(plan["pas"], 1)), (b, -1)):
            w.writerow([f"{la:.7f}", f"{lo:.7f}", plan["hauteur"], round(cap(a, b), 1), 0, 0, 2, -90, *[-1, 0] * 15, 0, plan["vitesse"], 0, 0, 0, 0, -1, photo])
    return f.getvalue()


def ardupilot(vol, plan):
    """Mission Mission Planner / QGroundControl (QGC WPL 110)."""
    h, (la, lo) = plan["hauteur"], plan["depart"]
    l = [(0, 16, 0, 0, 0, 0, la, lo, 0), (3, 22, 0, 0, 0, 0, la, lo, h), (3, 178, 1, plan["vitesse"], -1, 0, 0, 0, 0), (3, 205, -90, 0, 0, 0, 0, 0, 2)]
    for a, b in vol:
        l += [(3, 16, 0, 0, 0, 0, *a, h), (3, 206, round(plan["pas"], 1), 0, 1, 0, 0, 0, 0), (3, 16, 0, 0, 0, 0, *b, h), (3, 206, 0, 0, 0, 0, 0, 0, 0)]
    l.append((3, 20, 0, 0, 0, 0, 0, 0, 0))
    ligne = lambda i, x: "\t".join([str(i), str(int(i == 0)), str(x[0]), str(x[1]), *(f"{v:g}" for v in x[2:6]), f"{x[6]:.7f}", f"{x[7]:.7f}", f"{x[8]:g}", "1"])
    return "QGC WPL 110\n" + "\n".join(ligne(i, x) for i, x in enumerate(l)) + "\n"


def _kml(nom, corps):
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<kml xmlns="http://www.opengis.net/kml/2.2"><Document><name>{escape(nom)}</name>{corps}</Document></kml>\n'


def kml_zone(plan, nom):
    pts = " ".join(f"{lo:.7f},{la:.7f},0" for la, lo in [*plan["zone"], plan["zone"][0]])
    return _kml(nom, f"<Placemark><name>{escape(nom)}</name><Polygon><outerBoundaryIs><LinearRing><coordinates>{pts}</coordinates></LinearRing></outerBoundaryIs></Polygon></Placemark>")


def kml_trajet(plan, nom):
    c = "".join(f"<Placemark><name>Vol {i}</name><LineString><altitudeMode>relativeToGround</altitudeMode><coordinates>"
                + " ".join(f"{lo:.7f},{la:.7f},{plan['hauteur']}" for s in v for la, lo in s) + "</coordinates></LineString></Placemark>" for i, v in enumerate(plan["vols"], 1))
    la, lo = plan["depart"]
    return _kml(nom, c + f"<Placemark><name>Départ</name><Point><coordinates>{lo:.7f},{la:.7f},0</coordinates></Point></Placemark>")


# un seul mode d'emploi par application : le pilote ne voit que ce qui concerne son drone
MODES = {
    "pilot2": """DJI PILOT 2
1. Copiez zone.kml sur la carte SD de la radiocommande.
2. Dans DJI Pilot 2, importez-le comme zone de cartographie.
3. Recopiez la hauteur et les recouvrements ci-dessous : DJI Pilot 2 trace ses propres lignes.
""",
    "litchi": """LITCHI
1. Importez litchi_vol_1.csv dans Litchi Hub (flylitchi.com/hub).
2. Réglez vous-même : Heading Mode = Custom, Path Mode = Straight Lines, Finish Action = RTH.
3. Il y a un fichier par batterie.
""",
    "fly": f"""DJI FLY
DJI Fly n'a pas de bouton d'import. Il faut remplacer un trajet déjà créé.
1. Dans DJI Fly, créez un petit trajet de 2 points, enregistrez-le, puis fermez DJI Fly.
2. Reliez la radiocommande (RC 2) ou le téléphone à l'ordinateur par USB, en mode transfert de fichiers.
3. Ouvrez Android/data/dji.go.v5/files/waypoint/ puis le dossier le plus récent.
   Sur iPhone : application Fichiers > DJI Fly > waypoint ou wayline_mission.
4. Copiez d'abord le fichier .kmz qui s'y trouve sur votre ordinateur : c'est votre sauvegarde.
5. Donnez exactement son nom à dji_fly_vol_1.kmz et mettez-le à sa place.
6. Rouvrez DJI Fly. L'ancienne image du trajet peut rester affichée, c'est normal.
   Vérifiez chaque point, la hauteur, la vitesse et la fin (retour au départ).
7. AVANT de lancer le trajet : mode Photo, format 4:3, 12 MP, photo minutée toutes les {MINUTERIE} s, puis lancez la minuterie.
   Le fichier ne déclenche pas les photos lui-même. Ne changez pas la vitesse : elle règle le recouvrement.
8. Un trajet par batterie : refaites ces étapes pour chaque fichier.
Cette méthode n'est pas officielle. Une mise à jour de DJI Fly peut la bloquer.
""",
    "pixhawk": """MISSION PLANNER OU QGROUNDCONTROL
1. Ouvrez pixhawk_vol_1.waypoints. Il y a un fichier par batterie.
2. Vérifiez que l'appareil photo est bien déclenché par le pilote automatique.
Autre application : essayez zone.kml, puis recopiez les réglages ci-dessous.
"""}
SUITE = """
Pour voir les lignes en 3D : ouvrez trajet.kml dans Google Earth.

RÉGLAGES
{reglages}

AVANT DE VOLER
Relisez la mission dans l'application de pilotage : hauteur, départ, obstacles, retour.
Toutes les hauteurs sont comptées depuis le point de décollage, pas depuis le sol survolé.
Faites un premier essai court, prêt à reprendre la main.
Ces fichiers viennent d'un prototype de recherche : ils n'ont pas encore été essayés sur un vrai drone.
"""


def application(drone):
    return "fly" if drone in DJI_FLY else "litchi" if drone == "Phantom 4 Pro" else "pilot2" if drone in DRONES else "pixhawk"


def archive(plan, nom, reglages, drone, codes=None):
    """ZIP avec seulement les fichiers utiles à ce drone."""
    app, f = application(drone), io.BytesIO()
    with zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("LISEZMOI.txt", MODES[app] + SUITE.format(reglages="\n".join(f"{a} : {b}" for a, b in reglages)))
        z.writestr("zone.kml", kml_zone(plan, nom))
        z.writestr("trajet.kml", kml_trajet(plan, nom))
        for i, v in enumerate(plan["vols"], 1):
            if app == "fly":
                z.writestr(f"dji_fly_vol_{i}.kmz", dji_fly(v, plan, codes))
            elif app == "litchi":
                z.writestr(f"litchi_vol_{i}.csv", litchi(v, plan))
            elif app == "pixhawk":
                z.writestr(f"pixhawk_vol_{i}.waypoints", ardupilot(v, plan))
    return f.getvalue()
