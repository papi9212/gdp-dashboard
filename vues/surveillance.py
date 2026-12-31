import io

import folium
import numpy as np
import requests
import streamlit as st
from PIL import Image
from rasterio.errors import RasterioError
from streamlit_folium import st_folium

import acces
import alertes as controle
import choix_zone
import donnees as base
import ecouter
import extensions
import satellite
import services
import veille
import veille_base as vb
from commun import avant_apres, jpeg, nombre, titre
from detection import chercher_lieu
from territoire import region, vue_depart

S = st.session_state
titre("Surveillance", "Le satellite regarde votre zone et vous montre ce qui a changé.")
st.html("<style>.st-key-gros_alerte button{min-height:54px;font-size:1.05rem}</style>")
if "surveillance" not in extensions.actives():
    st.info("**Cette extension s'ouvre avec un code.** Demandez-le à l'administrateur, puis saisissez-le dans la page Extensions.", icon=":material/lock:")
    st.page_link(S.pages["extensions_vue"], label="Demander l'accès ou saisir mon code", icon=":material/key:")
    st.stop()
moi = S.get("agent")
S.setdefault("vs_vue", vue_depart(moi))
S.setdefault("vs_tour", 0)
ERREURS = (requests.RequestException, RasterioError, KeyError, ValueError)


def limites():
    st.caption("**Une alerte n'est pas une preuve : allez vérifier.** Au milieu des champs, l'outil se trompe souvent.")
    with st.expander("Ce que le satellite ne voit pas", icon=":material/info:"):
        st.markdown("- **Les petites choses :** un pixel mesure 10 mètres. Un petit puits ou quelques arbres coupés restent invisibles.\n- **La cause :** un chantier autorisé donne aussi une alerte.\n"
                    "- **Les champs :** à l'essai près de Kaffrine, les alertes étaient presque toutes des cultures.\n- **Sous les nuages :** pendant l'hivernage, la zone peut rester cachée plusieurs semaines.\n\nImages : Copernicus Sentinel-2, via Earth Search.")


@st.cache_data(ttl=6 * 3600, max_entries=20, show_spinner=False)
def _surveiller(lat, lon, metres, types):
    return veille.surveiller(lat, lon, metres, types)


def verifier(z):
    """Vérifie une zone enregistrée. Renvoie (nombre de nouvelles alertes, message)."""
    try:
        r = _surveiller(z["lat"], z["lon"], z["metres"], tuple(z["types"].split(",")))
    except ERREURS:
        return None, "Le service satellite ne répond pas. Réessayez plus tard."
    n = vb.enregistrer(z, r, jpeg)
    return n, None if r else "Pas assez d'images claires en ce moment : trop de nuages."


def choisir_zone(bouton):
    with st.form("vs_lieu", border=False):
        a, b = st.columns([3, 1], vertical_alignment="bottom")
        lieu = a.text_input("Écrivez une ville ou un village", placeholder="Kédougou")
        if b.form_submit_button("Chercher", width="stretch") and lieu.strip():
            try:
                t = chercher_lieu(lieu.strip())
            except requests.RequestException:
                t = None
            if t:
                S.vs_vue, S.vs_tour, S.vs_nom = {**S.vs_vue, "lat": t[0], "lon": t[1], "zoom": 13}, S.vs_tour + 1, (lieu.strip(), t[0], t[1])
            else:
                st.warning("Lieu introuvable. Glissez la carte jusqu'à l'endroit.")
    r = choix_zone.choisir(S.vs_vue, S.vs_tour, f"vs_zone{S.get('vs_visite', 0)}", {"mini": 1, "maxi": 7}, bouton)
    if r and r["t"] != S.get("vs_t"):
        S.vs_t, S.vs_vue = r["t"], r["vue"]
        z = np.array(r["zone"], float)
        c, cote = z.mean(0), (z[:, 0].max() - z[:, 0].min()) * 111_195
        if 900 <= cote <= 7200:
            return float(round(c[0], 5)), float(round(c[1], 5)), int(round(cote, -2))
        st.error("Choisissez une zone de 1 à 7 km de large.")
    return None


def nom_zone(c, mes):
    """Nom donné tout seul : le village cherché s'il est proche, sinon la région, avec un numéro."""
    v = S.get("vs_nom")
    n = v[0] if v and abs(v[1] - c[0]) < .1 and abs(v[2] - c[1]) < .1 else region(c[0], c[1]) or "Zone"
    n, pris, k = n[:1].upper() + n[1:70], {z["nom"] for z in mes}, 2
    if n not in pris:
        return n
    while f"{n} {k}" in pris:
        k += 1
    return f"{n} {k}"


def ouvrir(octets):
    return np.array(Image.open(io.BytesIO(octets)).convert("RGB"))


def voler(a):
    S.pv_dossier = (a["lat"], a["lon"], "Alerte satellite", {"sol": "Orpaillage", "vegetation": "Forêt", "feu": "Forêt", "eau": "Inondation"}[a["type"]])
    st.switch_page(S.pages["plan_vol"])


def carte(lat, lon, metres, liste, cle):
    m = folium.Map(location=(lat, lon), zoom_start=13, max_zoom=19, tiles=None, control_scale=True)
    folium.TileLayer(satellite.ESRI + "/tile/{z}/{y}/{x}", attr="Source : Esri, Vantor, Earthstar Geographics", max_zoom=19, max_native_zoom=17).add_to(m)
    d, e = metres / 2 / 111_195, metres / 2 / 111_195 / np.cos(np.radians(lat))
    folium.Rectangle([[lat - d, lon - e], [lat + d, lon + e]], color="#FFFFFF", weight=3, fill=False).add_to(m)
    for i, a in liste:
        folium.Marker((a["lat"], a["lon"]), icon=folium.DivIcon(icon_size=(34, 34), icon_anchor=(17, 17), html='<div style="width:34px;height:34px;border-radius:50%;border:3px solid #fff;color:#fff;font:700 16px/28px sans-serif;text-align:center;'
                      f'box-shadow:0 1px 4px #0008;background:rgb{veille.TYPES[a["type"]][2]}">{i}</div>')).add_to(m)
    m.fit_bounds([[lat - d, lon - e], [lat + d, lon + e]])
    st_folium(m, height=400, use_container_width=True, returned_objects=[], key=cle)


def phrase(a):
    nom, rond, _, _, texte = veille.TYPES[a["type"]]
    r = region(a["lat"], a["lon"])
    return f"**{rond} {nom}, {nombre(a['ha'])} hectare{'s' if a['ha'] >= 2 else ''}**" + (f", {r}" if r else "") + f". {texte}"


# ---------- Sans compte : une vérification, rien n'est gardé ----------
if not moi:
    st.subheader("Quelle zone regarder ?", anchor=False)
    if c := choisir_zone("✓ Vérifier cette zone"):
        S.vs_libre = c
    if z := S.get("vs_libre"):
        try:
            with st.spinner("Le satellite cherche ce qui a changé… environ 20 secondes."):
                r = _surveiller(*z, tuple(veille.TYPES))
        except ERREURS:
            st.error("Le service satellite ne répond pas. Réessayez plus tard.")
            st.stop()
        if not r:
            st.warning("Pas assez d'images claires en ce moment : trop de nuages.")
            st.stop()
        st.markdown(f"### {len(r['alertes'])} changement{'s' if len(r['alertes']) > 1 else ''} trouvé{'s' if len(r['alertes']) > 1 else ''}")
        st.caption(f"Image du {r['date']:%d/%m/%Y}, comparée à celles du {r['reference'][0]:%d/%m/%Y} au {r['reference'][-1]:%d/%m/%Y}.")
        carte(*z, list(enumerate(r["alertes"], 1)), "vs_carte_libre")
        for i, a in enumerate(r["alertes"], 1):
            with st.container(border=True, key=f"bloc_vs{i}"):
                st.markdown(f"{i}. {phrase(a)}")
                avant_apres(a["avant"], a["apres"], "Il y a un an", f"{r['date']:%d/%m/%Y}", f"vs_g{i}")
                if st.button("Préparer un vol de drone ici", key=f"vs_v{i}", icon=":material/flight_takeoff:"):
                    voler(a)
        if not r["alertes"]:
            st.success("Aucun grand changement depuis un an.")
    limites()
    st.stop()

# ---------- Agents : zones gardées ----------
with acces.base_ouverte():
    mes = vb.zones(moi)
    a_nous = moi["role"] not in services.SERVICES
    if not mes or S.get("vs_ajout"):
        st.subheader("Quelle zone surveiller ?", anchor=False)
        if mes:
            st.button("Retour", icon=":material/arrow_back:", on_click=lambda: S.pop("vs_ajout"))
        if c := choisir_zone("✓ Surveiller cette zone"):
            if (i := vb.ajouter_zone(moi, nom_zone(c, mes), *c)) is None:
                st.error(f"Votre équipe a déjà {vb.MAX_ZONES} zones. Supprimez-en une d'abord.")
            else:
                S.update(vs_ouverte=i, vs_rang=0, vs_visite=S.get("vs_visite", 0) + 1)
                S.pop("vs_ajout", None)
                st.rerun()
        limites()
        st.stop()

    dues = [z for z in mes if z["due"]]
    if dues and not S.get("vs_pause"):
        barre = st.progress(0., "Vérification des zones…")
        for q, z in enumerate(dues[:4]):
            barre.progress(q / min(len(dues), 4), f"Vérification de « {z['nom']} »… environ 20 secondes.")
            _, souci = verifier(z)
            if souci:
                st.toast(f"{z['nom']} : {souci}")
                S.vs_pause = True  # ne pas insister à chaque clic si le service est en panne
        barre.empty()
        mes = vb.zones(moi)
    ids = [z["id"] for z in mes]
    if S.get("vs_ouverte") not in ids:
        S.vs_ouverte = max(mes, key=lambda z: z["nouvelles"])["id"]
    total = sum(z["nouvelles"] for z in mes)
    if total:
        st.warning(f"### 🟠 {total} alerte{'s' if total > 1 else ''} à regarder")
    else:
        st.success("### 🟢 Rien de nouveau")
    if len(mes) > 1:
        st.write("**Vos zones**" if not a_nous else "**Toutes les zones**")
    for z in mes if len(mes) > 1 else []:
        if st.button(f"{'🟠' if z['nouvelles'] else '🟢'} {z['nom']}" + (f" ({z['nouvelles']})" if z["nouvelles"] else "") + (f" · {z['equipe']}" if a_nous else ""), key=f"vs_z{z['id']}", width="stretch",
                     type="primary" if z["id"] == S.vs_ouverte else "secondary"):
            S.vs_ouverte, S.vs_rang = z["id"], 0
            S.pop("vs_info", None)
            st.rerun()
    z = next(z for z in mes if z["id"] == S.vs_ouverte)
    liste = vb.alertes(z["id"])
    st.subheader(z["nom"], anchor=False)
    neuves = [a for a in liste if a["statut"] == vb.NOUVELLE]
    if d := S.get("vs_info"):  # le dossier vient d'être créé : on reste ici pour regarder l'alerte suivante
        with st.container(border=True, key="bloc_cree"):
            st.markdown("✅ **Dossier créé.** Votre équipe s'en occupe." if moi["brigade"] else "✅ **Dossier créé.**")
            if st.button("Ouvrir le dossier", icon=":material/folder_open:", width="stretch"):
                S.dossier = d
                S.pop("vs_info")
                st.switch_page(S.pages["agent"])
    if neuves:
        rang = S.get("vs_rang", 0) % len(neuves)
        a = neuves[rang]
        nature = vb.NATURE[a["type"]]
        permis = moi["role"] not in services.SERVICES or nature in services.SERVICES[moi["role"]][1]
        with st.container(border=True, key="gros_alerte"):
            st.write(f"**Alerte {rang + 1} sur {len(neuves)}**")
            st.markdown(phrase(a))
            st.caption("Glissez le rond blanc : à gauche avant, à droite maintenant.")
            avant_apres(ouvrir(a["avant"]), ouvrir(a["apres"]), "Il y a un an", f"{a['image']:%d/%m/%Y}", f"vs_g{a['id']}")
            if permis:
                st.write("**Le terrain a-t-il vraiment changé ?**")
                if st.button("✅ Oui, créer un dossier", type="primary", width="stretch", key=f"vs_d{a['id']}"):
                    acces.exiger(*services.TERRAIN, "ministere", "admin")
                    code = base.ajouter(a["lat"], a["lon"], z["nom"], nature, f"Alerte satellite : {veille.TYPES[a['type']][0].lower()}, {nombre(a['ha'])} ha, image du {a['image']:%d/%m/%Y}. Changement à vérifier sur place.", [], a["apres"], None)
                    if code:
                        controle.garder_origine(code, {"satellite": True})
                        if moi["brigade"]:
                            base.confier(code, moi["brigade"], moi["id"])
                        vb.decider(a, vb.DOSSIER, moi, code)
                        S.vs_info = code
                        st.rerun()
                    st.error("Trop de signalements aujourd'hui. Réessayez demain.")
            elif st.button("✅ J'ai vu", type="primary", width="stretch", key=f"vs_o{a['id']}"):
                vb.decider(a, vb.VUE, moi)
                st.rerun()
            if st.button("❌ Non, fausse alerte", width="stretch", key=f"vs_f{a['id']}"):
                vb.decider(a, vb.FAUSSE, moi)
                S.pop("vs_info", None)
                st.rerun()
            if st.button("🚁 Je ne sais pas : envoyer un drone", width="stretch", key=f"vs_v{a['id']}"):
                voler(a)
            if len(neuves) > 1 and st.button("Voir la suivante", icon=":material/arrow_forward:", width="stretch", key="vs_suite"):
                S.vs_rang = rang + 1
                S.pop("vs_info", None)
                st.rerun()
        ecouter.bouton(f"Alerte {rang + 1} sur {len(neuves)}. {veille.TYPES[a['type']][0]}, {nombre(a['ha'])} hectares. {veille.TYPES[a['type']][4]} Glissez le rond blanc sur l'image pour voir avant et maintenant. "
                       "Si le terrain a vraiment changé, appuyez sur oui. Si c'est un champ ou un nuage, appuyez sur non. Si vous ne savez pas, envoyez un drone.")
    if not neuves:
        st.write("Aucune alerte à regarder dans cette zone.")
    carte(z["lat"], z["lon"], z["metres"], list(enumerate(neuves, 1)), f"vs_carte{z['id']}_{len(neuves)}")
    st.caption((f"Dernière image claire : {z['image']:%d/%m/%Y}. " if z["image"] else "Aucune image claire pour l'instant. ") + (f"Vérifiée le {z['verifie']:%d/%m/%Y}, puis tous les {vb.JOURS} jours quand vous ouvrez cette page." if z["verifie"] else ""))
    if st.button("Ajouter une zone", icon=":material/add_location_alt:", width="stretch"):
        S.vs_ajout = True
        S.pop("vs_info", None)
        S.vs_vue, S.vs_tour = {**S.vs_vue, "zoom": 10}, S.vs_tour + 1  # vue large, pour ne pas reprendre la même zone
        st.rerun()
    vues = [a for a in liste if a["statut"] != vb.NOUVELLE]
    if vues:
        with st.expander(f"Alertes déjà regardées ({len(vues)})"):
            st.dataframe([{"Changement": veille.TYPES[a["type"]][0], "Hectares": round(a["ha"], 1), "Image": a["image"].strftime("%d/%m/%Y"), "Décision": a["statut"], "Dossier": a["code"], "Position": f"{a['lat']:.5f}, {a['lon']:.5f}"} for a in vues], hide_index=True)
    with st.expander("Gérer cette zone", icon=":material/settings:"):
        with st.form("vs_renommer", border=False):
            nom = st.text_input("Nom de la zone", value=z["nom"], max_chars=80, key=f"vs_nom{z['id']}")
            if st.form_submit_button("Changer le nom") and nom.strip():
                vb.renommer(z["id"], nom)
                st.rerun()
        with st.container(horizontal=True):
            if st.button("Vérifier maintenant", icon=":material/refresh:"):
                with st.spinner("Vérification…"):
                    n, souci = verifier(z)
                S.pop("vs_pause", None)
                st.toast(souci or (f"{n} nouvelle{'s' if n > 1 else ''} alerte{'s' if n > 1 else ''}." if n else "Rien de nouveau."))
                st.rerun()
            if st.button("Arrêter la surveillance", icon=":material/delete:"):
                S.vs_suppr = z["id"]
    if S.get("vs_suppr") == z["id"]:
        with st.container(border=True, key="bloc_effacer"):
            st.write(f"**Effacer « {z['nom']} » ?** La zone et ses alertes seront effacées. Les dossiers déjà créés restent.")
            with st.container(horizontal=True):
                if st.button("Oui, effacer cette zone", type="primary"):
                    vb.supprimer_zone(z["id"])
                    S.pop("vs_suppr")
                    st.rerun()
                st.button("Non, la garder", on_click=lambda: S.pop("vs_suppr"))
    if a_nous and (b := vb.bilan()):
        with st.expander("Bilan des alertes satellite", icon=":material/fact_check:"):
            st.dataframe([{"Changement": veille.TYPES[t][0], **{s: sum(n for k, q, n in b if k == t and q == s) for s in (vb.NOUVELLE, vb.DOSSIER, vb.VUE, vb.FAUSSE)}} for t in veille.TYPES], hide_index=True)
            st.caption("La part de fausses alertes mesure la qualité de l'outil sur le terrain.")
limites()
