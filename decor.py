"""Décor sénégalais dessiné pour l'application : baobabs, océan, pirogues et drone."""
import base64
from pathlib import Path

import streamlit as st

DOSSIER = Path(__file__).parent / "decor_images"
BANDE = "linear-gradient(90deg,#00853F 0 33.33%,#FDEF42 33.33% 66.66%,#E31B23 66.66%)"


@st.cache_data(show_spinner=False)
def _svg(nom):
    return "data:image/svg+xml;base64," + base64.b64encode((DOSSIER / nom).read_bytes()).decode()


def fond():
    """Fond de toutes les pages, bande aux couleurs du Sénégal et bouton d'import en français."""
    st.html(f"""<style>
[data-testid="stApp"]{{background:#FBF8F0 url("{_svg('paysage.svg')}") center bottom/max(100%,900px) auto no-repeat fixed}}
[data-testid="stHeader"]{{background:transparent}}
[data-testid="stApp"]::before{{content:"";position:fixed;inset:0 0 auto 0;height:5px;background:{BANDE};z-index:999999;pointer-events:none}}
[data-testid="stMainBlockContainer"]{{padding-top:3.6rem;padding-bottom:11rem}}
[data-testid="stMetric"],[data-testid="stForm"],[data-testid="stExpander"] details{{background:#FFFFFFF0}}
.heros{{position:relative;border-radius:14px;overflow:hidden;min-height:clamp(330px,34vw,430px);display:flex;align-items:flex-start;
 background:#0B4A47 url("{_svg('heros.svg')}") right bottom/cover no-repeat;box-shadow:0 6px 24px #17302D33}}
.heros div{{padding:clamp(22px,4vw,48px);max-width:min(640px,100%);color:#fff}}
.heros h1{{color:#fff;font-size:clamp(1.9rem,4.2vw,3.1rem);line-height:1.12;margin:0 0 .8rem;padding:0;text-shadow:0 1px 10px #0B4A4799}}
.heros p{{font-size:1.08rem;line-height:1.55;margin:0;max-width:34rem;text-shadow:0 1px 6px #0B4A47CC}}
.heros img{{position:absolute;right:11%;top:7%;width:clamp(110px,15vw,190px)}}
@media(max-width:640px){{.heros{{min-height:500px}}.heros img{{display:none}}}}
[class*="st-key-bloc_"]{{background:#FFFFFFF0}}
[data-testid="stFileUploaderDropzone"] button [data-testid="stMarkdownContainer"] p{{font-size:0}}
[data-testid="stFileUploaderDropzone"] button [data-testid="stMarkdownContainer"] p::after{{content:"Choisir un fichier";font-size:.875rem}}
</style>""")


def heros(titre, texte):
    st.html(f'<div class="heros"><img src="{_svg("drone.svg")}" alt=""><div><h1>{titre}</h1><p>{texte}</p></div></div>')
