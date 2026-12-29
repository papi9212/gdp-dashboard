import acces
import gestion_comptes
from commun import titre

acces.exiger("admin")
titre("Activité", "Connexions et actions sur les comptes.")
with acces.base_ouverte():
    gestion_comptes.activite()
