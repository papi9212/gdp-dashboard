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
.heros h1{{color:var(--encre);font-size:clamp(1.9rem,3.3vw,2.75rem);line-height:1.03;margin:0 0 .9rem;padding:0}}
.heros p{{color:var(--encre);font-size:1.12rem;line-height:1.5;margin:0}}
@media(max-width:640px){{.st-key-heros img{{height:250px}}.st-key-heros [data-testid="stColumn"]:last-child{{border-left:0;border-top:2px solid var(--encre)}}}}
[data-testid="stSidebarHeader"]{{margin-top:24px}}
html{{scroll-behavior:smooth}}
[data-stale="true"]{{opacity:1!important}}
[data-testid="stStatusWidget"]{{display:none}}
[data-testid="stApp"][data-test-script-state="running"]::before{{background-size:200% 100%;animation:travail 1.1s linear infinite}}
@keyframes travail{{from{{background-position:0 0}}to{{background-position:-200% 0}}}}
button,[data-testid="stPageLink-NavLink"]{{transition:background-color .15s,border-color .15s,transform .08s!important}}
[data-testid="stMain"] button:active{{transform:scale(.985)}}
[data-testid="stMain"] button:focus-visible,a:focus-visible{{outline:3px solid var(--soleil)!important;outline-offset:2px}}
.st-key-liste_dossiers{{gap:.4rem}}
.st-key-liste_dossiers button{{justify-content:flex-start;text-align:left;min-height:46px;height:auto;line-height:1.3}}
.st-key-liste_dossiers button>div{{justify-content:flex-start;text-align:left}}
.etapes{{list-style:none!important;display:flex;gap:.5rem;margin:0!important;padding:0!important}}
.etapes li{{flex:1;display:flex;align-items:center;gap:.5rem;padding:.55rem .7rem;border:2px solid #C9D3D1;border-radius:6px;background:#fff;font-weight:600;font-size:.95rem;color:#56666B;margin:0!important;transition:background-color .25s,border-color .25s}}
.etapes span{{flex:none;width:1.6rem;height:1.6rem;border-radius:50%;display:grid;place-items:center;background:#E4EBE9;font-size:.85rem}}
.etapes .actif{{border-color:var(--encre);color:var(--encre);background:var(--soleil)}}.etapes .actif span{{background:#fff}}
.etapes .fait{{border-color:var(--mer);color:var(--mer)}}.etapes .fait span{{background:var(--mer);color:#fff}}
.st-key-barre_bas{{display:none}}
@media(max-width:640px){{
.etapes li{{flex-direction:column;gap:.2rem;padding:.4rem .2rem;font-size:.8rem;text-align:center}}
.st-key-barre_bas{{display:flex!important;position:fixed;inset:auto 0 0 0;z-index:9990;background:#fff;border-top:2px solid var(--encre);padding:.25rem .3rem calc(.25rem + env(safe-area-inset-bottom));width:100%!important;flex-wrap:nowrap!important}}
.st-key-barre_bas>div{{flex:1 1 0!important;min-width:0!important;width:auto!important}}
.st-key-barre_bas [data-testid="stPageLink-NavLink"]{{flex-direction:column;align-items:center;justify-content:center;gap:0;padding:.3rem 0;min-height:50px;width:100%}}
.st-key-barre_bas p{{font-size:.74rem;white-space:nowrap}}
[data-testid="stMain"] [data-testid="stMetric"]{{padding:.5rem .7rem}}
.st-key-chiffres [data-testid="stHorizontalBlock"]{{display:grid;grid-template-columns:1fr 1fr;gap:.6rem}}.st-key-chiffres [data-testid="stColumn"]{{width:auto!important;min-width:0!important}}
}}
@media(prefers-reduced-motion:reduce){{*{{animation:none!important;transition:none!important}}html{{scroll-behavior:auto}}}}
[data-testid="stFileUploaderDropzone"] button [data-testid="stMarkdownContainer"] p{{font-size:0}}
[data-testid="stFileUploaderDropzone"] button [data-testid="stMarkdownContainer"] p::after{{content:"Choisir un fichier";font-size:.875rem}}
</style>""")


def heros(titre, texte, image):
    with st.container(key="heros"):
        a, b = st.columns([5, 7], vertical_alignment="center")
        a.html(f'<div class="heros"><h1>{titre}</h1><p>{texte}</p></div>')
        b.image(image, width="stretch")
    st.html('<div class="bande" role="presentation"></div>')
