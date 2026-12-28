"""Marges d'erreur mesurées. Tout chiffre affiché dans l'application comme score ou marge vient d'ici."""

# Changement minimal détectable, en points : 1,96 x racine(2) x écart-type de la part mesurée quand la MÊME image
# change seulement de lumière, de teinte, de cadrage (quelques pixels) et de compression. 8 variantes par image.
BRUIT = {"Maisons": 22, "Mer et eau": 16, "Inondations": 17, "Forêt": 23}
IMAGES_BRUIT = {"Maisons": 2, "Mer et eau": 3, "Inondations": 9, "Forêt": 4}

# Part inondée : écart entre le modèle et la vérité, sur 66 photos de test
MARGE_INONDATION = 20

FIABILITE = [
    {"Outil": "Inondations", "Testé sur": "66 photos jamais vues, plusieurs pays", "Résultat": "IoU 0,72", "Marge (95 %)": "0,67 à 0,76",
     "À retenir": "Une photo sur cinq a un IoU sous 0,5. Ne vaut pas pour Dakar : voir la ligne suivante."},
    {"Outil": "Inondations à Dakar", "Testé sur": "1 orthophoto de Médina Gounass, jamais vue", "Résultat": "IoU 0,09", "Marge (95 %)": "Impossible avec une image",
     "À retenir": "Échec : une route sèche est prise pour de l'eau et un étang sur deux est manqué. Référence annotée approximative."},
    {"Outil": "Maisons", "Testé sur": "1 orthophoto de Yeumbeul", "Résultat": "IoU 0,46 (satellite), 0,50 (drone)", "Marge (95 %)": "Impossible avec une image",
     "À retenir": "Trouve presque tout le bâti, mais voit du bâti là où il n'y en a pas."},
    {"Outil": "Maisons", "Testé sur": "1 orthophoto de Médina Gounass, jamais vue", "Résultat": "IoU 0,69 (satellite)", "Marge (95 %)": "Impossible avec une image",
     "À retenir": "Environ un tiers des rues est vu bâti. Référence annotée approximative."},
    {"Outil": "Statut d'une parcelle", "Testé sur": "500 carrés de Yeumbeul", "Résultat": "« Non bâti » juste à 96 %, « Bâti » juste à 70 %", "Marge (95 %)": "Impossible avec une image",
     "À retenir": "39 % des carrés vides sont vus bâtis en mode satellite, 25 % en mode drone."},
    {"Outil": "Coupe de bois", "Testé sur": "2 coupes en Inde", "Résultat": "IoU 0,68 et 0,94", "Marge (95 %)": "Impossible avec deux cas",
     "À retenir": "Réglages choisis sur ces mêmes images : résultat optimiste."},
    {"Outil": "Orpaillage", "Testé sur": "Validation de l'entraînement", "Résultat": "4 indices trouvés sur 10", "Marge (95 %)": "Non calculée",
     "À retenir": "Le score affiché n'est pas une probabilité : un dessin a obtenu 94 sur 100."},
    {"Outil": "Avancée de la mer", "Testé sur": "9 morceaux de validation, Saint-Louis", "Résultat": "IoU moyen 0,92", "Marge (95 %)": "Non calculée",
     "À retenir": "Résultat optimiste : ces morceaux viennent des mêmes images que l'entraînement. Aucun test indépendant."},
    {"Outil": "Occupation du sol", "Testé sur": "Aucun test au Sénégal", "Résultat": "Inconnu", "Marge (95 %)": "Inconnue", "À retenir": "Modèle appris en Allemagne."},
]
