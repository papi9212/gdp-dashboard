"""Choisir une zone sur la photo satellite : on glisse la carte sous un cadre rouge, ou on touche les coins."""
from pathlib import Path

import requests
import streamlit as st
import streamlit.components.v1 as components

import coordonnees
from detection import chercher_lieu

_zone = components.declare_component("choix_zone", path=str(Path(__file__).parent / "composants" / "zone"))


def choisir(vue, tour, cle, limites=None, bouton=None):
    """Renvoie {t, zone, vue} quand la personne appuie sur « Voler ici », sinon None. Un nouveau « tour » recentre la carte.
    limites : {"mini", "maxi"} en km de large, pour un simple carré."""
    return _zone(vue=vue, tour=tour, limites=limites, bouton=bouton, key=cle, default=None)


def rechercher(cle, zoom, exemple="Kédougou"):
    """Champ « ville ou coordonnées ». Renvoie {lat, lon, nom, precis} après une recherche réussie, sinon None. precis : des coordonnées ont été tapées."""
    with st.form(cle + "_recherche", border=False):
        a, b = st.columns([3, 1], vertical_alignment="bottom")
        lieu = a.text_input("Ville, village ou coordonnées", placeholder=f"{exemple}, ou 14.7930, -17.2830", key=cle + "_texte", help=coordonnees.AIDE)
        if not b.form_submit_button("Chercher", width="stretch") or not lieu.strip():
            return None
    lieu, precis = lieu.strip(), coordonnees.est_coordonnees(lieu)
    try:
        t = chercher_lieu(lieu)
    except requests.RequestException:
        st.warning("La recherche ne répond pas. Tapez des coordonnées, ou glissez la carte jusqu'à l'endroit.")
        return None
    if not t:
        st.warning("Coordonnées non comprises, ou hors du Sénégal. " + coordonnees.AIDE if precis else "Lieu introuvable. Essayez une ville plus grande, tapez des coordonnées, ou glissez la carte.")
        return None
    return {"lat": t[0], "lon": t[1], "nom": f"{t[0]:.5f}, {t[1]:.5f}" if precis else lieu, "precis": precis, "vue": {"lat": t[0], "lon": t[1], "zoom": zoom, **({"point": [t[0], t[1]]} if precis else {})}}
