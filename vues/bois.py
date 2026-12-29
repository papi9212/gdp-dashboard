import numpy as np
import streamlit as st
from PIL import Image, ImageDraw

from commun import (FORMATS, Exemple, avant_apres, coins_du_fichier, deux_images, geotiff, legende, png, pourcent, rapport, saisir_coins,
                    surface_pixel, titre)
from outils import fichier_csv, position
from vegetation import avis_modele, pertes, zones

ROUGE, ORANGE, VERT = (214, 30, 40), (245, 150, 20), (30, 140, 60)
LIMITES = ("L'outil voit une végétation qui a disparu, pas sa cause : coupe, feu, mine, récolte ou sécheresse. Comparez deux images de la même saison. "
           "Il ne voit pas la coupe de quelques arbres isolés. Chaque zone doit être vérifiée sur place.")
S = st.session_state

titre("Coupe de bois", "Ajoutez deux images de la même forêt. L'outil montre où la végétation verte a disparu.",
      "- Étape 1 : un indice de couleur repère ce qui était vert et ne l'est plus.\n"
      "- Étape 2 : le modèle d'occupation du sol de la thèse donne un deuxième avis. S'il voit aussi un changement, la perte est « probable », sinon « à vérifier ».\n"
      "- Test sur deux coupes en Inde, avec carte de référence : score IoU de 0,94 pour une coupe nette et de 0,68 pour une forêt claire au bord d'une mine. "
      "Scores optimistes : deux images seulement, avec une référence tirée elle aussi d'indices de végétation. Aucun test n'a encore été fait sur une forêt du Sénégal.\n"
      f"- {LIMITES}")
a, b = st.columns(2)
f = [a.file_uploader("Image la plus ancienne", FORMATS, key="bois_f0"), b.file_uploader("Image la plus récente", FORMATS, key="bois_f1")]
if any(f):
    S.bois_exemple = False
if S.get("bois_exemple"):
    a, b = st.columns([4, 1], vertical_alignment="center")
    a.caption("Exemple affiché : forêt en Inde. Contient des données Copernicus Sentinel-2 modifiées, tirées du projet IndiaForestChange-S2.")
    if b.button("Retirer l'exemple", key="bois_x", width="stretch"):
        S.bois_exemple = False
        st.rerun()
    f = [Exemple("foret_avant.png"), Exemple("foret_apres.png")]
elif not any(f):
    if st.button("Essayer avec une forêt en Inde", type="primary", icon=":material/play_arrow:"):
        S.bois_exemple = True
        st.rerun()
    st.stop()
elif not all(f):
    st.info("Ajoutez la deuxième image de la même zone.")
    st.stop()

i1, i2 = deux_images(*f)
v1, v2, perte = pertes(i1, i2)
if v1.mean() < 0.05:
    st.warning("La première image contient très peu de végétation verte : l'outil n'est pas utile ici, ou l'image date de la saison sèche.")
    st.stop()
saison = perte.sum() > 0.6 * v1.sum()
if saison:
    st.warning("**Presque toute la végétation a disparu.** C'est souvent une différence de saison, pas une coupe. Choisissez deux images du même mois.",
               icon=":material/calendar_month:")
with st.spinner("Deuxième avis du modèle…"):
    modele = avis_modele(i1, i2)
liste, num = zones(perte, modele)
probable = np.isin(num, [z["numero"] for z in liste if z["accord"] >= 0.5])
h, w = perte.shape
haut = st.container()
with st.expander("Ajouter les coordonnées pour obtenir des hectares", icon=":material/pin_drop:"):
    coins = saisir_coins("bois") or coins_du_fichier(f[1])
ha = surface_pixel(coins, w, h) / 10_000 if coins else None


def colorie(image, masques):
    r = image.astype("float32")
    for m, c in masques:
        r[m] = r[m] * 0.4 + np.array(c) * 0.6
    return r.astype("uint8")


carte = Image.fromarray(colorie(i2, [(perte & ~probable, ORANGE), (probable, ROUGE)]))
d, t = ImageDraw.Draw(carte), max(8, w // 55)
lignes = []
for k, z in enumerate(liste[:30], 1):
    d.ellipse([z["x"] - t, z["y"] - t, z["x"] + t, z["y"] + t], fill="white", outline=(23, 48, 45), width=max(1, t // 8))
    d.text((z["x"], z["y"]), str(k), fill=(23, 48, 45), anchor="mm", font_size=t * 1.2)
    p = position(coins, z["x"], z["y"], w, h) if coins else None
    lignes.append({"N°": k, "Avis": "Perte probable" if z["accord"] >= 0.5 else "À vérifier", "Part de l'image": pourcent(z["pixels"] / perte.size)}
                  | ({"Surface (ha)": round(z["pixels"] * ha, 2), "Latitude": round(p[0], 6), "Longitude": round(p[1], 6)} if coins else {}))
carte = np.array(carte)
detail = f"{perte.sum() * ha:,.1f} ha".replace(",", " ").replace(".", ",") if ha else None
with haut:
    c = st.columns(3)
    c[0].metric("Végétation à la première date", pourcent(float(v1.mean())), border=True, help="Part de l'image entière. Cultures et herbes vertes comprises.")
    c[1].metric("Végétation perdue", pourcent(float(perte.mean())), detail, delta_color="off", delta_arrow="off", border=True, help="Part de l'image entière.")
    c[2].metric("Zones à vérifier", len(liste), border=True)
    vue = st.segmented_control("Vue", ["Images", "Pertes"], default="Pertes", key="bois_vue", label_visibility="collapsed") or "Pertes"
    if vue == "Images":
        avant_apres(i1, i2, "Avant", "Après", "bois_g1")
    else:
        avant_apres(i1, carte, "Avant", "Pertes", "bois_g2")
        legende(["Perte probable (les deux méthodes)", "À vérifier (couleur seulement)"], [ROUGE, ORANGE])
    if lignes:
        st.dataframe(lignes, hide_index=True)
        if len(liste) > 30:
            st.caption(f"Les 30 plus grandes zones sur {len(liste)}.")
    else:
        st.info("Aucune zone de perte assez grande. Cela ne prouve pas l'absence de coupe.")
    a, b, c = st.columns(3)
    with a:
        rapport("rapport_foret.pdf", "Végétation perdue entre deux dates", [(i1, "Première date"), (i2, "Deuxième date"), (carte, "Rouge = probable, orange = à vérifier")],
                [("Végétation à la première date", pourcent(float(v1.mean()))), ("Végétation perdue", pourcent(float(perte.mean())) + (f" ({detail})" if detail else ""))]
                + [(f"Zone {x['N°']} : {x['Avis']}", x["Part de l'image"] + (f", {x['Latitude']:.5f}, {x['Longitude']:.5f}" if coins else "")) for x in lignes[:9]],
                ("Attention : différence de saison possible. " if saison else "") + LIMITES, "bois_pdf")
    b.download_button("Carte des pertes (PNG)", png(carte), "pertes_foret.png", "image/png", on_click="ignore", width="stretch")
    if lignes:
        c.download_button("Liste des zones (CSV)", fichier_csv(lignes), "zones_foret.csv", "text/csv", on_click="ignore", width="stretch")
    if coins:
        b.download_button("Carte pour SIG (GeoTIFF)", geotiff(carte, coins), "pertes_foret.tif", "image/tiff", on_click="ignore", width="stretch")
    if not st.session_state.get("agent"):
        st.page_link(S.pages["signaler"], label="Envoyer un signalement aux agents", icon=":material/add_location_alt:")
    st.caption(LIMITES)
