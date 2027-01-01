import streamlit as st

import donnees as base
from decor import titre
from territoire import SECOURS

titre("Bilan et vos droits", "Ce que deviennent les signalements, ce qui est enregistré, et qui appeler pour une vraie alerte.")
st.subheader("Que deviennent les signalements ?", anchor=False)
try:
    lignes = base.bilan()
except base.sa.exc.SQLAlchemyError:
    lignes = []
    st.error("La base de données ne répond pas.")
if not lignes:
    st.info("Aucun signalement pour l'instant.")
else:
    n = sum(l[3] for l in lignes)
    c = sum(l[3] for l in lignes if l[1] in ("Confirmé", "Traité"))
    r = sum(l[3] for l in lignes if l[1] == "Rejeté")
    for col, (v, t) in zip(st.container(key="bilan").columns(3), ((n, "reçu"), (c, "confirmé"), (r, "écarté après vérification"))):
        col.html(f'<div class="chiffre"><b>{v}</b><span>{t.replace("reçu", "reçus") if v > 1 and t == "reçu" else t.replace("confirmé", "confirmés") if v > 1 and t == "confirmé" else t}</span></div>')
    zone = st.expander("Voir le détail par problème", icon=":material/table:")
    zone.dataframe([{"Ce qui a été vu": n} | {s: sum(k for m, t, _, k in lignes if m == n and t == s) for s in base.STATUTS} for n in sorted({l[0] for l in lignes})], hide_index=True)
    f = sum(l[3] for l in lignes if l[2])
    zone.caption((f"Dont {f} cas fictif{'s' if f > 1 else ''} pour la démonstration. " if f else "") + "Aucune position ni date n'est publiée, pour protéger ceux qui signalent.")
    zone.caption("Ces nombres comptent des signalements, pas des sites : plus de messages peut vouloir dire plus d'habitants informés, pas plus de dégâts. Un même site peut être signalé plusieurs fois.")
st.info(f"**Pour une vraie alerte :** {SECOURS} Cette application ne prévient pas les secours.", icon=":material/call:")
st.subheader("Vos droits, en bref", anchor=False)
st.markdown("- Votre nom et votre numéro ne sont **jamais demandés**.\n- La photo est nettoyée et la vidéo est sans son.\n- Seuls le ministère, le service concerné et l'administrateur de l'application voient votre signalement, et chaque ouverture est notée.\n- L'anonymat total n'est **jamais garanti** : l'application est hébergée hors du Sénégal.")
with st.expander("Vos données, en détail", icon=":material/shield:"):
    st.markdown("- **Enregistré :** la photo nettoyée, la vidéo sans le son si vous en joignez une, la position du site, ce que vous avez choisi et écrit. Pour repérer les fausses alertes : si la photo a été prise dans l'application, son âge en jours et l'écart entre sa position et le point choisi.\n"
                "- **Jamais demandé :** votre nom, votre numéro, votre adresse.\n"
                "- **Qui peut voir :** le ministère et l'administrateur voient tout. Chaque service voit seulement ses sujets : les agents de sécurité l'orpaillage, les Eaux et Forêts la forêt, le cadastre et le service inondation les inondations et la mer.\n"
                "- **Effacement :** l'administrateur peut effacer un dossier. Il reste alors son code, les comptes qui l'ont ouvert ou modifié et les dates, sans photo ni position. " + ("" if base.permanente() else "Dans cette démonstration, tout disparaît quand l'application redémarre.") + "\n"
                "- **Limite :** votre opérateur et l'hébergeur peuvent garder des traces techniques de votre connexion.")
with st.expander("Cadre légal au Sénégal", icon=":material/gavel:"):
    st.markdown("- **Données personnelles :** la loi 2008-12 encadre ces traitements. Avant une ouverture réelle, il faut les formalités auprès de la Commission de protection "
                "des données personnelles (CDP), et un service public responsable pour ce qui touche aux infractions.\n"
                "- **Lanceurs d'alerte :** la loi 2025-14 vise surtout les faits connus dans le cadre du travail. Ne comptez pas sur elle pour vous protéger sans avis juridique.\n"
                "- **Falémé :** l'activité minière est suspendue jusqu'au 30 juin 2027 à moins de 500 m de la rive gauche.")
