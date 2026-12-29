import importlib
from datetime import date

import numpy as np
import streamlit as st
from PIL import Image

import evolution as suivis
import mesures as marges
import services
from commun import FORMATS, Exemple, avant_apres, coins_du_fichier, legende, lire_image, png, pourcent, rapport, surface_pixel, titre

importlib.reload(marges)  # l'hébergeur garde l'ancien fichier en mémoire après une mise à jour
importlib.reload(suivis)
THEMES, BRUIT = suivis.THEMES, marges.BRUIT

S = st.session_state
MAXI = 8
titre("Suivi dans le temps", "Ajoutez plusieurs images du même lieu, prises à des dates différentes. L'outil trace l'évolution et montre où et quand ça a changé.",
      "- Chaque image est analysée par le modèle du thème choisi. Les limites de chaque outil s'appliquent aussi ici.\n"
      f"- **Bruit du modèle :** la même image avec une lumière un peu différente peut faire bouger la mesure. Écart minimal pour conclure : "
      + ", ".join(f"{t.lower()} {b} points" for t, b in BRUIT.items()) + ". Estimé sur 2 à 9 images par thème : c'est un ordre de grandeur.\n"
      "- Les images doivent avoir exactement le même cadrage.\n"
      "- Rien n'est gardé sur cette page. Téléchargez le fichier de suivi pour continuer plus tard.")
permis = services.themes(S.agent["role"]) if S.get("agent") else None
permis = list(THEMES) if permis is None else [t for t in THEMES if t in permis]
depart = "Mer et eau" if "Mer et eau" in permis else permis[0] if permis else None
if not permis:
    st.info("Votre service n'a pas de thème de suivi.")
    st.stop()
if S.get("suivi_theme") not in permis:
    S.pop("suivi_theme", None)
theme = st.segmented_control("Que voulez-vous suivre ?", permis, default=depart if "suivi_theme" not in S else None, key="suivi_theme",
                             format_func=lambda t: "Mer, Saint-Louis" if t == "Mer et eau" else t) or depart
nom_mesure, _, limite = THEMES[theme]
fichiers = st.file_uploader(f"Images du même lieu (2 à {MAXI})", FORMATS, accept_multiple_files=True, key="suivi_f",
                            help="Astuce : mettez la date dans le nom du fichier, par exemple yeumbeul_2024-08-15.jpg.")
with st.expander("Continuer un suivi déjà commencé", icon=":material/history:"):
    ancien = st.file_uploader("Fichier de suivi (CSV) téléchargé la dernière fois", ["csv"], key="suivi_csv")
if fichiers or ancien:
    S.suivi_exemple = False
if S.get("suivi_exemple"):
    a, b = st.columns([4, 1], vertical_alignment="center")
    a.caption("Exemple affiché : Saint-Louis en 1985, 2004 et 2015. Images : Google Earth. Seule l'année est connue, d'où le 1er janvier.")
    if b.button("Retirer l'exemple", key="suivi_x", width="stretch"):
        S.suivi_exemple = False
        st.rerun()
    fichiers = [Exemple(f"saint_louis_{a}.jpg") for a in (1985, 2004, 2015)]
elif not fichiers and not ancien:
    if "Mer et eau" not in permis:
        st.stop()

    def exemple():
        S.suivi_exemple, S.suivi_theme = True, "Mer et eau"

    st.button("Essayer avec Saint-Louis, 1985 à 2015", type="primary", icon=":material/play_arrow:", on_click=exemple)
    st.stop()

passe, lieu0 = [], "Saint-Louis" if S.get("suivi_exemple") else ""
if ancien:
    try:
        lieu0, t0, passe = suivis.importer(ancien.getvalue())
    except (ValueError, KeyError, TypeError, UnicodeDecodeError):
        st.error("Ce fichier n'est pas un fichier de suivi de l'application.")
        st.stop()
    if t0 != theme:
        st.warning(f"Ce suivi concerne « {t0} ». Choisissez ce thème en haut pour le continuer.")
        st.stop()
if len(fichiers) > MAXI:
    st.warning(f"Seules les {MAXI} premières images sont analysées.")
    fichiers = fichiers[:MAXI]

lieu = st.text_input("Nom du lieu", lieu0, max_chars=80, key=f"suivi_lieu_{lieu0}", placeholder="Yeumbeul Sud")
images, masques, mesures = [], [], []
if fichiers:
    st.write("**Vérifiez les dates.** Double-cliquez sur une date pour la corriger.")
    t = st.data_editor([{"Image": f.name, "Date": suivis.date_du_nom(f.name)} for f in fichiers], hide_index=True, disabled=["Image"],
                       key="suivi_dates_" + "_".join(f.file_id for f in fichiers),
                       column_config={"Date": st.column_config.DateColumn("Date de l'image", format="DD/MM/YYYY", min_value=date(1940, 1, 1), max_value=date.today(), required=True)})
    dates = [x["Date"] for x in t]
    dates = [date.fromisoformat(d) if isinstance(d, str) else d for d in dates]
    if not all(dates):
        st.info("Il manque une date.")
        st.stop()
    if len(set(dates)) < len(dates):
        st.error("Deux images ont la même date. Corrigez-en une.")
        st.stop()
    forme, coins = None, None
    ordre = sorted(range(len(fichiers)), key=lambda i: dates[i])
    barre = st.progress(0.0, "Analyse des images…")
    for n, i in enumerate(ordre):
        im = lire_image(fichiers[i])
        k = min(1, 1200 / max(im.shape))
        if forme is None:
            forme = (round(im.shape[1] * k), round(im.shape[0] * k))
        elif abs(im.shape[1] / im.shape[0] - forme[0] / forme[1]) > 0.03 * forme[0] / forme[1]:
            barre.empty()
            st.error(f"« {fichiers[i].name} » n'a pas le même cadrage que la première image. Recadrez toutes les images sur la même zone.")
            st.stop()
        im = np.array(Image.fromarray(im).resize(forme, Image.LANCZOS))
        m = suivis.mesurer(theme, im)
        c = coins_du_fichier(fichiers[i])
        ha = float(m.sum() * surface_pixel(c, *forme) / 10_000) if c else None
        images.append(im)
        masques.append(m)
        mesures.append({"date": dates[i], "part": float(m.mean()), "hectares": ha})
        barre.progress((n + 1) / len(ordre), "Analyse des images…")
    barre.empty()
serie = suivis.fusionner(passe, mesures)
if len(serie) < 2:
    st.info("Ajoutez au moins une autre date pour voir une évolution.")
    st.stop()

a, b, c = st.columns(3)
v0, v1 = round(serie[0]["part"] * 100, 1), round(serie[-1]["part"] * 100, 1)
a.metric(f"{nom_mesure}, {serie[0]['date'].year}", pourcent(serie[0]["part"]), border=True)
b.metric(f"{nom_mesure}, {serie[-1]['date'].year}", pourcent(serie[-1]["part"]), border=True)
c.metric("Évolution", f"{v1 - v0:+.1f} point".replace(".", ",") + ("s" if abs(v1 - v0) >= 2 else ""), border=True)
phrase = suivis.resume(theme, serie)
st.write(phrase)
suivis.courbe(serie, theme)
st.caption(suivis.EXPLICATION)
if suivis.conclusion(theme, serie) == "bruit":
    st.info("Le chiffre global ne prouve rien, mais la carte peut quand même montrer un vrai changement : une grande zone d'un seul bloc est plus crédible que des petites taches.",
            icon=":material/lightbulb:")

pdf = []
if len(images) > 1:
    st.subheader("Où et quand ?", anchor=False)
    ds = [m["date"] for m in mesures]
    txt = [f"{d.year}" if len({x.year for x in ds}) == len(ds) else f"{d:%d/%m/%Y}" for d in ds]
    fond = images[-1] * 0.45 + 90
    if theme == "Inondations":
        f, cs = suivis.frequence(masques), suivis.palette(len(images), True)
        for k, col in enumerate(cs, 1):
            fond[f == k] = col
        noms, coul = [f"{k} fois sur {len(images)}" for k in range(1, len(images) + 1)], cs
        st.write("Plus le bleu est foncé, plus la zone a été inondée souvent.")
    else:
        et, inverse = suivis.etapes(theme, masques)
        cs = suivis.palette(len(et), theme.startswith("Mer"))
        for z, col in zip(et, cs):
            fond[z] = col
        fond[inverse] = (60, 160, 80) if theme == "Forêt" else (150, 110, 190)
        mot = {"Maisons": "Bâti apparu", "Mer et eau": "Devenu eau", "Mer, autre côte": "Devenu eau", "Forêt": "Végétation perdue"}[theme]
        noms = [f"{mot} entre {x} et {y}" for x, y in zip(txt, txt[1:])] + [{"Maisons": "Plus bâti", "Mer et eau": "Redevenu terre", "Mer, autre côte": "Redevenu terre", "Forêt": "Végétation revenue"}[theme]]
        coul = cs + [(60, 160, 80) if theme == "Forêt" else (150, 110, 190)]
        st.dataframe([{"Période": n, "Part de l'image": pourcent(float(z.mean()))} for n, z in zip(noms, [*et, inverse])], hide_index=True)
    carte = fond.clip(0, 255).astype("uint8")
    st.image(carte, width="stretch")
    legende(noms, coul)
    pdf = [(images[0], txt[0]), (images[-1], txt[-1]), (carte, "Évolution")]
    st.subheader("Comparer deux dates", anchor=False)
    a, b = st.columns(2)
    i = a.selectbox("Avant", range(len(txt)), format_func=txt.__getitem__, key=f"suivi_a{len(txt)}")
    j = b.selectbox("Après", range(len(txt)), index=len(txt) - 1, format_func=txt.__getitem__, key=f"suivi_b{len(txt)}")
    avant_apres(images[i], images[j], txt[i], txt[j], "suivi_g")

lieu = lieu.strip()
st.subheader("Garder ce suivi", anchor=False)
a, b, c = st.columns(3)
a.download_button("Fichier de suivi (CSV)", suivis.exporter(lieu or "Lieu", theme, serie), "suivi.csv", "text/csv", on_click="ignore", width="stretch", type="primary",
                  help="Rechargez-le ici la prochaine fois : vous n'aurez à ajouter que les nouvelles images.")
if pdf:
    with b:
        rapport("rapport_suivi.pdf", f"Suivi : {lieu or 'lieu non précisé'} ({theme.lower()})", pdf,
                [(f"{m['date']:%d/%m/%Y}", pourcent(m["part"]) + (f" ({m['hectares']:.1f} ha)".replace(".", ",") if m["hectares"] is not None else "")) for m in serie[-12:]],
                limite + f" En dessous de {BRUIT[theme]} points d'écart, on ne peut pas conclure. À vérifier sur le terrain.", "suivi_pdf", [("Évolution", phrase.replace("**", ""))])
    c.download_button("Carte d'évolution (PNG)", png(carte), "evolution.png", "image/png", on_click="ignore", width="stretch")
try:
    moi = suivis.agent_connecte()
    if moi and st.button("Enregistrer dans l'espace agent", icon=":material/save:", disabled=not lieu, help="Donnez d'abord un nom au lieu." if not lieu else None):
        suivis.enregistrer(moi, lieu, theme, serie)
        st.success(f"« {lieu} » est enregistré dans « Lieux suivis ».")
except suivis.sa.exc.SQLAlchemyError:
    st.error("La base de données ne répond pas.")
st.caption("Pour continuer plus tard, téléchargez le fichier de suivi. " + limite)
