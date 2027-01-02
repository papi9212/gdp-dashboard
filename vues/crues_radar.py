import io
import json

import altair as alt
import cv2
import numpy as np
import pandas as pd
import requests
import streamlit as st
from PIL import Image
from rasterio.errors import RasterioError

import choix_zone
import ecouter
import extensions
import radar
import satellite
from commun import legende, rapport, titre
from outils import fichier_csv, position
from territoire import vue_depart

S = st.session_state
titre("Crues par radar", "Le radar voit l'eau à travers les nuages, même en pleine saison des pluies.")
if "crues_radar" not in extensions.actives():
    st.info("**Cette extension s'ouvre avec un code.** Demandez-le à l'administrateur, puis saisissez-le dans la page Extensions.", icon=":material/lock:")
    st.page_link(S.pages["extensions_vue"], label="Demander l'accès ou saisir mon code", icon=":material/key:")
    st.stop()
ERREURS = (requests.RequestException, RasterioError, KeyError, ValueError)
MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre")
COURTS = ("janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc.")
LIMITES = ("Le radar voit mal l'eau entre les maisons et sous les plantes : en ville, « rien vu » ne veut pas dire « pas d'inondation ». Il passe tous les 12 jours environ : une inondation de quelques jours peut être manquée. "
           "Le vent, la marée, le sable lisse ou une rizière peuvent tromper l'outil. Il ne mesure pas la profondeur. À vérifier sur place.")
jour = lambda d: f"{'1er' if d.day == 1 else d.day} {MOIS[d.month - 1]}"
ha_ = lambda x: f"{x:,.0f}".replace(",", " ") if x >= 10 else f"{x:.1f}".replace(".", ",")
S.setdefault("cr_vue", vue_depart(S.get("agent")))
S.setdefault("cr_tour", 0)


@st.cache_data(ttl=86400, max_entries=10, show_spinner=False)
def fond(coins, cote=1000):
    """Photo satellite de la zone, pour se repérer. Gris si elle ne vient pas."""
    (n, o), (_, e), (s, _) = coins[0], coins[1], coins[2]
    try:
        r = requests.get(satellite.ESRI + "/export", timeout=15, params={"bbox": f"{o},{s},{e},{n}", "bboxSR": 4326, "imageSR": 4326, "size": f"{cote},{cote}", "format": "jpg", "f": "image"})
        r.raise_for_status()
        return np.array(Image.open(io.BytesIO(r.content)).convert("RGB").resize((cote, cote)))
    except (requests.RequestException, OSError):
        return np.full((cote, cote, 3), 120, "uint8")


def poser(image, couches):
    v = image.copy()
    for m, c, f in couches:
        g = cv2.resize(m.astype("uint8"), v.shape[1::-1], interpolation=cv2.INTER_NEAREST) > 0
        v[g] = (v[g] * (1 - f) + np.array(c) * f).astype("uint8")
    return v


def _essai():
    S.cr_lieu, S.cr_nom, S.cr_an = (14.9080, -12.4540, 2600), "Bakel", 2024


# ---------- 1. Où ? ----------
if not S.get("cr_lieu"):
    st.write("**Quel endroit ?** Cherchez une ville ou tapez des coordonnées, puis placez le cadre rouge. L'outil marche bien près des fleuves, des champs et des grands bassins.")
    if t := choix_zone.rechercher("cr", 13.5, "Matam"):
        S.cr_vue, S.cr_tour, S.cr_nom = t["vue"], S.cr_tour + 1, t["nom"]
    r = choix_zone.choisir(S.cr_vue, S.cr_tour, f"cr_zone{S.get('cr_visite', 0)}", {"mini": 1, "maxi": 5.5, "zoom": 14}, "✓ Regarder ici")
    if r and r["t"] != S.get("cr_t"):
        z = np.array(r["zone"], float)
        c, m = z.mean(0), (z[:, 0].max() - z[:, 0].min()) * 111_195
        S.update(cr_t=r["t"], cr_vue=r["vue"], cr_visite=S.get("cr_visite", 0) + 1, cr_lieu=(round(float(c[0]), 5), round(float(c[1]), 5), int(np.clip(round(m, -2), 1000, 5500))))
        st.rerun()
    st.button("Essayer avec Bakel : la crue de 2024", icon=":material/play_arrow:", on_click=_essai)
    st.stop()

# ---------- 2. Quelle année ? ----------
lat, lon, metres = S.cr_lieu
if st.button("Autre endroit", icon=":material/arrow_back:"):
    for k in ("cr_lieu", "cr_nom", "cr_ouvert"):
        S.pop(k, None)
    st.rerun()
an = st.selectbox("Saison des pluies", radar.annees(), key="cr_an")
try:
    with st.spinner("Lecture des images radar de toute la saison… 15 à 40 secondes."):
        r = radar.saison(lat, lon, metres, an)
except ERREURS:
    st.error("Les images radar ne répondent pas. Réessayez dans quelques minutes.")
    st.stop()
if not r:
    st.warning(f"Il n'y a pas assez d'images radar de cet endroit en {an}. Choisissez une autre année.")
    st.stop()
q, d = radar.resume(r), r["dates"]
nom = S.get("cr_nom") or f"{lat:.4f}, {lon:.4f}"
e, f = metres / 2 / 111_195, metres / 2 / 111_195 / np.cos(np.radians(lat))
coins = ((lat + e, lon - f), (lat + e, lon + f), (lat - e, lon - f), (lat - e, lon + f))

# ---------- 3. Ce qui s'est passé ----------
st.subheader(f"{nom}, {an}", anchor=False)
if q["max"] is None:
    st.info("**Aucune grande étendue d'eau nouvelle n'a été vue.** En ville, cela ne prouve pas qu'il n'y a pas eu d'inondation : le radar voit mal l'eau entre les maisons.", icon=":material/info:")
    texte = f"{nom}, {an}. Le radar n'a vu aucune grande étendue d'eau nouvelle."
else:
    (a0, a1), (b0, b1) = q["arrivee"], q["retrait"]
    arrivee = f"entre le {jour(a0)} et le {jour(a1)}" if a0 else f"avant le {jour(a1)}"
    retrait = f"entre le {jour(b0)} et le {jour(b1)}" if b1 else f"après le {jour(b0)}"
    st.markdown(f"#### 🌊 Jusqu'à {ha_(q['ha'][q['max']])} hectares d'eau en plus, le {jour(d[q['max']])}")
    st.write(f"**L'eau arrive** {arrivee}.  \n**L'eau se retire** {retrait}." + ("  \nL'eau est aussi venue à d'autres moments de la saison." if q["autres"] else ""))
    texte = f"{nom}, {an}. Jusqu'à {ha_(q['ha'][q['max']])} hectares d'eau en plus, le {jour(d[q['max']])}. L'eau arrive {arrivee}. Elle se retire {retrait}. Allez vérifier sur place."
ecouter.bouton(texte)
t = pd.DataFrame({"jour": [f"{x.day} {COURTS[x.month - 1]}" for x in d], "ha": [round(x, 1) for x in q["ha"]]})
st.altair_chart(alt.Chart(t).mark_bar(color="#143CFF").encode(x=alt.X("jour:N", sort=None, title="Passages du radar"), y=alt.Y("ha:Q", title="Hectares d'eau en plus"),
                                                              tooltip=[alt.Tooltip("jour:N", title="Jour"), alt.Tooltip("ha:Q", title="Hectares")]).properties(height=240), width="stretch")

photo = fond(coins)
EAU, PLUS = (120, 200, 230), (20, 60, 255)
vue = st.segmented_control("Carte", ["Jour par jour", "Combien de temps"], default="Jour par jour", key="cr_carte", label_visibility="collapsed", width="stretch") or "Jour par jour"
jours = radar.duree(r)
if vue == "Jour par jour":
    k = st.select_slider("Passage du radar", range(len(d)), value=q["max"] if q["max"] is not None else len(d) - 1, format_func=lambda i: jour(d[i]), key=f"cr_jour{lat}{lon}{an}")
    st.image(poser(photo, [(r["toujours"], EAU, .6), (r["crue"][k], PLUS, .6)]), f"Le {jour(d[k])} {an} : {ha_(q['ha'][k])} hectares d'eau en plus", width="stretch")
    legende(["Eau nouvelle", "Eau ou sol lisse, présent aussi en saison sèche"], [PLUS, EAU])
else:
    st.image(poser(photo, [((jours > 0) & (jours < 30), (170, 205, 255), .65), ((jours >= 30) & (jours < 60), (70, 120, 255), .65), (jours >= 60, (15, 20, 130), .65)]), "Temps passé sous l'eau pendant la saison", width="stretch")
    legende(["Moins d'un mois", "Un à deux mois", "Plus de deux mois"], [(170, 205, 255), (70, 120, 255), (15, 20, 130)])
st.caption(f"Fond : photo satellite récente (Esri, Vantor), pour se repérer. Radar : {len(d)} passages, {radar.SOURCE}.")

# ---------- 4. À emporter ----------
formes = []
h = len(jours)
if q["max"] is not None:
    for c in cv2.findContours(r["crue"][q["max"]].astype("uint8"), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
        if len(c) > 2:
            la, lo = position(coins, *map(float, c[:, 0].mean(0)), h, h)
            formes.append({"type": "Feature", "properties": {"lieu": nom, "jour": str(d[q["max"]]), "hectares": round(cv2.contourArea(c) * .01, 2), "latitude": round(la, 5), "longitude": round(lo, 5)},
                           "geometry": {"type": "Polygon", "coordinates": [[list(position(coins, float(x) + .5, float(y) + .5, h, h)[::-1]) for x, y in [*c[:, 0], c[0, 0]]]]}})
a, b, c = st.columns(3)
a.download_button("Dates (Excel, CSV)", fichier_csv([{"Jour": str(x), "Hectares d'eau en plus": round(y, 1)} for x, y in zip(d, q["ha"])]), f"crue_{an}.csv", "text/csv", on_click="ignore", width="stretch", key="cr_csv")
if formes:
    b.download_button("Carte pour QGIS", json.dumps({"type": "FeatureCollection", "features": formes}, ensure_ascii=False), f"crue_{an}.geojson", "application/geo+json", on_click="ignore", width="stretch", key="cr_geo")
with c:
    m = q["max"] if q["max"] is not None else len(d) - 1
    rapport(f"crue_{an}.pdf", f"Crue vue par radar : {nom}, {an}", [(poser(photo, [(r["toujours"], EAU, .6), (r["crue"][m], PLUS, .6)]), f"Le {jour(d[m])} {an}")],
            ([("Eau en plus, au maximum", f"{ha_(q['ha'][m])} hectares, le {jour(d[m])}"), ("Arrivée de l'eau", arrivee), ("Retrait de l'eau", retrait)] if q["max"] is not None else [("Résultat", "Aucune grande étendue d'eau nouvelle vue")])
            + [("Passages du radar", len(d)), ("Source", radar.SOURCE)], LIMITES, "cr_pdf")
with st.expander("Fiabilité et limites", icon=":material/info:"):
    st.markdown("- **Comparé à des images normales prises à deux jours près :** accord de 92 % à Saint-Louis (5 images), 77 % à Bakel (4) et 69 % à Matam (2). Les réglages ont été choisis sur ces mêmes images.\n"
                "- **À Keur Massar et Yeumbeul, le radar ne suit pas l'eau.** N'utilisez pas cet outil dans un quartier dense.\n- " + LIMITES.replace(". ", ".\n- "))
