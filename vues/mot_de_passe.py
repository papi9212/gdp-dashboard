import acces
import services
from commun import titre

moi = acces.exiger(*services.TERRAIN, "ministere")
titre("Mon mot de passe", f"Compte : {moi['id']}")
with acces.base_ouverte():
    acces.choisir_mot_de_passe(moi, False)
