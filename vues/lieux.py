import importlib

import espaces
import evolution
import mesures
from commun import titre

importlib.reload(mesures)  # l'hébergeur garde l'ancien fichier en mémoire après une mise à jour
importlib.reload(evolution)
moi = espaces.exiger("brigade", "ministere", "admin")
titre("Lieux suivis", "L'évolution des lieux enregistrés, date après date.")
espaces.note_base()
with espaces.base_ouverte():
    evolution.page_agents(moi)
