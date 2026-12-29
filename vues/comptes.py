import importlib

import acces
import gestion_comptes
from commun import titre

importlib.reload(gestion_comptes)  # l'hébergeur garde l'ancien fichier en mémoire après une mise à jour
moi = acces.exiger("admin")
titre("Comptes des agents", "Créez un compte par agent et choisissez son service : il verra seulement les sujets de ce service.")
acces.note_base()
with acces.base_ouverte():
    gestion_comptes.gerer(moi)
