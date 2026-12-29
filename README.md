# Applications de la thèse (ESP/UCAD)

**Version regroupée :** `streamlit run application.py`. Un accueil et un menu pour les quatre outils, un curseur avant / après,
le tracé de terrains, des exemples et des rapports PDF. Pages dans `vues/`, éléments communs dans `commun.py`.
Les images du dossier `exemples/` viennent de Google Earth, sauf la vignette « Orpaillage », qui est un dessin.

Les fichiers séparés ci-dessous restent utilisables.

Quatre prototypes Streamlit :

| Application | Fichier principal | Modèle |
|---|---|---|
| Avancée de la mer | `avancee_mer.py` | U-Net ResNet34, terre / eau |
| Occupation du sol | `occupation_sol.py` | U-Net, 5 classes |
| Orpaillage illégal | `orpaillage.py` | YOLOv9 (GELAN-C) |
| Bâti et impôt foncier | `bati_impots.py` | U-Net ResNet34, bâti / non bâti |

Lancer sur un ordinateur : `pip install -r requirements.txt`, puis `streamlit run avancee_mer.py`.

Modèle d'orpaillage : code d'entraînement [YOLOv9](https://github.com/WongKinYiu/yolov9), sous licence GPL-3.0.

## Signalements

Pages `vues/signaler.py` et `vues/agent.py`, base dans `base.py`. Réglages à mettre dans les secrets de Streamlit, jamais dans le code :

- `MOT_DE_PASSE_AGENT` : mot de passe du compte `admin`, qui crée les comptes des agents. Sans lui, l'espace agent est fermé.
- `DATABASE_URL` : base PostgreSQL permanente. Sans elle, la base est temporaire et s'efface au redémarrage.
- `DESTINATAIRE` : nom de l'organisme qui reçoit vraiment les signalements. Sans lui, la page publique affiche « Version de démonstration ».

### Comptes

| Accès | Peut faire |
|---|---|
| Administrateur (`admin`) | Créer, désactiver et réinitialiser les comptes, voir l'activité, supprimer un dossier |
| Ministère | Voir tous les sites, les confier à une brigade, clore un dossier, écrire le rapport du ministère |
| Brigade | Voir seulement les sites de sa brigade, ajouter interventions, photos et surfaces, écrire le rapport de la brigade |

Organisation inspirée de l'outil de Pixstart pour la Côte d'Ivoire (accès ministère et accès brigade). Le code est original.
Mots de passe hachés avec scrypt ; mot de passe provisoire à changer à la première connexion ; blocage de cinq minutes après cinq erreurs.
Fichiers : `donnees.py` (données et comptes), `gestion_comptes.py`, `dossiers.py`, `vues/agent.py`.

### Coupe de bois

`vegetation.py` : indice vert-rouge (végétation si vert > rouge), puis deuxième avis du modèle `sol.onnx`. Deux coupes de test en Inde : IoU 0,68 et 0,94.
Images d'exemple `foret_avant.png` et `foret_apres.png` tirées de [IndiaForestChange-S2](https://github.com/Hi-na-2004/IndiaForestChange-S2) (code MIT ; contient des données Copernicus Sentinel modifiées, 2023-2026).

### Adaptation au Sénégal

`territoire.py` : régions (limites simplifiées de Natural Earth, `regions.json`), natures de signalement, service proposé et règle de priorité.
`parcelles.py` : contrôle parcelle par parcelle (GeoTIFF et GeoJSON en EPSG:4326, champs `nicad` et `statut`). `exemples/parcelles_fictives.geojson` est entièrement inventé.

### Inondations

`modeles/inondation.onnx` : modèle `mer.onnx` réentraîné sur le jeu « Flood Area Segmentation » (Kaggle, faizalkarim, 290 images ; licence à vérifier avant tout usage commercial) et sur une partie de l'orthophoto de Yeumbeul.
Images en double écartées entre entraînement (188), validation (36) et test (66). IoU de test : 0,72. Aucune de ces images n'est dans le dépôt.

### Suivi dans le temps

`vues/suivi.py` et `evolution.py` : 2 à 8 images datées d'un même lieu, courbe, carte des changements par période, fichier de suivi (CSV) à recharger plus tard.
Un agent connecté peut enregistrer le lieu (table `lieux_suivis`) ; une brigade voit seulement ses lieux.

### Marges d'erreur

`mesures.py` réunit les marges mesurées, affichées dans `vues/fiabilite.py`. Bruit : écart-type de la part mesurée sur 8 variantes d'une même image (lumière, teinte, cadrage, compression), puis 1,96 x racine(2) x écart-type.
Harmoniser les couleurs entre deux dates a été essayé et rejeté : cela effaçait une vraie coupe de bois (IoU de 0,94 à 0).

### Réentraînement du 29 décembre 2026

| Fichier | Usage | Données |
|---|---|---|
| `sol6.onnx` | Page « Occupation du sol », six classes | OpenEarthMap : 156 images de six villes africaines et 99 images avec de l'eau ; Accra gardée pour le test |
| `mer_autres.onnx` | Page « Avancée de la mer », autre côte | `mer.onnx` réentraîné sur Saint-Louis et OpenEarthMap |
| `inondation_haut.onnx` | Page « Inondations », vue d'en haut | `inondation.onnx` réentraîné sur Flood Area Segmentation, Yeumbeul, OpenEarthMap et des images de Dakar sans eau |

`sol.onnx` (cinq classes) sert encore de deuxième avis pour la coupe de bois. Maisons et orpaillage : des modèles réentraînés ont été testés et rejetés, car moins bons à Médina Gounass ou en validation.
OpenEarthMap : Xia et al., WACV 2023, https://zenodo.org/records/7223446 ; annotations en partie sous licence CC BY-NC-SA 4.0, donc usage non commercial.
