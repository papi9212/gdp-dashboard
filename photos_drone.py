"""Envoi des photos d'un vol : réduites dans le navigateur, puis envoyées par petits lots. Les données GPS du drone sont gardées."""
import base64
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

_envoi = components.declare_component("photos_drone", path=str(Path(__file__).parent / "composants" / "photos_drone"))
S = st.session_state
MAXI, COTE = 100, 1600


def recevoir(cle):
    """Renvoie {nom: octets} quand tout est arrivé, sinon None."""
    e = S.setdefault(cle + "_recu", {"etat": [0, 0], "photos": {}, "rates": 0})
    v = _envoi(maxi=MAXI, cote=COTE, recu=e["etat"], key=cle, default=None)
    if not v or [v["envoi"], v["lot"]] == e["etat"]:
        return None
    if v["envoi"] != e["etat"][0]:
        e["photos"] = {}
    for p in v["photos"][:6]:
        o = base64.b64decode(p["image"])
        if len(e["photos"]) < MAXI and len(o) < 3_000_000 and o[:2] == b"\xff\xd8":
            n = str(p["nom"])[:120]
            e["photos"][n if n not in e["photos"] else f"{len(e['photos'])}_{n}"] = o
    e["etat"], e["rates"] = [v["envoi"], v["lot"]], v["rates"]
    if v["fini"]:
        S.pop(cle + "_recu")
        S[cle + "_rates"] = e["rates"]
        return e["photos"]
    st.rerun()  # accusé de réception : le navigateur envoie le lot suivant
