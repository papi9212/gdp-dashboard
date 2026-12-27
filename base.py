"""Base de données des signalements.

DATABASE_URL (PostgreSQL) dans les secrets de Streamlit : les signalements sont conservés.
Sans elle : base temporaire de démonstration, effacée à chaque redémarrage.
Aucune identité, adresse IP ou position de la personne qui signale n'est enregistrée.
"""
import hashlib
import hmac
import json
import secrets
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import sqlalchemy as sa
import streamlit as st

STATUTS = ["Nouveau", "En vérification", "Confirmé", "Traité", "Rejeté"]
MAX_PAR_JOUR = 300
_meta = sa.MetaData()
SIG = sa.Table(
    "signalements", _meta,
    sa.Column("code", sa.String(12), primary_key=True), sa.Column("recu", sa.DateTime, nullable=False),
    sa.Column("lat", sa.Float, nullable=False), sa.Column("lon", sa.Float, nullable=False), sa.Column("lieu", sa.String(200)),
    sa.Column("nature", sa.String(80)), sa.Column("description", sa.Text), sa.Column("indices", sa.Text),
    sa.Column("photo", sa.LargeBinary, nullable=False), sa.Column("photo_annotee", sa.LargeBinary),
    sa.Column("statut", sa.String(30), nullable=False), sa.Column("fictif", sa.Boolean, nullable=False))
JOURNAL = sa.Table(
    "journal", _meta, sa.Column("id", sa.Integer, primary_key=True, autoincrement=True), sa.Column("code", sa.String(12), nullable=False),
    sa.Column("quand", sa.DateTime, nullable=False), sa.Column("statut", sa.String(30)), sa.Column("note", sa.Text))


def secret(nom):
    try:
        return str(st.secrets.get(nom) or "")
    except Exception:  # aucun fichier de secrets
        return ""


def permanente():
    return bool(secret("DATABASE_URL"))


def destinataire():
    """Organisme qui reçoit réellement les signalements ; vide tant qu'il n'y en a pas."""
    return secret("DESTINATAIRE")


@st.cache_resource(show_spinner=False)
def _moteur(url):
    if url:
        url = url.replace("postgres://", "postgresql://", 1).replace("postgresql://", "postgresql+psycopg://", 1)
        m = sa.create_engine(url, pool_pre_ping=True, pool_size=2, max_overflow=2, connect_args={"connect_timeout": 10})
    else:
        m = sa.create_engine("sqlite:///" + str(Path(tempfile.gettempdir()) / "signalements_demo.db"))
    _meta.create_all(m)
    return m


def moteur():
    return _moteur(secret("DATABASE_URL"))


def _maintenant():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def ajouter(lat, lon, lieu, nature, description, indices, photo, annotee, fictif=False):
    """Enregistre un signalement et renvoie son code de suivi, ou None si la limite du jour est atteinte."""
    code = "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(10))
    with moteur().begin() as c:
        n = c.scalar(sa.select(sa.func.count()).select_from(SIG).where(SIG.c.recu > _maintenant() - timedelta(days=1)))
        if n >= MAX_PAR_JOUR:
            return None
        c.execute(SIG.insert().values(code=code, recu=_maintenant(), lat=round(lat, 6), lon=round(lon, 6), lieu=(lieu or "")[:200],
                                      nature=nature, description=(description or "")[:1000], indices=json.dumps(indices, ensure_ascii=False),
                                      photo=photo, photo_annotee=annotee, statut=STATUTS[0], fictif=fictif))
        c.execute(JOURNAL.insert().values(code=code, quand=_maintenant(), statut=STATUTS[0], note="Signalement reçu"))
    return code


def liste():
    """Tous les signalements, sans les photos, du plus récent au plus ancien."""
    cols = [x for x in SIG.c if x.name not in ("photo", "photo_annotee")]
    with moteur().connect() as c:
        return [dict(l._mapping) | {"indices": json.loads(l.indices or "[]")} for l in c.execute(sa.select(*cols).order_by(SIG.c.recu.desc()))]


def photos(code):
    with moteur().connect() as c:
        return c.execute(sa.select(SIG.c.photo, SIG.c.photo_annotee).where(SIG.c.code == code)).first()


def journal(code):
    with moteur().connect() as c:
        return [dict(l._mapping) for l in c.execute(sa.select(JOURNAL).where(JOURNAL.c.code == code).order_by(JOURNAL.c.id))]


def suivre(code):
    """Statut public d'un signalement : rien d'autre n'est montré."""
    with moteur().connect() as c:
        return c.scalar(sa.select(SIG.c.statut).where(SIG.c.code == code.strip().upper()))


def changer(code, statut, note):
    with moteur().begin() as c:
        c.execute(SIG.update().where(SIG.c.code == code).values(statut=statut))
        c.execute(JOURNAL.insert().values(code=code, quand=_maintenant(), statut=statut, note=(note or "")[:1000]))


def supprimer(code):
    with moteur().begin() as c:
        c.execute(JOURNAL.delete().where(JOURNAL.c.code == code))
        c.execute(SIG.delete().where(SIG.c.code == code))


@st.cache_resource(show_spinner=False)
def _essais():
    return {"n": 0, "bloque": 0.0}


def verifier_mot_de_passe(saisi):
    """'ok', 'faux' ou 'bloque' (cinq erreurs : attente de cinq minutes pour tout le monde)."""
    e = _essais()
    if time.time() < e["bloque"]:
        return "bloque"
    h = lambda x: hashlib.sha256(x.encode()).digest()
    if hmac.compare_digest(h(saisi), h(secret("MOT_DE_PASSE_AGENT"))):
        e["n"] = 0
        return "ok"
    e["n"] += 1
    if e["n"] >= 5:
        e.update(n=0, bloque=time.time() + 300)
        return "bloque"
    return "faux"
