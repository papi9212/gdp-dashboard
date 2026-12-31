import io
from datetime import date

import folium
import numpy as np
import requests
import streamlit as st
from folium.plugins import Draw
from PIL import Image, ImageDraw
from streamlit_folium import st_folium

import extensions
import satellite
import vol
from commun import nombre, rapport, titre
from detection import chercher_lieu
from territoire import region

S = st.session_state
COULEURS = ("#FFEB3B", "#4FC3F7", "#FF8A65", "#AED581", "#CE93D8", "#FFFFFF")
RAPPEL = ("Demandez l'autorisation de l'ANACIM avant tout vol, et celle du ministère de l'Intérieur pour un drone avec caméra. Le vol de loisir est interdit au Sénégal. "
          "Volez de jour, à 100 m de hauteur au plus, sans perdre le drone de vue, et jamais au-dessus d'un public. Un quartier très construit demande une autorisation spéciale. "
          "Vérifiez aussi les interdictions temporaires, le vent, la pluie, les lignes électriques et les antennes : l'application ne les connaît pas. "
          "Ce plan vient d'un prototype de recherche, pas encore essayé sur un vrai drone. Le pilote reste seul responsable.")
titre("Plan de vol automatique", "Dessinez la zone à photographier. L'application prépare les lignes de vol, compte les photos et les batteries, et donne les fichiers pour votre drone.",
      "- Hauteur calculée à partir du détail voulu, entre 50 et 100 m.\n- La direction des lignes est celle qui demande le moins de temps.\n- 60 % de l'autonomie annoncée est utilisée ; le reste couvre la montée, le retour et la réserve.\n"
      "- Durées estimées sans vent.\n- Règles : règlement RAS 06, annexe 5, de l'ANACIM. Aérodromes : OurAirports. Une piste récente ou militaire peut manquer.", "Comment le plan est calculé, et ses limites")
if "plan_vol" not in extensions.actives():
    st.info("**Cette extension s'ouvre avec un code.** Demandez-le à l'administrateur, puis saisissez-le dans la page Extensions.", icon=":material/lock:")
    st.page_link(S.pages["extensions_vue"], label="Demander l'accès ou saisir mon code", icon=":material/key:")
    st.stop()

S.setdefault("pv_zone", None)
S.setdefault("pv_centre", None)
S.setdefault("pv_depart", None)
S.setdefault("pv_tour", 0)  # change la clé de la carte pour la recentrer
if s := S.pop("pv_dossier", None):  # arrivée depuis un dossier
    S.update(pv_centre=(s[0], s[1]), pv_zone=vol.carre(s[0], s[1], 200), pv_depart=None, pv_nom=s[2], pv_tour=S.pv_tour + 1)
    if s[3] in vol.BUTS:
        S.pv_but = s[3]


def fond_de_carte(centre, zoom):
    m = folium.Map(location=centre, zoom_start=zoom, max_zoom=20, tiles=None, control_scale=True)
    try:  # à la campagne, les images s'arrêtent plus tôt : au-delà, la carte serait vide
        d = satellite._date_nette(round(centre[0], 3), round(centre[1], 3)) if zoom > 10 else None
    except (requests.RequestException, KeyError, ValueError):
        d = None
    folium.TileLayer(satellite.ESRI + "/tile/{z}/{y}/{x}", attr="Source : Esri, Vantor, Earthstar Geographics", max_zoom=20, max_native_zoom=min(max(d["zoom"] if d else 17, 15), 19)).add_to(m)
    return m


@st.cache_data(ttl=24 * 3600, max_entries=50, show_spinner=False)
def relief(points):
    """Altitudes du terrain (m) aux points donnés, Copernicus DEM 30 m."""
    import rasterio
    r = []
    with rasterio.Env(**satellite.ENV):
        for la, lo in {(int(np.floor(a)), int(np.floor(b))) for a, b in points}:
            n = f"Copernicus_DSM_COG_10_{'N' if la >= 0 else 'S'}{abs(la):02d}_00_{'E' if lo >= 0 else 'W'}{abs(lo):03d}_00_DEM"
            with rasterio.open(f"https://copernicus-dem-30m.s3.amazonaws.com/{n}/{n}.tif") as d:
                q = [p for p in points if (int(np.floor(p[0])), int(np.floor(p[1]))) == (la, lo)]
                r += [(p, float(v[0])) for p, v in zip(q, d.sample([(b, a) for a, b in q]))]
    return dict(r)


@st.cache_data(ttl=24 * 3600, max_entries=20, show_spinner=False)
def _photo_fond(o, s, e, n, w, h):
    r = requests.get(satellite.ESRI + "/export", timeout=15, params={"bbox": f"{o},{s},{e},{n}", "bboxSR": 4326, "imageSR": 4326, "size": f"{w},{h}", "format": "jpg", "f": "image"})
    r.raise_for_status()
    return r.content


def dessin(plan):
    """Image du plan pour la fiche PDF."""
    pts = [*plan["zone"], plan["depart"], *(q for v in plan["vols"] for l in v for q in l)]
    a = np.array(pts)
    (s, o), (n, e) = a.min(0), a.max(0)
    k = np.cos(np.radians((s + n) / 2))
    m = max(n - s, (e - o) * k) * .08
    s, n, o, e = s - m, n + m, o - m / k, e + m / k
    ech = 1100 / max(n - s, (e - o) * k)
    w, h = int((e - o) * k * ech), int((n - s) * ech)
    try:
        im = Image.open(io.BytesIO(_photo_fond(o, s, e, n, w, h))).convert("RGB")
    except (requests.RequestException, OSError):
        im = Image.new("RGB", (w, h), "#4A5B4A")
    d, xy = ImageDraw.Draw(im), lambda p: ((p[1] - o) * k * ech, (n - p[0]) * ech)
    for i, v in enumerate(plan["vols"]):
        d.line([xy(q) for l in v for q in l], fill=COULEURS[i % 6], width=3)
    d.line([xy(q) for q in [*plan["zone"], plan["zone"][0]]], fill="#E31B23", width=5)
    x, y = xy(plan["depart"])
    d.ellipse([x - 11, y - 11, x + 11, y + 11], fill="white", outline="black", width=4)
    return im


# ---------- 1. Zone ----------
st.subheader("1. La zone", anchor=False)
with st.form("pv_lieu", border=False):
    a, b = st.columns([4, 1], vertical_alignment="bottom")
    lieu = a.text_input("Aller à un lieu du Sénégal", placeholder="Kédougou")
    if b.form_submit_button("Chercher", width="stretch") and lieu.strip():
        try:
            if t := chercher_lieu(lieu.strip()):
                S.pv_centre, S.pv_tour = (t[0], t[1]), S.pv_tour + 1
            else:
                st.warning("Lieu introuvable. Essayez une ville proche, puis déplacez la carte.")
        except requests.RequestException:
            st.warning("La recherche de lieu ne répond pas. Déplacez la carte à la main.")
st.write("Sur la carte, touchez le **pentagone** ou le **carré** à gauche, puis dessinez la zone.")
c = S.pv_centre
carte = fond_de_carte(c or [14.4974, -14.4524], 16 if c else 7)
Draw(draw_options={"polyline": False, "circle": False, "marker": False, "circlemarker": False, "polygon": {"allowIntersection": False}}, edit_options={"edit": False}).add_to(carte)
if S.pv_zone:
    folium.Polygon(S.pv_zone, color="#E31B23", weight=3, fill=True, fill_opacity=.08).add_to(carte)
r = st_folium(carte, height=430, use_container_width=True, returned_objects=["last_active_drawing"], key=f"pv_carte{S.pv_tour}") or {}
if (g := r.get("last_active_drawing")) and g["geometry"]["type"] == "Polygon":
    z = [(la, lo) for lo, la in g["geometry"]["coordinates"][0][:-1]]
    if g != S.get("pv_dessin"):
        S.pv_dessin, S.pv_zone, S.pv_depart = g, z, None
        S.pv_centre = tuple(np.mean(z, 0))
if c:
    with st.expander("Ou une zone carrée autour du lieu choisi"):
        a, b = st.columns([3, 1], vertical_alignment="bottom")
        cote = a.slider("Côté du carré (m)", 100, 1000, 200, 50)
        if b.button("Utiliser ce carré", width="stretch"):
            S.update(pv_zone=vol.carre(*c, cote), pv_depart=None, pv_tour=S.pv_tour + 1)
            st.rerun()
if not S.pv_zone:
    st.stop()
if vol._croise(S.pv_zone):
    st.error("Le contour se croise. Dessinez la zone de nouveau.")
    st.stop()
ha = vol.surface(S.pv_zone)
if not .2 <= ha <= 400:
    st.error(f"La zone mesure {nombre(ha)} hectares. Dessinez une zone de 0,2 à 400 hectares.")
    st.stop()

# ---------- 2. Réglages ----------
st.subheader("2. Le vol", anchor=False)
a, b = st.columns(2)
but = a.selectbox("Que voulez-vous observer ?", list(vol.BUTS), key="pv_but")
liste = [*vol.DRONES, "Autre drone"]
nom_drone = b.selectbox("Votre drone", liste, index=liste.index(S.get("pv_drone", liste[0])))
S.pv_drone = nom_drone  # gardé si l'on change de page
drone = vol.DRONES.get(nom_drone)
if not drone:
    a, b, d, e, f = st.columns(5)
    cl, cL = a.number_input("Largeur du capteur (mm)", 3.0, 60.0, 13.2), b.number_input("Hauteur du capteur (mm)", 2.0, 50.0, 8.8)
    foc, px, aut = d.number_input("Focale réelle (mm)", 2.0, 100.0, 8.8), e.number_input("Photo : pixels en largeur", 1000, 15000, 5472), f.number_input("Autonomie (min)", 8, 90, 25)
    drone = (cl / foc, cL / foc, px, 2.5, aut)
cm, avant, lateral, conseil = vol.BUTS[but]
auto = vol.hauteur_pour(drone, cm)
with st.expander("Changer les réglages choisis"):
    a, b, d = st.columns(3)
    k = f"{but}{nom_drone}{auto}"
    hauteur = a.slider("Hauteur de vol (m)", vol.H_MIN, vol.H_MAX, auto, 5, key="pv_h" + k, help="100 m au plus sans permission spéciale. 50 m au moins, pour rester au-dessus des toits et des arbres.")
    avant = b.slider("Recouvrement avant (%)", 60, 90, avant, 5, key="pv_a" + k)
    lateral = d.slider("Recouvrement latéral (%)", 50, 90, lateral, 5, key="pv_l" + k)
plan = vol.calculer(S.pv_zone, drone, hauteur, avant, lateral, S.pv_depart)
n = len(plan["vols"])
if n > 12:
    st.error(f"Il faudrait {n} batteries. Réduisez la zone, ou augmentez la hauteur.")
    st.stop()

# ---------- 3. Résultat ----------
st.subheader("3. Votre plan", anchor=False)
cases = st.columns(5)
for x, (nom, v) in zip(cases, (("Surface", f"{nombre(ha)} ha"), ("Photos", str(plan["photos"])), ("Durée de vol", f"{sum(plan['durees']):.0f} min"), ("Batteries", str(n)), ("Détail au sol", f"{plan['cm']:.1f} cm".replace(".", ",")))):
    x.metric(nom, v)
m = fond_de_carte(tuple(np.mean(S.pv_zone, 0)), 16)
folium.Polygon(S.pv_zone, color="#E31B23", weight=3, fill=False).add_to(m)
for i, v in enumerate(plan["vols"]):
    folium.PolyLine([q for l in v for q in l], color=COULEURS[i % 6], weight=2.5, tooltip=f"Vol {i + 1} : {plan['durees'][i]:.0f} min").add_to(m)
folium.CircleMarker(plan["depart"], radius=8, color="black", weight=3, fill=True, fill_color="white", fill_opacity=1, tooltip="Départ et retour").add_to(m)
tous = np.array([*S.pv_zone, plan["depart"]])
m.fit_bounds([tous.min(0).tolist(), tous.max(0).tolist()])
clic = (st_folium(m, height=460, use_container_width=True, returned_objects=["last_clicked"], key="pv_plan" + str(hash(tuple(map(tuple, S.pv_zone))))) or {}).get("last_clicked")
st.caption("Contour rouge : la zone. Une couleur par batterie. Point blanc : le départ. **Touchez la carte pour déplacer le départ** à l'endroit où vous serez.")
if clic and clic != S.get("pv_clic"):
    S.pv_clic = clic
    S.pv_depart = (clic["lat"], clic["lng"])
    st.rerun()

alertes = vol.controles(plan, bool(region(*np.mean(S.pv_zone, 0))))
try:
    with st.spinner("Lecture du relief…"):
        pts = tuple((round(la, 5), round(lo, 5)) for la, lo in [plan["depart"], *(tuple(np.array(a) + (np.array(b) - a) * t) for v in plan["vols"] for a, b in v for t in (0, .25, .5, .75, 1))])
        alt = relief(pts)
    haut, bas = max(alt.values()) - alt[pts[0]], min(alt.values()) - alt[pts[0]]
    texte_relief = f"de {bas:+.0f} à {haut:+.0f} m"
    if haut > 15:
        alertes.append(("stop" if hauteur - haut < 40 else "attention", f"Le terrain monte de {haut:.0f} m au-dessus du départ : le drone n'y sera qu'à {hauteur - haut:.0f} m du sol. Décollez du point le plus haut."))
    if bas < -15:
        alertes.append(("stop" if hauteur - bas > 100 else "attention", f"Le terrain descend de {-bas:.0f} m : le drone y sera à {hauteur - bas:.0f} m du sol"
                        + (", au-delà des 100 m permis. Baissez la hauteur ou divisez la zone." if hauteur - bas > 100 else ", avec des photos moins détaillées.")))
except Exception:  # réseau, fichier absent en mer
    texte_relief = "non vérifié"
    alertes.append(("attention", "Le relief n'a pas pu être vérifié. Regardez s'il y a une colline, un pylône ou un grand arbre."))
stops = [t for g, t in alertes if g == "stop"]
if stops:
    st.error("**À régler avant de voler**\n" + "\n".join("- " + t for t in stops), icon=":material/block:")
if autres := [t for g, t in alertes if g != "stop"]:
    st.warning("**À vérifier**\n" + "\n".join("- " + t for t in autres), icon=":material/warning:")
if not alertes:
    st.success("Aucun problème trouvé sur les points vérifiés : aérodromes, hauteur, distance et relief.", icon=":material/check:")
st.info(f"**Conseil :** {conseil}", icon=":material/lightbulb:")
with st.container(border=True, key="bloc_regles"):
    st.markdown(f"**Avant de voler au Sénégal.** {RAPPEL}")

un = lambda x: f"{x:.1f}".replace(".", ",")  # un chiffre après la virgule : ces valeurs sont recopiées dans l'application de pilotage
reglages = [("Drone et but", f"{nom_drone.split(' et ')[0]}, {but.split(' et ')[0].lower()}"), ("Hauteur au-dessus du départ", f"{hauteur} m"), ("Détail au sol", f"{un(plan['cm'])} cm par pixel"),
            ("Recouvrement avant et latéral", f"{avant} % et {lateral} %"), ("Vitesse", f"{un(plan['vitesse'])} m/s"), ("Écart entre les photos, entre les lignes", f"{un(plan['pas'])} m, {un(plan['ecart'])} m"),
            *([("Photo minutée", f"toutes les {vol.MINUTERIE} s")] if nom_drone in vol.DJI_FLY else []),
            ("Direction des lignes", f"{plan['angle']:.0f}°"), ("Surface et photos", f"{un(ha)} ha, {plan['photos']} photos"), ("Durée et batteries", f"{sum(plan['durees']):.0f} min, {n} batterie{'s' if n > 1 else ''}"),
            ("Départ (latitude, longitude)", f"{plan['depart'][0]:.5f}, {plan['depart'][1]:.5f}"), ("Relief autour du départ", texte_relief)]
with st.expander("Tous les réglages"):
    st.table([{"Réglage": a, "Valeur": b} for a, b in reglages], hide_index=True)
st.subheader("4. Emporter le plan", anchor=False)
fly, codes = vol.application(nom_drone) == "fly", None
if fly:
    st.info(f"**Ce drone se pilote avec DJI Fly.** Le ZIP contient un fichier KMZ par batterie. DJI Fly n'a pas de bouton d'import : le mode d'emploi explique comment remplacer un trajet déjà créé. "
            f"Avant de lancer le trajet, démarrez la **photo minutée toutes les {vol.MINUTERIE} secondes** : le fichier ne déclenche pas les photos.", icon=":material/timer:")
    with st.expander("Plus sûr : partir d'un trajet créé sur votre drone (facultatif)"):
        st.write("Créez un trajet de 2 points dans DJI Fly, copiez son fichier .kmz ici. L'application reprend les codes de votre drone, et DJI Fly accepte plus facilement le plan.")
        if k := st.file_uploader("Trajet DJI Fly (.kmz)", ["kmz"], max_upload_size=5):
            if codes := vol.codes_dji(k.getvalue()):
                st.success("Codes de votre drone repris.")
            else:
                st.error("Ce fichier ne vient pas de DJI Fly.")
if plan["trop_long"]:
    st.error("Les fichiers ne sont pas proposés : une batterie ne suffirait pas pour finir une ligne.")
    st.stop()
if stops and not st.checkbox("J'ai lu les points à régler ci-dessus, et j'ai obtenu les accords nécessaires."):
    st.caption("Cochez cette case pour obtenir les fichiers.")
    st.stop()
a, b = st.columns(2)
with a:
    nom = S.get("pv_nom") or "Zone à photographier"
    st.download_button("Fichiers pour le drone (ZIP)", vol.archive(plan, nom, [*reglages, ("Établi le", f"{date.today():%d/%m/%Y}")], nom_drone, codes), "plan_de_vol.zip", "application/zip",
                       type="primary", icon=":material/flight_takeoff:", on_click="ignore", width="stretch")
with b:
    rapport("plan_de_vol.pdf", "Plan de vol", [(dessin(plan), "Rouge : la zone. Une couleur par batterie. Point blanc : le départ. Fond : Esri.")], reglages, RAPPEL, "pv_pdf",
            [("Contrôles automatiques", "\n".join("- " + t for _, t in alertes) or "Aucun problème trouvé sur les points vérifiés."), ("Conseil", conseil)])
st.caption("Le ZIP contient un fichier par batterie et un mode d'emploi. Après le vol, assemblez les photos en orthophoto (WebODM, Metashape ou Pix4D), puis ajoutez-la dans l'outil d'analyse.")
