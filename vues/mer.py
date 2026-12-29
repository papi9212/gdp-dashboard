import streamlit as st

from commun import (analyser, avant_apres, carte_changements, choisir, coins_du_fichier, deux_images, geotiff, legende, pourcent,
                    png, rapport, saisir_coins, superposer, surface_pixel, titre)
from mesures import BRUIT

NOMS = ["Terre", "Eau (mer, fleuve, lagune)"]
COULEURS = [[214, 178, 120], [0, 90, 200]]
LIMITES = ("Une partie des changements peut venir d'erreurs du modèle, de la marée, de la saison ou d'un décalage entre les images. "
           "Choisissez bien la côte : le modèle « Saint-Louis » se trompe beaucoup ailleurs.")

titre("Avancée de la mer", "Ajoutez deux images de la même côte. L'outil montre où la terre est devenue de l'eau, et l'inverse.",
      f"- Modèle U-Net (ResNet34), deux classes : terre et eau. Deux versions, selon la côte.\n- {LIMITES}\n"
      "- **Saint-Louis :** IoU de l'eau de 0,89 en validation, sur des images proches de celles de l'entraînement.\n"
      "- **Autre côte :** IoU de l'eau de 0,41 sur 12 images de quatre régions jamais vues (Zanzibar, Monrovia, Tonga, Cox's Bazar), contre 0,24 avec le modèle de Saint-Louis. "
      "L'eau annoncée est juste à 82 %, mais plus de la moitié de l'eau est manquée.\n"
      "- L'eau comprend aussi le fleuve et les lagunes : une saison humide peut ressembler à une avancée de la mer.")
COTES = {"Saint-Louis": "mer.onnx", "Autre côte": "mer_autres.onnx"}
cote = st.segmented_control("Quelle côte ?", list(COTES), default="Saint-Louis", key="mer_cote",
                            help="Un modèle connaît bien Saint-Louis. L'autre a appris sur des côtes de plusieurs pays et se trompe moins ailleurs.") or "Saint-Louis"
f = choisir("mer", ["Image la plus ancienne", "Image la plus récente"], ["saint_louis_1985.jpg", "saint_louis_2015.jpg"],
            ("Essayer avec Saint-Louis, 1985 et 2015", "Saint-Louis, 1985 et 2015"))
if f:
    i1, i2 = deux_images(*f)
    s1, s2 = analyser(COTES[cote], i1), analyser(COTES[cote], i2)
    zone = st.container()
    with st.expander("Ajouter les coordonnées pour obtenir des hectares", icon=":material/pin_drop:"):
        coins = saisir_coins("mer") or coins_du_fichier(f[1])
    ha = surface_pixel(coins, s1.shape[1], s1.shape[0]) * s1.size / 10_000 if coins else None
    perdu, gagne = round(float(((s1 == 0) & (s2 == 1)).mean()), 3), round(float(((s1 == 1) & (s2 == 0)).mean()), 3)
    detail = lambda x: f"{x * ha:,.1f} ha".replace(",", " ").replace(".", ",") if ha else None
    carte = carte_changements(i2, s1, s2, COULEURS)
    with zone:
        c = st.columns(3)
        for col, n, x in ((c[0], "Terre devenue eau", perdu), (c[1], "Eau devenue terre", gagne), (c[2], "Bilan pour la terre", gagne - perdu)):
            col.metric(n, pourcent(x), detail(x), delta_color="off", delta_arrow="off", border=True, help="Part de l'image entière.")
        if abs(gagne - perdu) * 100 <= BRUIT["Mer et eau"]:
            st.info(f"**Ce bilan ne suffit pas pour conclure.** Le modèle peut varier de {BRUIT['Mer et eau']} points même quand rien ne change. "
                    "Regardez la carte : une grande zone d'un seul bloc est plus crédible que des petites taches.", icon=":material/lightbulb:")
        vue = st.segmented_control("Vue", ["Images", "Terre et eau", "Changements"], default="Terre et eau", key="mer_vue",
                                   label_visibility="collapsed") or "Terre et eau"
        if vue == "Images":
            avant_apres(i1, i2, "Avant", "Après", "mer_g1")
        elif vue == "Terre et eau":
            avant_apres(superposer(i1, s1, COULEURS), superposer(i2, s2, COULEURS), "Avant", "Après", "mer_g2")
        else:
            st.image(carte, "Seuls les pixels qui changent sont colorés : bleu = devenu eau, beige = devenu terre.", width="stretch")
        legende(NOMS, COULEURS)
        a, b, c = st.columns(3)
        with a:
            rapport("rapport_littoral.pdf", "Évolution de la côte entre deux dates",
                    [(i1, "Première date"), (i2, "Deuxième date"), (carte, "Changements : bleu = devenu eau")],
                    [("Terre devenue eau", f"{pourcent(perdu)}" + (f" ({detail(perdu)})" if ha else "")),
                     ("Eau devenue terre", f"{pourcent(gagne)}" + (f" ({detail(gagne)})" if ha else ""))], LIMITES, "mer_pdf")
        b.download_button("Carte des changements (PNG)", png(carte), "changements.png", "image/png", on_click="ignore", width="stretch")
        if coins:
            c.download_button("Carte pour SIG (GeoTIFF)", geotiff(carte, coins), "changements.tif", "image/tiff", on_click="ignore", width="stretch")
        st.caption(LIMITES)
