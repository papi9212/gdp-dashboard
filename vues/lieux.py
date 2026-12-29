import importlib

import acces
import evolution
import mesures
import services
from commun import titre

importlib.reload(mesures)  # l'hébergeur garde l'ancien fichier en mémoire après une mise à jour
importlib.reload(evolution)
moi = acces.exiger(*services.TERRAIN, "ministere", "admin")
titre("Lieux suivis", "L'évolution des lieux enregistrés, date après date.")
acces.note_base()
with acces.base_ouverte():
    evolution.page_agents(moi)
