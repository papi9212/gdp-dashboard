import io
from datetime import date

import folium
import numpy as np
import requests
import streamlit as st
from folium.plugins import Draw
from PIL import Image, ImageDraw
from streamlit_folium import st_folium

import ecouter
import extensions
import satellite
import vol
from commun import nombre, rapport, titre
from detection import chercher_lieu
from ma_position import bouton_position
from territoire import region

S = st.session_state
COULEURS = ("#FFEB3B", "#4FC3F7", "#FF8A65", "#AED581", "#CE93D8", "#FFFFFF")
RAPPEL = ("Demandez l'autorisation de l'ANACIM avant tout vol, et celle du ministère de l'Intérieur pour un drone avec caméra. Le vol de loisir est interdit au Sénégal. "
          "Volez de jour, à 100 m de hauteur au plus, sans perdre le drone de vue, et jamais au-dessus d'un public. Un quartier très construit demande une autorisation spéciale. "
          "Vérifiez aussi les interdictions temporaires, le vent, la pluie, les lignes électriques et les antennes : l'application ne les connaît pas. "
          "Ce plan vient d'un prototype de recherche, pas encore essayé sur un vrai drone. Le pilote reste seul responsable.")
titre("Plan de vol", "L'application prépare le vol de votre drone.")
LIMITES = ("- Hauteur calculée à partir du détail voulu, entre 50 et 100 m.\n- La direction des lignes est celle qui demande le moins de temps.\n- 60 % de l'autonomie annoncée est utilisée ; le reste couvre la montée, le retour et la réserve.\n"
      "- Durées estimées sans vent.\n- Règles : règlement RAS 06, annexe 5, de l'ANACIM. Aérodromes : OurAirports. Une piste récente ou militaire peut manquer.")
st.html("""<style>.st-key-gros button{min-height:54px;font-size:1.05rem}.trois{display:flex;gap:.5rem;margin:.2rem 0}
.trois div{flex:1;background:#fff;border:2px solid #C9D3D1;border-radius:8px;padding:.6rem .3rem;text-align:center;font-size:.95rem}.trois b{display:block;font-size:1.5rem;line-height:1.3}</style>""")
if "plan_vol" not in extensions.actives():
    st.info("**Cette extension s'ouvre avec un code.** Demandez-le à l'administrateur, puis saisissez-le dans la page Extensions.", icon=":material/lock:")
    st.page_link(S.pages["extensions_vue"], label="Demander l'accès ou saisir mon code", icon=":material/key:")
    st.stop()

S.setdefault("pv_etape", 1)
S.setdefault("pv_zone", None)
S.setdefault("pv_centre", None)
S.setdefault("pv_depart", None)
S.setdefault("pv_tour", 0)  # change la clé de la carte pour la recentrer
if s := S.pop("pv_dossier", None):  # arrivée depuis un dossier
    S.update(pv_centre=(s[0], s[1]), pv_zone=vol.carre(s[0], s[1], 200), pv_depart=None, pv_nom=s[2], pv_tour=S.pv_tour + 1, pv_etape=2)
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


def aller(n):
    S.pv_etape = n


def suivant(texte, pret=True):
    """Bouton principal, avec un retour vers l'étape précédente."""
    with st.container(horizontal=True, key="navigation"):
        if S.pv_etape > 1:
            st.button("Retour", icon=":material/arrow_back:", on_click=aller, args=(S.pv_etape - 1,), key="retour")
        if texte:
            st.button(texte, type="primary", icon=":material/arrow_forward:", disabled=not pret, on_click=aller, args=(S.pv_etape + 1,), width="stretch", key="suite")


def centrer(lat, lon):
    """Nouveau centre : la zone carrée suit."""
    S.pv_centre, S.pv_depart, S.pv_tour = (lat, lon), None, S.pv_tour + 1
    S.pv_zone = vol.carre(lat, lon, S.get("pv_cote") or 200)


for k in ("pv_but", "pv_cote", "pv_libre"):  # garder les réponses quand on change d'écran
    if k in S:
        S[k] = S[k]
if not S.pv_zone:
    S.pv_etape = 1
st.html('<ol class="etapes">' + "".join(f'<li class="{"actif" if i == S.pv_etape else "fait" if i < S.pv_etape else ""}"><span>{"✓" if i < S.pv_etape else i}</span>{n}</li>' for i, n in enumerate(("Où ?", "Quoi ?", "Voler"), 1)) + "</ol>")
if S.get("pv_etape_vue", 1) != S.pv_etape:
    S.pv_etape_vue = S.pv_etape
    st.html(f"<script>/*{S.pv_etape}*/document.querySelector('[data-testid=stMain]')?.scrollTo(0,0)</script>", unsafe_allow_javascript=True)

# ---------- 1. Où ? ----------
if S.pv_etape == 1:
    st.subheader("Où voulez-vous voler ?", anchor=False)
    g = bouton_position("pv_gps")
    if g and g["t"] != S.get("pv_gps_t"):
        S.pv_gps_t = g["t"]
        centrer(g["lat"], g["lng"])
        st.rerun()
    with st.form("pv_lieu", border=False):
        a, b = st.columns([3, 1], vertical_alignment="bottom")
        lieu = a.text_input("Ou écrivez une ville, un village", placeholder="Kédougou")
        if b.form_submit_button("Chercher", width="stretch") and lieu.strip():
            try:
                t = chercher_lieu(lieu.strip())
            except requests.RequestException:
                st.warning("La recherche ne répond pas. Touchez la carte.")
            else:
                if t:
                    centrer(t[0], t[1])
                    st.rerun()
                st.warning("Lieu introuvable. Essayez une ville plus grande, puis touchez la carte.")
    libre = S.get("pv_libre", False)
    if S.pv_centre and not libre:
        with st.container(key="gros"):
            c = st.segmented_control("Taille de la zone", [100, 200, 400], default=None if "pv_cote" in S else 200, key="pv_cote", width="stretch",
                                     format_func={100: "Petite", 200: "Moyenne", 400: "Grande"}.get) or 200
        st.caption({100: "Environ 1 terrain de football.", 200: "Environ 6 terrains de football.", 400: "Environ 22 terrains de football."}[c])
        if S.get("pv_cote_vu", 200) != c:
            S.pv_cote_vu, S.pv_zone, S.pv_depart = c, vol.carre(*S.pv_centre, c), None
    st.write("**Touchez le pentagone sur la carte**, puis touchez chaque coin de la zone. Finissez sur le premier coin." if libre else
             "**Le carré rouge sera photographié.** Touchez la carte pour le déplacer." if S.pv_zone else "**Touchez la carte** à l'endroit à photographier.")
    c = S.pv_centre
    carte = fond_de_carte(c or [14.4974, -14.4524], 16 if c else 7)
    if libre:
        Draw(draw_options={"polyline": False, "circle": False, "marker": False, "circlemarker": False, "polygon": {"allowIntersection": False}}, edit_options={"edit": False}).add_to(carte)
    if S.pv_zone:
        folium.Polygon(S.pv_zone, color="#E31B23", weight=4, fill=True, fill_opacity=.1).add_to(carte)
    r = st_folium(carte, height=430, use_container_width=True, returned_objects=["last_active_drawing"] if libre else ["last_clicked"], key=f"pv_carte{S.pv_tour}{libre}") or {}
    if libre and (g := r.get("last_active_drawing")) and g["geometry"]["type"] == "Polygon" and g != S.get("pv_dessin"):
        z = [(la, lo) for lo, la in g["geometry"]["coordinates"][0][:-1]]
        S.pv_dessin, S.pv_zone, S.pv_depart, S.pv_centre = g, z, None, tuple(np.mean(z, 0))
        st.rerun()
    if not libre and (q := r.get("last_clicked")) and q != S.get("pv_touche"):
        S.pv_touche = q
        centrer(q["lat"], q["lng"])
        st.rerun()
    probleme = None
    if S.pv_zone:
        ha = vol.surface(S.pv_zone)
        if vol._croise(S.pv_zone):
            probleme = "Le contour se croise. Dessinez la zone de nouveau."
        elif not .2 <= ha <= 400:
            probleme = f"La zone mesure {nombre(ha)} hectares. Elle doit faire entre 0,2 et 400 hectares."
        if probleme:
            st.error(probleme)
    suivant("Continuer", bool(S.pv_zone) and not probleme)
    st.toggle("Dessiner la zone moi-même", key="pv_libre")
    st.stop()

# ---------- 2. Quoi ? ----------
ha = vol.surface(S.pv_zone)
liste = [*vol.DRONES, "Autre drone"]
S.setdefault("pv_drone", liste[0])
S.setdefault("pv_reglages", {})
nom_drone, but = S.pv_drone, S.get("pv_but") or "Maisons et parcelles"
if S.pv_etape == 2:
    st.subheader("Que voulez-vous regarder ?", anchor=False)
    ICONES = {"Maisons et parcelles": "🏠 Maisons", "Orpaillage": "⛏️ Orpaillage", "Inondation": "💧 Inondation", "Côte et avancée de la mer": "🌊 Mer", "Forêt": "🌳 Forêt"}
    S.setdefault("pv_but", but)
    with st.container(key="gros"):
        but = st.pills("Que voulez-vous regarder ?", list(vol.BUTS), key="pv_but", format_func=ICONES.get, label_visibility="collapsed") or but
    st.subheader("Quel est votre drone ?", anchor=False)
    nom_drone = S.pv_drone = st.selectbox("Quel est votre drone ?", liste, index=liste.index(S.pv_drone), label_visibility="collapsed")
    st.caption("Le nom est écrit sur le drone ou sur sa boîte.")
drone = vol.DRONES.get(nom_drone)
if not drone:
    v = S.setdefault("pv_capteur", [13.2, 8.8, 8.8, 5472, 25])
    if S.pv_etape == 2:
        st.info("Pour un autre drone, il faut les chiffres de sa caméra. Ils sont dans la notice. Demandez à un spécialiste si besoin.")
        a, b, d, e, f = st.columns(5)
        v[:] = [a.number_input("Largeur du capteur (mm)", 3.0, 60.0, v[0]), b.number_input("Hauteur du capteur (mm)", 2.0, 50.0, v[1]), d.number_input("Focale réelle (mm)", 2.0, 100.0, v[2]),
                e.number_input("Photo : pixels en largeur", 1000, 15000, v[3]), f.number_input("Autonomie (min)", 8, 90, v[4])]
    drone = (v[0] / v[2], v[1] / v[2], v[3], 2.5, v[4])
cm, avant, lateral, conseil = vol.BUTS[but]
auto = vol.hauteur_pour(drone, cm)
k = f"{but}{nom_drone}{auto}"
hauteur, avant, lateral = S.pv_reglages.get(k, (auto, avant, lateral))
if S.pv_etape == 2:
    with st.expander("Réglages de spécialiste (facultatif)", icon=":material/tune:"):
        a, b, d = st.columns(3)
        hauteur = a.slider("Hauteur de vol (m)", vol.H_MIN, vol.H_MAX, hauteur, 5, key="pv_h" + k, help="100 m au plus sans permission spéciale. 50 m au moins, pour rester au-dessus des toits et des arbres.")
        avant = b.slider("Recouvrement avant (%)", 60, 90, avant, 5, key="pv_a" + k)
        lateral = d.slider("Recouvrement latéral (%)", 50, 90, lateral, 5, key="pv_l" + k)
        S.pv_reglages[k] = (hauteur, avant, lateral)
    suivant("Préparer mon vol")
    st.stop()

# ---------- 3. Voler ----------
plan = vol.calculer(S.pv_zone, drone, hauteur, avant, lateral, S.pv_depart)
n, minutes = len(plan["vols"]), sum(plan["durees"])
if n > 12:
    st.error(f"La zone est trop grande : il faudrait {n} batteries. Revenez en arrière et choisissez une zone plus petite.")
    suivant(None)
    st.stop()
alertes = vol.controles(plan, bool(region(*np.mean(S.pv_zone, 0))))
try:
    with st.spinner("Préparation du vol…"):
        pts = tuple((round(la, 5), round(lo, 5)) for la, lo in [plan["depart"], *(tuple(np.array(a) + (np.array(b) - a) * t) for v in plan["vols"] for a, b in v for t in (0, .25, .5, .75, 1))])
        alt = relief(pts)
    haut, bas = max(alt.values()) - alt[pts[0]], min(alt.values()) - alt[pts[0]]
    texte_relief = f"de {bas:+.0f} à {haut:+.0f} m"
    if haut > 15:
        alertes.append(("stop" if hauteur - haut < 40 else "attention", f"Le terrain monte de {haut:.0f} m au-dessus du départ : le drone n'y sera qu'à {hauteur - haut:.0f} m du sol. Décollez du point le plus haut."))
    if bas < -15:
        alertes.append(("stop" if hauteur - bas > 100 else "attention", f"Le terrain descend de {-bas:.0f} m : le drone y sera à {hauteur - bas:.0f} m du sol"
                        + (", au-delà des 100 m permis. Baissez la hauteur ou choisissez une zone plus petite." if hauteur - bas > 100 else ", avec des photos moins détaillées.")))
except Exception:  # réseau, fichier absent en mer
    texte_relief = "non vérifié"
    alertes.append(("attention", "Le relief n'a pas pu être vérifié. Regardez s'il y a une colline, un pylône ou un grand arbre."))
stops, autres = [t for g, t in alertes if g == "stop"], [t for g, t in alertes if g != "stop"]

app = vol.application(nom_drone)
GESTES = {"pilot2": ["Téléchargez les fichiers.", "Copiez le fichier zone.kml sur la carte SD de la radiocommande.", "Dans DJI Pilot 2, importez-le comme zone de cartographie.", f"Mettez la hauteur à {hauteur} mètres.", "Vérifiez, puis décollez."],
          "litchi": ["Téléchargez les fichiers.", "Ouvrez Litchi Hub et importez le fichier litchi vol 1.", "Dans Litchi, ouvrez la mission.", "Vérifiez la hauteur et le retour, puis décollez."],
          "fly": ["Téléchargez les fichiers.", "Mettez le fichier dans DJI Fly. C'est l'étape difficile : faites-la avec quelqu'un qui connaît l'ordinateur. Le mode d'emploi est dans le ZIP.",
                  f"Avant de partir, lancez la photo automatique toutes les {vol.MINUTERIE} secondes.", "Vérifiez la hauteur et le retour, puis lancez le trajet."],
          "pixhawk": ["Téléchargez les fichiers.", "Ouvrez le fichier pixhawk vol 1 dans Mission Planner.", "Vérifiez la hauteur et le retour, puis décollez."]}[app]
AVANT = ["Demandez l'autorisation de l'ANACIM. Le vol de loisir est interdit.", "Volez de jour, sans pluie et sans vent fort.", "Regardez les fils électriques, les antennes et les arbres.", "Éloignez les gens. Gardez toujours le drone en vue."]
pl = "s" if n > 1 else ""
if stops:
    st.error("### 🔴 Ne volez pas encore\n" + "\n".join("- " + t for t in stops))
elif autres:
    st.warning("### 🟠 Vérifiez d'abord\n" + "\n".join("- " + t for t in autres))
else:
    st.success("### 🟢 Le plan est prêt\nAucun problème trouvé pour les aéroports, la hauteur, la distance et le terrain. L'autorisation reste obligatoire.")
if stops and autres:
    st.warning("\n".join("- " + t for t in autres))
st.html(f'<div class="trois"><div>🔋<b>{n}</b>batterie{pl}</div><div>⏱️<b>{minutes:.0f}</b>minutes</div><div>↕️<b>{hauteur}</b>mètres</div></div>')
etat = "Ne volez pas encore. " + " ".join(stops) if stops else "Vérifiez d'abord. " + " ".join(autres) if autres else "Le plan est prêt."
ecouter.bouton(f"{etat} Il faut {n} batterie{pl}. Le vol dure {minutes:.0f} minutes, à {hauteur} mètres de hauteur. Avant de voler. " + " ".join(AVANT) + " Ensuite. " + " ".join(GESTES))

m = fond_de_carte(tuple(np.mean(S.pv_zone, 0)), 16)
folium.Polygon(S.pv_zone, color="#E31B23", weight=3, fill=False).add_to(m)
for i, v in enumerate(plan["vols"]):
    folium.PolyLine([q for l in v for q in l], color=COULEURS[i % 6], weight=2.5, tooltip=f"Batterie {i + 1} : {plan['durees'][i]:.0f} min").add_to(m)
folium.CircleMarker(plan["depart"], radius=10, color="black", weight=3, fill=True, fill_color="white", fill_opacity=1, tooltip="Départ et retour").add_to(m)
tous = np.array([*S.pv_zone, plan["depart"]])
m.fit_bounds([tous.min(0).tolist(), tous.max(0).tolist()])
st.write("⚪ **Mettez-vous au point blanc pour décoller.** Vous êtes ailleurs ? Touchez la carte à cet endroit." + (" Une couleur par batterie." if n > 1 else ""))
clic = (st_folium(m, height=420, use_container_width=True, returned_objects=["last_clicked"], key="pv_plan" + str(hash(tuple(map(tuple, S.pv_zone))))) or {}).get("last_clicked")
if clic and clic != S.get("pv_clic"):
    S.pv_clic, S.pv_depart = clic, (clic["lat"], clic["lng"])
    st.rerun()

a, b = st.columns(2, gap="large")
a.markdown("#### Avant de voler\n" + "\n".join("- " + t for t in AVANT))
b.markdown("#### Comment faire\n" + "\n".join(f"{i}. {t}" for i, t in enumerate(GESTES, 1)))

un = lambda x: f"{x:.1f}".replace(".", ",")  # un chiffre après la virgule : ces valeurs sont recopiées dans l'application de pilotage
reglages = [("Drone et but", f"{nom_drone.split(' et ')[0]}, {but.split(' et ')[0].lower()}"), ("Hauteur au-dessus du départ", f"{hauteur} m"), ("Détail au sol", f"{un(plan['cm'])} cm par pixel"),
            ("Recouvrement avant et latéral", f"{avant} % et {lateral} %"), ("Vitesse", f"{un(plan['vitesse'])} m/s"), ("Écart entre les photos, entre les lignes", f"{un(plan['pas'])} m, {un(plan['ecart'])} m"),
            *([("Photo minutée", f"toutes les {vol.MINUTERIE} s")] if app == "fly" else []),
            ("Direction des lignes", f"{plan['angle']:.0f}°"), ("Surface et photos", f"{un(ha)} ha, {plan['photos']} photos"), ("Durée et batteries", f"{minutes:.0f} min, {n} batterie{pl}"),
            ("Départ (latitude, longitude)", f"{plan['depart'][0]:.5f}, {plan['depart'][1]:.5f}"), ("Relief autour du départ", texte_relief)]
codes = None
with st.expander("Détails pour un spécialiste", icon=":material/tune:"):
    st.table([{"Réglage": a, "Valeur": b} for a, b in reglages], hide_index=True)
    st.caption(f"Conseil : {conseil}")
    if app == "fly":
        st.write("**Pour que DJI Fly accepte mieux le plan :** créez un trajet de 2 points dans DJI Fly, et ajoutez son fichier .kmz ici. L'application reprend les codes de votre drone.")
        if f := st.file_uploader("Trajet DJI Fly (.kmz)", ["kmz"], max_upload_size=5):
            if codes := vol.codes_dji(f.getvalue()):
                st.success("Codes de votre drone repris.")
            else:
                st.error("Ce fichier ne vient pas de DJI Fly.")
if plan["trop_long"]:
    st.error("Une batterie ne suffirait pas. Revenez en arrière et choisissez une zone plus petite.")
elif not stops or st.checkbox("J'ai lu les points en rouge, et j'ai obtenu les accords nécessaires."):
    a, b = st.columns(2)
    with a:
        nom = S.get("pv_nom") or "Zone à photographier"
        st.download_button("Télécharger pour le drone", vol.archive(plan, nom, [*reglages, ("Établi le", f"{date.today():%d/%m/%Y}")], nom_drone, codes), "plan_de_vol.zip", "application/zip",
                           type="primary", icon=":material/flight_takeoff:", on_click="ignore", width="stretch")
    with b:
        rapport("plan_de_vol.pdf", "Plan de vol", [(dessin(plan), "Rouge : la zone. Une couleur par batterie. Point blanc : le départ. Fond : Esri.")], reglages, RAPPEL, "pv_pdf",
                [("Contrôles automatiques", "\n".join("- " + t for _, t in alertes) or "Aucun problème trouvé sur les points vérifiés."), ("Conseil", conseil)])
st.page_link(S.pages["orthophoto"], label="Après le vol : assembler mes photos", icon=":material/auto_awesome_mosaic:")
suivant(None)
with st.expander("Toutes les règles de vol au Sénégal", icon=":material/gavel:"):
    st.write(RAPPEL)
with st.expander("Comment le plan est calculé, et ses limites", icon=":material/info:"):
    st.markdown(LIMITES)
