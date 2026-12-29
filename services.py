"""Qui suit quoi : chaque service de terrain voit seulement ses propres sujets. Le ministère et l'administrateur voient tout."""
import importlib
import unicodedata

import donnees as base
import territoire

importlib.reload(territoire)  # l'hébergeur garde l'ancien fichier en mémoire après une mise à jour

ORPAILLAGE = ("Puits ou trous", "Dragues ou machines", "Eau trouble ou poissons morts", "Produits chimiques", "Machines ou matériel", "Pollution de l'eau")
FORET = ("Arbres coupés", "Feu de brousse")
EAU = ("Inondation", "Avancée de la mer")
_MER = ("Mer et eau", "Mer, autre côte")
# rôle : nom, sujets des signalements, outils du menu, thèmes de « Suivi dans le temps », phrase d'accueil
SERVICES = {
    "brigade": ("Agents de sécurité", ORPAILLAGE, ["orpaillage_vue"], (), "Tous les sites d'orpaillage signalés."),
    "eaux_forets": ("Eaux et Forêts", FORET, ["suivi", "bois"], ("Forêt",), "Les coupes de bois et les feux de brousse signalés."),
    "cadastre": ("Cadastre", EAU, ["suivi", "maisons", "inondations", "mer"], ("Maisons", "Inondations", *_MER), "Les inondations et l'avancée de la mer signalées. Les maisons et l'impôt foncier sont dans le menu."),
    "inondation": ("Service inondation", EAU, ["suivi", "inondations", "mer"], ("Inondations", *_MER), "Les inondations et l'avancée de la mer signalées.")}
TERRAIN = tuple(SERVICES)
base.ROLES.update({"brigade": "Agent de sécurité (orpaillage)", "eaux_forets": "Eaux et Forêts (forêt)", "cadastre": "Cadastre (maisons, eau)", "inondation": "Service inondation (eau, mer)"})


def voit(moi, x):
    """Un agent de terrain voit seulement ses sujets. Un sujet que personne ne suit (« Autre ») est vu par l'équipe choisie par le ministère."""
    if moi["role"] not in SERVICES or x["nature"] in SERVICES[moi["role"]][1]:
        return True
    return not services_pour(x["nature"]) and bool(moi["brigade"] and x["brigade"] == moi["brigade"])


def equipe_de(role, brigade=None):
    """Équipe inscrite sur le compte : la brigade, ou le nom du service."""
    return brigade if role == "brigade" else SERVICES[role][0] if role in SERVICES else None


def equipes(nature):
    """Équipes existantes qui suivent ce sujet ; toutes si personne ne le suit (« Autre »)."""
    tous = [a for a in base.agents() if a["brigade"] and a["actif"]]
    bons = [a for a in tous if nature in SERVICES.get(a["role"], ("", ()))[1]]
    return sorted({a["brigade"] for a in (bons if any(nature in s[1] for s in SERVICES.values()) else tous)})


def services_pour(nature):
    return " ou ".join(s[0] for s in SERVICES.values() if nature in s[1])


def themes(role):
    """Thèmes de suivi ouverts à ce rôle, ou None s'ils le sont tous."""
    return SERVICES[role][3] if role in SERVICES else None


def simple(t):
    return "".join(c for c in unicodedata.normalize("NFD", (t or "").lower()) if not unicodedata.combining(c)).strip()
