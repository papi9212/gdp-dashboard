"""Décor : photos du Sénégal, bande de pirogue et traits noirs inspirés de la peinture sous verre."""
import base64
from pathlib import Path

import streamlit as st

DOSSIER = Path(__file__).parent / "decor_images"
BANDE = "linear-gradient(90deg,#00853F 0 33.33%,#FDEF42 33.33% 66.66%,#E31B23 66.66%)"


@st.cache_data(show_spinner=False)
def _lire(nom, genre="image/svg+xml"):
    return f"data:{genre};base64," + base64.b64encode((DOSSIER / nom).read_bytes()).decode()


def fond():
    """Style de toutes les pages, bande aux couleurs du Sénégal et bouton d'import en français."""
    st.html(f"""<style>
@font-face{{font-family:Bricolage;src:url("{_lire('titre.woff2', 'font/woff2')}") format("woff2");font-weight:600 800;font-display:swap}}
:root{{--encre:#14232B;--mer:#0F6E66;--laterite:#B4451F;--soleil:#F5B81C}}
[data-testid="stApp"]{{background:#F7F8F5}}
[data-testid="stMain"]{{background:url("{_lire('paysage.svg')}") center bottom/max(100%,900px) auto no-repeat local}}
[data-testid="stHeader"]{{background:transparent}}
[data-testid="stApp"]::before{{content:"";position:fixed;inset:0 0 auto 0;height:5px;background:{BANDE};z-index:999999;pointer-events:none}}
[data-testid="stMainBlockContainer"]{{padding-top:3.6rem;padding-bottom:16rem;max-width:1180px}}
[data-testid="stMain"] h1,[data-testid="stMain"] h2,[data-testid="stMain"] h3,.heros h1{{font-family:Bricolage,"Source Sans",sans-serif;letter-spacing:-.015em}}
[data-testid="stSidebar"]{{border-right:2px solid var(--encre)}}
[data-testid="stSidebar"]::before{{content:"";position:absolute;inset:5px 0 auto 0;height:22px;background:url("{_lire('pirogue.svg')}") 0 0/auto 22px repeat-x;border-bottom:2px solid var(--encre);z-index:1}}
[data-testid="stMetric"],[data-testid="stExpander"] details{{background:#fff}}
[class*="st-key-bloc_"]{{background:#fff}}
[class*="st-key-porte_"]{{background:#fff;border:2px solid var(--encre)!important;border-radius:6px!important;overflow:hidden}}
[class*="st-key-porte_"] h3{{font-size:1.32rem;padding:.2rem 0 .3rem}}
[class*="st-key-porte_"] img{{border-radius:0!important;width:100%!important;max-width:none!important;display:block}}
.st-key-porte_eaux_forets,.st-key-porte_brigade,.st-key-porte_cadastre,.st-key-porte_inondation{{padding-top:0!important}}
[class*="st-key-porte_"]>div:has(>[data-testid="stFullScreenFrame"]),[class*="st-key-porte_"]>[data-testid="stElementContainer"]:has([data-testid="stImage"]){{margin:0 -1rem;width:calc(100% + 2rem)!important;max-width:none!important;border-bottom:2px solid var(--encre)}}
[class*="st-key-porte_"]>[data-testid="stElementContainer"]:has([data-testid="stImage"]) [data-testid="stImage"]{{width:100%!important}}
.st-key-porte_citoyen,.st-key-porte_ministere{{padding:0!important}}
.st-key-porte_citoyen [data-testid="stHorizontalBlock"],.st-key-porte_ministere [data-testid="stHorizontalBlock"]{{gap:0}}
.st-key-porte_citoyen [data-testid="stColumn"]:last-child{{padding:1.2rem clamp(1rem,3vw,2.2rem)}}
.st-key-porte_ministere [data-testid="stColumn"]:last-child{{padding:1rem 1.2rem}}
.st-key-porte_citoyen [data-testid="stColumn"]:first-child,.st-key-porte_ministere [data-testid="stColumn"]:first-child{{border-right:2px solid var(--encre)}}
.st-key-porte_citoyen h3{{font-size:1.75rem}}
[class*="st-key-porte_"]>div:last-child:has(button){{margin-top:auto}}
@media(min-width:641px){{.st-key-porte_citoyen [data-testid="stHorizontalBlock"],.st-key-porte_ministere [data-testid="stHorizontalBlock"]{{align-items:stretch;min-height:100%}}
.st-key-porte_citoyen [data-testid="stColumn"]:first-child,.st-key-porte_ministere [data-testid="stColumn"]:first-child{{position:relative;min-height:190px;align-self:stretch}}
.st-key-porte_citoyen [data-testid="stColumn"]:first-child div,.st-key-porte_ministere [data-testid="stColumn"]:first-child div{{position:static!important;overflow:visible!important}}
.st-key-porte_citoyen [data-testid="stColumn"]:first-child img,.st-key-porte_ministere [data-testid="stColumn"]:first-child img{{position:absolute!important;inset:0;height:100%!important;object-fit:cover}}}}
@media(max-width:640px){{.st-key-porte_citoyen [data-testid="stColumn"]:first-child,.st-key-porte_ministere [data-testid="stColumn"]:first-child{{border-right:0;border-bottom:2px solid var(--encre)}}}}
.bande{{height:26px;border:2px solid var(--encre);border-radius:4px;background:url("{_lire('pirogue.svg')}") center/auto 100% repeat-x;margin:-.35rem 0 .6rem}}
.st-key-heros{{border:2px solid var(--encre);border-radius:6px;overflow:hidden;background:var(--soleil)}}
.st-key-heros [data-testid="stHorizontalBlock"]{{gap:0;align-items:stretch}}
.st-key-heros [data-testid="stColumn"]:last-child{{border-left:2px solid var(--encre)}}
.st-key-heros img{{height:clamp(340px,36vw,440px);object-fit:cover;object-position:50% 85%;border-radius:0;display:block}}
[class*="st-key-porte_"] [data-testid="stFullScreenFrame"] div,.st-key-heros [data-testid="stFullScreenFrame"] div,[class*="st-key-porte_"] [data-testid="stImage"],.st-key-heros [data-testid="stImage"],[class*="st-key-porte_"] [data-testid="stImageContainer"],.st-key-heros [data-testid="stImageContainer"],.st-key-heros img{{width:100%!important;max-width:none!important}}
.heros{{padding:clamp(22px,3.2vw,44px)}}
.heros h1{{color:var(--encre);font-size:clamp(2.1rem,4vw,3.2rem);line-height:1.03;margin:0 0 .9rem;padding:0}}
.heros p{{color:var(--encre);font-size:1.12rem;line-height:1.5;margin:0}}
@media(max-width:640px){{.st-key-heros img{{height:250px}}.st-key-heros [data-testid="stColumn"]:last-child{{border-left:0;border-top:2px solid var(--encre)}}}}
[data-testid="stSidebarHeader"]{{margin-top:24px}}
[data-testid="stFileUploaderDropzone"] button [data-testid="stMarkdownContainer"] p{{font-size:0}}
[data-testid="stFileUploaderDropzone"] button [data-testid="stMarkdownContainer"] p::after{{content:"Choisir un fichier";font-size:.875rem}}
</style>""")


def heros(titre, texte, image):
    with st.container(key="heros"):
        a, b = st.columns([5, 7], vertical_alignment="center")
        a.html(f'<div class="heros"><h1>{titre}</h1><p>{texte}</p></div>')
        b.image(image, width="stretch")
    st.html('<div class="bande" role="presentation"></div>')
