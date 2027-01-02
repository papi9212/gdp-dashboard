import streamlit as st
from PIL import Image, ImageDraw
from streamlit_image_coordinates import streamlit_image_coordinates

from commun import analyser, avant_apres, choisir, coins_du_fichier, colorer, geotiff, lire_image, nombre, png, pourcent, rapport, superposer, titre
import nouvelles
from fiscalite import page_impot
from outils import fichier_csv, largeur_metres
from parcelles import page_parcelles

NOMS = ["Bâti", "Non bâti"]
COULEURS = [[214, 40, 40], [225, 214, 180]]
LIMITES = ("Le modèle se trompe, surtout sur le sable, les cours et les toits sombres. Un terrain tracé ici n'est pas une parcelle du cadastre. "
           "Ce document n'est ni un avis d'imposition ni un conseil fiscal : seule la DGID fixe les valeurs et l'impôt dû.")
TYPES = ["Satellite", "Drone"]
AIDE = "En mode drone, l'image est agrandie avant l'analyse : c'est plus long, mais mieux adapté aux grandes maisons vues de près."


def statut(part):
    """Trois statuts, comme dans la méthode de la thèse ; seuils indicatifs."""
    return "Bâti" if part >= 0.25 else "Non bâti" if part <= 0.10 else "Incertain"


def tracer(image, terrains, rect):
    im = Image.fromarray(image)
    d = ImageDraw.Draw(im)
    e, t = max(2, im.width // 300), max(15, im.width // 45)
    for k, x in enumerate(terrains, 1):
        d.rectangle(x["cadre"], outline=(255, 255, 255), width=e)
        d.rectangle([x["cadre"][0], x["cadre"][1], x["cadre"][0] + t * 1.6, x["cadre"][1] + t * 1.4], fill=(23, 48, 45))
        d.text((x["cadre"][0] + t * .8, x["cadre"][1] + t * .7), str(k), fill="white", anchor="mm", font_size=t)
    if rect:
        d.rectangle(rect, outline=(255, 220, 0), width=e + 1)
    return im


titre("Maisons et impôt foncier", "Repérez les terrains bâtis et non bâtis, puis les maisons construites ou enlevées entre deux dates.",
      "- Modèle U-Net (ResNet34), deux classes : bâti et non bâti. IoU moyen d'environ 0,75 en validation, sur peu d'images.\n"
      "- Sur l'orthophoto de drone de Yeumbeul, l'IoU des maisons est plus faible : environ 0,50. Des rues de sable y sont prises pour des maisons.\n"
      "- Sur une orthophoto de Médina Gounass jamais vue : IoU d'environ 0,69. Environ un tiers des rues y est vu bâti.\n"
      "- Sur 500 petits carrés de Yeumbeul : « Non bâti » est juste à 96 %, « Bâti » seulement à 70 % (75 % en mode drone).\n"
      f"- {LIMITES}")
o1, o2, o4, o3 = st.tabs(["Bâti ou non bâti", "Maisons nouvelles ou enlevées", "Contrôler des parcelles", "Estimer l'impôt"])

with o1:
    f = choisir("bati1", ["Image de drone ou de satellite"], ["ouakam_2022.jpg"], ("Essayer avec Ouakam, 2022", "Ouakam, 2022"))
    if f:
        if st.session_state.get("bati_vu") != f[0].file_id:
            st.session_state.update(bati_vu=f[0].file_id, terrains=[], rect=None, clic_vu=None)
            if f[0].name == "orthophoto.tif":  # vient de l'extension Orthophoto : photos de drone
                st.session_state.type1 = "Drone"
            elif f[0].name == "photo_satellite.tif":
                st.session_state.type1 = "Satellite"
        S = st.session_state
        type_image = st.segmented_control("Type d'image", TYPES, default=None if "type1" in S else TYPES[0], key="type1", help=AIDE) or TYPES[0]
        image, coins = lire_image(f[0]), coins_du_fichier(f[0])
        h, w = image.shape[:2]
        classes = analyser("bati.onnx", image, type_image == "Drone")
        rendu = superposer(image, classes, COULEURS, [0])
        total = float((classes == 0).mean())
        haut = st.container()
        largeur = st.number_input("Largeur réelle de toute l'image, en mètres (facultatif)", 0.0, 50000.0,
                                  min(50000.0, round(largeur_metres(coins), 1)) if coins else 0.0,
                                  help="Donne les surfaces en m². Sur Google Earth, utilisez la barre d'échelle ou l'outil règle.")
        m2 = (largeur / w) ** 2 if largeur else 0
        with haut:
            c = st.columns(3 if m2 else 2)
            c[0].metric("Part bâtie de l'image", pourcent(total), border=True)
            c[1].metric("Terrains mesurés", len(S.terrains), border=True)
            if m2:
                c[2].metric("Surface bâtie au sol", nombre(total * w * h * m2, " m²"), border=True)
            avant_apres(image, rendu, "Image", "Bâti en rouge", "bati_g1")

        st.subheader("Mesurer des terrains", anchor=False)
        st.write("Tracez un rectangle sur l'image avec la souris. Sur téléphone, utilisez les réglages sous l'image.")
        vue = tracer(rendu, S.terrains, S.rect)
        k = min(1, 1100 / w)
        clic = streamlit_image_coordinates(vue.resize((round(w * k), round(h * k))) if k < 1 else vue, key="trace", click_and_drag=True,
                                           width="stretch", image_format="JPEG", jpeg_quality=85, cursor="crosshair")
        if clic and clic.get("unix_time") != S.clic_vu:
            S.clic_vu = clic.get("unix_time")
            kx, ky = w / clic["width"], h / clic["height"]
            x, y = sorted((clic["x1"] * kx, clic["x2"] * kx)), sorted((clic["y1"] * ky, clic["y2"] * ky))
            if x[1] - x[0] > w / 100 and y[1] - y[0] > h / 100:
                S.rect = [max(0, round(x[0])), max(0, round(y[0])), min(w, round(x[1])), min(h, round(y[1]))]
                S.gx, S.gy = (round(S.rect[0] / w * 100), round(S.rect[2] / w * 100)), (round(S.rect[1] / h * 100), round(S.rect[3] / h * 100))
                st.rerun()

        def regler():
            (a, b), (c, d) = S.gx, S.gy
            S.rect = [round(a * w / 100), round(c * h / 100), round(b * w / 100), round(d * h / 100)] if b > a and d > c else None

        S.setdefault("gx", (0, 100))
        S.setdefault("gy", (0, 100))
        with st.expander("Tracer avec des réglages", icon=":material/tune:"):
            a, b = st.columns(2)
            a.slider("De gauche à droite (%)", 0, 100, key="gx", on_change=regler)
            b.slider("De haut en bas (%)", 0, 100, key="gy", on_change=regler)
        if S.rect:
            x0, y0, x1, y1 = S.rect
            part = float((classes[y0:y1, x0:x1] == 0).mean())
            with st.container(border=True, key="bloc_terrain"):
                a, b, c = st.columns([1, 1, 2], vertical_alignment="bottom")
                a.metric("Part bâtie du terrain", pourcent(part))
                b.metric("Statut proposé", statut(part), help="Bâti à partir de 25 %, non bâti jusqu'à 10 %, incertain entre les deux. Seuils indicatifs.")
                with c.form("ajout", border=False):
                    nom = st.text_input("Nom ou numéro du terrain", placeholder=f"Terrain {len(S.terrains) + 1}")
                    if st.form_submit_button("Ajouter à la liste", icon=":material/add:"):
                        S.terrains.append({"nom": nom.strip() or f"Terrain {len(S.terrains) + 1}", "cadre": S.rect, "part": part})
                        S.rect = None
                        st.rerun()
        lignes = []
        for i, t in enumerate(S.terrains, 1):
            x0, y0, x1, y1 = t["cadre"]
            part = float((classes[y0:y1, x0:x1] == 0).mean())
            lignes.append({"N°": i, "Terrain": t["nom"], "Statut proposé": statut(part), "Part bâtie": pourcent(part),
                           "Surface (m²)": round((x1 - x0) * (y1 - y0) * m2) if m2 else None,
                           "Bâti (m²)": round((x1 - x0) * (y1 - y0) * m2 * part) if m2 else None, "Vérifié sur place": ""})
        if lignes:
            st.dataframe(lignes, hide_index=True)
            if st.button("Vider la liste", icon=":material/delete:"):
                S.terrains = []
                st.rerun()
        a, b, c = st.columns(3)
        with a:
            rapport("rapport_bati.pdf", "Repérage du bâti",
                    [(image, "Image analysée"), (tracer(rendu, S.terrains, None), "Bâti en rouge, terrains numérotés")],
                    [("Part bâtie de l'image", pourcent(total))] + ([("Surface bâtie au sol", nombre(total * w * h * m2, " m2"))] if m2 else [])
                    + [(f"{x['N°']}. {x['Terrain']}" + (f" ({nombre(x['Surface (m²)'])} m2)" if m2 else ""), f"{x['Statut proposé']}, {x['Part bâtie']} bâti")
                       for x in lignes], LIMITES, "bati_pdf")
        b.download_button("Carte (PNG)", png(rendu), "bati.png", "image/png", on_click="ignore", width="stretch")
        if lignes:
            c.download_button("Liste des terrains (CSV)", fichier_csv(lignes), "terrains.csv", "text/csv", on_click="ignore", width="stretch")
        if coins:
            b.download_button("Carte pour SIG (GeoTIFF)", geotiff(colorer(classes, COULEURS), coins), "bati.tif", "image/tiff", on_click="ignore",
                              width="stretch")

with o2:
    nouvelles.page()

with o4:
    page_parcelles(statut, LIMITES)

with o3:
    page_impot()
