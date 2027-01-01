"""Écran « Changements dans le temps » des inondations : zones nouvellement inondées, zones qui ne le sont plus, et maisons touchées."""
import json

import cv2
import numpy as np
import pandas as pd
import requests
import streamlit as st
from PIL import Image, ImageDraw

import archives
import choix_zone
import crues
import maisons_dates
from commun import analyser, avant_apres, choisir, coins_du_fichier, deux_images, legende, nombre, rapport
from detection import chercher_lieu
from outils import fichier_csv, largeur_metres, position
from territoire import vue_depart

S = st.session_state
AGENTS = ("inondation", "cadastre", "ministere", "admin")
ETATS = {"venue": ("Nouvellement inondé", "🔵", (20, 60, 255)), "partie": ("N'est plus inondé", "🟠", (255, 140, 0)),
         "restee": ("Toujours en eau", "🩵", (120, 200, 230)), "plantes": ("Eau ou plantes : à vérifier", "🟣", (200, 60, 220))}
PRES, TOIT = 15, 150  # mètres autour de l'eau ; m² comptés pour une maison
EXEMPLE = (14.9080, -12.4540, 1300, "Bakel", "Fin des pluies 2023", "Fin des pluies 2024")
ERREURS = (requests.RequestException, OSError, ValueError, KeyError)
LIMITES = ("Le satellite passe tous les quelques jours et ne voit pas à travers les nuages : une inondation courte, pendant la pluie, peut être manquée. Un pixel mesure 10 mètres : l'eau dans une rue ou "
           "une cour n'est pas vue, ni l'eau sous les plantes. L'outil ne mesure pas la profondeur. Une maison proche de l'eau n'est pas forcément inondée. À vérifier sur place.")


@st.cache_data(ttl=6 * 3600, max_entries=40, show_spinner=False)
def _periode(lat, lon, metres, nom, debut, fin, tuile=None):
    return crues.telecharger(lat, lon, metres, debut, fin, tuile)


@st.cache_data(ttl=86400, max_entries=6, show_spinner=False)
def _toits(lat, lon, metres):
    """Photo récente et précise du quartier, avec les toits vus par le modèle « Maisons »."""
    im, coins = archives.image(archives._versions()[-1][1], lat, lon, metres)
    return None if im is None else (im, maisons_dates._proba(im) > .5, coins)


def _charger(lat, lon, metres, a, b):
    p = crues.periodes()
    x = _periode(lat, lon, metres, a, *p[a])
    return x, _periode(lat, lon, metres, b, *p[b], x["tuile"]) if x else None


def _commencer(**r):
    S.ed = r


def _satellite(lat, lon, metres, a, b, lieu):
    """Renvoie un message si la comparaison est impossible."""
    with st.spinner("Recherche des images satellite claires… 20 à 40 secondes."):
        x, y = _charger(lat, lon, metres, a, b)
    if not x or not y:
        return f"Pas d'image sans nuage pour « {b if x else a} ». Choisissez une autre période."
    i1, i2 = crues.couleurs(x, y)
    d, e = metres / 2 / 111_195, metres / 2 / 111_195 / np.cos(np.radians(lat))
    jours = lambda p: ", ".join(f"{j:%d/%m/%Y}" for j in sorted(p["dates"]))
    _commencer(i1=i1, i2=i2, d1=a, d2=b, m=crues.comparer(x, y), mpx=10.0, coins=[(lat + d, lon - e), (lat + d, lon + e), (lat - d, lon - e), (lat - d, lon + e)], lieu=lieu,
               zone=(lat, lon, metres), note=f"{a} : images du {jours(x)}. {b} : images du {jours(y)}.", suspect=crues.suspect(x, y), cache=float(1 - (x["vu"] & y["vu"]).mean()))
    S.pop("ed_annees", None), S.pop("ed_neuves", None)


def _quartier():
    S.setdefault("ed_vue", vue_depart(None))
    S.setdefault("ed_tour", 0)
    if not S.get("ed_zone"):
        st.write("**Quel endroit ?** Cherchez une ville, puis mettez le quartier dans le cadre rouge.")
        with st.form("ed_lieu", border=False):
            a, b = st.columns([3, 1], vertical_alignment="bottom")
            lieu = a.text_input("Ville, village ou quartier", placeholder="Keur Massar")
            if b.form_submit_button("Chercher", width="stretch") and lieu.strip():
                try:
                    t = chercher_lieu(lieu.strip())
                except requests.RequestException:
                    st.warning("La recherche ne répond pas. Glissez la carte jusqu'à l'endroit.")
                else:
                    if t:
                        S.ed_vue, S.ed_tour, S.ed_nom = {"lat": t[0], "lon": t[1], "zoom": 15.5}, S.ed_tour + 1, lieu.strip()
                    else:
                        st.warning("Lieu introuvable. Glissez la carte jusqu'à l'endroit.")
        r = choix_zone.choisir(S.ed_vue, S.ed_tour, f"ed_zone{S.get('ed_visite', 0)}", {"mini": .5, "maxi": 1.3, "zoom": 15.5}, "✓ Regarder ici")
        if r and r["t"] != S.get("ed_t"):
            z = np.array(r["zone"], float)
            c, m = z.mean(0), (z[:, 0].max() - z[:, 0].min()) * 111_195
            S.update(ed_t=r["t"], ed_vue=r["vue"], ed_visite=S.get("ed_visite", 0) + 1, ed_zone=(round(float(c[0]), 5), round(float(c[1]), 5), int(np.clip(round(m, -2), 500, 1300))))
            st.rerun()
        return
    st.write("**Comparer quelles périodes ?**")
    noms = list(crues.periodes())
    pluies = [k for k, n in enumerate(noms) if n.startswith("Fin")]
    a, b = st.columns(2)
    i = a.selectbox("Avant", range(len(noms) - 1), index=pluies[-2], format_func=noms.__getitem__, key="ed_avant")
    suite = [k for k in range(len(noms)) if k > i]
    j = b.selectbox("Après", suite, index=suite.index(pluies[-1]) if pluies[-1] in suite else len(suite) - 1, format_func=noms.__getitem__, key=f"ed_apres{i}")
    st.caption("« Fin des pluies » : 20 septembre au 31 octobre. « Saison sèche » : mars à mai. Comparez deux fois la même saison pour voir une vraie évolution.")
    if st.button("Voir les changements", type="primary", icon=":material/water:", width="stretch"):
        try:
            m = _satellite(*S.ed_zone, noms[i], noms[j], S.get("ed_nom", ""))
        except ERREURS:
            m = "Les images satellite ne répondent pas. Réessayez dans quelques minutes."
        if m:
            st.warning(m)
        else:
            st.rerun()
    if st.button("Changer d'endroit", icon=":material/arrow_back:"):
        S.pop("ed_zone")
        st.rerun()


def _mes_images():
    f = choisir("ino2", ["Image la plus ancienne", "Image la plus récente"], [], None)
    if not f:
        return
    st.caption("Images vues d'en haut, de la même zone. Le modèle confond parfois l'eau avec du sable lisse, un toit clair ou une route, surtout à Dakar.")
    i1, i2 = deux_images(*f)
    k = min(1, 1000 / max(i1.shape[:2]))
    i1, i2 = (cv2.resize(i, None, fx=k, fy=k, interpolation=cv2.INTER_AREA) if k < 1 else i for i in (i1, i2))
    coins = coins_du_fichier(f[1])
    m = st.number_input("Largeur réelle de toute l'image, en mètres", 0.0, 5000.0, min(5000.0, round(largeur_metres(coins), 1)) if coins else 0.0, key="ed_largeur", help="Indispensable pour calculer les surfaces.")
    a, b = st.columns(2)
    d1, d2 = a.text_input("Date de la première (facultatif)", max_chars=20, key="ed_d1"), b.text_input("Date de la deuxième (facultatif)", max_chars=20, key="ed_d2")
    if not m:
        st.info("Indiquez la largeur réelle de l'image pour continuer.")
    elif st.button("Voir les changements", type="primary", icon=":material/water:", width="stretch", key="ed_lancer"):
        px = m / i2.shape[1]
        e1, e2 = (analyser("inondation_haut.onnx", i) == 1 for i in (i1, i2))
        n = max(20, round(50 / px ** 2))
        def propre(z):
            q, num, st_, _ = cv2.connectedComponentsWithStats(cv2.morphologyEx(z.astype("uint8"), cv2.MORPH_OPEN, np.ones((3, 3), "uint8")), connectivity=8)
            return np.isin(num, [t for t in range(1, q) if st_[t, cv2.CC_STAT_AREA] >= n])
        z = np.zeros(e1.shape, bool)
        _commencer(i1=i1, i2=i2, d1=d1 or "Avant", d2=d2 or "Après", m={"venue": propre(e2 & ~e1), "partie": propre(e1 & ~e2), "restee": propre(e1 & e2), "plantes": z}, mpx=px, coins=coins, lieu="", zone=None,
                   note="Eau repérée par le modèle « Inondations » sur vos images.", suspect=False, cache=0.0, bati=analyser("bati.onnx", i1) == 0)
        st.rerun()


def _poser(image, masques, cote=1000):
    """Couleurs des changements sur l'image, agrandie si elle est petite."""
    k = max(1, round(cote / image.shape[1]))
    v = cv2.resize(image, None, fx=k, fy=k, interpolation=cv2.INTER_CUBIC) if k > 1 else image.copy()
    for t, m in masques.items():
        g = np.repeat(np.repeat(m, k, 0), k, 1)
        v[g] = (v[g] * .35 + np.array(ETATS[t][2]) * .65).astype("uint8")
    return v, k


def _bande(points, px):
    """Forme longue et étroite : mur, chemin ou bord de champ, pas une maison."""
    a, b = sorted(c * px for c in cv2.minAreaRect(points)[1])
    return b > 3 * max(a, .1) and a < 10


def _vrais_toits(bati, px):
    """Enlève les lignes fines (murets, chemins, bords de champs) et les taches trop petites pour être des maisons."""
    t = max(3, round(5 / px)) | 1
    b = cv2.morphologyEx(bati.astype("uint8"), cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (t, t)))
    q, num, s, _ = cv2.connectedComponentsWithStats(b, connectivity=4)
    garde = s[:, cv2.CC_STAT_AREA] * px ** 2 >= 40
    garde[0] = False
    for i in np.flatnonzero(garde):
        x, y, w, h = s[i, :4]
        if max(w, h) * px > 12 and s[i, cv2.CC_STAT_AREA] * px ** 2 < 800:
            garde[i] = not _bande(cv2.findNonZero((num[y:y + h, x:x + w] == i).astype("uint8")), px)
    return garde[num]


def _maisons(n, l):
    """Surface de toits à moins de 15 m de chaque zone, puis total par état. Renvoie aussi la photo."""
    if n["zone"]:
        try:
            with st.spinner("Recherche des maisons sur la photo précise…"):
                r = _toits(*n["zone"])
        except ERREURS:
            r = None
        if r is None:
            return None, {}
        photo, bati, _ = r
        px = n["zone"][2] / photo.shape[1]
    else:
        photo, bati, px = n["i1"], n["bati"], n["mpx"]
    bati = _vrais_toits(bati, px)
    h, w = bati.shape
    grand = lambda m: cv2.resize(m.astype("uint8"), (w, h), interpolation=cv2.INTER_NEAREST)
    total, v = {}, photo.copy()
    libre = bati.copy()
    for t in ("venue", "restee", "partie"):
        m = grand(n["m"][t])
        if not m.any():
            total[t] = 0
            continue
        d = cv2.distanceTransform(1 - m, cv2.DIST_L2, 5) * px <= PRES
        touche = d & libre
        libre &= ~touche
        total[t] = touche.sum() * px ** 2 / TOIT
        v[touche] = (v[touche] * .4 + np.array({"venue": (227, 27, 35), "restee": (255, 210, 0), "partie": (40, 170, 70)}[t]) * .6).astype("uint8")
        cv2.drawContours(v, cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0], -1, ETATS[t][2], 3)
    for z in l:
        m = np.zeros(n["m"]["venue"].shape, "uint8")
        cv2.drawContours(m, z["contour"], -1, 1, -1)
        z["maisons"] = float(((cv2.distanceTransform(1 - grand(m), cv2.DIST_L2, 5) * px <= PRES) & bati).sum() * px ** 2 / TOIT)
    return v, total


def _zones(n):
    l = []
    for t in ("venue", "partie", "plantes"):
        q, num, s, _ = cv2.connectedComponentsWithStats(n["m"][t].astype("uint8"), connectivity=8)
        for i in range(1, q):
            m = (num == i).astype("uint8")
            d = cv2.distanceTransform(np.pad(m, 1), cv2.DIST_L2, 3)[1:-1, 1:-1]
            y, x = np.unravel_index(d.argmax(), d.shape)
            l.append({"type": t, "x": float(x) + .5, "y": float(y) + .5, "ha": s[i, cv2.CC_STAT_AREA] * n["mpx"] ** 2 / 1e4, "contour": cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]})
    return sorted(l, key=lambda z: -z["ha"])[:20]


def _annees(n):
    """Surface en eau à la fin des pluies, année par année, et endroits le plus souvent en eau."""
    if not S.get("ed_annees"):
        st.write("**Et les autres années ?** L'application peut regarder chaque fin de saison des pluies depuis 2017.")
        if not st.button("Voir toutes les années (1 à 2 minutes)", icon=":material/timeline:", width="stretch"):
            return
        barre, r, p = st.progress(0.0, "Images satellite…"), {}, {k: v for k, v in crues.periodes().items() if k.startswith("Fin")}
        for k, (nom, (d, f)) in enumerate(p.items()):
            barre.progress(k / len(p), f"{nom}…")
            try:
                r[nom[-4:]] = _periode(*n["zone"], nom, d, f)
            except ERREURS:
                pass
        barre.empty()
        r = {a: x for a, x in r.items() if x}
        if len(r) < 2:
            st.warning("Pas assez d'images claires. Réessayez dans quelques minutes.")
            return
        S.ed_annees = {"ha": {a: float(x["eau"].sum() * .01) for a, x in r.items()}, "nb": np.sum([x["eau"] for x in r.values()], 0), "fond": crues.couleurs(list(r.values())[-1])[0], "n": len(r),
                       "douteux": [a for a, x in r.items() if x["eau"].sum() < .15 * np.median([y["eau"].sum() for y in r.values()]) and np.median([y["eau"].sum() for y in r.values()]) > 500]}
    g = S.ed_annees
    st.subheader("Année par année", anchor=False)
    st.bar_chart(pd.DataFrame({"Hectares en eau": g["ha"]}), color="#143CFF", height=230, y_label="Hectares en eau", x_label="Fin des pluies")
    if g["douteux"]:
        st.caption(f"Année à vérifier : {', '.join(g['douteux'])}. L'eau y disparaît presque entièrement, sans doute à cause d'un reflet du soleil ou de la brume.")
    v, k = _poser(g["fond"], {})
    part = np.repeat(np.repeat(g["nb"] / g["n"], k, 0), k, 1)
    for bas, haut, c in ((.01, .34, (150, 200, 255)), (.34, .67, (60, 120, 255)), (.67, 1.01, (10, 20, 140))):
        m = (part >= bas) & (part < haut)
        v[m] = (v[m] * .3 + np.array(c) * .7).astype("uint8")
    st.image(v, f"Combien de fois chaque endroit était en eau, sur {g['n']} années", width="stretch")
    legende(["Rarement", "Souvent", "Presque toujours"], [(150, 200, 255), (60, 120, 255), (10, 20, 140)])


def _neuves(n):
    """Maisons construites dans des endroits déjà vus en eau."""
    if "ed_neuves" not in S:
        st.write("**A-t-on construit dans ces zones ?** L'application peut chercher les maisons nouvelles au bord de l'eau.")
        if not st.button("Chercher les maisons construites près de l'eau (1 à 2 minutes)", icon=":material/home_work:", width="stretch"):
            return
        try:
            with st.spinner("Comparaison de deux photos précises…"):
                lat, lon, m = n["zone"]
                d = archives.dates(lat, lon)
                d = [x for x in d[:-1] if x[0][-4:] >= "2016"][:1] + d[-1:] if d[:-1] and d[-2][0][-4:] >= "2016" else d  # les photos plus anciennes sont trop floues
                i1, i2 = (archives.image(d[k][1], lat, lon, m)[0] for k in (0, -1)) if len(d) > 1 else (None, None)
                if i1 is None or i2 is None:
                    st.warning("Il n'y a pas deux photos précises de cet endroit.")
                    return
                l = [o for o in maisons_dates.comparer(i1, i2, m / i2.shape[1])[0] if o["type"] == "Nouvelle" and not _bande(np.concatenate(o["contour"]), m / i2.shape[1])]
        except ERREURS:
            st.warning("Les photos ne répondent pas. Réessayez dans quelques minutes.")
            return
        h, w = i2.shape[:2]
        eau = n["m"]["venue"] | n["m"]["partie"] | n["m"]["restee"]
        if S.get("ed_annees"):
            eau = eau | (S.ed_annees["nb"] > 0)
        dist = cv2.distanceTransform(1 - cv2.resize(eau.astype("uint8"), (w, h), interpolation=cv2.INTER_NEAREST), cv2.DIST_L2, 5) * m / w if eau.any() else np.full((h, w), 1e9)
        proche = [o for o in l if min(dist[q[0][1], q[0][0]] for c in o["contour"] for q in c) <= PRES]
        v = i2.copy()
        cv2.drawContours(v, cv2.findContours((dist <= 0).astype("uint8"), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0], -1, ETATS["venue"][2], 3)
        for o in proche:
            cv2.drawContours(v, o["contour"], -1, (227, 27, 35), 4)
        S.ed_neuves = {"n": len(proche), "total": len(l), "v": v, "d": (d[0][0], d[-1][0])}
    g = S.ed_neuves
    st.subheader("Maisons nouvelles près de l'eau", anchor=False)
    st.write(f"**{g['n']}** sur {g['total']} constructions nouvelles ({g['d'][0]} → {g['d'][1]}) sont à moins de {PRES} m d'un endroit vu en eau.")
    st.caption("L'outil manque des maisons, surtout hors de Dakar où la photo est moins fine. Zéro ne veut donc pas dire qu'on n'a rien construit.")
    st.image(g["v"], "Rouge : maison nouvelle ou terminée près de l'eau. Bleu : endroit vu en eau.", width="stretch")


def _resultat():
    n = S.ed
    if st.button("Autre endroit ou autres périodes", icon=":material/arrow_back:"):
        S.pop("ed")
        st.rerun()
    ha = {t: float(m.sum() * n["mpx"] ** 2 / 1e4) for t, m in n["m"].items()}
    dire = lambda x: f"{x:,.1f} ha".replace(",", " ").replace(".", ",")
    st.subheader((n["lieu"] + ", " if n["lieu"] else "") + f"{n['d1']} → {n['d2']}", anchor=False)
    st.markdown(f"#### 🔵 {dire(ha['venue'])} nouvellement inondés · 🟠 {dire(ha['partie'])} ne le sont plus")
    st.write(f"🩵 {dire(ha['restee'])} toujours en eau." + (f" 🟣 {dire(ha['plantes'])} à vérifier : de l'eau à une date, des plantes à l'autre. Les plantes peuvent cacher l'eau." if ha["plantes"] >= .05 else ""))
    if n["suspect"]:
        st.warning("Presque toute l'eau disparaît ou apparaît d'un coup. C'est souvent un reflet du soleil ou de la brume, pas un vrai changement. Essayez une autre période.", icon=":material/warning:")
    if n["cache"] > .05:
        st.caption(f"{n['cache'] * 100:.0f} % de la zone est cachée par des nuages à l'une des dates.")
    l = _zones(n)
    photo, total = _maisons(n, l)
    carte, k = _poser(n["i2"], n["m"])
    d, t = ImageDraw.Draw(im := Image.fromarray(carte)), max(13, carte.shape[1] // 60)
    for i, z in enumerate(l, 1):
        d.text((z["x"] * k, z["y"] * k), str(i), fill="white", anchor="mm", font_size=t, stroke_width=3, stroke_fill="black")
    carte, avant = np.array(im), _poser(n["i1"], {})[0]
    avant_apres(avant, carte, n["d1"], n["d2"], "ed_g")
    legende([ETATS[t][0] for t in ETATS], [ETATS[t][2] for t in ETATS])
    st.caption(n["note"])

    st.subheader("Maisons près de l'eau", anchor=False)
    env = lambda x: "aucune" if x < .5 else f"environ {nombre(max(1, round(x, -1 if x >= 20 else 0)))}"
    if photo is None:
        st.info("La photo précise de cet endroit n'est pas disponible : les maisons ne sont pas comptées.")
    else:
        st.write(f"🔴 **Nouvellement touchées :** {env(total['venue'])}  \n🟢 **Ne le sont plus :** {env(total['partie'])}  \n🟡 **Toujours au bord de l'eau :** {env(total['restee'])}")
        st.image(photo, "Rouge : maisons nouvellement touchées. Vert : qui ne le sont plus. Jaune : toujours au bord de l'eau.", width="stretch")
        st.caption(f"Toits à moins de {PRES} m de l'eau, en comptant {TOIT} m² par maison. C'est un ordre de grandeur." + (" Les toits viennent d'une photo récente : une maison détruite depuis n'est pas comptée." if n["zone"] else ""))

    lignes, formes = [], []
    for i, z in enumerate(l, 1):
        x = {"N°": i, "Changement": ETATS[z["type"]][0], "Surface (ha)": round(z["ha"], 2)} | ({"Maisons proches (env.)": round(z["maisons"])} if "maisons" in z else {})
        if n["coins"]:
            h, w = n["i2"].shape[:2]
            la, lo = position(n["coins"], z["x"], z["y"], w, h)
            x |= {"Latitude": round(la, 6), "Longitude": round(lo, 6), "Itinéraire": f"https://www.google.com/maps/dir/?api=1&destination={la:.6f},{lo:.6f}"}
            ronds = [[list(position(n["coins"], float(q[0][0]) + .5, float(q[0][1]) + .5, w, h)[::-1]) for q in [*c, c[0]]] for c in z["contour"] if len(c) > 2]
            formes.append({"type": "Feature", "properties": {a: b for a, b in x.items() if a != "Itinéraire"} | {"avant": n["d1"], "apres": n["d2"]},
                           "geometry": {"type": "MultiPolygon", "coordinates": [[q] for q in ronds]} if ronds else {"type": "Point", "coordinates": [lo, la]}})
        lignes.append(x)
    if lignes:
        st.subheader("Zones à vérifier", anchor=False)
        st.dataframe(lignes, hide_index=True, column_config={"Itinéraire": st.column_config.LinkColumn(display_text="Y aller")})
        a, b, c = st.columns(3)
        a.download_button("Liste (Excel, CSV)", fichier_csv([q | {"Constaté sur place": ""} for q in lignes]), "zones_inondees.csv", "text/csv", on_click="ignore", width="stretch", key="ed_csv")
        if formes:
            b.download_button("Carte pour QGIS", json.dumps({"type": "FeatureCollection", "features": formes}, ensure_ascii=False), "zones_inondees.geojson", "application/geo+json", on_click="ignore", width="stretch", key="ed_geo")
        with c:
            rapport("inondations_changements.pdf", "Inondations dans le temps" + (f", {n['lieu']}" if n["lieu"] else ""), [(avant, n["d1"]), (carte, n["d2"])] + ([(photo, "Maisons près de l'eau")] if photo is not None else []),
                    [(ETATS[t][0], dire(ha[t])) for t in ETATS] + ([("Maisons nouvellement touchées", env(total["venue"])), ("Maisons qui ne le sont plus", env(total["partie"])), ("Maisons toujours au bord de l'eau", env(total["restee"]))] if photo is not None else []),
                    LIMITES, "ed_pdf")
    else:
        st.info("Aucun changement assez grand pour être vu. Cela ne prouve pas qu'il n'y a pas eu d'inondation.")
    if n["zone"]:
        _annees(n)
        _neuves(n)
    st.caption("**Limites :** " + LIMITES + (" Images : Copernicus Sentinel-2 ; photo précise : " + archives.SOURCE + "." if n["zone"] else ""))


def page():
    if S.get("ed"):
        _resultat()
        return
    agent = (S.get("agent") or {}).get("role") in AGENTS
    st.write("**Voir où l'eau est venue, où elle est partie, et quelles maisons sont concernées.**")
    source = "Mes images"
    if agent:
        source = st.segmented_control("Images", ["Photos satellite", "Mes images"], default="Photos satellite", key="ed_source", label_visibility="collapsed", width="stretch") or "Photos satellite"
    if source == "Photos satellite":
        _quartier()
    else:
        _mes_images()
    if not S.get("ed_zone") and st.button("Essayer avec Bakel : la crue de 2024", icon=":material/play_arrow:", type="secondary" if agent else "primary", key="ed_essai"):
        la, lo, m, lieu, a, b = EXEMPLE
        try:
            m = _satellite(la, lo, m, a, b, lieu)
        except ERREURS:
            m = "Les images satellite ne répondent pas. Réessayez dans quelques minutes."
        if m:
            st.warning(m)
        else:
            st.rerun()
    if not agent:
        st.caption("Le service inondation, le cadastre et le ministère peuvent aussi choisir n'importe quel endroit sur la carte, avec les images satellite depuis 2017.")
