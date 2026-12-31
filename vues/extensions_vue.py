import streamlit as st

import acces
import extensions
from decor import titre

P = st.session_state.pages
titre("Extensions", "Des outils en plus, à activer seulement si vous en avez besoin. Ils apparaissent ensuite dans votre menu.")
for cle, (nom, icone, resume, points) in extensions.CATALOGUE.items():
    active = cle in extensions.actives()
    with st.container(border=True, key="bloc_ext_" + cle):
        a, b = st.columns([3, 1], vertical_alignment="center", gap="large")
        with a:
            st.markdown(f"#### {icone} {nom}")
            st.write(resume)
            st.markdown("\n".join("- " + p for p in points))
        with b:
            if active:
                st.badge("Activée", icon=":material/check:", color="green")
                st.page_link(P[cle], label="Ouvrir", icon=":material/arrow_forward:")
            if st.button("Désactiver" if active else "Activer", key="ext_" + cle, type="secondary" if active else "primary", width="stretch"):
                with acces.base_ouverte():
                    extensions.basculer(cle, not active)
                if not active:
                    st.switch_page(P[cle])
                st.rerun()
st.caption("Votre choix est gardé avec votre compte." if st.session_state.get("agent") else "Sans compte, l'extension reste active jusqu'à la fermeture de la page.")
