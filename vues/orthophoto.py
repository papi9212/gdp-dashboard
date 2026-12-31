import base64
from pathlib import Path

import folium
import streamlit as st
from streamlit_folium import st_folium

import ecouter
import extensions
import orthophoto_calcul as calcul
import photos_drone
import satellite
from commun import nombre, rapport, titre

S = st.session_state
EXEMPLE = Path(__file__).resolve().parent.parent / "exemples" / "vol_exemple"
titre("Orthophoto", "Les photos de votre drone deviennent une seule grande image, placée sur la carte.")
if "orthophoto" not in extensions.actives():
    st.info("**Cette extension s'ouvre avec un code.** Demandez-le à l'administrateur, puis saisissez-le dans la page Extensions.", icon=":material/lock:")
    st.page_link(S.pages["extensions_vue"], label="Demander l'accès ou saisir mon code", icon=":material/key:")
    st.stop()
st.html("""<style>.trois{display:flex;gap:.5rem;margin:.2rem 0}.trois div{flex:1;background:#fff;border:2px solid #C9D3D1;border-radius:8px;padding:.6rem .3rem;text-align:center;font-size:.95rem}
.trois b{display:block;font-size:1.5rem;line-height:1.3}</style>""")


def recommencer():
    for k in ("or_photos", "or_resultat", "or_exemple"):
        S.pop(k, None)
    S.or_tour = S.get("or_tour", 0) + 1


etape = 3 if S.get("or_resultat") else 2 if S.get("or_photos") else 1
st.html('<ol class="etapes">' + "".join(f'<li class="{"actif" if i == etape else "fait" if i < etape else ""}"><span>{"✓" if i < etape else i}</span>{n}</li>' for i, n in enumerate(("Photos", "Assembler", "Résultat"), 1)) + "</ol>")

# ---------- 1. Photos ----------
if etape == 1:
    st.subheader("Où sont les photos du vol ?", anchor=False)
    st.markdown(f"1. Mettez la **carte mémoire du drone** dans l'ordinateur.\n2. Appuyez sur le bouton vert.\n3. Prenez **toutes les photos d'un même vol** ({photos_drone.MAXI} au plus).")
    p = photos_drone.recevoir(f"or_envoi{S.get('or_tour', 0)}")
    st.caption("Les photos sont réduites avant l'envoi : environ 0,3 Mo chacune. Elles sont effacées après le calcul. Sur un téléphone Android, la position des photos est parfois supprimée : préférez l'ordinateur.")
    ecouter.bouton("Mettez la carte mémoire du drone dans l'ordinateur. Appuyez sur le bouton vert. Prenez toutes les photos d'un même vol. Gardez la page ouverte pendant l'envoi.")
    if p is not None:
        S.or_photos, S.or_auto = p, len(p) >= 5  # pas besoin d'un autre bouton
        st.rerun()
    if st.button("Essayer avec un exemple", icon=":material/play_arrow:", width="stretch"):
        S.or_photos, S.or_exemple = {f.name: f.read_bytes() for f in sorted(EXEMPLE.glob("*.JPG"))}, True
        st.rerun()
    with st.expander("Comment réussir ses photos", icon=":material/photo_camera:"):
        st.markdown("- Caméra **droit vers le bas**.\n- Chaque photo doit montrer **une grande partie de la précédente**. Le plan de vol automatique s'en occupe.\n- Volez en milieu de journée, sans vent fort.\n"
                    "- Évitez les zones avec seulement de l'eau ou du sable lisse : l'ordinateur n'y trouve aucun détail à relier.")
    st.stop()

# ---------- 2. Assembler ----------
if etape == 2:
    n = len(S.or_photos)
    st.subheader("Assembler les photos", anchor=False)
    st.success(f"**{n} photo{'s' if n > 1 else ''} reçue{'s' if n > 1 else ''}.**" + (" Exemple : un parc aux États-Unis, photos de Piero Toffanin, licence BSD." if S.get("or_exemple") else ""), icon=":material/check:")
    if r := S.get(f"or_envoi{S.get('or_tour', 0)}_rates"):
        st.caption(f"{r} fichier{'s' if r > 1 else ''} ignoré{'s' if r > 1 else ''} : ce ne sont pas des photos JPG lisibles.")
    if n < 5:
        st.error("Il faut au moins 5 photos.")
        st.button("Choisir d'autres photos", on_click=recommencer)
        st.stop()
    a, b = st.columns([1, 2])
    a.button("Changer", icon=":material/arrow_back:", on_click=recommencer, width="stretch")
    zone = st.empty()
    auto = S.pop("or_auto", False)  # photos déposées : le calcul part tout seul
    if b.button("Assemblage en cours…" if auto else "Créer l'orthophoto", type="primary", icon=":material/auto_awesome_mosaic:", width="stretch", disabled=auto, key="or_creer") or auto:
        barre = zone.progress(0., "Démarrage…")
        try:
            S.or_resultat = calcul.lancer(S.or_photos, lambda x, t: barre.progress(min(x, 1.), t))
        except calcul.Occupe:
            zone.warning("Une autre personne crée une orthophoto en ce moment. Attendez deux minutes, puis appuyez encore.")
        except calcul.Echec as e:
            zone.error(f"**L'assemblage n'a pas marché.** {e}")
        else:
            S.pop("or_photos")
            st.rerun()
        if auto:
            st.button("Essayer encore", icon=":material/refresh:", on_click=lambda: S.update(or_auto=True), width="stretch")
    st.caption(f"Environ {max(1, round(n / 35))} à {max(2, round(n / 15))} minutes. Gardez la page ouverte.")
    st.stop()

# ---------- 3. Résultat ----------
r = S.or_resultat
perdues = r["recues"] - r["utilisees"]
soucis = []
if r["utilisees"] < .85 * r["recues"]:
    soucis.append(f"{perdues} photos sur {r['recues']} n'ont pas pu être reliées. Il peut manquer une partie de la zone.")
if r["faible"] > .3:
    soucis.append("Peu de photos se recouvrent sur une grande partie de la zone : les bords peuvent être déformés.")
if r["erreur_px"] > 2:
    soucis.append("Les photos se raccordent mal. Regardez si les routes et les murs sont coupés.")
if r["gps_m"] > 8:
    soucis.append("Le GPS du drone était peu précis : l'image peut être décalée sur la carte.")
if soucis:
    st.warning("### 🟠 Image créée, à vérifier\n" + "\n".join("- " + t for t in soucis))
else:
    st.success("### 🟢 L'orthophoto est prête\nLes photos se raccordent bien.")
st.html(f'<div class="trois"><div>🖼️<b>{r["utilisees"]}/{r["recues"]}</b>photos</div><div>📐<b>{nombre(r["hectares"])}</b>hectare{"s" if r["hectares"] >= 2 else ""}</div><div>🔍<b>{r["pas"] * 100:.0f} cm</b>par pixel</div></div>')


@st.cache_data(max_entries=3, show_spinner="Préparation des fichiers…")
def fichiers(_r, cle):
    l0, l1, c0, c1 = calcul.rectangle(_r["plein"])
    utile = _r["image"][l0:l1, c0:c1]
    return calcul.geotiff(_r["image"], _r["coins"], True), calcul.geotiff(utile, calcul.coins_coupes(_r, l0, l1, c0, c1)) if min(utile.shape[:2]) > 200 else None, calcul.jpg(_r["image"]), float(_r["plein"][l0:l1, c0:c1].size / max(_r["plein"].sum(), 1))


entiere, coupee, vue, part = fichiers(r, f"{r['x0']}{r['y1']}{r['points']}{r['recues']}")
(n_, o_), (s_, e_) = r["coins"][0], r["coins"][3]
t1, t2 = st.tabs(["L'image", "Sur la carte"])
t1.image(vue, width="stretch")
with t2:

    m = folium.Map(location=((n_ + s_) / 2, (o_ + e_) / 2), zoom_start=17, max_zoom=21, tiles=None, control_scale=True)
    folium.TileLayer(satellite.ESRI + "/tile/{z}/{y}/{x}", attr="Source : Esri, Vantor, Earthstar Geographics", max_zoom=21, max_native_zoom=17).add_to(m)
    folium.raster_layers.ImageOverlay("data:image/jpeg;base64," + base64.b64encode(vue).decode(), bounds=[[s_, o_], [n_, e_]], opacity=.95).add_to(m)
    m.fit_bounds([[s_, o_], [n_, e_]])
    st_folium(m, height=460, use_container_width=True, returned_objects=[], key="or_carte")
if coupee:
    st.subheader("Que cherchez-vous sur cette image ?", anchor=False)
    for c, (page, nom) in zip(st.columns(3), (("maisons", "🏠 Maisons"), ("inondations", "💧 Eau"), ("orpaillage_vue", "⛏️ Orpaillage"))):
        if page in S.pages and c.button(nom, key="or_" + page, width="stretch"):
            calcul.donner(page, coupee)
            st.switch_page(S.pages[page])
    st.caption(f"L'outil reçoit la partie sans bord noir ({min(part, 1) * 100:.0f} % de l'image).")
LIMITES = ("Image faite avec des photos réduites, pour aller vite. La position vient du GPS du drone : comptez 3 à 5 mètres de décalage possible. Les toits et les arbres hauts peuvent être un peu déplacés. "
           "Ce n'est pas un document de cadastre : il faut des points mesurés au sol pour cela.")
a, b = st.columns(2)
with a:
    st.download_button("Télécharger l'orthophoto", entiere, "orthophoto.tif", "image/tiff", type="primary", icon=":material/download:", on_click="ignore", width="stretch")
details = [("Photos utilisées", f"{r['utilisees']} sur {r['recues']}"), ("Surface", f"{nombre(r['hectares'])} ha"), ("Taille d'un pixel au sol", f"{r['pas'] * 100:.1f} cm".replace(".", ",")),
           ("Écart moyen entre photos raccordées", f"{r['erreur_px']:.1f} pixel, {r['erreur_cm']:.0f} cm".replace(".", ",")), ("Écart avec le GPS du drone", f"{r['gps_m']:.1f} m".replace(".", ",")),
           ("Photos qui voient chaque endroit", f"{r['recouvrement']:.0f}"), ("Relief dans la zone", f"{r['relief']:.0f} m"), ("Points communs calculés", str(r["points"])),
           ("Centre (latitude, longitude)", f"{(n_ + s_) / 2:.5f}, {(o_ + e_) / 2:.5f}"), *([("Date des photos", r["date"][:16])] if r["date"] else [])]
with b:
    rapport("orthophoto.pdf", "Orthophoto", [(r["image"], "Orthophoto. Noir : aucune photo.")], details, LIMITES, "or_pdf", [("Contrôle", "\n".join("- " + t for t in soucis) or "Aucun problème trouvé.")])
st.button("Assembler un autre vol", icon=":material/restart_alt:", on_click=recommencer, width="stretch")
with st.expander("Détails pour un spécialiste", icon=":material/tune:"):
    st.table([{"Mesure": a, "Valeur": b} for a, b in details], hide_index=True)
    st.markdown("**Méthode :** points SIFT, ajustement de faisceaux (positions, inclinaisons, focale, distorsion), relief lissé à partir des points communs, puis redressement. Ce n'est pas un modèle 3D dense.\n\n"
                "**Vérifié** sur un vol public de 122 photos au-dessus d'une forêt en colline : 3,4 m d'erreur moyenne sur quatre points mesurés au sol, 1,2 m après recalage.\n\n"
                "**Pour une qualité de publication**, utilisez les photos d'origine dans [WebODM](https://webodm.org), Metashape ou Pix4D, avec des points mesurés au sol.")
    st.caption(LIMITES)
