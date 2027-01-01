"""Base de données des signalements, des comptes et des interventions.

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
    sa.Column("statut", sa.String(30), nullable=False), sa.Column("fictif", sa.Boolean, nullable=False), sa.Column("brigade", sa.String(60)),
    sa.Column("touches", sa.Text), sa.Column("reponse", sa.Text))
JOURNAL = sa.Table(
    "journal", _meta, sa.Column("id", sa.Integer, primary_key=True, autoincrement=True), sa.Column("code", sa.String(12), nullable=False),
    sa.Column("quand", sa.DateTime, nullable=False), sa.Column("statut", sa.String(30)), sa.Column("note", sa.Text),
    sa.Column("auteur", sa.String(40)))
AGENTS = sa.Table(
    "agents", _meta, sa.Column("id", sa.String(40), primary_key=True), sa.Column("nom", sa.String(80), nullable=False),
    sa.Column("role", sa.String(20), nullable=False), sa.Column("brigade", sa.String(60)), sa.Column("empreinte", sa.String(200), nullable=False),
    sa.Column("actif", sa.Boolean, nullable=False), sa.Column("provisoire", sa.Boolean, nullable=False), sa.Column("vu", sa.DateTime))
INTER = sa.Table(
    "interventions", _meta, sa.Column("id", sa.Integer, primary_key=True, autoincrement=True), sa.Column("code", sa.String(12), nullable=False),
    sa.Column("quand", sa.DateTime, nullable=False), sa.Column("auteur", sa.String(40), nullable=False), sa.Column("texte", sa.Text),
    sa.Column("surface", sa.Float))
PHOTOS = sa.Table(
    "photos_terrain", _meta, sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
    sa.Column("intervention", sa.Integer, nullable=False), sa.Column("code", sa.String(12), nullable=False), sa.Column("photo", sa.LargeBinary, nullable=False))
RAPPORTS = sa.Table(
    "rapports", _meta, sa.Column("code", sa.String(12), primary_key=True), sa.Column("type", sa.String(20), primary_key=True),
    sa.Column("texte", sa.Text), sa.Column("auteur", sa.String(40)), sa.Column("quand", sa.DateTime))
ACCES = sa.Table(
    "acces", _meta, sa.Column("id", sa.Integer, primary_key=True, autoincrement=True), sa.Column("quand", sa.DateTime, nullable=False),
    sa.Column("agent", sa.String(40), nullable=False), sa.Column("action", sa.String(200), nullable=False))
# Qui a ouvert ou modifié quel dossier. Jamais effacé par l'application, et sans photo, position ni texte libre.
TRACES = sa.Table(
    "traces_dossiers", _meta, sa.Column("id", sa.Integer, primary_key=True, autoincrement=True), sa.Column("quand", sa.DateTime, nullable=False),
    sa.Column("agent", sa.String(40), nullable=False, index=True), sa.Column("code", sa.String(12), nullable=False, index=True), sa.Column("action", sa.String(120), nullable=False))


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
def _moteur(url, tables):  # « tables » : une table ajoutée au code est créée sans attendre un redémarrage
    if url:
        url = url.replace("postgres://", "postgresql://", 1).replace("postgresql://", "postgresql+psycopg://", 1)
        m = sa.create_engine(url, pool_pre_ping=True, pool_size=2, max_overflow=2, pool_recycle=240,
                             connect_args={"connect_timeout": 20, "prepare_threshold": None})  # Neon : base en veille et adresse « pooler »
    else:
        m = sa.create_engine("sqlite:///" + str(Path(tempfile.gettempdir()) / "signalements_demo.db"))
    _meta.create_all(m)
    with m.begin() as c:  # colonnes ajoutées depuis la première version
        for t, col in (("signalements", "brigade VARCHAR(60)"), ("signalements", "touches TEXT"), ("signalements", "reponse TEXT"), ("journal", "auteur VARCHAR(40)")):
            if col.split()[0] not in {x["name"] for x in sa.inspect(c).get_columns(t)}:
                c.execute(sa.text(f"ALTER TABLE {t} ADD COLUMN {col}"))
    return m


def moteur():
    return _moteur(secret("DATABASE_URL"), tuple(sorted(_meta.tables)))


def _maintenant():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def ajouter(lat, lon, lieu, nature, description, indices, photo, annotee, fictif=False, touches=()):
    """Enregistre un signalement et renvoie son code de suivi, ou None si la limite du jour est atteinte."""
    code = "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(10))
    with moteur().begin() as c:
        n = c.scalar(sa.select(sa.func.count()).select_from(SIG).where(SIG.c.recu > _maintenant() - timedelta(days=1)))
        if n >= MAX_PAR_JOUR:
            return None
        c.execute(SIG.insert().values(code=code, recu=_maintenant(), lat=round(lat, 6), lon=round(lon, 6), lieu=(lieu or "")[:200],
                                      nature=nature, description=(description or "")[:1000], indices=json.dumps(indices, ensure_ascii=False),
                                      photo=photo, photo_annotee=annotee, statut=STATUTS[0], fictif=fictif, touches=json.dumps(list(touches), ensure_ascii=False)))
        c.execute(JOURNAL.insert().values(code=code, quand=_maintenant(), statut=STATUTS[0], note="Signalement reçu"))
    return code


def liste():
    """Tous les signalements, sans les photos, du plus récent au plus ancien."""
    cols = [x for x in SIG.c if x.name not in ("photo", "photo_annotee")]
    with moteur().connect() as c:
        return [dict(l._mapping) | {"indices": json.loads(l.indices or "[]"), "touches": ["Eau potable" if t == "Eau de boisson" else t for t in json.loads(l.touches or "[]")]} for l in c.execute(sa.select(*cols).order_by(SIG.c.recu.desc()))]


def photos(code):
    with moteur().connect() as c:
        return c.execute(sa.select(SIG.c.photo, SIG.c.photo_annotee).where(SIG.c.code == code)).first()


def journal(code):
    with moteur().connect() as c:
        return [dict(l._mapping) for l in c.execute(sa.select(JOURNAL).where(JOURNAL.c.code == code).order_by(JOURNAL.c.id))]


def suivre(code):
    """(statut, réponse publique) d'un signalement, ou None : rien d'autre n'est montré."""
    with moteur().connect() as c:
        l = c.execute(sa.select(SIG.c.statut, SIG.c.reponse).where(SIG.c.code == code.strip().upper())).first()
    return tuple(l) if l else None


def repondre(code, texte, auteur):
    """Message lisible par la personne qui a signalé, avec son code."""
    with moteur().begin() as c:
        c.execute(SIG.update().where(SIG.c.code == code).values(reponse=texte[:500] or None))
        _noter(c, code, c.scalar(sa.select(SIG.c.statut).where(SIG.c.code == code)), "Réponse publique enregistrée", auteur)


def bilan():
    """Nombre de signalements par nature et statut, sans position ni date."""
    with moteur().connect() as c:
        return [tuple(l) for l in c.execute(sa.select(SIG.c.nature, SIG.c.statut, SIG.c.fictif, sa.func.count()).group_by(SIG.c.nature, SIG.c.statut, SIG.c.fictif))]


def _noter(c, code, statut, note, auteur, action=None):
    c.execute(JOURNAL.insert().values(code=code, quand=_maintenant(), statut=statut, note=(note or "")[:1000], auteur=auteur))
    _trace(c, code, action or note, auteur)


def _trace(c, code, action, agent):
    c.execute(TRACES.insert().values(quand=_maintenant(), agent=agent, code=code, action=(action or "")[:120]))


def consulter(code, agent, action="Dossier ouvert"):
    with moteur().begin() as c:
        _trace(c, code, action, agent)


def traces(code="", agent=None, n=300):
    """Dernières traces, du plus récent au plus ancien."""
    q = sa.select(TRACES).order_by(TRACES.c.id.desc()).limit(n)
    if code:
        q = q.where(TRACES.c.code == code.strip().upper())
    if agent:
        q = q.where(TRACES.c.agent == agent)
    with moteur().connect() as c:
        return [dict(l._mapping) for l in c.execute(q)]


def changer(code, statut, note, auteur):
    with moteur().begin() as c:
        c.execute(SIG.update().where(SIG.c.code == code).values(statut=statut))
        _noter(c, code, statut, note, auteur, f"Statut changé : {statut}")


def confier(code, brigade, auteur):
    with moteur().begin() as c:
        c.execute(SIG.update().where(SIG.c.code == code).values(brigade=brigade))
        _noter(c, code, c.scalar(sa.select(SIG.c.statut).where(SIG.c.code == code)),
               f"Dossier confié à la brigade {brigade}" if brigade else "Dossier retiré à la brigade", auteur)


def intervenir(code, texte, surface, images, auteur):
    """Compte rendu d'une visite : commentaire, surface estimée (ha) et photos."""
    with moteur().begin() as c:
        n = c.execute(INTER.insert().values(code=code, quand=_maintenant(), auteur=auteur, texte=(texte or "")[:2000], surface=surface)).inserted_primary_key[0]
        for im in images:
            c.execute(PHOTOS.insert().values(intervention=n, code=code, photo=im))
        _noter(c, code, c.scalar(sa.select(SIG.c.statut).where(SIG.c.code == code)), f"Intervention ajoutée ({len(images)} photo(s))", auteur)


def interventions(code):
    with moteur().connect() as c:
        r = [dict(l._mapping) | {"photos": []} for l in c.execute(sa.select(INTER).where(INTER.c.code == code).order_by(INTER.c.quand.desc()))]
        d = {x["id"]: x for x in r}
        for l in c.execute(sa.select(PHOTOS.c.intervention, PHOTOS.c.photo).where(PHOTOS.c.code == code).order_by(PHOTOS.c.id)):
            if l.intervention in d:
                d[l.intervention]["photos"].append(l.photo)
        return r


def ecrire_rapport(code, genre, texte, auteur):
    v = dict(texte=texte[:5000], auteur=auteur, quand=_maintenant())
    with moteur().begin() as c:
        if not c.execute(RAPPORTS.update().where(RAPPORTS.c.code == code, RAPPORTS.c.type == genre).values(**v)).rowcount:
            c.execute(RAPPORTS.insert().values(code=code, type=genre, **v))
        _noter(c, code, c.scalar(sa.select(SIG.c.statut).where(SIG.c.code == code)), f"Rapport {genre} enregistré", auteur)


def rapports(code):
    with moteur().connect() as c:
        return {l.type: dict(l._mapping) for l in c.execute(sa.select(RAPPORTS).where(RAPPORTS.c.code == code))}


def supprimer(code, auteur):
    with moteur().begin() as c:
        for t in (JOURNAL, PHOTOS, INTER, RAPPORTS, SIG):
            c.execute(t.delete().where(t.c.code == code))
        c.execute(ACCES.insert().values(quand=_maintenant(), agent=auteur, action=f"Dossier {code} supprimé"))
        _trace(c, code, "Dossier supprimé", auteur)


# ---------- Comptes ----------
ROLES = {"admin": "Administrateur", "ministere": "Ministère", "brigade": "Brigade d'intervention"}
ADMIN = "admin"  # compte de départ, ouvert par le secret MOT_DE_PASSE_AGENT


def empreinte(mdp):
    sel = secrets.token_bytes(16)
    return sel.hex() + "$" + hashlib.scrypt(mdp.encode(), salt=sel, n=2**14, r=8, p=1).hex()


def _correct(mdp, e):
    sel, h = e.split("$")
    return hmac.compare_digest(hashlib.scrypt(mdp.encode(), salt=bytes.fromhex(sel), n=2**14, r=8, p=1).hex(), h)


def verifier(compte, mdp):
    return _correct(mdp, compte["empreinte"])


def provisoire():
    """Mot de passe provisoire, facile à recopier."""
    return "-".join("".join(secrets.choice("abcdefghjkmnpqrstuvwxyz23456789") for _ in range(4)) for _ in range(3))


def tracer(agent, action):
    with moteur().begin() as c:
        c.execute(ACCES.insert().values(quand=_maintenant(), agent=agent, action=action[:200]))


def acces(n=100):
    with moteur().connect() as c:
        return [dict(l._mapping) for l in c.execute(sa.select(ACCES).order_by(ACCES.c.id.desc()).limit(n))]


def agent(ident):
    """Compte actif, ou None. Relu à chaque page : un compte désactivé perd l'accès tout de suite."""
    if ident == ADMIN:
        s = secret("MOT_DE_PASSE_AGENT")
        return {"id": ADMIN, "nom": "Administrateur", "role": "admin", "brigade": None, "provisoire": False, "actif": True,
                "jeton": hashlib.sha256(s.encode()).hexdigest()} if s else None
    with moteur().connect() as c:
        l = c.execute(sa.select(AGENTS).where(AGENTS.c.id == ident, AGENTS.c.actif)).first()
    return dict(l._mapping) | {"jeton": l.empreinte} if l else None


def agents():
    with moteur().connect() as c:
        return [dict(l._mapping) for l in c.execute(sa.select(AGENTS).order_by(AGENTS.c.id))]


def brigades():
    return sorted({a["brigade"] for a in agents() if a["brigade"]})


def creer_agent(ident, nom, role, brigade, par):
    """Crée un compte et renvoie son mot de passe provisoire, ou None si l'identifiant existe déjà."""
    if ident == ADMIN:
        return None
    mdp = provisoire()
    try:
        with moteur().begin() as c:
            c.execute(AGENTS.insert().values(id=ident, nom=nom[:80], role=role, brigade=brigade, empreinte=empreinte(mdp), actif=True, provisoire=True))
    except sa.exc.IntegrityError:
        return None
    tracer(par, f"Compte {ident} créé ({ROLES[role]})")
    return mdp


def modifier_agent(ident, par, action, **valeurs):
    with moteur().begin() as c:
        c.execute(AGENTS.update().where(AGENTS.c.id == ident).values(**valeurs))
    tracer(par, action)


@st.cache_resource(show_spinner=False)
def _essais():
    return {}


_LEURRE = empreinte(secrets.token_hex(8))


def connecter(ident, mdp):
    """(compte, 'ok'), (None, 'faux') ou (None, 'bloque') : cinq erreurs sur un identifiant le bloquent cinq minutes."""
    essais, ident = _essais(), ident.strip().lower()[:40]
    n, fin = essais.get(ident, (0, 0))
    if time.time() < fin:
        return None, "bloque"
    a = agent(ident)
    if ident == ADMIN and a:
        ok = hmac.compare_digest(hashlib.sha256(mdp.encode()).hexdigest(), a["jeton"])
    else:
        ok = _correct(mdp, a["empreinte"] if a else _LEURRE) and a is not None
    if ok:
        essais.pop(ident, None)
        tracer(ident, "Connexion")
        if ident != ADMIN:
            with moteur().begin() as c:
                c.execute(AGENTS.update().where(AGENTS.c.id == ident).values(vu=_maintenant()))
        return a, "ok"
    if len(essais) > 2000:
        essais.clear()
    essais[ident] = (0, time.time() + 300) if n + 1 >= 5 else (n + 1, 0)
    if n + 1 >= 5:
        if a:
            tracer(ident, "Compte bloqué cinq minutes après cinq erreurs")
        return None, "bloque"
    return None, "faux"
