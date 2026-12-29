"""Suivi d'un lieu sur plusieurs dates : mesures, cartes d'évolution et lieux enregistrés par les agents."""
import csv
import io
import re
from datetime import date

import altair as alt
import numpy as np
import sqlalchemy as sa
import streamlit as st
from PIL import Image
from scipy import ndimage

import donnees as base
import services
from commun import analyser
from mesures import BRUIT

# thème : (nom de ce qui est mesuré, phrase, limites)
THEMES = {
    "Maisons": ("Part bâtie", "le bâti", "Le modèle prend parfois du sable pour des maisons."),
    "Mer et eau": ("Part en eau", "l'eau", "La marée et la saison changent aussi la quantité d'eau."),
    "Mer, autre côte": ("Part en eau", "l'eau", "Ce modèle est plus stable, mais il manque plus de la moitié de l'eau sur les côtes de test."),
    "Inondations": ("Part inondée", "l'eau", "Le sable lisse est parfois pris pour de l'eau boueuse."),
    "Forêt": ("Part de végétation verte", "la végétation verte", "Comparez des images du même mois : en saison sèche, la végétation verdit moins."),
}
EXPLICATION = "Barres claires : marge d'erreur estimée de chaque mesure (95 %). Si les barres se recouvrent beaucoup, le changement n'est pas prouvé."
CHAMPS = ["lieu", "theme", "date", "part", "hectares"]


def date_du_nom(nom):
    """Date trouvée dans le nom du fichier : 2015-08-21, 20150821 ou 2015."""
    for m in re.finditer(r"(?<!\d)((?:19|20)\d\d)(?:[-_. ]?(\d\d)[-_. ]?(\d\d))?(?!\d)", nom):
        try:
            return date(int(m[1]), int(m[2] or 1), int(m[3] or 1))
        except ValueError:
            continue
    return None


@st.cache_data(max_entries=16, show_spinner=False)
def mesurer(theme, image):
    """Vrai où l'élément suivi est présent."""
    h, w = image.shape[:2]
    if theme == "Forêt":
        from vegetation import verdure
        return verdure(image)
    if theme == "Inondations":
        k = min(1, 1000 / max(h, w))
        c = analyser("inondation_haut.onnx", np.array(Image.fromarray(image).resize((round(w * k), round(h * k)))) if k < 1 else image) == 1
        return np.array(Image.fromarray(c.astype("uint8")).resize((w, h), 0)) > 0
    return analyser("bati.onnx", image) == 0 if theme == "Maisons" else analyser("mer_autres.onnx" if theme == "Mer, autre côte" else "mer.onnx", image) == 1


def _propre(m):
    m = ndimage.binary_opening(m, iterations=max(1, round(max(m.shape) / 700)))
    num, n = ndimage.label(m)
    t = np.bincount(num.ravel(), minlength=n + 1)
    t[0] = 0
    return (t >= m.size * 0.0003)[num]


def etapes(theme, masques):
    """Pour chaque date après la première, zones qui changent à cette date et le restent jusqu'à la dernière.
    Forêt : zones perdues. Autres thèmes : zones apparues. Renvoie aussi le mouvement inverse entre la première et la dernière date."""
    b = np.stack([~m if theme == "Forêt" else m for m in masques])
    reste = np.logical_and.accumulate(b[::-1], axis=0)[::-1]  # présent de cette date jusqu'à la dernière
    r = [_propre(reste[k] & ~reste[k - 1] & ~b[0]) for k in range(1, len(b))]
    return r, _propre(b[0] & ~b[-1])


def frequence(masques):
    """Nombre de dates où chaque pixel est inondé."""
    return np.sum(masques, axis=0)


def palette(n, bleu=False):
    a, b = (np.array(c, float) for c in (((150, 215, 245), (10, 40, 140)) if bleu else ((255, 214, 80), (190, 10, 40))))
    return [tuple((a + (b - a) * (k / max(1, n - 1))).round().astype(int).tolist()) for k in range(n)]


def courbe(mesures, theme):
    """Courbe d'une série de mesures, avec l'incertitude de chaque point."""
    titre, k = THEMES[theme][0], BRUIT[theme] / 2 ** 0.5
    d = alt.Data(values=[{"d": m["date"].isoformat(), "p": round(m["part"] * 100, 1), "b": round(max(0, m["part"] * 100 - k), 1), "h": round(min(100, m["part"] * 100 + k), 1)} for m in mesures])
    x = alt.X("d:T", title=None, axis=alt.Axis(format="%m/%Y", labelAngle=0, tickCount=6))
    y = alt.Y("p:Q", title=titre + " (%)", scale=alt.Scale(zero=False, nice=True))
    t = [alt.Tooltip("d:T", title="Date", format="%d/%m/%Y"), alt.Tooltip("p:Q", title=titre + " (%)"), alt.Tooltip("b:Q", title="Bas"), alt.Tooltip("h:Q", title="Haut")]
    g = alt.Chart(d)
    st.altair_chart((g.mark_rule(color="#0E6B62", opacity=0.35, strokeWidth=9, strokeCap="round").encode(x, alt.Y("b:Q", title=titre + " (%)", scale=alt.Scale(zero=False, nice=True)), y2="h:Q", tooltip=t)
                     + g.mark_line(color="#0E6B62", strokeWidth=2.5).encode(x, y) + g.mark_circle(color="#0E6B62", size=110, opacity=1).encode(x, y, tooltip=t)
                     + g.mark_text(dy=-14, color="#17302D", fontSize=13).encode(x, y, text=alt.Text("p:Q", format=".1f"))).properties(height=290, padding={"left": 5, "right": 24, "top": 18, "bottom": 5}), width="stretch")


def _v(x, signe=False):
    return f"{x:{'+' if signe else ''}.1f}".replace(".", ",")


def conclusion(theme, mesures):
    """'net' si l'écart entre la première et la dernière date dépasse le bruit du modèle, sinon 'bruit'."""
    return "net" if abs(mesures[-1]["part"] - mesures[0]["part"]) * 100 > BRUIT[theme] else "bruit"


def resume(theme, mesures):
    """Phrase simple sur l'évolution. Pas de moyenne par an si la courbe monte puis descend, ou si l'écart est dans le bruit."""
    a, b = mesures[0], mesures[-1]
    e, ans = round(b["part"] * 100, 1) - round(a["part"] * 100, 1), (b["date"] - a["date"]).days / 365.25
    pas = [y["part"] - x["part"] for x, y in zip(mesures, mesures[1:])]
    sujet = THEMES[theme][1]
    r = f"Du {a['date']:%d/%m/%Y} au {b['date']:%d/%m/%Y}, {sujet} passe de {_v(a['part'] * 100)} % à {_v(b['part'] * 100)} % de l'image, soit {_v(e, True)} point{'s' if abs(e) >= 2 else ''}. "
    if conclusion(theme, mesures) == "bruit":
        return r + f"**On ne peut pas conclure avec ce chiffre :** le modèle peut varier de {BRUIT[theme]} points même quand rien ne change."
    r += f"**Changement net :** il dépasse les {BRUIT[theme]} points de variation possibles du modèle"
    if len(pas) > 1 and not (all(p >= 0 for p in pas) or all(p <= 0 for p in pas)):
        return r + ". L'évolution n'est pas régulière : regardez chaque période."
    return r + (f", soit {f'{e / ans:+.1f}'.replace('.', ',')} point par an en moyenne." if ans >= 2 else ".")


def exporter(lieu, theme, mesures):
    t = io.StringIO()
    e = csv.writer(t)
    e.writerow(CHAMPS)
    nom = ("'" + lieu) if lieu[:1] in ("=", "+", "-", "@") else lieu
    for m in mesures:
        e.writerow([nom, theme, m["date"].isoformat(), round(m["part"], 5), "" if m["hectares"] is None else round(m["hectares"], 3)])
    return t.getvalue().encode("utf-8-sig")


def importer(contenu):
    """(lieu, thème, mesures) d'un fichier de suivi, ou ValueError."""
    l = list(csv.DictReader(io.StringIO(contenu.decode("utf-8-sig"))))
    if not l or not set(CHAMPS) <= set(l[0]) or len(l) > 500 or len({x["theme"] for x in l}) != 1 or l[0]["theme"] not in THEMES:
        raise ValueError
    r = [{"date": date.fromisoformat(x["date"]), "part": float(x["part"]), "hectares": float(x["hectares"]) if x["hectares"] else None} for x in l]
    if any(not 0 <= m["part"] <= 1 for m in r):
        raise ValueError
    return l[0]["lieu"].lstrip("'")[:80], l[0]["theme"], r


def fusionner(anciennes, nouvelles):
    """Une mesure par date ; la nouvelle remplace l'ancienne."""
    return sorted(({m["date"]: m for m in anciennes} | {m["date"]: m for m in nouvelles}).values(), key=lambda m: m["date"])


# ---------- Lieux suivis par les agents ----------
_meta = sa.MetaData()
LIEUX = sa.Table("lieux_suivis", _meta, sa.Column("lieu", sa.String(80), primary_key=True), sa.Column("theme", sa.String(20), primary_key=True),
                 sa.Column("brigade", sa.String(60), primary_key=True), sa.Column("date", sa.Date, primary_key=True),
                 sa.Column("part", sa.Float, nullable=False), sa.Column("hectares", sa.Float), sa.Column("auteur", sa.String(40)))


@st.cache_resource(show_spinner=False)
def _creer_tables(adresse):
    """Une fois par base : si l'adresse change dans les secrets, les tables sont créées dans la nouvelle base."""
    _meta.create_all(base.moteur())
    return True


def _preparer():
    _creer_tables(base.secret("DATABASE_URL"))


def agent_connecte():
    s = st.session_state.get("agent")
    a = base.agent(s["id"]) if s else None
    return a if a and a["jeton"] == s["jeton"] and not a["provisoire"] else None


def enregistrer(moi, lieu, theme, mesures):
    _preparer()
    c0 = dict(lieu=lieu, theme=theme, brigade=moi["brigade"] or "")
    with base.moteur().begin() as c:
        for m in mesures:
            c.execute(LIEUX.delete().where(*(LIEUX.c[k] == v for k, v in c0.items()), LIEUX.c.date == m["date"]))
            c.execute(LIEUX.insert().values(**c0, date=m["date"], part=m["part"], hectares=m["hectares"], auteur=moi["id"]))


def lieux(moi):
    """{(lieu, thème, brigade): mesures} : tout pour le ministère, les thèmes de son service pour un agent de terrain."""
    _preparer()
    q = sa.select(LIEUX).order_by(LIEUX.c.date)
    if (t := services.themes(moi["role"])) is not None:
        q = q.where(LIEUX.c.theme.in_(t))
    r = {}
    with base.moteur().connect() as c:
        for l in c.execute(q):
            r.setdefault((l.lieu, l.theme, l.brigade), []).append(dict(l._mapping))
    return r


def page_agents(moi):
    tous = lieux(moi)
    st.page_link(st.session_state.pages["suivi"], label="Ajouter un lieu ou une nouvelle date", icon=":material/add_photo_alternate:")
    if not tous:
        st.info("Aucun lieu suivi. Analysez des images dans « Suivi dans le temps », puis cliquez sur « Enregistrer dans l'espace agent ».")
        return
    st.dataframe([{"Lieu": k[0], "Thème": k[1], "Service": k[2], "Dates": len(v), "Première mesure (%)": round(v[0]["part"] * 100, 1), "Dernière mesure (%)": round(v[-1]["part"] * 100, 1),
                   "Conclusion": "Changement net" if conclusion(k[1], v) == "net" else "Dans le bruit", "Évolution (points)": round(round(v[-1]["part"] * 100, 1) - round(v[0]["part"] * 100, 1), 1), "Dernière date": v[-1]["date"].strftime("%d/%m/%Y")} for k, v in tous.items()], hide_index=True)
    k = st.selectbox("Lieu", list(tous), format_func=lambda k: " / ".join(x for x in k if x))
    v = tous[k]
    if len(v) > 1:
        st.write(resume(k[1], v))
        courbe(v, k[1])
        st.caption(EXPLICATION)
    st.caption(THEMES[k[1]][2])
    a, b = st.columns(2)
    a.download_button("Fichier de suivi (CSV)", exporter(k[0], k[1], v), "suivi.csv", "text/csv", on_click="ignore", width="stretch")
    if moi["role"] not in services.SERVICES:
        with b.popover("Supprimer ce lieu", icon=":material/delete:", width="stretch"):
            st.write("Toutes ses mesures seront effacées.")
            if st.button("Effacer définitivement", key="sup_lieu"):
                with base.moteur().begin() as c:
                    c.execute(LIEUX.delete().where(LIEUX.c.lieu == k[0], LIEUX.c.theme == k[1], LIEUX.c.brigade == k[2]))
                base.tracer(moi["id"], f"Lieu suivi {k[0]} supprimé")
                st.rerun()
