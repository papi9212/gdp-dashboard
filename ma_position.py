"""Bouton qui lit la position de l'appareil, seulement quand la personne appuie dessus."""
from pathlib import Path

import streamlit.components.v1 as components

_bouton = components.declare_component("ma_position", path=str(Path(__file__).parent / "composants" / "position"))


def bouton_position(cle):
    """{"lat", "lng", "precision" (m), "t"} après un appui accepté, sinon None."""
    return _bouton(key=cle, default=None)
