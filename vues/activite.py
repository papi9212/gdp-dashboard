import espaces
import gestion_comptes
from commun import titre

espaces.exiger("admin")
titre("Activité", "Connexions et actions sur les comptes.")
with espaces.base_ouverte():
    gestion_comptes.activite()
