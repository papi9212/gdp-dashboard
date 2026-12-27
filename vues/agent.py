import io
import time

import folium
import streamlit as st
from PIL import Image
from streamlit_folium import st_folium

import base
from commun import EXEMPLES, rapport, titre
from outils import fichier_csv

S = st.session_state
COULEUR = {"Nouveau": "red", "En vérification": "orange", "Confirmé": "darkred", "Traité": "green", "Rejeté": "gray"}
LIMITES = ("Les indices sont proposés par un modèle qui en manque beaucoup et donne de fausses alertes. Un signalement n'est pas une preuve : "
           "il doit être vérifié sur place avant toute action.")

titre("Espace agent", "Consultez les signalements, vérifiez-les et suivez leur traitement.")
if not base.secret("MOT_DE_PASSE_AGENT"):
    st.warning("L'espace agent est fermé : aucun mot de passe n'est encore configuré dans les secrets de l'application.", icon=":material/lock:")
    st.stop()
if S.get("agent") and time.time() - S.agent > 1800:
    del S["agent"]
    st.info("Session fermée après 30 minutes sans activité.")
if not S.get("agent"):
    with st.form("connexion"):
        mdp = st.text_input("Mot de passe", type="password")
        if st.form_submit_button("Ouvrir", type="primary"):
            r = base.verifier_mot_de_passe(mdp)
            if r == "ok":
                S.agent = time.time()
                st.rerun()
            st.error("Trop d'erreurs. Réessayez dans cinq minutes." if r == "bloque" else "Mot de passe incorrect.")
    st.stop()
S.agent = time.time()

a, b = st.columns([4, 1], vertical_alignment="center")
if base.permanente():
    a.caption("Base permanente connectée." + ("" if base.destinataire() else " Aucun organisme destinataire n'est déclaré : la page publique reste en démonstration."))
else:
    a.caption("Base de démonstration : les signalements disparaissent au redémarrage de l'application.")
if b.button("Fermer la session", width="stretch"):
    del S["agent"]
    st.rerun()

try:
    tous = base.liste()
except Exception:
    st.error("La base de données ne répond pas. Réessayez dans quelques minutes.")
    st.stop()
if not tous:
    st.info("Aucun signalement pour l'instant.")
    if not base.permanente() and st.button("Charger trois cas fictifs"):
        photo = (EXEMPLES / "vignette_orpaillage.jpg").read_bytes()
        for la, lo, n, t in ((12.62, -12.05, "Puits ou trous", "Plusieurs trous récents."), (12.71, -11.62, "Pollution de l'eau", "Eau trouble en aval."),
                             (13.05, -12.02, "Machines ou matériel", "Bruit de moteur la nuit.")):
            base.ajouter(la, lo, "Lieu fictif", n, "CAS FICTIF. " + t, [["Site (vu du ciel)", 0.62]], photo, None, True)
        st.rerun()
    st.stop()

for c, s in zip(st.columns(len(base.STATUTS)), base.STATUTS):
    c.metric(s, sum(x["statut"] == s for x in tous), border=True)
choix = st.pills("Afficher", base.STATUTS, selection_mode="multi", default=base.STATUTS[:3])
vus = [x for x in tous if x["statut"] in choix]
if not vus:
    st.info("Aucun signalement avec ces statuts.")
    st.stop()

st.dataframe([{"Code": x["code"], "Reçu (UTC)": x["recu"].strftime("%d/%m/%Y %H:%M"), "Statut": x["statut"], "Nature": x["nature"],
               "Indices du modèle": len(x["indices"]), "Latitude": x["lat"], "Longitude": x["lon"], "Fictif": "oui" if x["fictif"] else ""}
              for x in vus], hide_index=True)
carte = folium.Map()
for x in vus:
    folium.Marker((x["lat"], x["lon"]), tooltip=f"{x['code']} : {x['statut']}", icon=folium.Icon(color=COULEUR[x["statut"]])).add_to(carte)
la, lo = [x["lat"] for x in vus], [x["lon"] for x in vus]
carte.fit_bounds([[min(la) - .05, min(lo) - .05], [max(la) + .05, max(lo) + .05]])
st_folium(carte, height=360, use_container_width=True, returned_objects=[], key="agent_carte")
st.download_button("Télécharger la liste (CSV)", fichier_csv([{"Code": x["code"], "Reçu (UTC)": x["recu"], "Statut": x["statut"], "Nature": x["nature"],
                   "Latitude": x["lat"], "Longitude": x["lon"], "Lieu": x["lieu"], "Indices": len(x["indices"]),
                   "Précisions": ("'" if (x["description"] or "")[:1] in "=+-@" else "") + (x["description"] or "")} for x in vus]),
                   "signalements.csv", "text/csv", on_click="ignore")

st.subheader("Ouvrir un dossier", anchor=False)
code = st.selectbox("Signalement", [x["code"] for x in vus],
                    format_func=lambda c: next(f"{c}, {x['nature']}, {x['statut']}" for x in vus if x["code"] == c))
x = next(x for x in vus if x["code"] == code)
ph = base.photos(code)
a, b = st.columns([3, 2], gap="large")
with a:
    vue = st.segmented_control("Vue", ["Photo", "Indices encadrés"], default="Photo", key="v" + code, label_visibility="collapsed") if ph.photo_annotee else "Photo"
    st.image(ph.photo_annotee if vue == "Indices encadrés" else ph.photo, width="stretch")
with b:
    st.markdown(f"**{x['nature']}**, reçu le {x['recu']:%d/%m/%Y à %H:%M} (UTC)")
    st.write(f"Position : {x['lat']:.5f}, {x['lon']:.5f}")
    if x["lieu"]:
        st.caption(x["lieu"])
    st.link_button("Itinéraire vers le site", f"https://www.google.com/maps/dir/?api=1&destination={x['lat']},{x['lon']}", icon=":material/directions:")
    st.text(x["description"] or "Aucune précision donnée.")
    st.write("Indices du modèle : " + (", ".join(f"{n} ({s * 100:.0f} %)" for n, s in x["indices"][:6]) or "aucun, ce qui ne prouve rien") + ".")
    with st.form("suivi" + code):
        statut = st.selectbox("Statut", base.STATUTS, index=base.STATUTS.index(x["statut"]))
        note = st.text_area("Action menée ou décision", max_chars=1000)
        if st.form_submit_button("Enregistrer", type="primary"):
            base.changer(code, statut, note)
            if statut not in choix:
                st.toast(f"{code} est maintenant « {statut} ».")
            st.rerun()
j = base.journal(code)
st.markdown("**Historique**")
st.dataframe([{"Date (UTC)": l["quand"].strftime("%d/%m/%Y %H:%M"), "Statut": l["statut"], "Note": l["note"]} for l in j], hide_index=True)
a, b = st.columns(2)
with a:
    rapport(f"dossier_{code}.pdf", f"Dossier de signalement {code}" + (" (fictif)" if x["fictif"] else ""),
            [(Image.open(io.BytesIO(ph.photo_annotee or ph.photo)), "Photo reçue")],
            [("Reçu le (UTC)", f"{x['recu']:%d/%m/%Y %H:%M}"), ("Latitude, longitude", f"{x['lat']:.5f}, {x['lon']:.5f}"), ("Nature", x["nature"]),
             ("Statut", x["statut"]), ("Indices trouvés par le modèle", len(x["indices"]))]
            + [(f"{l['quand']:%d/%m/%Y} : {l['note'] or 'sans note'}", l["statut"]) for l in j[-8:]], LIMITES, "agent_pdf")
with b.popover("Supprimer ce dossier", icon=":material/delete:", width="stretch"):
    st.write("La photo, la position et l'historique seront effacés définitivement.")
    if st.button("Effacer définitivement", key="sup" + code):
        base.supprimer(code)
        st.rerun()
st.caption(LIMITES)
