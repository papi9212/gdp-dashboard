"""Marges d'erreur mesurées. Tout chiffre affiché dans l'application comme score ou marge vient d'ici."""

# Changement minimal détectable, en points : 1,96 x racine(2) x écart-type de la part mesurée quand la MÊME image
# change seulement de lumière, de teinte, de cadrage (quelques pixels) et de compression. 8 variantes par image.
BRUIT = {"Maisons": 22, "Mer et eau": 16, "Mer, autre côte": 5, "Inondations": 14, "Forêt": 23}
IMAGES_BRUIT = {"Maisons": 2, "Mer et eau": 3, "Mer, autre côte": 3, "Inondations": 9, "Forêt": 4}

# Part inondée : écart entre le modèle et la vérité, sur 66 photos de test
MARGE_INONDATION = 20

FIABILITE = [
    {"Outil": "Inondations", "Testé sur": "66 photos jamais vues, plusieurs pays", "Résultat": "IoU 0,72", "Marge (95 %)": "0,67 à 0,76",
     "À retenir": "Une photo sur cinq a un IoU sous 0,5. Ne vaut pas pour Dakar : voir la ligne suivante."},
    {"Outil": "Inondations à Dakar", "Testé sur": "1 orthophoto de Médina Gounass, étangs seulement", "Résultat": "IoU 0,14 (0,12 avant)", "Marge (95 %)": "Impossible avec une image",
     "À retenir": "Échec : une route sèche est encore prise pour de l'eau, mais deux fois moins qu'avant le réentraînement. Référence approximative."},
    {"Outil": "Inondations à Yeumbeul", "Testé sur": "1 partie d'orthophoto, vue d'en haut", "Résultat": "IoU 0,41", "Marge (95 %)": "Impossible avec une image",
     "À retenir": "55 % de l'eau annoncée est vraie, 61 % de l'eau libre est trouvée."},
    {"Outil": "Maisons", "Testé sur": "1 orthophoto de Yeumbeul", "Résultat": "IoU 0,46 (satellite), 0,50 (drone)", "Marge (95 %)": "Impossible avec une image",
     "À retenir": "Trouve presque tout le bâti, mais voit du bâti là où il n'y en a pas."},
    {"Outil": "Maisons", "Testé sur": "1 orthophoto de Médina Gounass, jamais vue", "Résultat": "IoU 0,69 (satellite)", "Marge (95 %)": "Impossible avec une image",
     "À retenir": "Environ un tiers des rues est vu bâti. Référence annotée approximative."},
    {"Outil": "Statut d'une parcelle", "Testé sur": "500 carrés de Yeumbeul", "Résultat": "« Non bâti » juste à 96 %, « Bâti » juste à 70 %", "Marge (95 %)": "Impossible avec une image",
     "À retenir": "39 % des carrés vides sont vus bâtis en mode satellite, 25 % en mode drone."},
    {"Outil": "Maisons nouvelles", "Testé sur": "Tivaouane Peulh, avant 02/2023 à 05/2026 : 64 maisons tirées de la liste", "Résultat": "63 sur 64 sont de vrais changements", "Marge (95 %)": "92 à 100 %",
     "À retenir": "Quartier en construction, sur du sable : cas favorable. Vérifié à l'œil sur l'image, pas sur place. Les chantiers sans toit sont souvent manqués."},
    {"Outil": "Maisons nouvelles, quartier dense", "Testé sur": "Keur Massar, 10/2020 à 05/2026", "Résultat": "Environ 3 sur 4 justes", "Marge (95 %)": "Non calculée",
     "À retenir": "Un toit repeint ou une rue dégagée trompe l'outil."},
    {"Outil": "Maisons enlevées, redevenues terrain", "Testé sur": "Tivaouane Peulh avec les dates inversées : 381 maisons absentes de l'image ancienne", "Résultat": "Environ 6 sur 10 retrouvées", "Marge (95 %)": "Non calculée",
     "À retenir": "Réglé sur ces mêmes images. Dans le vrai sens, 7 cas signalés dans 4 quartiers : 5 plausibles à l'œil, 1 douteux, 1 faux (un camion). Murs restés debout et terrains envahis de buissons sont souvent manqués."},
    {"Outil": "Inondations dans le temps (satellite)", "Testé sur": "8 lieux du Sénégal, 2017 à 2026, à l'œil seulement", "Résultat": "Fleuve, lagune et bassins bien suivis ; pas d'eau inventée à Kaolack", "Marge (95 %)": "Non calculée",
     "À retenir": "La crue d'octobre 2024 ressort à Bakel et à Matam. Rien n'a été vérifié au sol. L'eau de moins de 500 m², dans les rues ou sous les plantes, n'est pas vue."},
    {"Outil": "Crues par radar", "Testé sur": "Comparé à 11 images Sentinel-2 prises à 2 jours près", "Résultat": "IoU 0,92 à Saint-Louis, 0,77 à Bakel, 0,69 à Matam", "Marge (95 %)": "Non calculée",
     "À retenir": "Seuils réglés sur ces mêmes images, et la référence est aussi un calcul, pas une mesure au sol. Échec dans les quartiers denses de Dakar (IoU 0,15 à 0,23)."},
    {"Outil": "Coupe de bois", "Testé sur": "2 coupes en Inde", "Résultat": "IoU 0,68 et 0,94", "Marge (95 %)": "Impossible avec deux cas",
     "À retenir": "Réglages choisis sur ces mêmes images : résultat optimiste."},
    {"Outil": "Orpaillage", "Testé sur": "20 photos de test, sans doublon", "Résultat": "Précision 64 %, rappel 32 %", "Marge (95 %)": "Précision 41 à 86 %, rappel 17 à 45 %",
     "À retenir": "Deux alertes sur trois sont justes, deux indices sur trois sont manqués. Le score affiché n'est pas une probabilité."},
    {"Outil": "Orpaillage, site ou non", "Testé sur": "45 photos de sites au Ghana, 100 d'engins ordinaires, 70 d'inondations", "Résultat": "Sites repérés : 33 sur 45 (22 avec l'ancien réglage)", "Marge (95 %)": "Sites : 59 à 84 %",
     "À retenir": "Fausses alertes : 35 engins sur 100 (61 avant) et 5 inondations sur 70 (46 avant). Images de mêmes sources que l'entraînement, aucune du Sénégal : résultat optimiste."},
    {"Outil": "Mer, Saint-Louis", "Testé sur": "9 morceaux de validation, Saint-Louis", "Résultat": "IoU moyen 0,92", "Marge (95 %)": "Non calculée",
     "À retenir": "Résultat optimiste : ces morceaux viennent des mêmes images que l'entraînement. Aucun test indépendant."},
    {"Outil": "Mer, autre côte", "Testé sur": "12 images, quatre régions jamais vues", "Résultat": "IoU 0,41 (0,24 avec l'ancien modèle)", "Marge (95 %)": "Non calculée",
     "À retenir": "L'eau annoncée est juste à 82 %, mais plus de la moitié de l'eau est manquée."},
    {"Outil": "Occupation du sol", "Testé sur": "27 images d'Accra, jamais vues", "Résultat": "83 % des pixels justes en trois groupes (68 % avant)", "Marge (95 %)": "Non calculée",
     "À retenir": "Six classes. Bâtiments : IoU 0,50. Le sol nu n'est presque jamais reconnu. Aucun score au Sénégal."},
    {"Outil": "Surveillance par satellite", "Testé sur": "19 lieux du Sénégal, images Sentinel-2 réelles", "Résultat": "Pas de score : alertes regardées à l'œil", "Marge (95 %)": "Non calculée",
     "À retenir": "Repère bien les nouvelles zones minières et les grands chantiers. Se trompe souvent dans les champs, comme près de Kaffrine. Aucune vérification au sol."},
]
