import folium
import numpy as np
import requests
import streamlit as st
from PIL import Image, ImageDraw
from streamlit_folium import st_folium
from streamlit_geolocation import streamlit_geolocation

from commun import coins_du_fichier, lire_image, png, rapport, saisir_coins, titre
from detection import CLASSES, chercher_lieu, detecter, gps_photo
from outils import fichier_csv, position

LIMITES = ("En validation, le modèle trouve environ 4 indices sur 10 : une image sans détection ne prouve pas l'absence d'orpaillage. "
           "Le score n'est pas une probabilité : un simple dessin a obtenu 94 sur 100. Une personne doit confirmer chaque indice avant tout signalement.")

def placer(position, lieu):
    st.session_state.position, st.session_state.lieu = position, lieu


st.session_state.setdefault("position", None)
st.session_state.setdefault("lieu", "")

titre("Orpaillage", "Ajoutez une photo ou une vue aérienne. L'outil encadre les indices possibles et prépare une fiche avec la position.",
      f"- Modèle YOLOv9 (GELAN-C).\n- {LIMITES}\n- Cette page n'enregistre et ne transmet rien : vous téléchargez vous-même le résultat.\n"
      "- Protégez les personnes : ne montrez pas de visage et ne notez pas votre nom dans la fiche si vous signalez un site.")
st.subheader("1. L'image", anchor=False)
fichier = st.file_uploader("Photo, image de drone ou de satellite", ["jpg", "jpeg", "png", "tif", "tiff"])
coins = None
if fichier:
    coins = coins_du_fichier(fichier)
    if st.session_state.get("fichier_vu") != fichier.file_id:
        st.session_state.fichier_vu = fichier.file_id
        if gps := gps_photo(fichier):
            placer(gps, "Position GPS de la photo")
    with st.expander("Image aérienne : coordonnées des quatre coins (facultatif)"):
        st.caption("Avec ces coordonnées, chaque indice détecté reçoit sa propre latitude et sa propre longitude.")
        coins = saisir_coins("orp") or coins

if not fichier:
    st.info("Ajoutez une image pour lancer la détection.")
    st.stop()

st.subheader("2. Les indices", anchor=False)
a, b = st.columns(2)
choix = a.pills("Indices à chercher", CLASSES, selection_mode="multi", default=CLASSES)
seuil = b.slider("Score minimal", 0.05, 0.95, 0.25, 0.05, help="Ce score classe les indices ; ce n'est pas une probabilité. Plus haut : moins de fausses alertes, mais plus d'indices manqués.")
zone_indices = st.container()
image = lire_image(fichier)
h, w = image.shape[:2]
with zone_indices, st.spinner("Détection en cours…"):
    trouves = [d for d in detecter(image, seuil) if d[0] in choix]
points = [position(coins, (q[0] + q[2]) / 2, (q[1] + q[3]) / 2, w, h) for _, _, q in trouves] if coins else []

st.subheader("3. Le lieu", anchor=False)
with st.form("recherche"):
    nom = st.text_input("Nom du lieu, au Sénégal", placeholder="Kédougou")
    if st.form_submit_button("Chercher") and nom.strip():
        try:
            t = chercher_lieu(nom.strip())
        except requests.RequestException:
            t = None
            st.error("Le service de recherche ne répond pas. Cliquez sur la carte.")
        else:
            if t is None:
                st.warning("Lieu introuvable. Cliquez sur la carte.")
        if t:
            placer(t[:2], t[2])
if st.checkbox("Utiliser la position GPS de mon appareil", help="Votre navigateur vous demandera votre accord. "
               "Rien n'est enregistré, mais la position figure dans le CSV que vous téléchargez."):
    st.write("Cliquez sur la cible, puis acceptez :")
    g = streamlit_geolocation()
    if g and g.get("latitude") is not None:
        ici = (g["latitude"], g["longitude"])
        if st.session_state.get("gps_vu") != ici:
            st.session_state.gps_vu = ici
            placer(ici, "Position GPS de l'appareil")
st.write("Vous pouvez aussi cliquer sur la carte pour placer le point exact.")
zone_carte = st.container()


with zone_carte:
    pos = position(coins, 0.5, 0.5, 1, 1) if coins else st.session_state.position
    lieu = "Centre de l'image géoréférencée" if coins else st.session_state.lieu
    carte = folium.Map(location=pos or [14.4974, -14.4524], zoom_start=(15 if coins else 10) if pos else 6)
    for (n, s, _), p in zip(trouves, points):
        folium.CircleMarker(p, radius=7, color="red", fill=True, tooltip=f"{n} {s:.2f}").add_to(carte)
    if pos and not coins:
        folium.Marker(pos).add_to(carte)
    clic = (st_folium(carte, height=380, use_container_width=True, returned_objects=["last_clicked"], key="carte") or {}).get("last_clicked")
    if clic and not coins and clic != st.session_state.get("dernier_clic"):
        st.session_state.dernier_clic = clic
        placer((clic["lat"], clic["lng"]), "Point choisi sur la carte")
        st.rerun()
    if pos:
        st.success(f"{lieu} : latitude {pos[0]:.5f}, longitude {pos[1]:.5f}")

with zone_indices:
    rendu = Image.fromarray(image)
    dessin = ImageDraw.Draw(rendu)
    trait = max(2, max(image.shape) // 300)
    for n, s, q in trouves:
        dessin.rectangle(q, outline=(255, 0, 0), width=trait)
        # La police intégrée n'a pas les lettres accentuées
        texte, taille = f"{n} {s:.2f}".replace("é", "e"), max(13, max(image.shape) // 40)
        x, y = q[0], max(0, q[1] - taille - 6)
        x = max(0, min(x, rendu.width - int(dessin.textlength(texte, font_size=taille)) - 8))
        dessin.rectangle(dessin.textbbox((x + 4, y + 2), texte, font_size=taille), fill=(255, 0, 0), outline=(255, 0, 0), width=4)
        dessin.text((x + 4, y + 2), texte, fill=(255, 255, 255), font_size=taille)
    c = st.columns(3)
    c[0].metric("Indices trouvés", len(trouves), border=True)
    c[1].metric("Meilleur score", f"{max(s for _, s, _ in trouves) * 100:.0f} / 100" if trouves else "Aucune", border=True)
    c[2].metric("Position", "Connue" if pos else "À préciser", border=True)
    st.image(rendu, width="stretch" if image.shape[1] > 700 else "content")
    if not trouves:
        st.info("Aucun indice trouvé. Cela ne prouve pas l'absence d'orpaillage : baissez le score minimal ou essayez une image plus nette.")
    if trouves:
        if not pos:
            st.warning("Aucun lieu choisi : indiquez-le plus bas, sinon la position restera vide dans la fiche.")
        lignes = []
        for k, (n, s, q) in enumerate(trouves):
            p = points[k] if coins else pos
            lignes.append({"Latitude": round(p[0], 6) if p else "", "Longitude": round(p[1], 6) if p else "",
                           "Position": "de l'indice" if coins else "du lieu signalé" if p else "", "Lieu": lieu if p else "",
                           "Indice": n, "Score": round(s, 2), "x1": q[0], "y1": q[1], "x2": q[2], "y2": q[3]}
                          | ({"Coins de l'image (lat lon)": " | ".join(f"{a:.6f} {b:.6f}" for a, b in coins), "SCR": "EPSG:4326"} if coins else {}))
        st.dataframe([{"Indice": l["Indice"], "Score (sur 100)": round(l["Score"] * 100), "Latitude": str(l["Latitude"]),
                       "Longitude": str(l["Longitude"]), "Position": l["Position"]} for l in lignes], hide_index=True)
        a, b, c = st.columns(3)
        with a:
            rapport("fiche_orpaillage.pdf", "Indices possibles d'orpaillage", [(rendu, "Indices encadrés en rouge")],
                    [("Lieu", lieu if pos else "non précisé"), ("Latitude, longitude", f"{pos[0]:.5f}, {pos[1]:.5f}" if pos else "non précisées")]
                    + [(f"Indice {k} : {l['Indice']}", f"score {l['Score'] * 100:.0f} / 100") for k, l in enumerate(lignes[:11], 1)], LIMITES, "orp_pdf")
        b.download_button("Liste (CSV)", fichier_csv(lignes), "detections.csv", "text/csv", on_click="ignore", width="stretch")
        c.download_button("Image annotée (PNG)", png(np.array(rendu)), "detections.png", "image/png", on_click="ignore", width="stretch")
    if not st.session_state.get("agent"):
        st.page_link(st.session_state.pages["signaler"], label="Envoyer un signalement aux agents", icon=":material/add_location_alt:")
    st.caption(LIMITES)
