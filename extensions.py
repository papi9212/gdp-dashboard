"""Extensions ouvertes sur demande : l'utilisateur demande, l'administrateur autorise pour un nombre de mois et donne un code, l'utilisateur saisit le code.
Un agent garde l'accès avec son compte. Un visiteur ressaisit son code à chaque visite. Seule l'empreinte du code est enregistrée."""
import calendar
import hashlib
import secrets
import time
from datetime import timedelta

import streamlit as st

import donnees as base

S = st.session_state
sa = base.sa
# page : (nom, icône, résumé, ce qu'elle fait)
CATALOGUE = {"plan_vol": ("Plan de vol automatique", ":material/flight_takeoff:", "Prépare un vol de drone à partir d'une zone dessinée sur la carte.",
                          ("Choisit la hauteur, la direction des lignes et la vitesse.", "Compte les photos, la durée et les batteries.",
                           "Vérifie les aérodromes, la hauteur permise et la distance au pilote.", "Donne les fichiers pour DJI Fly, DJI Pilot 2, Litchi, Mission Planner et Google Earth.")),
             "orthophoto": ("Orthophoto", ":material/auto_awesome_mosaic:", "Assemble les photos d'un vol en une seule grande image, placée sur la carte.",
                            ("Accepte jusqu'à 100 photos, réduites avant l'envoi.", "Corrige l'inclinaison du drone et le relief.", "Dit si le résultat est bon ou à vérifier.",
                             "Envoie l'image vers les outils Maisons, Inondations et Orpaillage.")),
             "surveillance": ("Surveillance par satellite", ":material/satellite_alt:", "Regarde une zone à votre place et vous alerte quand quelque chose change.",
                              ("Compare les images récentes avec la même saison un an plus tôt.", "Repère le terrain mis à nu, la végétation disparue, les zones brûlées et l'eau nouvelle.",
                               "Garde vos zones et les revérifie quand vous ouvrez la page.", "Crée un dossier ou un plan de vol à partir d'une alerte.")),
             "crues_radar": ("Crues par radar", ":material/radar:", "Voit l'eau à travers les nuages et dit quand elle arrive et quand elle se retire.",
                             ("Un passage tous les 12 jours environ, même en pleine saison des pluies.", "Donne le jour du maximum et la surface inondée.",
                              "Montre combien de temps chaque endroit est resté sous l'eau.", "Marche près des fleuves et des champs, pas dans un quartier dense."))}
_meta = sa.MetaData()
DEM = sa.Table("demandes_extension", _meta, sa.Column("id", sa.Integer, primary_key=True, autoincrement=True), sa.Column("extension", sa.String(40), nullable=False),
               sa.Column("agent", sa.String(40)), sa.Column("nom", sa.String(80), nullable=False), sa.Column("organisme", sa.String(80)), sa.Column("contact", sa.String(120)),
               sa.Column("motif", sa.String(500)), sa.Column("quand", sa.DateTime, nullable=False), sa.Column("statut", sa.String(12), nullable=False),
               sa.Column("mois", sa.Integer), sa.Column("code", sa.String(64), index=True), sa.Column("autorise", sa.DateTime), sa.Column("debut", sa.DateTime), sa.Column("fin", sa.DateTime))
ATTENTE, AUTORISEE, ACTIVE, REFUSEE, RETIREE = "En attente", "Autorisée", "Active", "Refusée", "Retirée"
JOURS_CODE = 30        # un code jamais utilisé ne marche plus après ce délai
MAX_ATTENTE = 100      # demandes de visiteurs en attente, pour éviter les envois en masse
_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


@st.cache_resource(show_spinner=False)
def _creer_tables(adresse):
    _meta.create_all(base.moteur())
    return True


def _db():
    _creer_tables(base.secret("DATABASE_URL"))
    return base.moteur()


def _empreinte(code):
    return hashlib.sha256("".join(c for c in (code or "").upper() if c.isalnum()).encode()).hexdigest()


def plus_mois(d, n):
    a, m = divmod(d.month - 1 + n, 12)
    a, m = d.year + a, m + 1
    return d.replace(year=a, month=m, day=min(d.day, calendar.monthrange(a, m)[1]))


def licences():
    """{extension: date de fin} pour la personne connectée ou le code saisi. Relu toutes les 30 secondes : un accès retiré se ferme tout de suite après."""
    a = S.get("agent")
    if a and a["role"] == "admin":
        return {n: None for n in CATALOGUE}
    qui = a["id"] if a else S.get("ext_codes")  # visiteur : un code par extension
    if not qui:
        return {}
    v = S.get("ext_vues")
    if v and v[0] == qui and time.time() - v[1] < 30:
        return v[2]
    try:
        with _db().connect() as c:
            filtre = DEM.c.agent == qui if a else sa.and_(DEM.c.code.in_(qui), DEM.c.agent.is_(None))
            r = {l.extension: l.fin for l in c.execute(sa.select(DEM.c.extension, DEM.c.fin).where(filtre, DEM.c.statut == ACTIVE, DEM.c.fin > base._maintenant()).order_by(DEM.c.fin))}
    except sa.exc.SQLAlchemyError:
        return {}
    S.ext_vues = (qui, time.time(), r)
    return r


def actives():
    return set(licences()) & set(CATALOGUE)


def demande_en_cours(ext):
    """Dernière demande de l'agent connecté, ou None."""
    if not S.get("agent"):
        return None
    with _db().connect() as c:
        l = c.execute(sa.select(DEM).where(DEM.c.agent == S.agent["id"], DEM.c.extension == ext).order_by(DEM.c.id.desc()).limit(1)).first()
    return dict(l._mapping) if l else None


def demander(ext, motif, nom=None, organisme=None, contact=None):
    """Enregistre la demande. False si elle existe déjà ou s'il y a trop de demandes en attente."""
    a = S.get("agent")
    with _db().begin() as c:
        libre = sa.select(sa.func.count()).select_from(DEM).where(DEM.c.statut == ATTENTE, DEM.c.extension == ext)
        if c.scalar(libre.where(DEM.c.agent == a["id"] if a else DEM.c.agent.is_(None))) >= (1 if a else MAX_ATTENTE):
            return False
        c.execute(DEM.insert().values(extension=ext, agent=a["id"] if a else None, nom=(a["nom"] if a else nom).strip()[:80], organisme=((a["brigade"] or base.ROLES[a["role"]]) if a else organisme or "").strip()[:80],
                                      contact=(contact or "").strip()[:120], motif=(motif or "").strip()[:500], quand=base._maintenant(), statut=ATTENTE))
    return True


@st.cache_resource(show_spinner=False)
def _erreurs():
    return []


def saisir(ext, code):
    """Active l'extension si le code est bon. Renvoie la date de fin, « bloque » ou None."""
    e, h, t = _erreurs(), _empreinte(code), time.time()
    e[:] = [x for x in e if t - x < 300]
    if len(e) >= 30 or S.get("ext_essais", (0, 0))[0] >= 5 and t - S.ext_essais[1] < 300:
        return "bloque"
    a, m = S.get("agent"), base._maintenant()
    with _db().begin() as c:
        l = c.execute(sa.select(DEM).where(DEM.c.code == h, DEM.c.extension == ext, DEM.c.agent == a["id"] if a else DEM.c.agent.is_(None))).first()
        fin = l.fin if l and l.statut == ACTIVE and l.fin > m else None
        if l and l.statut == AUTORISEE and m - l.autorise <= timedelta(days=JOURS_CODE):
            fin = plus_mois(m, l.mois)
            if not c.execute(DEM.update().where(DEM.c.id == l.id, DEM.c.statut == AUTORISEE).values(statut=ACTIVE, debut=m, fin=fin)).rowcount:
                fin = c.scalar(sa.select(DEM.c.fin).where(DEM.c.id == l.id))
            base_note = f"Extension activée : {CATALOGUE[ext][0]}, demande {l.id}"
            c.execute(base.ACCES.insert().values(quand=m, agent=a["id"] if a else "visiteur", action=base_note))
    if not fin:
        e.append(t)
        S.ext_essais = (S.get("ext_essais", (0, 0))[0] % 5 + 1, t)
        return None
    S.pop("ext_essais", None)
    S.pop("ext_vues", None)
    if not a:
        S.ext_codes = tuple({*S.get("ext_codes", ()), h})
    return fin


# ---------- Côté administrateur ----------
def toutes():
    with _db().connect() as c:
        return [dict(l._mapping) for l in c.execute(sa.select(DEM).order_by(DEM.c.id.desc()).limit(300))]


def en_attente():
    with _db().connect() as c:
        return c.scalar(sa.select(sa.func.count()).select_from(DEM).where(DEM.c.statut == ATTENTE))


def etat(x):
    m = base._maintenant()
    if x["statut"] == ACTIVE and x["fin"] <= m:
        return "Terminée"
    if x["statut"] == AUTORISEE and m - x["autorise"] > timedelta(days=JOURS_CODE):
        return "Code expiré"
    return "Code à saisir" if x["statut"] == AUTORISEE else x["statut"]


def nouveau_code(x, moi, mois=None):
    """Crée un code, montré une seule fois. Avec un nombre de mois : autorisation. Sans : remplace un code perdu."""
    c_ = "".join(secrets.choice(_ALPHABET) for _ in range(12))
    v = {"code": _empreinte(c_)}
    if mois or x["statut"] == AUTORISEE:
        v |= {"statut": AUTORISEE, "mois": mois or x["mois"], "autorise": base._maintenant(), "debut": None, "fin": None}
    _modifier(x, moi, f"Extension autorisée pour {mois} mois : {x['nom']}" if mois else f"Nouveau code d'extension : {x['nom']}", **v)
    return "-".join(c_[i:i + 4] for i in (0, 4, 8))


def _modifier(x, moi, action, **valeurs):
    with _db().begin() as c:
        c.execute(DEM.update().where(DEM.c.id == x["id"]).values(**valeurs))
        c.execute(base.ACCES.insert().values(quand=base._maintenant(), agent=moi["id"], action=action[:200]))


def refuser(x, moi):
    _modifier(x, moi, f"Extension refusée : {x['nom']}", statut=REFUSEE, code=None)


def retirer(x, moi):
    _modifier(x, moi, f"Extension retirée : {x['nom']}", statut=RETIREE, code=None)


def prolonger(x, moi, mois):
    _modifier(x, moi, f"Extension prolongée de {mois} mois : {x['nom']}", statut=ACTIVE, fin=plus_mois(max(x["fin"], base._maintenant()), mois))


def supprimer(x, moi):
    with _db().begin() as c:
        c.execute(DEM.delete().where(DEM.c.id == x["id"]))
        c.execute(base.ACCES.insert().values(quand=base._maintenant(), agent=moi["id"], action=f"Demande d'extension {x['id']} supprimée"))
