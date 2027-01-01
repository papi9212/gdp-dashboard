"""Écran « Maisons nouvelles ou enlevées » : choisir un quartier et deux dates, regarder chaque maison, puis sortir la liste de visite."""
import json

import cv2
import numpy as np
import requests
import streamlit as st
from PIL import Image, ImageDraw

import archives
import choix_zone
import maisons_dates
from commun import avant_apres, choisir, coins_du_fichier, deux_images, nombre, rapport
from detection import chercher_lieu
from outils import fichier_csv, largeur_metres, position
from parcelles import _declare, _lire, _polygones
from territoire import vue_depart

S = st.session_state
AGENTS = ("cadastre", "ministere", "admin")
ROUGE, BLEU = (227, 27, 35), (30, 110, 230)
EXEMPLE = (14.7930, -17.2830, 590, "2020-10-14", "2026-09-24")
LIMITES = ("Une maison repérée n'est pas une infraction : elle peut avoir toutes ses autorisations. L'outil manque des chantiers sans toit et des maisons enlevées, et prend parfois un tas de sable, une cour "
           "ou un toit repeint pour un changement. Chaque ligne doit être vérifiée sur place avant toute décision. Positions approchées.")
VRAI, FAUX = "Vrai", "Faux"


def _commencer(i1, i2, d1, d2, coins, metre_pixel, lieu):
    S.nm = {"i1": i1, "i2": i2, "d1": d1, "d2": d2, "coins": coins, "mpx": metre_pixel, "lieu": lieu}
    S.nm_avis, S.nm_rang = {}, 0


def _archives(lat, lon, metres, v1, v2, lieu):
    """Télécharge les deux dates. Renvoie False si une partie de la zone n'a pas de photo."""
    with st.spinner("Téléchargement des deux photos satellite…"):
        (i1, c), (i2, _) = archives.image(v1[1], lat, lon, metres), archives.image(v2[1], lat, lon, metres)
    if i1 is None or i2 is None:
        return False
    _commencer(i1, i2, v1[0], v2[0], c, metres / i1.shape[1], lieu)
    return True


def _exemple():
    la, lo, m, a, b = EXEMPLE
    v = {x[0]: x[1] for x in archives._versions()}
    return a in v and b in v and _archives(la, lo, m, ("01/2020", v[a]), ("05/2026", v[b]), "Tivaouane Peulh")


def _quartier():
    """Agent : un quartier sur la carte, puis deux dates."""
    S.setdefault("nm_vue", vue_depart(None))
    S.setdefault("nm_tour", 0)
    if not S.get("nm_zone"):
        st.write("**Quel quartier ?** Cherchez une ville, puis mettez les maisons dans le cadre rouge.")
        with st.form("nm_lieu", border=False):
            a, b = st.columns([3, 1], vertical_alignment="bottom")
            lieu = a.text_input("Ville, village ou quartier", placeholder="Tivaouane Peulh")
            if b.form_submit_button("Chercher", width="stretch") and lieu.strip():
                try:
                    t = chercher_lieu(lieu.strip())
                except requests.RequestException:
                    st.warning("La recherche ne répond pas. Glissez la carte jusqu'à l'endroit.")
                else:
                    if t:
                        S.nm_vue, S.nm_tour, S.nm_nom = {"lat": t[0], "lon": t[1], "zoom": 16.5}, S.nm_tour + 1, lieu.strip()
                    else:
                        st.warning("Lieu introuvable. Glissez la carte jusqu'à l'endroit.")
        r = choix_zone.choisir(S.nm_vue, S.nm_tour, f"nm_zone{S.get('nm_visite', 0)}", {"mini": .25, "maxi": .75, "zoom": 16.5}, "✓ Comparer ce quartier")
        if r and r["t"] != S.get("nm_t"):
            z = np.array(r["zone"], float)
            c, m = z.mean(0), (z[:, 0].max() - z[:, 0].min()) * 111_195
            S.update(nm_t=r["t"], nm_vue=r["vue"], nm_visite=S.get("nm_visite", 0) + 1, nm_zone=(round(float(c[0]), 5), round(float(c[1]), 5), int(np.clip(m, 250, 750))))
            st.rerun()
        return
    la, lo, m = S.nm_zone
    try:
        with st.spinner("Recherche des anciennes photos de ce quartier…"):
            d = archives.dates(la, lo)
    except (requests.RequestException, ValueError, KeyError):
        st.warning("Les archives ne répondent pas. Réessayez dans quelques minutes, ou ajoutez vos propres images.")
        d = []
    if len(d) < 2:
        if d:
            st.warning("Il n'y a qu'une seule photo assez précise de cet endroit. Essayez plus près d'une ville.")
    else:
        st.write(f"**Quelles dates ?** {len(d)} photos existent pour ce quartier.")
        noms = [x[0] for x in d]
        a, b = st.columns(2)
        i = a.selectbox("Avant", range(len(d) - 1), format_func=noms.__getitem__, key="nm_avant")
        j = b.selectbox("Maintenant", range(i + 1, len(d)), index=len(d) - i - 2, format_func=noms.__getitem__, key=f"nm_apres{i}")
        if st.button("Chercher les maisons nouvelles", type="primary", icon=":material/search:", width="stretch"):
            try:
                if _archives(la, lo, m, d[i], d[j], S.get("nm_nom", "")):
                    st.rerun()
                st.warning("Une partie du quartier n'est pas photographiée à cette date. Choisissez une autre date.")
            except requests.RequestException:
                st.warning("Les archives ne répondent pas. Réessayez dans quelques minutes.")
    if st.button("Changer de quartier", icon=":material/arrow_back:"):
        S.pop("nm_zone")
        st.rerun()


def _mes_images():
    f = choisir("bati2", ["Image la plus ancienne", "Image la plus récente"], [], None)
    if not f:
        return
    i1, i2 = deux_images(*f)
    if i1.shape != i2.shape:
        i1 = cv2.resize(i1, (i2.shape[1], i2.shape[0]), interpolation=cv2.INTER_AREA)
    coins = coins_du_fichier(f[1])
    m = st.number_input("Largeur réelle de toute l'image, en mètres", 0.0, 5000.0, min(5000.0, round(largeur_metres(coins), 1)) if coins else 0.0, key="nm_largeur",
                        help="Indispensable pour connaître la taille des maisons. Sur Google Earth, utilisez l'outil règle.")
    a, b = st.columns(2)
    d1, d2 = a.text_input("Date de la première (facultatif)", max_chars=20), b.text_input("Date de la deuxième (facultatif)", max_chars=20)
    if not m:
        st.info("Indiquez la largeur réelle de l'image pour continuer.")
    elif not .1 <= m / i2.shape[1] <= 1:
        st.warning("L'image est trop précise ou pas assez : il faut entre 10 cm et 1 m par pixel. Vérifiez la largeur.")
    elif st.button("Chercher les maisons nouvelles", type="primary", icon=":material/search:", width="stretch", key="nm_lancer"):
        _commencer(i1, i2, d1 or "Avant", d2 or "Après", coins, m / i2.shape[1], "")
        st.rerun()


def _dedans(p, lat, lon):
    """Le point est-il dans cet anneau (longitude, latitude) ?"""
    r = False
    for (x1, y1, *_), (x2, y2, *_) in zip(p, p[1:] + p[:1]):
        if (y1 > lat) != (y2 > lat) and lon < (x2 - x1) * (lat - y1) / (y2 - y1) + x1:
            r = not r
    return r


def _parcelles(l, n):
    """Numéro et statut déclaré de la parcelle de chaque maison, si l'agent donne son fichier."""
    with st.expander("Ajouter les parcelles du cadastre (facultatif)", icon=":material/grid_on:"):
        f = st.file_uploader("Parcelles (GeoJSON)", ["geojson", "json"], key="nm_parc", help="Depuis QGIS : Exporter, format GeoJSON, projection EPSG:4326. Champs lus : « nicad » (ou « numero », « id ») et « statut ».")
        if not f:
            st.caption("Chaque maison recevra le numéro de sa parcelle et son statut déclaré. Le fichier n'est pas enregistré.")
            return 0
        try:
            geo = [(_polygones(x.get("geometry")), x.get("properties")) for x in json.loads(f.getvalue().decode("utf-8-sig"))["features"][:5000]]
            for o in l:
                lat, lon = position(n["coins"], o["x"], o["y"], *n["i2"].shape[1::-1])
                for polys, prop in geo:
                    if any(_dedans(p[0], lat, lon) for p in polys):
                        o["parcelle"], o["declare"] = _lire(prop, "nicad", "numero", "id"), _declare(_lire(prop, "statut", "declare", "usage"))
                        break
        except (ValueError, KeyError, TypeError, IndexError, AttributeError):
            st.error("Ce fichier n'est pas un GeoJSON de parcelles (polygones).")
            return 0
        k = sum(o["type"] == "Nouvelle" and o.get("declare") == "Non bâti" and S.nm_avis.get(i) != FAUX for i, o in enumerate(l))
        st.write(f"{sum('parcelle' in o for o in l)} changements sur {len(l)} tombent dans une parcelle.")
    return k


def _dessiner(im, l, actif=None):
    v = im.copy()
    for i, o in enumerate(l):
        if S.nm_avis.get(i) == FAUX:
            continue
        cv2.drawContours(v, o["contour"], -1, (255, 220, 0) if i == actif else ROUGE if o["type"] == "Nouvelle" else BLEU, 5 if i == actif else 2)
    return v


def _numeroter(im, l):
    v = Image.fromarray(_dessiner(im, l))
    d, t = ImageDraw.Draw(v), max(11, v.width // 75)
    for i, o in enumerate(l):
        if S.nm_avis.get(i) != FAUX:
            d.text((o["x"], o["y"]), str(i + 1), fill="white", anchor="mm", font_size=t, stroke_width=2, stroke_fill="black")
    return np.array(v)


def _pres(im, o, metres, mpx):
    """Morceau d'image autour d'une maison."""
    r = max(round(metres / 2 / mpx), int(max(np.ptp(np.concatenate(o["contour"])[:, 0], axis=0)) * .75))
    v = im.copy()
    cv2.drawContours(v, o["contour"], -1, (255, 220, 0), 2)
    v = np.pad(v, ((r, r), (r, r), (0, 0)))[int(o["y"]):int(o["y"]) + 2 * r, int(o["x"]):int(o["x"]) + 2 * r]
    return cv2.resize(v, (560, 560), interpolation=cv2.INTER_CUBIC)


def _resultat():
    n = S.nm
    if st.button("Autre quartier ou autres dates", icon=":material/arrow_back:"):
        S.pop("nm")
        st.rerun()
    l, p1, p2 = maisons_dates.comparer(n["i1"], n["i2"], n["mpx"])
    st.subheader((n["lieu"] + ", " if n["lieu"] else "") + f"{n['d1']} → {n['d2']}", anchor=False)
    if not l:
        st.info("Aucun changement assez net. Essayez deux dates plus éloignées, ou un autre quartier.")
        avant_apres(n["i1"], n["i2"], n["d1"], n["d2"], "nm_rien")
        return
    actifs = [o for i, o in enumerate(l) if S.nm_avis.get(i) != FAUX]
    neuves = sum(o["type"] == "Nouvelle" for o in actifs)
    st.markdown(f"#### 🔴 {neuves} nouvelle{'s' if neuves > 1 else ''} ou terminée{'s' if neuves > 1 else ''} · 🔵 {len(actifs) - neuves} enlevée{'s' if len(actifs) - neuves > 1 else ''}")
    st.caption(f"« Terminée » : agrandie, ou toit posé entre les deux dates. « Enlevée » : il y avait une maison, c'est redevenu un terrain. Déjà regardées : {len(S.nm_avis)} sur {len(l)}.")
    avant_apres(_dessiner(n["i1"], l), _numeroter(n["i2"], l), n["d1"], n["d2"], "nm_g")

    rang = S.nm_rang % len(l)
    o = l[rang]
    with st.container(border=True, key="gros_maison"):
        st.write(f"**{rang + 1} sur {len(l)}. " + (f"🔴 Maison nouvelle ou terminée**, environ {nombre(o['m2'])} m²" if o["type"] == "Nouvelle" else f"🔵 Maison enlevée, redevenue terrain**, environ {nombre(o['m2'])} m²"))
        u, v = _pres(n["i1"], o, 50, n["mpx"]), _pres(n["i2"], o, 50, n["mpx"])
        st.image(np.hstack([u, np.full((560, 12, 3), 255, "uint8"), v]), f"À gauche : {n['d1']}. À droite : {n['d2']}.", width="stretch")
        st.write("**" + ("Est-ce une vraie construction ?" if o["type"] == "Nouvelle" else "La maison a-t-elle vraiment disparu ?") + "**")
        for texte, avis, genre in (("✅ Oui", VRAI, "primary"), ("❌ Non", FAUX, "secondary")):
            if st.button(texte, type=genre, width="stretch", key=f"nm_{avis}"):
                S.nm_avis[rang] = avis
                S.nm_rang = next((k % len(l) for k in range(rang + 1, rang + len(l)) if k % len(l) not in S.nm_avis), rang)
                st.rerun()
        x = y = st.container(horizontal=True)
        if x.button("Précédente", icon=":material/arrow_back:", width="stretch"):
            S.nm_rang = rang - 1
            st.rerun()
        if y.button("Suivante", icon=":material/arrow_forward:", width="stretch"):
            S.nm_rang = rang + 1
            st.rerun()
    if S.nm_avis.get(rang):
        st.caption(f"Votre réponse : {S.nm_avis[rang].lower()}. Vous pouvez la changer.")

    a_voir = _parcelles(l, n) if n["coins"] else 0
    if a_voir:
        st.warning(f"**{a_voir} maison{'s' if a_voir > 1 else ''} nouvelle{'s' if a_voir > 1 else ''} sur des parcelles déclarées « non bâti ».** À visiter en premier.", icon=":material/priority_high:")
    lignes, formes = [], []
    for i, o in enumerate(l):
        if S.nm_avis.get(i) == FAUX:
            continue
        lat, lon = position(n["coins"], o["x"], o["y"], *n["i2"].shape[1::-1]) if n["coins"] else (None, None)
        x = {"N°": i + 1, "Changement": "Nouvelle ou terminée" if o["type"] == "Nouvelle" else "Enlevée, redevenue terrain", "Surface (m²)": round(o["m2"]), "Vérifiée à l'écran": "Oui" if S.nm_avis.get(i) else "Non"}
        if any("parcelle" in q for q in l):
            x |= {"Parcelle": o.get("parcelle", ""), "Déclaré": o.get("declare", "")}
        if n["coins"]:
            x |= {"Latitude": round(lat, 6), "Longitude": round(lon, 6), "Itinéraire": f"https://www.google.com/maps/dir/?api=1&destination={lat:.6f},{lon:.6f}"}
            formes.append({"type": "Feature", "properties": {k: v for k, v in x.items() if k != "Itinéraire"} | {"avant": n["d1"], "apres": n["d2"]},
                           "geometry": {"type": "MultiPolygon", "coordinates": [[[list(position(n["coins"], *map(float, q[0]), *n["i2"].shape[1::-1])[::-1]) for q in [*c, c[0]]]] for c in o["contour"] if len(c) > 2]}})
        lignes.append(x)
    if not lignes:
        return
    st.subheader("Liste de visite", anchor=False)
    lignes.sort(key=lambda q: q.get("Déclaré") != "Non bâti")
    st.dataframe(lignes, hide_index=True, column_config={"Itinéraire": st.column_config.LinkColumn(display_text="Y aller")})
    a, b, c = st.columns(3)
    a.download_button("Liste (Excel, CSV)", fichier_csv([q | {"Constaté sur place": ""} for q in lignes]), "maisons_a_visiter.csv", "text/csv", on_click="ignore", width="stretch")
    if formes:
        b.download_button("Carte pour QGIS", json.dumps({"type": "FeatureCollection", "features": formes}, ensure_ascii=False), "maisons_a_visiter.geojson", "application/geo+json", on_click="ignore", width="stretch")
    with c:
        rapport("maisons_nouvelles.pdf", "Maisons nouvelles ou enlevées" + (f", {n['lieu']}" if n["lieu"] else ""), [(_dessiner(n["i1"], l), n["d1"]), (_numeroter(n["i2"], l), n["d2"])],
                [("Maisons nouvelles ou terminées", neuves), ("Maisons enlevées, redevenues terrain", len(actifs) - neuves), ("Changements regardés à l'écran", f"{len(S.nm_avis)} sur {len(l)}"),
                 ("Changements refusés par la personne", sum(v == FAUX for v in S.nm_avis.values()))] + ([("Sur une parcelle déclarée non bâtie", a_voir)] if a_voir else []), LIMITES, "nm_pdf")
    st.caption("**" + LIMITES.split(" :")[0] + "** :" + LIMITES.split(" :", 1)[1])
    with st.expander("Part bâtie et source", icon=":material/info:"):
        st.write(f"Part bâtie vue par le modèle : {p1 * 100:.0f} % à la première date, {p2 * 100:.0f} % à la deuxième. Ce chiffre varie aussi avec la lumière : comptez plutôt les maisons.")
        if n["lieu"] or S.get("nm_zone"):
            st.caption(f"Images : {archives.SOURCE}.")
            if archives.niveau(*EXEMPLE[:2] if n["lieu"] == "Tivaouane Peulh" and not S.get("nm_zone") else S.nm_zone[:2]) < archives.FIN:
                st.caption("Ici, la photo est deux fois moins fine qu'autour de Dakar : l'outil manque plus de maisons.")


def page():
    st.html("<style>.st-key-gros_maison button{min-height:50px}</style>")
    if S.get("nm"):
        _resultat()
        return
    agent = (S.get("agent") or {}).get("role") in AGENTS
    st.write("**Voir ce qui a été construit ou enlevé entre deux dates**, maison par maison, puis sortir la liste de visite.")
    source = "Mes images"
    if agent:
        source = st.segmented_control("Images", ["Photos satellite", "Mes images"], default="Photos satellite", key="nm_source", label_visibility="collapsed", width="stretch") or "Photos satellite"
    if source == "Photos satellite":
        _quartier()
    else:
        _mes_images()
    if not S.get("nm_zone") and st.button("Essayer avec Tivaouane Peulh, 2020 et 2026", icon=":material/play_arrow:", type="secondary" if agent else "primary", key="nm_essai"):
        try:
            if _exemple():
                st.rerun()
        except (requests.RequestException, ValueError, KeyError):
            pass
        st.warning("Les archives satellite ne répondent pas. Réessayez dans quelques minutes.")
    if not agent:
        st.caption("Les agents du cadastre et du ministère peuvent aussi choisir n'importe quel quartier sur la carte, avec les photos satellite depuis 2016 environ.")
