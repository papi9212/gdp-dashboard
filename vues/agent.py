import dossiers
import espaces
from commun import titre

moi = espaces.exiger("brigade", "ministere", "admin")
if moi["role"] == "brigade":
    titre(f"Sites confiés à ma brigade : {moi['brigade']}", "Ouvrez un dossier, ajoutez vos photos et vos mesures, puis écrivez votre rapport.")
else:
    titre("Tous les sites signalés", "Vérifiez les sites, confiez-les aux brigades et rédigez vos rapports.")
espaces.note_base()
with espaces.base_ouverte():
    dossiers.afficher(moi)
