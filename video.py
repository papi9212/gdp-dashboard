"""Vidéo d'un signalement : courte, sans le son ni données cachées, réduite avant d'être enregistrée."""
import io
import re
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path

import cv2
import imageio_ffmpeg
import numpy as np
import sqlalchemy as sa
import streamlit as st

import donnees as base

DUREE, IMAGES = 30, 5  # secondes gardées, images proposées
PLACE_MAX = 200 * 1024 ** 2  # la base gratuite est petite
FORMATS = {"mp4": "mov", "mov": "mov", "m4v": "mov", "3gp": "mov", "webm": "matroska"}
_meta = sa.MetaData()
VIDEOS = sa.Table("videos", _meta, sa.Column("code", sa.String(12), primary_key=True), sa.Column("video", sa.LargeBinary, nullable=False))


@st.cache_resource(show_spinner=False)
def _creer_tables(adresse):
    _meta.create_all(base.moteur())
    return True


def _preparer():
    _creer_tables(base.secret("DATABASE_URL"))


def _infos(texte):
    """Âge en jours et position, s'ils sont dans le fichier."""
    age = gps = None
    if m := re.search(r"creation_?(?:time|date)\s*:\s*(\d{4}-\d\d-\d\d)", texte):
        try:
            j = (base._maintenant().date() - datetime.strptime(m[1], "%Y-%m-%d").date()).days
            age = max(0, j) if j < 20000 else None  # certains téléphones écrivent 1904 ou 1970
        except ValueError:
            pass
    if m := re.search(r"location[\w.\-]*\s*:\s*([+-]\d{1,2}\.\d+)([+-]\d{1,3}\.\d+)", texte):
        gps = float(m[1]), float(m[2])
        if gps == (0.0, 0.0) or abs(gps[0]) > 90 or abs(gps[1]) > 180:
            gps = None
    return age, gps


@st.cache_data(show_spinner=False, max_entries=4)
def preparer(octets, extension):
    """{"video": mp4 léger et muet, "images": [RGB], "age", "gps"}, ou None si le fichier n'est pas une vidéo lisible."""
    with tempfile.TemporaryDirectory() as d:
        entree, sortie = Path(d) / "entree", Path(d) / "sortie.mp4"
        entree.write_bytes(octets)
        cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-nostdin", "-y", "-threads", "2", "-protocol_whitelist", "file", "-f", FORMATS[extension], "-i", str(entree),
               "-t", str(DUREE), "-map", "0:v:0", "-an", "-sn", "-dn", "-map_metadata", "-1", "-map_chapters", "-1", "-vf", "scale='trunc(min(1,854/max(iw,ih))*iw/2)*2':-2,fps=15,format=yuv420p",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "29", "-maxrate", "900k", "-bufsize", "1800k", "-movflags", "+faststart", str(sortie),
               "-t", str(DUREE), "-map", "0:v:0", "-an", "-vf", f"fps=1,scale='min(1280,iw)':-2", "-q:v", "3", str(Path(d) / "i%03d.jpg")]
        try:
            r = subprocess.run(cmd, capture_output=True, timeout=120)
        except subprocess.TimeoutExpired:
            return None
        vues = sorted(Path(d).glob("i*.jpg"))
        if r.returncode or not vues or not sortie.exists():
            return None
        choix = [vues[i] for i in sorted({round(k) for k in np.linspace(0, len(vues) - 1, IMAGES)})]
        age, gps = _infos(r.stderr.decode("utf-8", "replace"))
        return {"video": sortie.read_bytes(), "images": [cv2.cvtColor(cv2.imread(str(p)), cv2.COLOR_BGR2RGB) for p in choix], "age": age, "gps": gps}


def meilleure(images, detecter):
    """Numéro de l'image avec le meilleur indice d'orpaillage, sinon la plus nette."""
    scores = [max((s for _, s, _ in detecter(i, .25)), default=0) for i in images]
    if max(scores):
        return int(np.argmax(scores)), max(scores)
    return int(np.argmax([cv2.Laplacian(cv2.cvtColor(i, cv2.COLOR_RGB2GRAY), cv2.CV_64F).var() for i in images])), 0


def fichier_image(image, nom):
    """L'image choisie, sous la même forme qu'une photo importée."""
    f = io.BytesIO(cv2.imencode(".jpg", cv2.cvtColor(image, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 90])[1].tobytes())
    f.name, f.file_id = "image.jpg", nom
    return f


def garder(code, octets):
    """False si la place réservée aux vidéos est pleine."""
    _preparer()
    with base.moteur().begin() as c:
        if (c.scalar(sa.select(sa.func.sum(sa.func.length(VIDEOS.c.video)))) or 0) + len(octets) > PLACE_MAX:
            return False
        c.execute(VIDEOS.insert().values(code=code, video=octets))
    return True


def lire(code):
    _preparer()
    with base.moteur().connect() as c:
        return c.scalar(sa.select(VIDEOS.c.video).where(VIDEOS.c.code == code))


def oublier(code):
    _preparer()
    with base.moteur().begin() as c:
        c.execute(VIDEOS.delete().where(VIDEOS.c.code == code))


def images_par_seconde(octets):
    """[(seconde, image RGB)] : une image par seconde de la vidéo enregistrée."""
    with tempfile.NamedTemporaryFile(suffix=".mp4") as f:
        f.write(octets)
        f.flush()
        v = cv2.VideoCapture(f.name)
        pas, n, r = max(1, round(v.get(cv2.CAP_PROP_FPS) or 15)), 0, []
        while len(r) < DUREE and (lu := v.read())[0]:
            if n % pas == 0:
                r.append((n // pas, cv2.cvtColor(lu[1], cv2.COLOR_BGR2RGB)))
            n += 1
        v.release()
    return r
