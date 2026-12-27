import io

import cv2
import folium
import numpy as np
import requests
import streamlit as st
from PIL import Image
from streamlit_folium import st_folium
from streamlit_geolocation import streamlit_geolocation
from streamlit_image_coordinates import streamlit_image_coordinates

import base
from commun import FORMATS, coins_du_fichier, lire_image, titre
from detection import chercher_lieu, dessiner, detecter, gps_photo
from outils import position

NATURES = ["Puits ou trous", "Machines ou matériel", "Pollution de l'eau", "Arbres coupés", "Autre"]
S = st.session_state


def jpeg(image, cote=1600):
    """Nouvelle image sans données cachées (ni GPS, ni appareil, ni date)."""
    im = Image.fromarray(image)
    im.thumbnail((cote, cote))
    t = io.BytesIO()
    im.save(t, "JPEG", quality=85)
    return t.getvalue()


def flouter(image, zones):
    y = image.copy()
    for x0, y0, x1, y1 in zones:
        z = y[y0:y1, x0:x1]
        if z.size:
            p = cv2.resize(z, (max(1, (x1 - x0) // max(8, (x1 - x0) // 6)), max(1, (y1 - y0) // max(8, (y1 - y0) // 6))), interpolation=cv2.INTER_AREA)
            y[y0:y1, x0:x1] = cv2.resize(p, (x1 - x0, y1 - y0), interpolation=cv2.INTER_NEAREST)
    return y


def placer(pos, lieu):
    S.sig_pos, S.sig_lieu = pos, lieu


titre("Signaler un site", "Envoyez une photo et l'emplacement d'un site d'orpaillage possible. Aucun nom ni numéro n'est demandé.")
qui = base.destinataire()
if qui and base.permanente():
    st.info(f"Les signalements sont reçus par : **{qui}**. En cas de danger immédiat, appelez d'abord les secours.", icon=":material/mark_email_read:")
else:
    st.warning("**Version de démonstration.** Aucun service officiel ne reçoit ces signalements pour l'instant. "
               "Utilisez des photos d'essai, pas une vraie dénonciation.", icon=":material/science:")

if S.get("sig_code"):
    with st.container(border=True):
        st.subheader("Signalement enregistré", anchor=False)
        st.write("Notez ce code. C'est le seul moyen de suivre le signalement, et il ne révèle pas qui vous êtes.")
        st.code(S.sig_code, language=None)
        if st.button("Faire un autre signalement"):
            for k in [k for k in S if k.startswith("sig_")]:
                del S[k]
            st.rerun()
    st.stop()

with st.expander("Suivre un signalement avec son code", icon=":material/search:"):
    with st.form("suivi", border=False):
        code = st.text_input("Code de suivi", max_chars=12)
        if st.form_submit_button("Voir le statut") and code.strip():
            r = base.suivre(code)
            st.success(f"Statut : {r}") if r else st.error("Code inconnu. Vérifiez les lettres et les chiffres.")
with st.expander("Votre sécurité", icon=":material/shield:"):
    st.markdown("- Ne prenez aucun risque pour une photo, et ne vous approchez pas du site.\n"
                "- L'application n'enregistre ni votre nom, ni votre numéro, ni votre position, seulement celle du site que vous choisissez.\n"
                "- La photo est recopiée sans ses données cachées. Vous pouvez flouter les visages, les plaques et tout ce qui vous désigne.\n"
                "- L'hébergeur du site et votre opérateur peuvent garder des traces techniques de votre connexion : l'anonymat total n'est pas garanti.")

st.subheader("1. La photo", anchor=False)
f = st.file_uploader("Photo du site ou orthophoto", FORMATS, key=f"photo{S.get('tour_signalement', 0)}")
if not f:
    st.caption("Sur téléphone, ce bouton permet aussi de prendre une photo.")
    st.stop()
if S.get("sig_vu") != f.file_id:
    S.update(sig_vu=f.file_id, sig_flou=[], sig_clic=None, sig_pos=None, sig_lieu="")
    coins = coins_du_fichier(f)
    if coins:
        placer(position(coins, .5, .5, 1, 1), "Centre de l'orthophoto")
    elif gps := gps_photo(f):
        placer(gps, "Position enregistrée dans la photo")
image = lire_image(f)
h, w = image.shape[:2]
floue = flouter(image, S.sig_flou)
st.write("**Floutez ce qui identifie quelqu'un :** touchez chaque visage, plaque ou nom sur la photo. Avec une souris, vous pouvez aussi tracer un rectangle.")
taille = st.select_slider("Taille du flou au toucher", ["Petite", "Moyenne", "Grande"], "Moyenne", key="sig_taille")
k = min(1, 900 / w)
vue = Image.fromarray(floue).resize((round(w * k), round(h * k)))
c = streamlit_image_coordinates(vue, key="sig_trace", click_and_drag=True, width="stretch" if w > 700 else None, image_format="JPEG", jpeg_quality=85,
                                cursor="crosshair")
if c and c.get("unix_time") != S.sig_clic:
    S.sig_clic = c.get("unix_time")
    x, y = sorted((c["x1"], c["x2"])), sorted((c["y1"], c["y2"]))
    if x[1] - x[0] <= 4 or y[1] - y[0] <= 4:  # simple toucher : carré autour du doigt
        r = {"Petite": .04, "Moyenne": .08, "Grande": .15}[taille] * max(c["width"], c["height"])
        x, y = [x[0] - r, x[0] + r], [y[0] - r, y[0] + r]
    S.sig_flou = S.sig_flou + [[max(0, round(x[0] * w / c["width"])), max(0, round(y[0] * h / c["height"])),
                               min(w, round(x[1] * w / c["width"])), min(h, round(y[1] * h / c["height"]))]]
    st.rerun()
if S.sig_flou and st.button("Annuler le dernier flou", icon=":material/undo:"):
    S.sig_flou = S.sig_flou[:-1]
    st.rerun()

st.subheader("2. L'emplacement du site", anchor=False)
if S.sig_pos:
    st.success(f"{S.sig_lieu} : {S.sig_pos[0]:.5f}, {S.sig_pos[1]:.5f}. Corrigez sur la carte si besoin.")
else:
    st.info("La photo ne contient pas de position. Cherchez un lieu, puis cliquez sur la carte.")
with st.form("lieu", border=False):
    a, b = st.columns([3, 1], vertical_alignment="bottom")
    nom = a.text_input("Ville ou village le plus proche", placeholder="Kédougou")
    if b.form_submit_button("Chercher", width="stretch") and nom.strip():
        try:
            r = chercher_lieu(nom.strip())
        except requests.RequestException:
            st.error("Le service de recherche ne répond pas. Cliquez sur la carte.")
        else:
            if r:
                placer(r[:2], r[2])
                st.rerun()
            st.warning("Lieu introuvable. Cliquez sur la carte.")
if st.checkbox("Je suis sur le site : utiliser la position de mon appareil"):
    st.write("Cliquez sur la cible, puis acceptez :")
    g = streamlit_geolocation()
    if g and g.get("latitude") is not None and S.get("sig_gps") != (g["latitude"], g["longitude"]):
        S.sig_gps = (g["latitude"], g["longitude"])
        placer(S.sig_gps, "Position choisie par la personne")
        st.rerun()
carte = folium.Map(location=S.sig_pos or [14.4974, -14.4524], zoom_start=12 if S.sig_pos else 6)
if S.sig_pos:
    folium.Marker(S.sig_pos).add_to(carte)
clic = (st_folium(carte, height=360, use_container_width=True, returned_objects=["last_clicked"], key="sig_carte") or {}).get("last_clicked")
if clic and clic != S.get("sig_clic_carte"):
    S.sig_clic_carte = clic
    placer((clic["lat"], clic["lng"]), "Point choisi sur la carte")
    st.rerun()

st.subheader("3. Vérifier et envoyer", anchor=False)
nature = st.pills("Ce que vous avez vu", NATURES, default=NATURES[0])
texte = st.text_area("Précisions (facultatif)", max_chars=1000, placeholder="Exemple : plusieurs puits au bord de la rivière, activité surtout la nuit.",
                     help="N'écrivez ni votre nom, ni celui d'une autre personne.")
ok = st.checkbox("J'ai vérifié la photo et l'emplacement, et rien ne permet de m'identifier.")
if st.button("Envoyer le signalement", type="primary", icon=":material/send:", disabled=not (ok and S.sig_pos)):
    if S.get("envois", 0) >= 5:
        st.error("Limite de cinq signalements atteinte pour cette visite.")
        st.stop()
    with st.spinner("Recherche d'indices et enregistrement…"):
        trouves = detecter(floue, 0.25)
        try:
            code = base.ajouter(*S.sig_pos, S.sig_lieu, nature or "Autre", texte, [[n, round(s, 2)] for n, s, _ in trouves], jpeg(floue),
                                jpeg(dessiner(floue, trouves)) if trouves else None)
        except Exception:
            st.error("Le signalement n'a pas été enregistré : la base de données ne répond pas. Réessayez dans quelques minutes.")
            st.stop()
    if not code:
        st.error("Trop de signalements reçus aujourd'hui. Réessayez demain.")
        st.stop()
    S.envois = S.get("envois", 0) + 1
    S.tour_signalement = S.get("tour_signalement", 0) + 1
    S.sig_code = code
    st.rerun()
if not S.sig_pos:
    st.caption("Il manque l'emplacement du site.")
elif not ok:
    st.caption("Cochez la case pour pouvoir envoyer.")
