import importlib

import alertes
import dossiers
import espaces
import satellite
from commun import titre

importlib.reload(alertes)
importlib.reload(satellite)
importlib.reload(dossiers)  # l'hébergeur garde l'ancien fichier en mémoire après une mise à jour
moi = espaces.exiger("brigade", "ministere", "admin")
if moi["role"] == "brigade":
    titre(f"Brigade de {moi['brigade']}", "Tous les sites d'orpaillage signalés, et les autres dossiers confiés à votre brigade. Ouvrez un dossier, ajoutez vos photos et vos mesures, puis écrivez votre rapport.")
else:
    titre("Tous les sites signalés", "Vérifiez les sites, confiez-les aux brigades et rédigez vos rapports.")
espaces.note_base()
with espaces.base_ouverte():
    dossiers.afficher(moi)
