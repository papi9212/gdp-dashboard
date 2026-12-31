"""Zones surveillées et alertes satellite gardées en base. Chaque équipe voit les siennes ; le ministère et l'administrateur voient tout."""
import math
from datetime import timedelta

import streamlit as st

import donnees as base
import services
import veille

sa = base.sa
JOURS = 5        # une zone est revérifiée si la dernière vérification a plus de 5 jours
MAX_ZONES = 6    # par équipe
_meta = sa.MetaData()
ZONES = sa.Table("zones_satellite", _meta, sa.Column("id", sa.Integer, primary_key=True, autoincrement=True), sa.Column("nom", sa.String(80), nullable=False), sa.Column("equipe", sa.String(60), nullable=False),
                 sa.Column("lat", sa.Float, nullable=False), sa.Column("lon", sa.Float, nullable=False), sa.Column("metres", sa.Integer, nullable=False), sa.Column("types", sa.String(60), nullable=False),
                 sa.Column("cree", sa.DateTime, nullable=False), sa.Column("verifie", sa.DateTime), sa.Column("image", sa.Date), sa.Column("auteur", sa.String(40)))
ALERTES = sa.Table("alertes_satellite", _meta, sa.Column("id", sa.Integer, primary_key=True, autoincrement=True), sa.Column("zone", sa.Integer, nullable=False, index=True), sa.Column("type", sa.String(20), nullable=False),
                   sa.Column("lat", sa.Float, nullable=False), sa.Column("lon", sa.Float, nullable=False), sa.Column("ha", sa.Float, nullable=False), sa.Column("trouvee", sa.DateTime, nullable=False),
                   sa.Column("image", sa.Date, nullable=False), sa.Column("avant", sa.LargeBinary), sa.Column("apres", sa.LargeBinary), sa.Column("statut", sa.String(20), nullable=False), sa.Column("code", sa.String(12)), sa.Column("agent", sa.String(40)))
NOUVELLE, FAUSSE, DOSSIER, VUE = "Nouvelle", "Fausse alerte", "Dossier créé", "Vue"
# ce que chaque service cherche
PAR_ROLE = {"brigade": ("sol",), "eaux_forets": ("vegetation", "feu"), "cadastre": ("sol", "eau"), "inondation": ("eau",)}
NATURE = {"sol": "Puits ou trous", "vegetation": "Arbres coupés", "feu": "Feu de brousse", "eau": "Inondation"}


@st.cache_resource(show_spinner=False)
def _creer_tables(adresse):
    _meta.create_all(base.moteur())
    return True


def _db():
    _creer_tables(base.secret("DATABASE_URL"))
    return base.moteur()


def types(role):
    return PAR_ROLE.get(role, tuple(veille.TYPES))


def equipe(moi):
    return moi["brigade"] or base.ROLES[moi["role"]]


def zones(moi):
    with _db().connect() as c:
        q = sa.select(ZONES).order_by(ZONES.c.nom)
        if moi["role"] in services.SERVICES:
            q = q.where(ZONES.c.equipe == equipe(moi))
        r = [dict(l._mapping) for l in c.execute(q)]
        n = dict(c.execute(sa.select(ALERTES.c.zone, sa.func.count()).where(ALERTES.c.statut == NOUVELLE).group_by(ALERTES.c.zone)).all())
    for z in r:
        z["nouvelles"] = n.get(z["id"], 0)
        z["due"] = z["verifie"] is None or base._maintenant() - z["verifie"] > timedelta(days=JOURS)
    return r


def ajouter_zone(moi, nom, lat, lon, metres):
    if len([z for z in zones(moi) if z["equipe"] == equipe(moi)]) >= MAX_ZONES:
        return None
    with _db().begin() as c:
        return c.execute(ZONES.insert().values(nom=nom.strip()[:80], equipe=equipe(moi), lat=lat, lon=lon, metres=int(metres), types=",".join(types(moi["role"])), cree=base._maintenant(), auteur=moi["id"])).inserted_primary_key[0]


def renommer(i, nom):
    with _db().begin() as c:
        c.execute(ZONES.update().where(ZONES.c.id == i).values(nom=nom.strip()[:80]))


def supprimer_zone(i):
    with _db().begin() as c:
        c.execute(ALERTES.delete().where(ALERTES.c.zone == i))
        c.execute(ZONES.delete().where(ZONES.c.id == i))


def _loin(a, b):
    return math.hypot((a["lat"] - b["lat"]) * 111_195, (a["lon"] - b["lon"]) * 111_195 * math.cos(math.radians(a["lat"])))


def enregistrer(z, r, jpeg):
    """Garde les nouvelles alertes. Une alerte déjà connue au même endroit n'est pas répétée, sauf si elle a beaucoup grandi. Renvoie leur nombre."""
    m, n = base._maintenant(), 0
    with _db().begin() as c:
        if r:
            connues = [dict(l._mapping) for l in c.execute(sa.select(ALERTES.c.id, ALERTES.c.type, ALERTES.c.lat, ALERTES.c.lon, ALERTES.c.ha).where(ALERTES.c.zone == z["id"]))]
            for a in r["alertes"]:
                p = [k for k in connues if k["type"] == a["type"] and _loin(k, a) < 350]
                if p and a["ha"] < 1.6 * max(k["ha"] for k in p) + .5:
                    continue
                c.execute(ALERTES.insert().values(zone=z["id"], type=a["type"], lat=a["lat"], lon=a["lon"], ha=a["ha"], trouvee=m, image=r["date"], avant=jpeg(a["avant"]), apres=jpeg(a["apres"]), statut=NOUVELLE))
                n += 1
        c.execute(ZONES.update().where(ZONES.c.id == z["id"]).values(verifie=m, **({"image": r["date"]} if r else {})))
    return n


def alertes(i):
    with _db().connect() as c:
        return [dict(l._mapping) for l in c.execute(sa.select(ALERTES).where(ALERTES.c.zone == i).order_by((ALERTES.c.statut != NOUVELLE), ALERTES.c.trouvee.desc(), ALERTES.c.ha.desc()).limit(60))]


def decider(a, statut, moi, code=None):
    with _db().begin() as c:
        c.execute(ALERTES.update().where(ALERTES.c.id == a["id"]).values(statut=statut, agent=moi["id"], code=code))


def bilan():
    """Vraies et fausses alertes décidées par les agents, par type."""
    with _db().connect() as c:
        return c.execute(sa.select(ALERTES.c.type, ALERTES.c.statut, sa.func.count()).group_by(ALERTES.c.type, ALERTES.c.statut)).all()
