"""Choisir une zone sur la photo satellite : on glisse la carte sous un cadre rouge, ou on touche les coins."""
from pathlib import Path

import streamlit.components.v1 as components

_zone = components.declare_component("choix_zone", path=str(Path(__file__).parent / "composants" / "zone"))


def choisir(vue, tour, cle, limites=None, bouton=None):
    """Renvoie {t, zone, vue} quand la personne appuie sur « Voler ici », sinon None. Un nouveau « tour » recentre la carte.
    limites : {"mini", "maxi"} en km de large, pour un simple carré."""
    return _zone(vue=vue, tour=tour, limites=limites, bouton=bouton, key=cle, default=None)
