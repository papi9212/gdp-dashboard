"""Carte des sites et dossier d'un site, selon l'accès."""
import io
import math
import time

import folium
import streamlit as st
from PIL import Image
from streamlit_folium import st_folium

import alertes
import donnees as base
import extensions
import satellite
import services
import video
from commun import EXEMPLES, jpeg, lire_image, rapport
from detection import dessiner, detecter
from outils import fichier_csv
from territoire import priorite, region, service

S = st.session_state
COULEUR = {"Nouveau": "red", "En vérification": "orange", "Confirmé": "darkred", "Traité": "green", "Rejeté": "gray"}
BADGE = {"Nouveau": "red", "En vérification": "orange", "Confirmé": "violet", "Traité": "green", "Rejeté": "gray"}
LIMITES = ("Les indices sont proposés par un modèle qui en manque beaucoup et donne de fausses alertes. Un signalement n'est pas une preuve : "
           "il doit être vérifié sur place avant toute action.")
AUCUNE = "Non attribué"
LISTE_MAX = 60


def _indice(x):
    return max((s for _, s in x["indices"]), default=0)


def _quand(d):
    return d.strftime("%d/%m/%Y %H:%M")


def _autre_dossier():
    """Oublie le dernier repère touché : on peut le toucher de nouveau."""
    S.tour_carte = S.get("tour_carte", 0) + 1


def _metres(x, y):
    dy, dx = (x["lat"] - y["lat"]) * 111_320, (x["lon"] - y["lon"]) * 111_320 * math.cos(math.radians(x["lat"]))
    return math.hypot(dx, dy)


def _cas_fictifs():
    """Six cas : trois pour l'orpaillage, puis forêt, inondation et mer."""
    b = services.equipes("Puits ou trous")
    for i, (la, lo, n, t, score, image, touches) in enumerate((
            (12.62, -12.05, "Puits ou trous", "Plusieurs trous récents.", .62, "orpaillage", ["Jardins ou champs"]),
            (12.71, -11.62, "Eau trouble ou poissons morts", "Eau trouble en aval.", .41, "orpaillage", ["Eau de boisson", "Pêche"]),
            (13.35, -12.72, "Dragues ou machines", "Bruit de moteur la nuit.", .55, "orpaillage", []),
            (12.98, -14.62, "Arbres coupés", "Plusieurs grands arbres abattus.", 0, "bois", []),
            (14.78, -17.31, "Inondation", "Rue sous l'eau après la pluie.", 0, "inondation", ["Personnes en danger"]),
            (16.03, -16.47, "Avancée de la mer", "La mer touche les premières maisons.", 0, "mer", ["Pêche"]))):
        c = base.ajouter(la, lo, "Lieu fictif", n, "CAS FICTIF. " + t, [["Site (vu du ciel)", score]] if score else [], (EXEMPLES / f"vignette_{image}.jpg").read_bytes(), None, True, touches)
        if b and i < 1:
            _confier(c, b[0], "demo")


def _bouton_fictifs(tous):
    if not base.permanente() and not any(x["fictif"] for x in tous) and st.button("Charger six cas fictifs", icon=":material/science:", help="Orpaillage, forêt, inondation et mer, pour la démonstration."):
        _cas_fictifs()
        st.rerun()


def _combien(n):
    return f"{n} signalements attendent d'être confiés" if n > 1 else "1 signalement attend d'être confié"


def _confier(code, equipe, auteur):
    with base.moteur().begin() as c:
        c.execute(base.SIG.update().where(base.SIG.c.code == code).values(brigade=equipe))
        base._noter(c, code, c.scalar(base.sa.select(base.SIG.c.statut).where(base.SIG.c.code == code)), f"Dossier confié : {equipe}" if equipe else "Dossier retiré à son équipe", auteur)


def _a_confier(libres, moi):
    """Envoi rapide d'un nouveau signalement à une équipe."""
    with st.container(key="bloc_confier"), st.expander(f"**{_combien(len(libres)).capitalize()} à une équipe**", icon=":material/assignment_ind:"):
        st.caption("Chaque service voit déjà ses propres sujets et peut les prendre en charge.")
        a, b, c = st.columns([3, 2, 1], vertical_alignment="bottom")
        x = a.selectbox("Signalement", libres, format_func=lambda x: f"{x['nature']}, {region(x['lat'], x['lon']) or 'hors du Sénégal ?'}, {_quand(x['recu'])} ({x['code']})", key="conf_site")
        r, br = services.simple(region(x["lat"], x["lon"])), services.equipes(x["nature"])
        n = b.selectbox("Équipe", br, index=next((i for i, e in enumerate(br) if services.simple(e) == r), 0) if br else None, key="conf_brigade" + x["code"], disabled=not br,
                        placeholder="Aucune équipe", help="Seules les équipes qui suivent ce sujet sont proposées, avec d'abord celle de la même région.")
        if not br:
            st.caption(f"Aucun compte pour ce sujet. L'administrateur doit créer un agent : {services.services_pour(x['nature']) or 'un service'}.")
        if c.button("Confier", type="primary", width="stretch", disabled=not br):
            _confier(x["code"], n, moi["id"])
            S.pop("conf_site", None)
            st.toast(f"{x['code']} confié : {n}.")
            st.rerun()


def afficher(moi):
    pilote = moi["role"] in ("ministere", "admin")
    recus = base.liste()
    libres = [x for x in recus if services.voit(moi, x) and not x["brigade"] and x["statut"] in base.STATUTS[:3]]
    tous = [x for x in recus if services.voit(moi, x)]
    for x in tous:
        x["region"] = region(x["lat"], x["lon"]) or "Hors du Sénégal ?"
        x["pres"] = [y["code"] for y in tous if y["code"] != x["code"] and _metres(x, y) <= 1000]
        x["priorite"], x["raisons"] = priorite(x)
        x["attente"] = (base._maintenant() - x["recu"]).days if x["statut"] in ("Nouveau", "En vérification") else 0
    alertes.analyser(tous, services.ORPAILLAGE)
    tous.sort(key=lambda x: (["Haute", "Moyenne", "Normale"].index(x["priorite"]), -x["attente"]))
    if not tous:
        if pilote:
            st.info("Aucun signalement pour l'instant.")
        else:
            st.info(f"**Aucun dossier pour l'instant.** Les signalements de vos sujets apparaissent ici directement : {', '.join(services.SERVICES[moi['role']][1][:4]).lower()}.")
        if pilote:
            _bouton_fictifs(tous)
        return
    if pilote:
        _bouton_fictifs(tous)
    if pilote and libres:
        _a_confier(libres, moi)
    elif n := len(libres):
        st.info(f"**{n} dossier{'s' if n > 1 else ''} sans équipe.** Ouvrez le dossier, puis cliquez sur « Prendre en charge ».", icon=":material/notification_important:")
    ouverts = [x for x in tous if x["statut"] in ("Nouveau", "En vérification")]
    for c, (nom, k, aide) in zip(st.container(key="chiffres").columns(4), (
            ("À traiter", len(ouverts), "Statut « Nouveau » ou « En vérification »."), ("Priorité haute", sum(x["priorite"] == "Haute" for x in ouverts), "Parmi les dossiers à traiter."),
            ("Sans équipe", len(libres), "Personne ne les a encore pris en charge."), ("Douteux", sum(x["avis"] == "Douteux" for x in ouverts), "Alertes peut-être fausses, à contrôler."))):
        c.html(f'<div class="chiffre{"" if k else " vide"}" title="{aide}"><b>{k}</b><span>{nom}</span></div>')
    a, b = st.columns([4, 1], vertical_alignment="bottom")
    choix = a.pills("Statut", base.STATUTS, selection_mode="multi", default=base.STATUTS[:3], format_func=lambda s: f"{s} : {sum(x['statut'] == s for x in tous)}")
    with b.popover("Filtres", icon=":material/tune:", width="stretch"):
        regs = st.multiselect("Région", sorted({x["region"] for x in tous}), placeholder="Toutes")
        noms = st.multiselect("Équipe", [AUCUNE] + sorted({x["brigade"] for x in tous if x["brigade"]}), placeholder="Toutes")
        avis = st.multiselect("Contrôle", list(alertes.SITUATION), placeholder="Tous", format_func=lambda a: f"{alertes.SITUATION[a][0]} {a}", help="Aide à repérer les fausses alertes. L'agent décide toujours.")
        mini = st.slider("Score minimum du modèle", 0, 100, 0, 5, help="Score du meilleur indice trouvé sur la photo. À 0, les photos sans aucun indice restent visibles.")
    vus = [x for x in tous if (not avis or x["avis"] in avis) and x["statut"] in choix and _indice(x) * 100 >= mini and (not regs or x["region"] in regs) and (not noms or (x["brigade"] or AUCUNE) in noms)]
    if vieux := [x["code"] for x in tous if x["attente"] >= 7]:
        st.warning(f"Sans décision depuis 7 jours ou plus : {', '.join(vieux[:8])}.", icon=":material/schedule:")
    if not vus:
        st.info("Aucun site avec ces filtres.")
        return

    codes = [x["code"] for x in vus]
    if S.get("dossier") not in codes:
        S.dossier = codes[0]
    gauche, droite = st.container(key="espace_dossiers").columns([3, 7], gap="medium")
    with gauche:
        st.markdown(f"**{len(vus)} dossier{'s' if len(vus) > 1 else ''}**, le plus urgent en premier")
        with st.container(height=min(420, 60 + 52 * len(vus)) if len(vus) > 4 else "content", border=False, key="liste_dossiers"):
            for x in vus[:LISTE_MAX]:
                st.button(f"{alertes.SITUATION[x['avis']][0]} **{x['nature']}** · {x['region'].replace(' ?', '')} · {x['statut']}", key="ouvrir" + x["code"], width="stretch",
                          type="primary" if x["code"] == S.dossier else "secondary", on_click=_ouvrir, args=(x["code"],), help=f"{x['code']}, priorité {x['priorite'].lower()}, reçu le {_quand(x['recu'])}")
            if len(vus) > LISTE_MAX:
                st.caption(f"Les {LISTE_MAX} plus urgents sont affichés. Utilisez les filtres pour voir les autres.")
        with st.container(key="carte_dossiers"):
            carte = folium.Map()
            for x in vus:
                folium.Marker((x["lat"], x["lon"]), tooltip=x["code"], icon=folium.Icon(color=COULEUR[x["statut"]], icon="info-sign")).add_to(carte)
            la, lo = [x["lat"] for x in vus], [x["lon"] for x in vus]
            carte.fit_bounds([[min(la) - .05, min(lo) - .05], [max(la) + .05, max(lo) + .05]])
            clic = (st_folium(carte, height=290, use_container_width=True, returned_objects=["last_object_clicked_tooltip"], key=f"carte_sites{S.get('tour_carte', 0)}") or {}
                    ).get("last_object_clicked_tooltip")
            if clic != S.get("clic_site"):
                S.clic_site = clic
                if clic in codes and clic != S.dossier:
                    _ouvrir(clic)
                    st.rerun()
            st.caption("Touchez un repère pour ouvrir le dossier. Rouge, nouveau ; orange, en vérification ; rouge foncé, confirmé ; vert, traité.")
    with droite:
        _dossier(next(x for x in vus if x["code"] == S.dossier), moi, pilote, tous)

    st.divider()
    with st.expander("Tableau complet", icon=":material/table:"):
        lignes = [{"Code": x["code"], "Reçu (heure de Dakar)": _quand(x["recu"]), "Priorité proposée": x["priorite"], "Contrôle": x["avis"], "Points suspects": " ".join(x["contre"]), "Statut": x["statut"], "Région": x["region"], "Équipe": x["brigade"] or AUCUNE,
                   "Nature": x["nature"], "Touché": ", ".join(x["touches"]), "Service proposé": service(x["nature"]),
                   "Score du modèle (sur 100)": round(_indice(x) * 100), "Latitude": x["lat"], "Longitude": x["lon"], "Fictif": "oui" if x["fictif"] else ""} for x in vus]
        st.dataframe(lignes, hide_index=True)
        st.download_button("Télécharger la liste (CSV)", fichier_csv(lignes), "sites.csv", "text/csv", on_click="ignore")
    decides = [x for x in tous if x["statut"] in ("Confirmé", "Traité", "Rejeté")]
    if pilote and decides:
        with st.expander("Bilan des alertes vérifiées", icon=":material/fact_check:"):
            st.dataframe([{"Contrôle de l'application": f"{alertes.SITUATION[a][0]} {a}", "Vraies alertes": sum(x["avis"] == a and x["statut"] != "Rejeté" for x in decides),
                           "Fausses alertes": sum(x["avis"] == a and x["statut"] == "Rejeté" for x in decides)} for a in alertes.SITUATION], hide_index=True)
            st.caption("Ce tableau montre si le contrôle aide vraiment : les fausses alertes devraient être surtout en rouge.")


@st.cache_data(show_spinner=False, max_entries=8, ttl=3600)
def _film(code):
    return video.lire(code)


@st.cache_data(show_spinner=False, max_entries=8)
def _indices_video(code, _film):
    """[(seconde, meilleur score, noms, image encadrée ou None)], une ligne par seconde de vidéo."""
    vues, r = video.images_par_seconde(_film), []
    barre = st.progress(0.0, "Le modèle regarde la vidéo…")
    for k, (t, image) in enumerate(vues, 1):
        d = detecter(image, .25)
        r.append((t, max((s for _, s, _ in d), default=0), sorted({n for n, _, _ in d}), jpeg(dessiner(image, d)) if d else None))
        barre.progress(k / len(vues), f"Le modèle regarde la vidéo… {k} image{'s' if k > 1 else ''} sur {len(vues)}")
    barre.empty()
    return r


@st.fragment
def _analyse_video(code, film):
    """Recherche des indices sur toute la vidéo, à la demande de l'agent."""
    if st.button("Chercher les indices dans la vidéo", icon=":material/frame_inspect:", width="stretch", key="yolo" + code):
        S["yolo_ouvert"] = code
    if S.get("yolo_ouvert") != code:
        return
    r = _indices_video(code, film)
    trouves = [l for l in r if l[1]]
    if not trouves:
        st.info(f"Aucun indice sur les {len(r)} images regardées. Le modèle en manque souvent : regardez aussi la vidéo.")
        return
    st.markdown(f"**Indices sur {len(trouves)} image{'s' if len(trouves) > 1 else ''} sur {len(r)}** (une par seconde).")
    st.bar_chart([{"Seconde": t, "Score": round(s * 100)} for t, s, _, _ in r], x="Seconde", y="Score", height=150, color="#B4451F")
    tri = sorted(trouves, key=lambda l: -l[1])
    n = st.selectbox("Moment à regarder", range(len(tri)), format_func=lambda i: f"{tri[i][0]} s : {', '.join(tri[i][2])}, score {tri[i][1] * 100:.0f} / 100", key="yolo_t" + code)
    st.image(tri[n][3], width="stretch")


def _ouvrir(code):
    S.dossier = code
    _autre_dossier()


def _encore_actif(moi):
    """Un bloc rechargé seul ne repasse pas par la porte d'entrée : on revérifie le compte avant d'écrire."""
    a = base.agent(moi["id"])
    if not a or a["jeton"] != moi["jeton"]:
        st.rerun()


@st.fragment
def _controle(x, moi, clos):
    """Vraie ou fausse alerte : points suspects, points rassurants, puis décision de l'agent."""
    code, (rond, phrase) = x["code"], alertes.SITUATION[x["avis"]]
    with st.container(border=True, key="bloc_controle"):
        st.markdown(f"**{rond} Contrôle de l'alerte : {x['avis'].lower()}.** {phrase}")
        a, b = st.columns(2, gap="large") if x["contre"] and x["pour"] else (st, st)
        if x["contre"]:
            a.markdown("**À contrôler**\n" + "\n".join(f"- {t}" for t in x["contre"]))
        if x["pour"]:
            b.markdown("**Plutôt rassurant**\n" + "\n".join(f"- {t}" for t in x["pour"]))
        satellite.montrer(x["lat"], x["lon"], code)
        if clos or x["statut"] not in ("Nouveau", "En vérification"):
            return
        motif = st.pills("Si c'est une fausse alerte, pourquoi ?", alertes.MOTIFS, key="motif" + code)
        a, b = st.columns(2)
        if a.button("Fausse alerte", icon=":material/block:", width="stretch", key="faux" + code, disabled=not motif, help=None if motif else "Choisissez d'abord une raison."):
            _encore_actif(moi)
            base.changer(code, "Rejeté", f"Fausse alerte : {motif.lower()}", moi["id"])
            st.toast(f"{code} classé en fausse alerte.")
            st.rerun()
        if b.button("Alerte confirmée", icon=":material/check:", type="primary", width="stretch", key="vrai" + code):
            _encore_actif(moi)
            base.changer(code, "Confirmé", "Alerte vérifiée par un agent", moi["id"])
            st.toast(f"{code} confirmé.")
            st.rerun()


def _prendre(code, brigade, auteur):
    """Attribue un dossier encore libre. False si une autre équipe l'a pris entre-temps."""
    with base.moteur().begin() as c:
        ok = c.execute(base.SIG.update().where(base.SIG.c.code == code, base.SIG.c.brigade.is_(None)).values(brigade=brigade)).rowcount
        if ok:
            statut = c.scalar(base.sa.select(base.SIG.c.statut).where(base.SIG.c.code == code))
            base._noter(c, code, statut, f"Dossier pris en charge : {brigade}", auteur)
    return bool(ok)


def _changer_statut(x, moi, pilote):
    permis = base.STATUTS if pilote else [s for s in base.STATUTS if s != "Traité"]
    with st.form("suivi" + x["code"]):
        statut = st.selectbox("Statut", permis, index=permis.index(x["statut"]), help=None if pilote else "Seul le ministère peut clore un dossier (« Traité »).")
        note = st.text_input("Motif ou précision", max_chars=500, placeholder="Exemple : site autorisé, déjà traité, photo illisible")
        if st.form_submit_button("Enregistrer le statut", type="primary"):
            base.changer(x["code"], statut, note, moi["id"])
            st.toast(f"{x['code']} : « {statut} ».")
            st.rerun()


def _dossier(x, moi, pilote, tous):
    code, ph, inter, rap, j = x["code"], base.photos(x["code"]), base.interventions(x["code"]), base.rapports(x["code"]), base.journal(x["code"])
    if ph is None:
        st.warning("Ce dossier vient d'être supprimé.")
        return
    vus = S.setdefault("traces_vues", {})  # une trace par ouverture, pas à chaque clic dans la page
    if vus.get("dernier") != (moi["id"], code) or time.time() - vus["t"] > 1800:
        base.consulter(code, moi["id"])
        vus.update(dernier=(moi["id"], code), t=time.time())
    ailleurs = not pilote and x["brigade"] != moi["brigade"]  # visible, mais pas encore ou pas à cette équipe
    clos = ailleurs or (x["statut"] == "Traité" and not pilote)
    st.subheader(f"{x['nature']}, {x['region'].replace(' ?', '').lower() if x['region'].startswith('Hors') else x['region']}", anchor=False)
    with st.container(horizontal=True, vertical_alignment="center"):
        st.badge(x["statut"], color=BADGE[x["statut"]])
        st.badge("Priorité " + x["priorite"].lower(), color={"Haute": "red", "Moyenne": "orange"}.get(x["priorite"], "gray"))
        st.caption(f"{code} · {x['brigade'] or AUCUNE}", width="content")
    if ailleurs and x["brigade"]:
        st.info(f"Dossier suivi par une autre équipe : {x['brigade']}. Vous pouvez le lire, pas le modifier.", icon=":material/visibility:")
    elif ailleurs and x["statut"] in base.STATUTS[:3]:
        a, b = st.columns([3, 1], vertical_alignment="center")
        a.write("**Ce dossier n'a pas encore d'équipe.** En le prenant en charge, votre équipe devient responsable du dossier. Le ministère le verra.")
        if b.button("Prendre en charge", type="primary", width="stretch", key="prendre" + code):
            if _prendre(code, moi["brigade"], moi["id"]):
                st.toast(f"{code} : pris en charge, {moi['brigade']}.")
            else:
                st.toast("Une autre équipe vient de prendre ce dossier.")
            st.rerun()
    _controle(x, moi, clos)
    surf = [i for i in reversed(inter) if i["surface"] is not None]
    t = st.tabs(["Infos", "Évolution", "Interventions", "Rapports"])
    with t[0]:
        a, b = st.columns([3, 2], gap="large")
        with a:
            st.image(ph.photo_annotee or ph.photo, width="stretch")
            if film := _film(code):
                st.video(film, format="video/mp4", muted=True)
                st.caption("Vidéo envoyée par la personne, sans le son.")
                if x["nature"] in services.ORPAILLAGE:
                    _analyse_video(code, film)
        with b:
            st.markdown(f"**{x['nature']}**, reçu le {x['recu']:%d/%m/%Y à %H:%M}")
            st.write(f"Priorité proposée : **{x['priorite']}**" + (f" ({', '.join(x['raisons'])})" if x["raisons"] else "") + ".")
            st.write(f"Service proposé : {service(x['nature'])}")
            st.write(f"Région : {x['region'].replace(' ?', '')}. Position : {x['lat']:.5f}, {x['lon']:.5f}")
            if x["region"] in ("Kédougou", "Tambacounda") and x["nature"] not in ("Arbres coupés", "Feu de brousse", "Inondation"):
                st.caption("Activité minière suspendue jusqu'au 30 juin 2027 à moins de 500 m de la rive gauche de la Falémé. Vérifiez la distance sur une carte officielle, "
                           "et si le site a un permis.")
            if x["lieu"]:
                st.caption(x["lieu"])
            st.link_button("Itinéraire vers le site", f"https://www.google.com/maps/dir/?api=1&destination={x['lat']},{x['lon']}", icon=":material/directions:")
            if st.button("Préparer un vol de drone ici", icon=":material/flight_takeoff:", key="vol" + code):
                but = "Forêt" if x["nature"] in services.FORET else "Inondation" if x["nature"] == "Inondation" else "Côte et avancée de la mer" if x["nature"] == "Avancée de la mer" else "Orpaillage"
                S.pv_dossier = (x["lat"], x["lon"], f"Dossier {code}", but)
                st.switch_page(S.pages["plan_vol"])
            st.text(x["description"] or "Aucune précision donnée.")
            st.write("Indices du modèle : " + (", ".join(f"{n} ({s * 100:.0f} / 100)" for n, s in x["indices"][:6]) or "aucun") + ".")
            st.write(f"Équipe : {x['brigade'] or AUCUNE}")
            if x["pres"]:
                st.info(f"À moins de 1 km : {', '.join(x['pres'][:5])}. Il peut s'agir du même site.")
            if pilote:
                br = services.equipes(x["nature"])
                if br or x["brigade"]:
                    opts = [AUCUNE] + sorted(set(br) | ({x["brigade"]} if x["brigade"] else set()))
                    with st.form("confier" + code):
                        n = st.selectbox("Confier à", opts, index=opts.index(x["brigade"] or AUCUNE))
                        if st.form_submit_button("Confier le dossier"):
                            if (n if n != AUCUNE else None) != x["brigade"]:
                                _confier(code, None if n == AUCUNE else n, moi["id"])
                            st.rerun()
                else:
                    st.caption("Aucune équipe ne suit ce sujet : l'administrateur doit d'abord créer un compte.")
            if ailleurs:
                pass
            elif clos:
                st.success("Dossier clos par le ministère : il n'est plus modifiable.")
            else:
                _changer_statut(x, moi, pilote)
            if pilote:
                with st.form("reponse" + code):
                    rep = st.text_area("Réponse à la personne qui a signalé", x["reponse"] or "", max_chars=500, help="Elle la lira avec son code de suivi. "
                                       "N'écrivez ni nom, ni date d'intervention prévue.")
                    if st.form_submit_button("Publier la réponse"):
                        base.repondre(code, rep.strip(), moi["id"])
                        st.rerun()
    with t[1]:
        if surf:
            st.markdown("**Surface estimée par les agents (hectares)**")
            if len(surf) > 1:
                st.bar_chart([{"Visite": f"{n}. {i['quand']:%d/%m/%Y}", "Hectares": i["surface"]} for n, i in enumerate(surf, 1)], x="Visite", y="Hectares", height=260, sort=False, color="#0E6B62")
            st.write("Dernière estimation : **" + f"{surf[-1]['surface']:g}".replace(".", ",") + f" ha**, le {surf[-1]['quand']:%d/%m/%Y}.")
        else:
            st.info("Aucune surface notée. Les agents peuvent en ajouter une à chaque intervention.")
        st.markdown("**Historique du dossier**")
        st.dataframe([{"Date (heure de Dakar)": _quand(l["quand"]), "Statut": l["statut"], "Note": l["note"], "Par": l["auteur"] or ""} for l in reversed(j)], hide_index=True)
    with t[2]:
        if not clos:
            with st.expander("Ajouter une intervention", icon=":material/add_a_photo:", expanded=not inter and not pilote):
                with st.form("inter" + code, clear_on_submit=True):
                    texte = st.text_area("Ce qui a été vu ou fait", max_chars=2000)
                    surface = st.number_input("Surface estimée du site, en hectares (facultatif)", 0.0, 100000.0, None, 0.1)
                    fs = st.file_uploader("Photos (trois au plus)", ["jpg", "jpeg", "png"], accept_multiple_files=True, help="Évitez les visages. Les données cachées des photos sont effacées.")
                    if st.form_submit_button("Ajouter", type="primary"):
                        if not texte.strip():
                            st.error("Écrivez au moins une phrase.")
                        elif len(fs) > 3:
                            st.error("Trois photos au plus par intervention.")
                        else:
                            base.intervenir(code, texte.strip(), surface, [jpeg(lire_image(f)) for f in fs], moi["id"])
                            st.rerun()
        if inter:
            st.markdown(f"**{len(inter)} intervention{'s' if len(inter) > 1 else ''}**")
        else:
            st.caption("Aucune intervention pour l'instant.")
        for i in inter:
            with st.container(border=True, key=f"bloc_{i['id']}"):
                st.markdown(f"**{_quand(i['quand'])}**, par {i['auteur']}" + (f", {i['surface']:g} ha".replace(".", ",") if i["surface"] is not None else ""))
                st.text(i["texte"])
                if i["photos"]:
                    for c, p in zip(st.columns(3), i["photos"]):
                        c.image(p, width="stretch")
    with t[3]:
        a, b = st.columns(2, gap="large")
        for col, genre, nom, droit in ((a, "brigade", "Rapport de l'équipe", not pilote and not clos), (b, "ministère", "Rapport du ministère", pilote)):
            r = rap.get(genre)
            with col:
                st.markdown(f"**{nom}**")
                if r:
                    st.caption(f"Par {r['auteur']}, le {_quand(r['quand'])}")
                if droit:
                    with st.form(f"rap{genre}{code}"):
                        txt = st.text_area(nom, r["texte"] if r else "", max_chars=5000, height=180, label_visibility="collapsed")
                        if st.form_submit_button("Enregistrer le rapport") and txt.strip():
                            base.ecrire_rapport(code, genre, txt.strip(), moi["id"])
                            st.rerun()
                else:
                    st.text(r["texte"] if r else "Pas encore de rapport.")
        ims = [(Image.open(io.BytesIO(ph.photo_annotee or ph.photo)), "Photo du signalement")]
        ims += [(Image.open(io.BytesIO(p)), f"Terrain, {i['quand']:%d/%m/%Y}") for i in inter for p in i["photos"]][:2]
        rapport(f"dossier_{code}.pdf", f"Dossier du site {code}" + (" (fictif)" if x["fictif"] else ""), ims,
                [("Reçu le (heure de Dakar)", _quand(x["recu"])), ("Latitude, longitude", f"{x['lat']:.5f}, {x['lon']:.5f}"), ("Nature", x["nature"]), ("Touché", ", ".join(x["touches"]) or "non précisé"),
                 ("Priorité proposée", x["priorite"]), ("Service proposé", service(x["nature"])), ("Région", x["region"]), ("Statut", x["statut"]),
                 ("Équipe", x["brigade"] or AUCUNE), ("Meilleur score du modèle", f"{_indice(x) * 100:.0f} / 100" if x["indices"] else "aucun"),
                 ("Dernière surface estimée", f"{surf[-1]['surface']:g} ha".replace(".", ",") if surf else "non mesurée"), ("Interventions", len(inter))],
                LIMITES, "pdf" + code,
                [(n, rap[g]["texte"]) for g, n in (("brigade", "Rapport de l'équipe"), ("ministère", "Rapport du ministère")) if g in rap]
                + [(f"Intervention du {_quand(i['quand'])}, par {i['auteur']}", i["texte"]) for i in inter])
        if moi["role"] == "admin":
            with st.popover("Supprimer ce dossier", icon=":material/delete:", width="stretch"):
                st.write("Les photos, la position, les rapports et l'historique seront effacés définitivement. Il restera seulement le code du dossier, les comptes qui l'ont ouvert ou modifié et les dates.")
                if st.button("Effacer définitivement", key="sup" + code):
                    base.supprimer(code, moi["id"])
                    alertes.oublier(code)
                    video.oublier(code)
                    st.rerun()
