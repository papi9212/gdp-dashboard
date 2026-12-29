import importlib

import alertes
import dossiers
import acces
import satellite
import services
from commun import titre

importlib.reload(alertes)
importlib.reload(satellite)
importlib.reload(dossiers)  # l'hébergeur garde l'ancien fichier en mémoire après une mise à jour
moi = acces.exiger(*services.TERRAIN, "ministere", "admin")
if moi["role"] in services.SERVICES:
    nom, _, _, _, phrase = services.SERVICES[moi["role"]]
    titre(f"Brigade de {moi['brigade']}" if moi["role"] == "brigade" else nom, f"{phrase} Ouvrez un dossier, ajoutez vos photos et vos mesures, puis écrivez votre rapport.")
else:
    titre("Tous les sites signalés", "Vérifiez les sites, confiez-les aux services et rédigez vos rapports.")
acces.note_base()
with acces.base_ouverte():
    dossiers.afficher(moi)
