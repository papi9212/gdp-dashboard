import streamlit as st

import donnees as base
from commun import titre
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
    st.dataframe([{"Ce qui a été vu": n} | {s: sum(k for m, t, _, k in lignes if m == n and t == s) for s in base.STATUTS} for n in sorted({l[0] for l in lignes})], hide_index=True)
    f = sum(l[3] for l in lignes if l[2])
    st.caption((f"Dont {f} cas fictif{'s' if f > 1 else ''} pour la démonstration. " if f else "") + "Aucune position ni date n'est publiée, pour protéger ceux qui signalent.")
    st.caption("Ces nombres comptent des signalements, pas des sites : plus de messages peut vouloir dire plus d'habitants informés, pas plus de dégâts. Un même site peut être signalé plusieurs fois.")
a, b = st.columns(2, gap="large")
with a:
    st.subheader("Vos données", anchor=False)
    st.markdown("- **Enregistré :** la photo nettoyée, la vidéo sans le son si vous en joignez une, la position du site, ce que vous avez choisi et écrit. Pour repérer les fausses alertes : si la photo a été prise dans l'application, son âge en jours et l'écart entre sa position et le point choisi.\n"
                "- **Jamais demandé :** votre nom, votre numéro, votre adresse.\n"
                "- **Qui peut voir :** le ministère voit tout. Chaque service voit seulement ses sujets : les agents de sécurité l'orpaillage, les Eaux et Forêts la forêt, le cadastre et le service inondation les inondations et la mer.\n"
                "- **Effacement :** l'administrateur peut effacer un dossier. " + ("" if base.permanente() else "Dans cette démonstration, tout disparaît quand l'application redémarre.") + "\n"
                "- **Limite :** l'application est hébergée hors du Sénégal. L'anonymat total n'est jamais garanti.")
with b:
    st.subheader("Cadre légal au Sénégal", anchor=False)
    st.markdown("- **Données personnelles :** la loi 2008-12 encadre ces traitements. Avant une ouverture réelle, il faut les formalités auprès de la Commission de protection "
                "des données personnelles (CDP), et un service public responsable pour ce qui touche aux infractions.\n"
                "- **Lanceurs d'alerte :** la loi 2025-14 vise surtout les faits connus dans le cadre du travail. Ne comptez pas sur elle pour vous protéger sans avis juridique.\n"
                "- **Falémé :** l'activité minière est suspendue jusqu'au 30 juin 2027 à moins de 500 m de la rive gauche.")
st.info(f"**Pour une vraie alerte :** {SECOURS} Cette application ne prévient pas les secours.", icon=":material/call:")
