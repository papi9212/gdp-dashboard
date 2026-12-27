# Applications de la thèse (ESP/UCAD)

Quatre prototypes Streamlit :

| Application | Fichier principal | Modèle |
|---|---|---|
| Avancée de la mer | `avancee_mer.py` | U-Net ResNet34, terre / eau |
| Occupation du sol | `occupation_sol.py` | U-Net, 5 classes |
| Orpaillage illégal | `orpaillage.py` | YOLOv9 (GELAN-C) |
| Bâti et impôt foncier | `bati_impots.py` | U-Net ResNet34, bâti / non bâti |

Lancer sur un ordinateur : `pip install -r requirements.txt`, puis `streamlit run avancee_mer.py`.

Modèle d'orpaillage : code d'entraînement [YOLOv9](https://github.com/WongKinYiu/yolov9), sous licence GPL-3.0.
