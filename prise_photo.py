"""Prendre une photo avec l'appareil : caméra arrière sur téléphone, webcam sur ordinateur."""
import base64
import io
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

_appareil = components.declare_component("prise_photo", path=str(Path(__file__).parent / "composants" / "photo"))
_CSS = "".join(f'[data-testid="stCameraInput"] button:not([aria-label="Switch camera"]){x}' for x in ("{font-size:0}",)) + (
    '[data-testid="stCameraInputButton"]::after{content:"Prendre la photo";font-size:1rem}'
    '[data-testid="stCameraInput"]:has(img) [data-testid="stCameraInputButton"]::after{content:"Reprendre la photo"}')


def sur_telephone():
    return any(x in (st.context.headers.get("User-Agent") or "") for x in ("Mobi", "Android", "iPhone", "iPad"))


def prendre_photo(cle):
    """Fichier image avec file_id et name, comme st.file_uploader, ou None."""
    if not sur_telephone():
        st.html(f"<style>{_CSS}</style>")
        return st.camera_input("Photo avec la caméra de l'ordinateur", key=cle)
    r = _appareil(key=cle, default=None)
    if not r:
        return None
    f = io.BytesIO(base64.b64decode(r["image"]))
    f.name, f.file_id = "photo.jpg", f"{cle}-{r['t']}"
    return f
