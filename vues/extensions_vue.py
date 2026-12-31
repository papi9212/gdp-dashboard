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
        choix = st.pills("Pourquoi en avez-vous besoin ?", ["⛏️ Orpaillage", "💧 Inondation", "🌊 Mer", "🏠 Maisons", "🌳 Forêt", "Autre"], selection_mode="multi", key="ext_motif_" + cle)
        plus = st.text_input("Une précision ? (facultatif)", max_chars=300, key="ext_plus_" + cle)
        motif = ". ".join(t for t in (", ".join(c.split(" ", 1)[-1] for c in choix), plus.strip()) if t)
        if not moi:
            st.caption("Ces informations servent seulement à traiter votre demande. Seul l'administrateur les voit. Vous pouvez lui demander de les supprimer.")
        if st.form_submit_button(titre_bouton, type="primary", icon=":material/send:", width="stretch"):
            if not motif.strip() or (not moi and not (nom.strip() and contact.strip())):
                st.error("Touchez au moins une raison." if moi else "Indiquez votre nom, un contact et une raison.")
            elif extensions.demander(cle, motif, nom, org, contact):
                S["ext_envoyee"] = cle
                st.rerun()
            else:
                st.error("Une demande est déjà en attente." if moi else "Trop de demandes sont en attente. Réessayez plus tard.")


def _suite(cle, d, e):
    """Demande, attente ou code, selon l'état."""
    if S.get("ext_envoyee") == cle and not moi:
        st.success("Demande envoyée. L'administrateur vous répondra au contact indiqué. Revenez ensuite ici pour saisir votre code.", icon=":material/check:")
    if e == extensions.ATTENTE:
        st.info(f"**Demande envoyée le {d['quand']:%d/%m/%Y}.** L'administrateur doit encore l'accepter.", icon=":material/hourglass_top:")
        return
    if e == "Code à saisir":
        st.success(f"**Demande acceptée pour {d['mois']} mois.** Saisissez le code donné par l'administrateur.", icon=":material/check:")
        _code(cle)
        return
    if e in ("Terminée", "Code expiré", extensions.REFUSEE, extensions.RETIREE):
        st.warning({"Terminée": f"Votre accès s'est terminé le {d['fin']:%d/%m/%Y}." if d["fin"] else "", "Code expiré": "Le code n'a pas été utilisé à temps.", extensions.REFUSEE: "Votre dernière demande a été refusée.",
                    extensions.RETIREE: "Votre accès a été retiré."}[e] + " Vous pouvez faire une nouvelle demande.")
    with st.expander("🔒 Demander l'accès" if moi else "🔒 Demander l'accès ou saisir mon code", expanded=S.get("ext_envoyee") == cle):
        st.markdown("\n".join("- " + p for p in extensions.CATALOGUE[cle][3]))
        if moi:
            _demande(cle, "Envoyer ma demande")
            return
        t1, t2 = st.tabs(["Demander l'accès", "J'ai un code"])
        with t1:
            if S.get("ext_envoyee") != cle:
                _demande(cle, "Envoyer ma demande")
            else:
                st.write("Votre demande est enregistrée.")
        with t2:
            _code(cle)


titre("Extensions", "Des outils en plus. L'administrateur vous donne un code pour les ouvrir.")
st.html("<style>[class*=st-key-ext_ouvrir] button{min-height:54px;font-size:1.05rem}</style>")
with acces.base_ouverte():
    lic = extensions.licences()
    for cle, (nom, icone, resume, _) in sorted(extensions.CATALOGUE.items(), key=lambda x: x[0] not in lic):  # les outils ouverts en premier
        with st.container(border=True, key="bloc_ext_" + cle):
            st.markdown(f"#### {icone} {nom}")
            st.write(resume)
            if cle in lic:
                if st.button("Ouvrir", type="primary", icon=":material/arrow_forward:", width="stretch", key="ext_ouvrir_" + cle):
                    st.switch_page(P[cle])
                if lic[cle]:
                    st.caption(f"Ouvert jusqu'au {lic[cle]:%d/%m/%Y}")
                continue
            d = extensions.demande_en_cours(cle)
            _suite(cle, d, extensions.etat(d) if d else None)
if not moi:
    st.caption("Sans compte, gardez votre code : il faut le saisir de nouveau à chaque visite.")
