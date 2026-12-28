"""Perte de végétation entre deux dates : indice vert-rouge, puis avis du modèle d'occupation du sol."""
import numpy as np
from PIL import Image
from scipy import ndimage

from commun import analyser


def verdure(image):
    """Vrai où la végétation est verte : indice (vert - rouge) / (vert + rouge) supérieur à zéro."""
    s = max(1.5, max(image.shape) / 500)
    r, g = (ndimage.gaussian_filter(image[..., i].astype("float32"), s) for i in (0, 1))
    return g > r


def _nettoyer(m, minimum):
    p = max(1, round(max(m.shape) / 400))
    m = ndimage.binary_closing(ndimage.binary_opening(m, iterations=p), iterations=2 * p)
    num, n = ndimage.label(m)
    t = np.bincount(num.ravel(), minlength=n + 1)
    t[0] = 0
    return (t >= minimum)[num]


def pertes(i1, i2, part_min=0.0005):
    """(végétation avant, végétation après, zones perdues), sans les très petites zones."""
    v1, v2 = verdure(i1), verdure(i2)
    return v1, v2, _nettoyer(v1 & ~v2, part_min * v1.size)


def _sol(image):
    h, w = image.shape[:2]
    k = max(1, 900 / max(h, w))  # le modèle lit mal les très petites images
    c = analyser("sol.onnx", np.array(Image.fromarray(image).resize((round(w * k), round(h * k)), 3)) if k > 1 else image)
    return np.array(Image.fromarray(c.astype("uint8")).resize((w, h), 0))


def avis_modele(i1, i2):
    """Vrai où le modèle d'occupation du sol change de classe entre les deux dates."""
    return _sol(i1) != _sol(i2)


def zones(perte, modele):
    """Zones de la plus grande à la plus petite : surface en pixels, centre, part confirmée par le modèle."""
    num, n = ndimage.label(perte)
    r = []
    for i, b in enumerate(ndimage.find_objects(num), 1):
        z = num[b] == i
        y, x = ndimage.center_of_mass(z)
        r.append({"pixels": int(z.sum()), "x": x + b[1].start, "y": y + b[0].start, "accord": float(modele[b][z].mean()), "numero": i})
    return sorted(r, key=lambda q: -q["pixels"]), num
