import espaces
import gestion_comptes
from commun import titre

moi = espaces.exiger("admin")
titre("Comptes des agents", "Créez un compte par agent : ministère ou brigade.")
espaces.note_base()
with espaces.base_ouverte():
    gestion_comptes.gerer(moi)
