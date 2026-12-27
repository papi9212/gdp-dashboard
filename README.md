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

- `MOT_DE_PASSE_AGENT` : ouvre l'espace agent (fermé sans lui).
- `DATABASE_URL` : base PostgreSQL permanente. Sans elle, la base est temporaire et s'efface au redémarrage.
- `DESTINATAIRE` : nom de l'organisme qui reçoit vraiment les signalements. Sans lui, la page publique affiche « Version de démonstration ».
