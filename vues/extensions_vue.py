import streamlit as st

import acces
import extensions
from decor import titre

S = st.session_state
P, moi = S.pages, S.get("agent")


def _code(cle):
    with st.form("ext_code_" + cle, border=False):
        a, b = st.columns([3, 1], vertical_alignment="bottom")
        code = a.text_input("Votre code", max_chars=20, placeholder="ABCD-EFGH-2345", autocomplete="off")
        if b.form_submit_button("Activer", type="primary", width="stretch") and code.strip():
            r = extensions.saisir(cle, code)
            if r == "bloque":
                st.error("Trop d'essais. Réessayez dans cinq minutes.")
            elif r:
                st.toast(f"Extension active jusqu'au {r:%d/%m/%Y}.")
                st.switch_page(P[cle])
            else:
                st.error("Code incorrect, expiré ou retiré. " + ("Il ne marche qu'avec le compte qui a fait la demande." if moi else "Si vous avez un compte agent, connectez-vous d'abord."))


def _demande(cle, titre_bouton):
    with st.form("ext_dem_" + cle, clear_on_submit=False):
        nom = org = contact = None
        if not moi:
            a, b = st.columns(2)
            nom, org = a.text_input("Votre nom", max_chars=80), b.text_input("Organisme (facultatif)", max_chars=80)
            contact = st.text_input("Téléphone ou courriel, pour recevoir le code", max_chars=120)
        motif = st.text_area("Pourquoi en avez-vous besoin ?", max_chars=500, height=90, placeholder="Exemple : cartographier un quartier inondé à Keur Massar")
        if not moi:
            st.caption("Ces informations servent seulement à traiter votre demande. Seul l'administrateur les voit. Vous pouvez lui demander de les supprimer.")
        if st.form_submit_button(titre_bouton, type="primary", icon=":material/send:"):
            if not motif.strip() or (not moi and not (nom.strip() and contact.strip())):
                st.error("Expliquez votre besoin." if moi else "Indiquez votre nom, un contact et votre besoin.")
            elif extensions.demander(cle, motif, nom, org, contact):
                S["ext_envoyee"] = cle
                st.rerun()
            else:
                st.error("Une demande est déjà en attente." if moi else "Trop de demandes sont en attente. Réessayez plus tard.")


titre("Extensions", "Des outils en plus, ouverts sur demande. L'administrateur autorise l'accès pour une durée et vous donne un code.")
with acces.base_ouverte():
    lic = extensions.licences()
    for cle, (nom, icone, resume, points) in extensions.CATALOGUE.items():
        with st.container(border=True, key="bloc_ext_" + cle):
            a, b = st.columns([3, 1], vertical_alignment="center", gap="large")
            with a:
                st.markdown(f"#### {icone} {nom}")
                st.write(resume)
                st.markdown("\n".join("- " + p for p in points))
            if cle in lic:
                with b:
                    st.badge("Active", icon=":material/check:", color="green")
                    if lic[cle]:
                        st.caption(f"Jusqu'au {lic[cle]:%d/%m/%Y}")
                    st.page_link(P[cle], label="Ouvrir", icon=":material/arrow_forward:")
                continue
            b.badge("Sur demande", icon=":material/lock:", color="gray")
            d = extensions.demande_en_cours(cle)
            e = extensions.etat(d) if d else None
            if S.get("ext_envoyee") == cle and not moi:
                st.success("Demande envoyée. L'administrateur vous répondra au contact indiqué. Revenez ensuite ici pour saisir votre code.", icon=":material/check:")
            if e == extensions.ATTENTE:
                st.info(f"**Demande envoyée le {d['quand']:%d/%m/%Y}.** L'administrateur doit encore l'accepter.", icon=":material/hourglass_top:")
                continue
            if e == "Code à saisir":
                st.success(f"**Demande acceptée pour {d['mois']} mois.** Saisissez le code donné par l'administrateur.", icon=":material/check:")
                _code(cle)
                continue
            if e in ("Terminée", "Code expiré", extensions.REFUSEE, extensions.RETIREE):
                st.warning({"Terminée": f"Votre accès s'est terminé le {d['fin']:%d/%m/%Y}." if d["fin"] else "", "Code expiré": "Le code n'a pas été utilisé à temps.", extensions.REFUSEE: "Votre dernière demande a été refusée.",
                            extensions.RETIREE: "Votre accès a été retiré."}[e] + " Vous pouvez faire une nouvelle demande.")
            if moi:
                _demande(cle, "Demander l'accès")
            else:
                t1, t2 = st.tabs(["Demander l'accès", "J'ai un code"])
                with t1:
                    if S.get("ext_envoyee") != cle:
                        _demande(cle, "Envoyer ma demande")
                    else:
                        st.write("Votre demande est enregistrée.")
                with t2:
                    _code(cle)
if not moi:
    st.caption("Sans compte, gardez votre code : il faut le saisir de nouveau à chaque visite.")
