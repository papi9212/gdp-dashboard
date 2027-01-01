import acces
import gestion_comptes
from commun import titre

acces.exiger("admin")
titre("Activité", "Qui a fait quoi, et quand.")
with acces.base_ouverte():
    gestion_comptes.activite()
