import streamlit as st

import donnees as base
import espaces
from commun import titre

titre("Suivre mon signalement", "Entrez le code reçu après votre signalement. Il ne révèle pas qui vous êtes.")
with st.form("suivi"):
    code = st.text_input("Code de suivi", max_chars=12)
    if st.form_submit_button("Voir où en est mon signalement", type="primary") and code.strip():
        with espaces.base_ouverte():
            r = base.suivre(code)
        if not r:
            st.error("Code inconnu. Vérifiez les lettres et les chiffres.")
        else:
            st.success(f"Statut : {r[0]}")
            st.write({"Nouveau": "Votre signalement est arrivé. Personne ne l'a encore examiné.", "En vérification": "Des agents vérifient l'information.",
                      "Confirmé": "Les agents ont confirmé le problème.", "Traité": "Le dossier est terminé.", "Rejeté": "Les agents n'ont pas retenu ce signalement."}.get(r[0], ""))
            if r[1]:
                st.write("Réponse des agents :")
                st.text(r[1])
st.caption("Code perdu : il ne peut pas être retrouvé, car rien ne relie le signalement à vous.")
