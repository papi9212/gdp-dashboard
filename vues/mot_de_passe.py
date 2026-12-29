import espaces
from commun import titre

moi = espaces.exiger("brigade", "ministere")
titre("Mon mot de passe", f"Compte : {moi['id']}")
with espaces.base_ouverte():
    espaces.choisir_mot_de_passe(moi, False)
