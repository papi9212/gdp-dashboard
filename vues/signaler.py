import cv2
import folium
import numpy as np
import requests
import streamlit as st
from PIL import Image
from streamlit_folium import st_folium
from streamlit_image_coordinates import streamlit_image_coordinates

import alertes
import donnees as base
import video
from commun import FORMATS, coins_du_fichier, jpeg, lire_image, titre
from detection import chercher_lieu, dessiner, detecter, gps_photo
from ma_position import bouton_position
from outils import position
from prise_photo import prendre_photo, sur_telephone
from territoire import NATURES, ORPAILLAGE, SECOURS, TOUCHES, region

S = st.session_state


def flouter(image, zones):
    y = image.copy()
    for x0, y0, x1, y1 in zones:
        z = y[y0:y1, x0:x1]
        if z.size:
            p = cv2.resize(z, (max(1, (x1 - x0) // max(8, (x1 - x0) // 6)), max(1, (y1 - y0) // max(8, (y1 - y0) // 6))), interpolation=cv2.INTER_AREA)
            y[y0:y1, x0:x1] = cv2.resize(p, (x1 - x0, y1 - y0), interpolation=cv2.INTER_NEAREST)
    return y


def placer(pos, lieu):
    S.sig_pos, S.sig_lieu, S.sig_precision = pos, lieu, 0


titre("Signaler un site", "Trois étapes courtes. Aucun nom ni numéro n'est demandé.")
qui = base.destinataire()
if qui and base.permanente():
    st.info(f"Les signalements sont reçus par : **{qui}**. En cas de danger immédiat, appelez d'abord les secours.", icon=":material/mark_email_read:")
elif S.get("sig_etape", 1) != 2:
    st.warning(f"**Version de démonstration :** aucun service officiel ne reçoit encore ces signalements. Pour une vraie alerte : {SECOURS}", icon=":material/science:")

if S.get("sig_code"):
    with st.container(border=True, key="bloc_code"):
        st.subheader("Signalement enregistré", anchor=False)
        st.write("Notez ce code. C'est le seul moyen de suivre le signalement, et il ne révèle pas qui vous êtes.")
        st.write("Le ministère le reçoit maintenant dans son espace. Le service concerné le voit aussi tout de suite : agents de sécurité, Eaux et Forêts, cadastre ou service inondation.")
        st.code(S.sig_code, language=None)
        if S.get("sig_sans_video"):
            st.warning("L'image est enregistrée, mais la vidéo n'a pas pu l'être.")
        st.page_link(S.pages["mon_signalement"], label="Suivre ce signalement", icon=":material/search:")
        if st.button("Faire un autre signalement"):
            for k in [k for k in S if k.startswith("sig_")]:
                del S[k]
            st.rerun()
    st.stop()

S.setdefault("sig_pos", None)
S.setdefault("sig_lieu", "")
S.setdefault("sig_etape", 1)
S.setdefault("sig_media", None)
for k in ("sig_nature", "sig_touches", "sig_texte", "sig_taille", "sig_image"):  # garder les réponses quand on revient en arrière
    if k in S:
        S[k] = S[k]


def aller(n):
    S.sig_etape = n


def suivant(texte, pret, icone=":material/arrow_forward:"):
    """Bouton principal, avec un retour vers l'étape précédente."""
    with st.container(horizontal=True, key="navigation"):
        if S.sig_etape > 1:
            st.button("Retour", icon=":material/arrow_back:", on_click=aller, args=(S.sig_etape - 1,), key="retour")
        return st.button(texte, type="primary", icon=icone, disabled=not pret, width="stretch", key="suite")


NOMS_ETAPES = ("Emplacement", "Photo", "Envoi")
st.html('<ol class="etapes">' + "".join(f'<li class="{"actif" if i == S.sig_etape else "fait" if i < S.sig_etape else ""}"><span>{"✓" if i < S.sig_etape else i}</span>{n}</li>'
                                        for i, n in enumerate(NOMS_ETAPES, 1)) + "</ol>")
if S.get("sig_etape_vue", 1) != S.sig_etape:  # nouvel écran : revenir en haut de la page
    S.sig_etape_vue = S.sig_etape
    st.html(f"<script>/*{S.sig_etape}*/document.querySelector('[data-testid=stMain]')?.scrollTo(0,0)</script>", unsafe_allow_javascript=True)

if S.sig_etape == 1:
    st.subheader("Où est le site ?", anchor=False)
    g = bouton_position(f"sig_gps{S.get('tour_signalement', 0)}")
    if g and g["t"] != S.get("sig_gps_t"):
        S.sig_gps_t = g["t"]
        placer((g["lat"], g["lng"]), "Position choisie par la personne")
        S.sig_precision = g["precision"]
        st.rerun()
    if S.sig_pos:
        r = region(*S.sig_pos)
        st.success(f"{S.sig_lieu} : {S.sig_pos[0]:.5f}, {S.sig_pos[1]:.5f}{f' (région de {r})' if r else ''}. Si ce n'est pas l'endroit du site, touchez la carte pour le corriger.")
        if S.get("sig_precision", 0) > 200:
            st.warning(f"Position peu précise : à {S.sig_precision} m près. Mettez-vous dehors et appuyez encore, ou touchez la carte au bon endroit.")
        if not r:
            st.warning("Ce point semble être hors du Sénégal, ou tout près de la frontière. Vérifiez-le sur la carte.")
    else:
        st.caption("Vous n'êtes pas sur place ? Touchez la carte à l'endroit du site. Ce point est envoyé aux agents : n'indiquez pas votre maison.")
    carte = folium.Map(location=S.sig_pos or [14.4974, -14.4524], zoom_start=(16 if S.get("sig_precision") else 12) if S.sig_pos else 6)
    if S.sig_pos:
        folium.Marker(S.sig_pos).add_to(carte)
        if S.get("sig_precision"):
            folium.Circle(S.sig_pos, radius=S.sig_precision, weight=1, fill=True, fill_opacity=.12).add_to(carte)
    clic = (st_folium(carte, height=320, use_container_width=True, returned_objects=["last_clicked"], key="sig_carte") or {}).get("last_clicked")
    if clic and clic != S.get("sig_clic_carte"):
        S.sig_clic_carte = clic
        placer((clic["lat"], clic["lng"]), "Point choisi sur la carte")
        st.rerun()

    if suivant("Continuer vers la photo", bool(S.sig_pos)):
        aller(2)
        st.rerun()
    if not S.sig_pos:
        st.button("La position est dans ma photo ou ma vidéo", type="tertiary", icon=":material/image:", on_click=aller, args=(2,), key="passer")
    with st.expander("Chercher une ville ou un village", icon=":material/search:"):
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
    with st.expander("Votre sécurité", icon=":material/shield:"):
        st.markdown("- Ne prenez aucun risque pour une photo, et ne vous approchez pas du site.\n"
                    "- L'application n'enregistre ni votre nom, ni votre numéro, seulement l'emplacement du site. Votre position est lue uniquement si vous appuyez sur « Mettre ma position sur la carte ».\n"
                    "- La photo est recopiée sans ses données cachées. Vous pouvez flouter les visages, les plaques et tout ce qui vous désigne.\n"
                    "- L'hébergeur du site et votre opérateur peuvent garder des traces techniques de votre connexion : l'anonymat total n'est pas garanti.")

    st.stop()

if S.sig_etape == 2 and not S.sig_media:
    st.subheader("Votre photo ou votre vidéo", anchor=False)
    PRENDRE, IMPORTER, FILMER = ":material/photo_camera: Photo", ":material/upload: Importer", ":material/videocam: Vidéo"
    mode = st.segmented_control("Votre photo ou vidéo", [PRENDRE, IMPORTER, FILMER], default=PRENDRE if sur_telephone() else IMPORTER, key="mode_photo", label_visibility="collapsed", width="stretch") or IMPORTER
    tour, v = S.get("tour_signalement", 0), None
    if mode == FILMER:
        st.write(f"Filmez ou choisissez une vidéo courte : **{video.DUREE} secondes** au plus, 50 Mo. **Le son sera supprimé**, car une voix peut identifier quelqu'un.")
        with st.container(key="choix_video"):
            fv = st.file_uploader("Votre vidéo", list(video.FORMATS), key=f"video{tour}")
        # sur téléphone, ce réglage propose directement de filmer
        st.html("<script>(()=>{let n=0;const t=setInterval(()=>{document.querySelector('.st-key-choix_video input[type=file]')?.setAttribute('accept','video/*');if(++n>25)clearInterval(t)},200)})()</script>",
                unsafe_allow_javascript=True)
        f = None
        if fv:
            with st.spinner("Préparation de la vidéo : son supprimé, taille réduite, recherche d'indices…"):
                v = video.preparer(fv.getvalue(), fv.name.rsplit(".", 1)[-1].lower())
                if v:
                    S.sig_image, S.sig_score = video.meilleure(v["images"], detecter)
            if not v:
                st.error("Cette vidéo n'a pas pu être lue. Essayez une vidéo plus courte, ou envoyez une photo.")
            else:
                f = video.fichier_image(v["images"][S.get("sig_image") or 0], fv.file_id)
    elif mode == PRENDRE:
        f = prendre_photo(f"prise{tour}")
    else:
        f = st.file_uploader("Photo de votre galerie, ou orthophoto", FORMATS, key=f"photo{tour}")
    if not f:
        st.button("Retour", icon=":material/arrow_back:", on_click=aller, args=(1,), key="retour")
        st.stop()
    S.update(sig_flou=[], sig_clic=None, sig_photo=None, sig_joindre_ok=bool(v), sig_origine={"prise": False, "age": v["age"], "video": True} if v else alertes.lire_origine(f, mode == PRENDRE))
    coins = coins_du_fichier(f)
    if coins:
        S.sig_photo = (position(coins, .5, .5, 1, 1), "Centre de l'orthophoto")
    elif gps := (v["gps"] if v else gps_photo(f)):
        S.sig_photo = (gps, "Position enregistrée dans la vidéo" if v else "Position enregistrée dans la photo")
    if S.sig_photo and not S.sig_pos:
        placer(*S.sig_photo)
    S.sig_media = {"image": lire_image(f), "video": v}
    st.rerun()

v = S.sig_media["video"]
if v and S.get("sig_image") is not None:
    S.sig_image_ok = S.sig_image
image = lire_image(video.fichier_image(v["images"][S.get("sig_image_ok") or 0], "v")) if v else S.sig_media["image"]
floue = flouter(image, S.sig_flou)

if S.sig_etape == 2:
    st.subheader("Vérifiez votre vidéo" if v else "Vérifiez votre photo", anchor=False)
    if v:
        st.video(v["video"], format="video/mp4", muted=True)
        S.sig_joindre_ok = st.checkbox("Joindre la vidéo au signalement, sans le son", S.sig_joindre_ok, help="Décochez pour envoyer seulement l'image choisie ci-dessous.")
        if S.sig_joindre_ok:
            st.warning("Le flou ne s'applique qu'à l'image, **pas à la vidéo**. Si on y reconnaît quelqu'un, décochez la case ci-dessus.", icon=":material/visibility:")
        if len(v["images"]) > 1:
            st.segmented_control("Image principale du dossier", range(len(v["images"])), format_func=lambda i: f"{i + 1}", key="sig_image", width="stretch")
        if S.get("sig_score"):
            st.caption("Le modèle a proposé l'image où il voit un indice d'orpaillage.")
    if S.sig_photo and S.sig_pos and tuple(S.sig_photo[0]) != tuple(S.sig_pos):
        st.button("Utiliser plutôt la position contenue dans la vidéo" if v else "Utiliser plutôt la position contenue dans la photo", icon=":material/image:", on_click=placer, args=S.sig_photo)
    h, w = image.shape[:2]
    st.write("**Touchez chaque visage, plaque ou nom pour le flouter.** S'il n'y en a pas, continuez.")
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
    if suivant("Continuer", True):
        aller(3)
        st.rerun()
    if st.button("Changer de photo ou de vidéo", type="tertiary", icon=":material/refresh:", key="changer"):
        S.sig_media, S.tour_signalement = None, S.get("tour_signalement", 0) + 1
        S.pop("sig_image", None)
        st.rerun()
    st.stop()

st.subheader("Qu'avez-vous vu ?", anchor=False)
if not S.sig_pos:
    st.warning("Il manque l'emplacement du site : votre photo n'en contient pas.", icon=":material/location_off:")
    st.button("Placer le site sur la carte", type="primary", on_click=aller, args=(1,), key="placer")
nature = st.pills("Ce que vous avez vu", list(NATURES), format_func=lambda n: f"{NATURES[n][0]} {n}", key="sig_nature")
touches = st.pills("Qui ou quoi est touché ? (facultatif, plusieurs choix)", list(TOUCHES), selection_mode="multi", format_func=lambda n: f"{TOUCHES[n]} {n}", key="sig_touches")
if "Personnes en danger" in touches:
    st.error(f"**N'attendez pas une réponse ici.** Appelez : {SECOURS}", icon=":material/emergency:")
texte = st.text_area("Précisions (facultatif)", max_chars=1000, key="sig_texte", placeholder="Exemple : plusieurs puits au bord de la rivière, activité surtout la nuit.",
                     help="N'écrivez ni votre nom, ni celui d'une autre personne.")
ok = st.checkbox("J'ai vérifié la photo, la vidéo si j'en envoie une, et l'emplacement, et rien ne permet de m'identifier.")
if suivant("Envoyer le signalement", bool(ok and S.sig_pos and nature), ":material/send:"):
    if S.get("envois", 0) >= 5:
        st.error("Limite de cinq signalements atteinte pour cette visite.")
        st.stop()
    with st.spinner("Recherche d'indices et enregistrement…"):
        trouves = detecter(floue, 0.25) if nature in ORPAILLAGE else []  # ce modèle ne connaît que l'orpaillage
        try:
            code = base.ajouter(*S.sig_pos, S.sig_lieu, nature, texte, [[n, round(s, 2)] for n, s, _ in trouves], jpeg(floue),
                                jpeg(dessiner(floue, trouves)) if trouves else None, touches=touches)
        except Exception:
            st.error("Le signalement n'a pas été enregistré : la base de données ne répond pas. Réessayez dans quelques minutes.")
            st.stop()
    if not code:
        st.error("Trop de signalements reçus aujourd'hui. Réessayez demain.")
        st.stop()
    try:
        o = S.sig_origine | {"precision": S.get("sig_precision", 0)}
        if S.get("sig_photo"):
            o["ecart"] = round(alertes.metres(S.sig_photo[0], S.sig_pos), -2)
        alertes.garder_origine(code, o)
    except Exception:  # le signalement est déjà enregistré : ces précisions sont facultatives
        pass
    S.sig_sans_video = False
    if v and S.get("sig_joindre_ok"):
        try:
            S.sig_sans_video = not video.garder(code, v["video"])
        except Exception:
            S.sig_sans_video = True
    S.envois = S.get("envois", 0) + 1
    S.tour_signalement = S.get("tour_signalement", 0) + 1
    S.sig_code = code
    st.rerun()
if not S.sig_pos:
    pass
elif not nature:
    st.caption("Choisissez ce que vous avez vu.")
elif not ok:
    st.caption("Cochez la case pour pouvoir envoyer.")
