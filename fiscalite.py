"""Estimation de l'impôt foncier : règles du Code général des impôts du Sénégal."""
import streamlit as st

# Surtaxe, article 307 du CGI (loi 2012-31, version annotée de janvier 2023) :
# début de la 1re tranche, fin de la tranche à 1 %, fin de la tranche à 2 % ; 3 % au-delà
SURTAXE = {
    "Communes de la région de Dakar": (1_000_000, 10_000_000, 20_000_000),
    "Saint-Louis": (1_000_000, 4_000_000, 10_000_000),
    "Diourbel, Kaolack, Louga, Thiès, Ziguinchor": (1_000_000, 3_000_000, 5_000_000),
    "Fatick, Kolda, Tambacounda, Matam, Sédhiou, Kédougou, Kaffrine": (500_000, 2_000_000, 4_000_000),
    "Autre localité (vérifier si la surtaxe s'applique)": None,
}


def calcul_surtaxe(valeur, zone):
    t = SURTAXE[zone]
    if t is None:
        return 0.0
    a, b, c = t
    return (max(0, min(valeur, b) - a) + 2 * max(0, min(valeur, c) - b) + 3 * max(0, valeur - c)) / 100


def fcfa(x):
    return f"{x:,.0f}".replace(",", " ") + " FCFA"


def page_impot():
    st.write("Le modèle voit si un terrain est bâti, mais il ne connaît pas sa valeur : c'est à vous de la saisir.")
    statut = st.radio("Situation du terrain", ["Bâti", "Non bâti", "Insuffisamment bâti"], horizontal=True,
                      help="Insuffisamment bâti (art. 304) : la valeur des constructions est inférieure à celle du terrain.")
    zone = st.selectbox("Localité", list(SURTAXE))
    lignes = []
    if statut != "Non bâti":
        loc = st.number_input("Valeur locative annuelle (FCFA)", 0, None, 0, 100_000)
        principale = st.checkbox("Résidence principale occupée par son propriétaire")
        neuf = st.checkbox("Construction achevée depuis moins de 5 ans et déclarée dans les délais")
        base = 0 if neuf else max(0, loc - 1_500_000) if principale else loc
        lignes.append(("Contribution foncière des propriétés bâties", "5 % de la valeur locative", base, base * 0.05))
    if statut != "Bâti":
        ven = st.number_input("Valeur vénale du terrain (FCFA)", 0, None, 0, 500_000)
        exo = st.checkbox("Terrain exonéré (art. 298, 299 ou 306 : terrain agricole, sportif, interdit de construire…)")
        v = 0 if exo else ven
        if statut == "Non bâti":
            lignes.append(("Contribution foncière des propriétés non bâties", "5 % de la valeur vénale", v, v * 0.05))
        else:
            bat = st.number_input("Valeur vénale des constructions (FCFA)", 0, None, 0, 500_000)
            if bat >= ven > 0:
                st.info("Les constructions valent au moins autant que le terrain : il n'est pas « insuffisamment bâti », donc pas de surtaxe.")
                v = 0
        lignes.append(("Surtaxe", "1 %, 2 % puis 3 % par tranches", v, calcul_surtaxe(v, zone)))
    st.dataframe([{"Impôt": n, "Règle": r, "Base": fcfa(b), "Montant": fcfa(m)} for n, r, b, m in lignes], hide_index=True)
    st.metric("Estimation annuelle", fcfa(sum(l[3] for l in lignes)))
    with st.expander("Règles utilisées et limites"):
        st.markdown(
            "- Source : [Code général des impôts annoté, janvier 2023](https://kof-experts.sn/wp-content/uploads/2024/04/CGI-annote-Janvier-2023.pdf), articles 283 à 319.\n"
            "- La surtaxe est calculée par tranches ; la loi l'applique au **total** des terrains d'un même propriétaire dans une localité.\n"
            "- Les autres exonérations (retraités, lieux de culte, écoles…) ne sont pas calculées.\n"
            "- Au 27 décembre 2026, un projet de nouveau Code est en discussion à l'Assemblée nationale : ces taux peuvent changer.")
