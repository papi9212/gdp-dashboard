"""Bouton « Écouter » : le téléphone lit le texte en français, sans rien envoyer sur internet."""
import json
import re

import streamlit as st
import streamlit.components.v1 as components


def bouton(texte, cle=""):
    t = json.dumps(re.sub(r"[*_#`]", "", texte), ensure_ascii=False).replace("<", "\\u003c")
    (st.iframe if hasattr(st, "iframe") else components.html)(f"""<style>body{{margin:0;font-family:"Source Sans 3",system-ui,sans-serif}}button{{width:100%;min-height:54px;border:2px solid #0E6B62;border-radius:8px;background:#fff;color:#0E6B62;font-weight:600;font-size:17px;cursor:pointer}}
button:focus-visible{{outline:3px solid #F2A541;outline-offset:-3px}}</style><button type="button">🔊 Écouter</button><script>
const b=document.querySelector("button"),s=window.speechSynthesis,t={t};
if(!s)b.textContent="Lecture impossible sur cet appareil",b.disabled=true;
else b.onclick=()=>{{if(s.speaking){{s.cancel();b.textContent="🔊 Écouter";return}}const u=new SpeechSynthesisUtterance(t);u.lang="fr-FR";u.rate=.9;u.onend=u.onerror=()=>b.textContent="🔊 Écouter";b.textContent="⏹ Arrêter";s.speak(u)}};
addEventListener("pagehide",()=>s&&s.cancel());</script>""", height=58)
