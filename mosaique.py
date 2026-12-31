"""Orthophoto à partir de photos de drone : points communs, calage des caméras (ajustement de faisceaux), relief, puis assemblage.
Léger : photos réduites, calcul sur processeur. Unités : mètres autour du centre du vol."""
import io
import re

import cv2
import numpy as np
from PIL import Image
from scipy.interpolate import griddata
from scipy.ndimage import gaussian_filter, median_filter
from scipy.spatial import cKDTree

COTE = 1600        # plus grand côté des photos reçues
COTE_POINTS = 900  # taille utilisée pour chercher les points communs
SORTIE_MAX = 4000  # plus grand côté de l'orthophoto (pixels)
M_LAT = 111_194.93


class Echec(Exception):
    """Message destiné à l'utilisateur."""


def lire(octets, nom=""):
    """Position, altitude, cap et focale écrits par le drone dans la photo."""
    im = Image.open(io.BytesIO(octets))
    e = im.getexif()
    g, x = e.get_ifd(0x8825), e.get_ifd(0x8769)
    r = {"nom": nom, "w": im.width, "h": im.height, "lat": None, "lon": None, "alt": None, "f": None, "incline": None, "heure": str(x.get(36867) or "")}
    try:
        deg = lambda v: float(v[0]) + float(v[1]) / 60 + float(v[2]) / 3600
        lat, lon = deg(g[2]) * (-1 if g[1] == "S" else 1), deg(g[4]) * (-1 if g[3] == "W" else 1)
        if (lat or lon) and abs(lat) <= 85 and abs(lon) <= 180:
            r["lat"], r["lon"] = lat, lon
            r["alt"] = float(g[6]) if 6 in g else None
    except (KeyError, IndexError, TypeError, ZeroDivisionError, ValueError):
        pass
    xmp = dict(re.findall(rb'drone-dji:(RelativeAltitude|GimbalPitchDegree)[=>]"?([-+.\d]+)', octets[:300_000]))
    if b"RelativeAltitude" in xmp:
        r["alt"], r["sol"] = float(xmp[b"RelativeAltitude"]), True
    if b"GimbalPitchDegree" in xmp:
        r["incline"] = 90 + float(xmp[b"GimbalPitchDegree"])
    if (f := x.get(41989)) and 8 < f < 300:
        r["f"] = float(f) / 43.27  # focale rapportée à la diagonale
    return r


def _image(octets, cote=COTE):
    im = cv2.imdecode(np.frombuffer(octets, np.uint8), cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION)
    k = cote / max(im.shape[:2])
    return cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_AREA) if k < 1 else im


# ---------- 1. Points communs ----------
def _points(octets):
    """Détails remarquables : place (centrée, divisée par la demi-diagonale, y vers le haut), signature, orientation, taille."""
    g = cv2.cvtColor(_image(octets, COTE_POINTS), cv2.COLOR_BGR2GRAY)
    k, d = cv2.SIFT_create(3500, contrastThreshold=.01).detectAndCompute(cv2.createCLAHE(2.0, (8, 8)).apply(g), None)
    if d is None or len(k) < 30:
        return None
    d = np.sqrt(d / (d.sum(1, keepdims=True) + 1e-7)).astype("float32")
    h, w = g.shape
    p = (np.array([q.pt for q in k]) - [(w - 1) / 2, (h - 1) / 2]) * [1, -1] / (np.hypot(w, h) / 2)
    return p.astype("float64"), d, np.array([q.angle for q in k]), np.array([q.size for q in k])


def _paires(xy, voisins=10):
    t = cKDTree(xy)
    v = t.query(xy, min(voisins + 1, len(xy)))[1]
    s = {tuple(sorted((i, int(j)))) for i, l in enumerate(v) for j in l if i != j}
    return sorted(s | {(i, i + 1) for i in range(len(xy) - 1)})


def _apparier(A, B, mini=13):
    """Points communs à deux photos. Les fausses correspondances sont d'abord écartées par la taille, l'orientation puis le déplacement."""
    S = A[1] @ B[1].T
    n = np.arange(len(S))
    b = S.argmax(1)
    v = S[n, b]
    S[n, b] = -1
    q = np.flatnonzero((2 - 2 * v) < .86 ** 2 * (2 - 2 * S.max(1)))
    q = q[np.abs(np.log2(A[3][q] / B[3][b[q]])) < .6]
    if len(q) < mini:
        return None
    a = (A[2][q] - B[2][b[q]]) % 360
    h = np.bincount((a / 10).astype(int) % 36, minlength=36)
    c = (h + np.roll(h, 1) + np.roll(h, -1)).argmax() * 10 + 5
    e = (a - c + 180) % 360 - 180
    q, e = q[np.abs(e) < 25], e[np.abs(e) < 25]
    if len(q) < mini:
        return None
    t = -np.radians(np.median(e) + c)
    Q = B[0][b[q]]
    T = A[0][q] - np.stack([np.cos(t) * Q[:, 0] - np.sin(t) * Q[:, 1], np.sin(t) * Q[:, 0] + np.cos(t) * Q[:, 1]], 1)
    h = cv2.blur(np.histogram2d(T[:, 0], T[:, 1], bins=20, range=[[-2, 2], [-2, 2]])[0], (3, 3), borderType=cv2.BORDER_CONSTANT)
    q = q[np.abs(T - (np.array(np.unravel_index(h.argmax(), h.shape)) * .2 - 1.9)).max(1) < .35]
    q = q[np.unique(b[q], return_index=True)[1]]
    if len(q) < mini:
        return None
    H, ok = cv2.findHomography(A[0][q], B[0][b[q]], cv2.USAC_MAGSAC, .02, maxIters=5000, confidence=.999)
    if H is None or ok.sum() < mini or not .36 < abs(np.linalg.det(H[:2, :2])) < 2.6 or np.abs(H[2, :2]).max() > .5:
        return None
    q = q[ok.ravel().astype(bool)]
    return q, b[q]


def _groupes(n, paires):
    p = list(range(n))

    def r(i):
        while p[i] != i:
            p[i] = p[p[i]]
            i = p[i]
        return i
    for i, j in paires:
        p[r(i)] = r(j)
    return np.array([r(i) for i in range(n)])


# ---------- 2. Départ : une similitude par photo ----------
def _similitudes(n, liens, xy):
    """Résout ensemble X = a·x − b·y + tx, Y = b·x + a·y + ty pour toutes les photos, calé sur le GPS."""
    poids = np.ones(len(liens))
    for _ in range(4):
        N, B = np.zeros((4 * n, 4 * n)), np.zeros(4 * n)
        for (i, j, P, Q), w in zip(liens, poids):
            o = np.ones(len(P))
            z = 0 * o
            for a, b in (((P[:, 0], -P[:, 1], o, z), (Q[:, 0], -Q[:, 1], o, z)), ((P[:, 1], P[:, 0], z, o), (Q[:, 1], Q[:, 0], z, o))):
                J = np.concatenate([np.stack(a, 1), -np.stack(b, 1)], 1)
                k = np.r_[4 * i:4 * i + 4, 4 * j:4 * j + 4]
                N[np.ix_(k, k)] += w * J.T @ J
        for i in range(n):
            N[4 * i + 2, 4 * i + 2] += .3
            N[4 * i + 3, 4 * i + 3] += .3
            B[4 * i + 2:4 * i + 4] += .3 * xy[i]
        N[np.diag_indices(4 * n)] += 1e-9
        s = np.linalg.solve(N, B).reshape(n, 4)
        e = np.array([np.sqrt(np.mean(np.sum((_sim(s[i], P) - _sim(s[j], Q)) ** 2, 1))) for i, j, P, Q in liens])
        poids = 1 / (1 + (e / (2 * np.median(e) + 1e-9)) ** 2)
    # le GPS bruité rétrécit un peu l'ensemble : on rétablit l'échelle
    c, d = s[:, 2:] - s[:, 2:].mean(0), xy - xy.mean(0)
    z, y = c[:, 0] + 1j * c[:, 1], d[:, 0] + 1j * d[:, 1]
    r = (np.conj(z) @ y) / max((np.abs(z) ** 2).sum(), 1e-9)
    ab, t = (s[:, 0] + 1j * s[:, 1]) * r, z * r
    return np.stack([ab.real, ab.imag, t.real + xy[:, 0].mean(), t.imag + xy[:, 1].mean()], 1)


def _sim(s, p):
    return np.stack([s[0] * p[:, 0] - s[1] * p[:, 1] + s[2], s[1] * p[:, 0] + s[0] * p[:, 1] + s[3]], 1)


# ---------- 3. Calage fin : positions, inclinaisons, focale, distorsion et relief ----------
def _rot(r):
    """Matrices de rotation (vecteurs de rotation, n × 3)."""
    t = np.linalg.norm(r, axis=1)[:, None, None]
    z = np.zeros(len(r))
    K = np.stack([np.stack([z, -r[:, 2], r[:, 1]], 1), np.stack([r[:, 2], z, -r[:, 0]], 1), np.stack([-r[:, 1], r[:, 0], z], 1)], 1)
    a = np.where(t < 1e-6, 1 - t ** 2 / 6, np.sin(t) / np.maximum(t, 1e-9))
    b = np.where(t < 1e-6, .5 - t ** 2 / 24, (1 - np.cos(t)) / np.maximum(t, 1e-9) ** 2)
    return np.eye(3) + a * K + b * K @ K


def projeter(cam, base, X, k):
    """Point du sol vers la photo. cam : centre (3) et petite rotation (3) ; base : rotation de départ ; k : focale, k1, k2."""
    v = np.einsum("nji,nj->ni", base @ _rot(cam[:, 3:]), X - cam[:, :3])  # repère de la photo : z vers le haut
    d = -v[:, 2:]
    q = np.clip(v[:, :2] / np.where(d < 1e-3, 1e-3, d), -1e3, 1e3)  # derrière l'appareil : rejeté très loin
    r = np.sum(q ** 2, 1, keepdims=True)
    return k[0] * q * (1 + k[1] * r + k[2] * r ** 2)


def _traces(points, liens):
    """Même point du sol vu dans plusieurs photos."""
    deb = np.cumsum([0] + [len(p[0]) if p else 0 for p in points])
    g = _groupes(deb[-1], ((deb[i] + a, deb[j] + b) for i, j, ia, ib in liens for a, b in zip(ia, ib)))
    vus = np.unique(np.concatenate([np.r_[deb[i] + ia, deb[j] + ib] for i, j, ia, ib in liens]))
    ph = np.searchsorted(deb, vus, "right") - 1
    _, t = np.unique(g[vus], return_inverse=True)
    n = np.bincount(t)
    u, c = np.unique(np.stack([t, ph], 1), axis=0, return_counts=True)
    double = np.unique(u[c > 1][:, 0])  # deux points d'une même photo : erreur d'appariement
    ok = (n[t] >= 2) & ~np.isin(t, double)
    _, t = np.unique(t[ok], return_inverse=True)
    return ph[ok], t, vus[ok] - deb[ph[ok]]


def _choisir(ph, t, n, maxi=5500):
    """Garde les points les plus vus, bien répartis entre les photos."""
    long = np.bincount(t)
    if len(long) <= maxi:
        return np.ones(len(t), bool)
    ordre, garde, compte = np.argsort(-long + np.random.default_rng(0).random(len(long)) * .5), np.zeros(len(long), bool), np.zeros(n)
    par = np.split(ph[np.argsort(t, kind="stable")], np.cumsum(long)[:-1])
    quota = 3.2 * maxi / n
    for k in ordre:
        if garde.sum() >= maxi:
            break
        if (compte[par[k]] < quota).any():
            garde[k] = True
            compte[par[k]] += 1
    return garde[t]


def _ajuster(cam, base, X, k, ph, t, obs, gps, sig, sigk, k0, tours=12, echelle=.0012, nacelle=.05):
    """Ajustement de faisceaux (Levenberg-Marquardt, complément de Schur). obs en demi-diagonales."""
    n, m, c = len(cam), len(X), 6 * len(cam) + 3
    lam, w_obs = 1e-3, 1 / echelle
    qui = np.argsort(t, kind="stable")
    ph, t, obs = ph[qui], t[qui], obs[qui]
    deb = np.searchsorted(t, np.arange(m + 1))
    # couples d'observations d'un même point, pour le complément de Schur
    A, B = [], []
    for l in np.unique(np.diff(deb)):
        d = deb[:-1][np.diff(deb) == l].astype(np.int32)
        i, j = np.meshgrid(np.arange(l, dtype=np.int32), np.arange(l, dtype=np.int32), indexing="ij")
        A.append((d[:, None] + i.ravel()).ravel())
        B.append((d[:, None] + j.ravel()).ravel())
    A, B = np.concatenate(A), np.concatenate(B)

    def cout(cam, X, k):
        r = (projeter(cam[ph], base[ph], X[t], k) - obs) * w_obs
        e = np.sum(r ** 2, 1)
        a = np.sum(np.log1p(e / 4) * 4) + np.sum(((cam[:, :3] - gps) / sig) ** 2) + np.sum((cam[:, 3:] / nacelle) ** 2) + np.sum(((k - k0) / sigk) ** 2)
        return a, r, 1 / (1 + e / 4)

    f, r, w = cout(cam, X, k)
    for _ in range(tours):
        h = np.array([1e-3] * 3 + [1e-6] * 3)
        p0 = projeter(cam[ph], base[ph], X[t], k)
        Jc = np.empty((len(t), 2, 6))
        for q in range(6):
            z = cam.copy()
            z[:, q] += h[q]
            Jc[:, :, q] = (projeter(z[ph], base[ph], X[t], k) - p0) / h[q]
        Jx = -Jc[:, :, :3]
        Jk = np.stack([(projeter(cam[ph], base[ph], X[t], k + d) - p0) / 1e-6 for d in np.eye(3) * 1e-6], 2)
        s = (np.sqrt(w) * w_obs)[:, None, None]
        Jc, Jx, Jk, rr = Jc * s, Jx * s, Jk * s, r * np.sqrt(w)[:, None]
        V = np.zeros((m, 3, 3))
        np.add.at(V, t, Jx.transpose(0, 2, 1) @ Jx)
        gx = np.zeros((m, 3))
        np.add.at(gx, t, np.einsum("nij,ni->nj", Jx, rr))
        Jg = np.concatenate([Jc, Jk], 2)
        U = np.zeros((c, c))
        g = np.zeros(c)
        blocs = np.zeros((n, 6, 6))
        np.add.at(blocs, ph, Jc.transpose(0, 2, 1) @ Jc)
        ck = np.zeros((n, 6, 3))
        np.add.at(ck, ph, Jc.transpose(0, 2, 1) @ Jk)
        gc = np.zeros((n, 6))
        np.add.at(gc, ph, np.einsum("nij,ni->nj", Jc, rr))
        i6 = np.arange(n) * 6
        for a in range(6):
            for b in range(6):
                U[i6 + a, i6 + b] = blocs[:, a, b]
            U[i6 + a, -3:] = ck[:, a]
            U[-3:, i6 + a] = ck[:, a].T
            g[i6 + a] = gc[:, a]
        U[-3:, -3:] = np.einsum("nij,nik->jk", Jk, Jk)
        g[-3:] = np.einsum("nij,ni->j", Jk, rr)
        D = np.r_[np.concatenate([np.repeat((1 / sig ** 2)[None] if sig.ndim == 1 else 1 / sig ** 2, n if sig.ndim == 1 else 1, 0), np.tile(1 / nacelle ** 2, (n, 3))], 1).ravel(), 1 / sigk ** 2]
        ecart = np.r_[np.concatenate([cam[:, :3] - gps, cam[:, 3:]], 1).ravel(), k - k0]
        W = Jg.transpose(0, 2, 1) @ Jx  # (obs, 9, 3)
        for _ in range(6):
            Vi = np.linalg.inv(V + (lam * np.trace(V, axis1=1, axis2=2)[:, None, None] / 3 + 1e-9) * np.eye(3))
            WV = W @ Vi[t]
            S = U.copy()
            S[np.diag_indices(c)] += D + lam * (np.diag(U) + D)
            b = -(g + D * ecart) + 0
            corr = np.einsum("nij,nj->ni", WV, gx[t])
            bc = np.zeros((n, 6))
            np.add.at(bc, ph, corr[:, :6])
            b[:-3] += bc.ravel()
            b[-3:] += corr[:, 6:].sum(0)
            Sc, sk, kk = np.zeros((n * n, 6, 6)), np.zeros((n, 6, 3)), np.zeros((3, 3))
            for o in range(0, len(A), 60_000):  # par morceaux : peu de mémoire
                ia, ib = A[o:o + 60_000], B[o:o + 60_000]
                Q = WV[ia] @ W[ib].transpose(0, 2, 1)
                pq = ph[ia].astype(np.int64) * n + ph[ib]
                for a in range(6):
                    for d in range(6):
                        Sc[:, a, d] += np.bincount(pq, Q[:, a, d], n * n)
                np.add.at(sk, ph[ia], Q[:, :6, 6:])
                kk += Q[:, 6:, 6:].sum(0)
            S[:-3, :-3] -= Sc.reshape(n, n, 6, 6).transpose(0, 2, 1, 3).reshape(6 * n, 6 * n)
            S[:-3, -3:] -= sk.reshape(6 * n, 3)
            S[-3:, :-3] -= sk.reshape(6 * n, 3).T
            S[-3:, -3:] -= kk
            dc = np.linalg.solve(S, b)
            dx = np.zeros((m, 3))
            dg = np.concatenate([dc[:-3].reshape(n, 6)[ph], np.repeat(dc[None, -3:], len(ph), 0)], 1)
            np.add.at(dx, t, np.einsum("nji,nj->ni", W, dg))
            dx = -np.einsum("nij,nj->ni", Vi, gx + dx)
            c2, x2, k2 = cam + dc[:-3].reshape(n, 6), X + dx, k + dc[-3:]
            f2, r2, w2 = cout(c2, x2, k2)
            if np.isfinite(f2) and f2 < f:
                break
            lam *= 6
        else:
            break
        fini = (f - f2) / f < 1e-4
        cam, X, k, f, r, w, lam = c2, x2, k2, f2, r2, w2, max(lam / 5, 1e-7)
        if fini:
            break
    e = np.empty(len(t))
    e[qui] = np.linalg.norm(r, axis=1) / w_obs
    return cam, X, k, e


# ---------- 4. Relief et assemblage ----------
def _relief(X, e, pas, x0, y1, nx, ny):
    """Grille d'altitudes lissée, à partir des points du sol."""
    p = X[(e < np.percentile(e, 95)) & (np.abs(X[:, 2] - np.median(X[:, 2])) < 6 * np.percentile(np.abs(X[:, 2] - np.median(X[:, 2])), 80) + 1)]
    v = cKDTree(p[:, :2]).query(p[:, :2], min(9, len(p)))[1]
    med = np.median(p[v, 2], 1)
    p = p[np.abs(p[:, 2] - med) < 3 * np.median(np.abs(p[:, 2] - med)) + .5]
    gx, gy = np.meshgrid(x0 + (np.arange(nx) + .5) * pas, y1 - (np.arange(ny) + .5) * pas)
    z = griddata(p[:, :2], p[:, 2], (gx, gy), "linear")
    vide = np.isnan(z)
    z[vide] = griddata(p[:, :2], p[:, 2], (gx[vide], gy[vide]), "nearest")
    return gaussian_filter(median_filter(z, 5), 1.5).astype("float32")


def assembler(photos, avance=lambda x, t: None):
    """photos : [(nom, octets JPEG)]. Renvoie un dictionnaire avec l'image, son calage et la qualité mesurée."""
    infos = [lire(o, n) for n, o in photos]
    garde = [i for i, x in enumerate(infos) if x["lat"] is not None and (x["incline"] is None or abs(x["incline"]) <= 20)]
    sans_gps, penchees = sum(x["lat"] is None for x in infos), sum(x["lat"] is not None and x["incline"] is not None and abs(x["incline"]) > 20 for x in infos)
    if len(garde) < 5:
        raise Echec(f"Il faut au moins 5 photos prises vers le bas, avec leur position GPS. Ici : {len(garde)}." + (f" {sans_gps} photos n'ont pas de position." if sans_gps else "")
                    + (f" {penchees} photos sont prises de côté." if penchees else ""))
    lat0, lon0 = np.median([infos[i]["lat"] for i in garde]), np.median([infos[i]["lon"] for i in garde])
    m = np.array([M_LAT * np.cos(np.radians(lat0)), M_LAT])
    pos = lambda i: (np.array([infos[i]["lon"], infos[i]["lat"]]) - [lon0, lat0]) * m
    loin = [i for i in garde if np.hypot(*pos(i)) > 3000]
    garde = [i for i in garde if i not in loin]
    pts = []
    for q, i in enumerate(garde):
        avance(.35 * q / len(garde), f"Recherche des détails : photo {q + 1} sur {len(garde)}")
        pts.append(_points(photos[i][1]))
    xy = np.array([pos(i) for i in garde])
    paires, liens = _paires(xy), []
    for q, (i, j) in enumerate(paires):
        if q % 10 == 0:
            avance(.35 + .25 * q / len(paires), "Comparaison des photos entre elles")
        if pts[i] and pts[j] and (r := _apparier(pts[i], pts[j])):
            liens.append((i, j, *r))
    if not liens:
        raise Echec("Les photos ne se ressemblent pas assez. Il faut que chaque photo montre une grande partie de la précédente.")
    g = _groupes(len(garde), [(i, j) for i, j, *_ in liens])
    bon = np.flatnonzero(g == np.bincount(g).argmax())
    if len(bon) < 5:
        raise Echec("Moins de 5 photos se recouvrent. Refaites le vol avec plus de recouvrement.")
    nouv = {int(i): q for q, i in enumerate(bon)}
    liens = [(nouv[i], nouv[j], a, b) for i, j, a, b in liens if i in nouv]
    pts, xy, ids = [pts[i] for i in bon], xy[bon], [garde[i] for i in bon]
    n = len(ids)
    if np.ptp(xy, 0).max() < 5:
        raise Echec("Toutes les photos ont été prises au même endroit. Le drone doit avancer entre deux photos.")

    avance(.62, "Placement des photos sur la carte")
    alea = np.random.default_rng(0)
    s = _similitudes(n, [(i, j, pts[i][0][a[c]], pts[j][0][b[c]]) for i, j, a, b in liens for c in [alea.permutation(len(a))[:60]]], xy)
    echelle = np.median(np.hypot(s[:, 0], s[:, 1]))  # mètres pour une demi-diagonale
    fs = [infos[i]["f"] for i in ids if infos[i]["f"]]
    f0 = 2 * float(np.median(fs)) if fs else 1.7     # en demi-diagonales
    alts = np.array([infos[i]["alt"] if infos[i]["alt"] is not None else np.nan for i in ids])
    haut, dz = f0 * echelle, float(np.std(alts))
    if all(infos[i].get("sol") for i in ids):    # hauteur mesurée par le baromètre du drone
        z, sz = haut + alts - np.median(alts), 2.0
    elif np.isfinite(dz) and dz < .12 * haut:    # altitude GPS stable : utile, mais moins précise
        z, sz = haut + alts - np.median(alts), max(3.0, dz)
    else:                                        # altitude GPS qui dérive : hauteur déduite des images
        z, sz = f0 * np.hypot(s[:, 0], s[:, 1]), .1 * haut
    nacelle = .02 if all(infos[i]["incline"] is not None for i in ids) else .08  # caméra stabilisée ou non (radians)
    lacet = np.arctan2(s[:, 1], s[:, 0])
    base = _rot(np.stack([0 * lacet, 0 * lacet, lacet], 1))
    cam = np.concatenate([s[:, 2:], z[:, None] * np.ones((n, 1)), np.zeros((n, 3))], 1)
    gps = np.concatenate([xy, z[:, None] * np.ones((n, 1))], 1)
    ph, t, ip = _traces(pts, liens)
    c = _choisir(ph, t, n)
    ph, ip, t = ph[c], ip[c], t[c]
    rang = np.lexsort((alea.random(len(t)), t))
    place = np.arange(len(t)) - np.searchsorted(t[rang], t[rang])
    c = rang[place < 9]  # au plus 9 photos par point : au-delà, le calcul est lourd et le gain nul
    ph, ip = ph[c], ip[c]
    _, t = np.unique(t[c], return_inverse=True)
    obs = np.array([pts[a][0][b] for a, b in zip(ph, ip)])
    X = np.zeros((t.max() + 1, 3))
    sol = np.array([_sim(s[a], o[None])[0] for a, o in zip(ph, obs)])
    for q in (0, 1):
        X[:, q] = np.bincount(t, sol[:, q]) / np.bincount(t)
    k0 = np.array([f0, 0, 0])
    sigk = np.array([.03 * f0 if fs else .25 * f0, .15, .15])
    sig = np.array([2.5, 2.5, sz])
    k = k0.copy()
    avance(.68, "Calage précis des photos et calcul du relief")
    for passe, seuil in enumerate((.02, .008, .005)):
        cam, X, k, e = _ajuster(cam, base, X, k, ph, t, obs, gps, sig, sigk, k0, 14, (.004, .002, .0012)[passe], nacelle)
        avance(.72 + .05 * passe, "Calage précis des photos et calcul du relief")
        ok = e < max(seuil, 3 * np.median(e))
        ok &= np.bincount(t, ok, len(X))[t] >= 2
        ph, obs, e = ph[ok], obs[ok], e[ok]
        u, t = np.unique(t[ok], return_inverse=True)
        X = X[u]
    vues = np.bincount(ph, minlength=n)
    et = np.bincount(t, e) / np.bincount(t)
    demi = np.hypot(infos[ids[0]]["w"], infos[ids[0]]["h"]) / 2  # pixels
    gsd = float(np.median(cam[:, 2] - np.median(X[:, 2])) / k[0] / demi)

    # emprise : ce que les photos bien calées voient vraiment
    bons = np.flatnonzero(vues >= 15)
    if len(bons) < 5:
        raise Echec("Le calage des photos a échoué : il y a trop peu de points communs. L'eau, le sable lisse et les photos floues en donnent peu.")
    zs = float(np.median(X[:, 2]))
    coins = []
    for i in bons:
        w, h = infos[ids[i]]["w"], infos[ids[i]]["h"]
        d = np.hypot(w, h)
        q = np.array([[-w, h], [w, h], [w, -h], [-w, -h]]) / d / k[0]
        v = (base[i] @ _rot(cam[i:i + 1, 3:])[0] @ np.c_[q, -np.ones(4)].T).T
        coins.append(cam[i, :3] + v * ((zs - cam[i, 2]) / v[:, 2])[:, None])
    q = np.concatenate(coins)[:, :2]
    (x0, y0), (x1, y1) = q.min(0), q.max(0)
    pas = float(max(gsd, max(x1 - x0, y1 - y0) / SORTIE_MAX))
    W, H = int((x1 - x0) / pas) + 1, int((y1 - y0) / pas) + 1
    gz = max(2.0, max(x1 - x0, y1 - y0) / 250)
    nx, ny = int((x1 - x0) / gz) + 2, int((y1 - y0) / gz) + 2
    R = _relief(X, et, gz, x0, y1, nx, ny)

    def sol_bloc(c0, l0, c1, l1, saut=1):
        gx, gy = np.meshgrid((np.arange(c0, c1, saut) + .5 * saut).astype("float32"), (np.arange(l0, l1, saut) + .5 * saut).astype("float32"))
        zz = cv2.remap(R, (gx * pas / gz - .5).astype("float32"), (gy * pas / gz - .5).astype("float32"), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        return np.stack([x0 + gx * pas, y1 - gy * pas, zz], -1)

    def vue(i, P):
        """Coordonnées (pixels) des points du sol dans la photo, calculées sur une grille lâche puis interpolées."""
        w, h = infos[ids[i]]["w"], infos[ids[i]]["h"]
        a = projeter(np.repeat(cam[i:i + 1], P[..., 0].size, 0), np.repeat(base[i:i + 1], P[..., 0].size, 0), P.reshape(-1, 3), k) * np.hypot(w, h) / 2
        return np.stack([a[:, 0] + (w - 1) / 2, (h - 1) / 2 - a[:, 1]], -1).reshape(*P.shape[:2], 2).astype("float32")

    # quelle photo pour chaque endroit : celle qui le voit le plus à la verticale
    S = 8
    l8, c8 = -(-H // S), -(-W // S)
    P8 = sol_bloc(0, 0, c8 * S, l8 * S, S)
    connu = cKDTree(X[:, :2]).query(P8[..., :2].reshape(-1, 2))[0].reshape(l8, c8) < .3 * echelle  # loin de tout point calculé, le relief est inconnu
    dist = np.full((l8, c8), 9., "float32")
    nb = np.zeros((l8, c8), "uint16")
    grilles = {}
    for i in bons:
        w, h = infos[ids[i]]["w"], infos[ids[i]]["h"]
        a = vue(i, P8)
        dans = (a[..., 0] > 6) & (a[..., 0] < w - 7) & (a[..., 1] > 6) & (a[..., 1] < h - 7)
        d = np.linalg.norm((a - [(w - 1) / 2, (h - 1) / 2]) / (np.hypot(w, h) / 2), axis=2)
        dans &= connu
        d = np.where(dans, d + .12 * min(3, np.median(e[ph == i]) / max(np.median(e), 1e-9)) * .3, 9).astype("float32")
        nb += dans
        if dans.any():
            l, c_ = np.flatnonzero(dans.any(1)), np.flatnonzero(dans.any(0))
            b = (max(l[0] - 1, 0), min(l[-1] + 2, l8), max(c_[0] - 1, 0), min(c_[-1] + 2, c8))
            grilles[i] = (b, a[b[0]:b[1], b[2]:b[3]], d[b[0]:b[1], b[2]:b[3]])
            dist = np.minimum(dist, d)
    # luminosité : un gain par photo, à partir des recouvrements
    acc, tot = np.zeros((H, W, 3), "float32"), np.zeros((H, W), "float32")
    ordre, petits = list(grilles), {}
    for i in ordre:
        im = _image(photos[ids[i]][1], 400)
        petits[i] = im
    gains = _gains(ordre, petits, grilles, infos, ids, l8, c8)
    for q, i in enumerate(ordre):
        avance(.85 + .14 * q / len(ordre), f"Assemblage : photo {q + 1} sur {len(ordre)}")
        (l0, l1, c0, c1), a, d = grilles[i]
        p = np.where(d < 9, np.exp(-(d - dist[l0:l1, c0:c1]) / .02), 0).astype("float32")
        if not (p > .02).any():
            continue
        ha, la = min(l1 * S, H) - l0 * S, min(c1 * S, W) - c0 * S
        gx, gy = np.meshgrid((np.arange(la, dtype="float32") + .5) / S - .5, (np.arange(ha, dtype="float32") + .5) / S - .5)
        A = cv2.remap(a, gx, gy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        p = cv2.remap(p, gx, gy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        im = _image(photos[ids[i]][1])
        w, h = infos[ids[i]]["w"], infos[ids[i]]["h"]
        p[(A[..., 0] < 1) | (A[..., 0] > w - 2) | (A[..., 1] < 1) | (A[..., 1] > h - 2)] = 0
        p[p < .02] = 0
        t_ = cv2.remap(im, A[..., 0], A[..., 1], cv2.INTER_LINEAR if pas <= 1.3 * gsd else cv2.INTER_AREA, borderMode=cv2.BORDER_REPLICATE).astype("float32") * gains[i]
        acc[l0 * S:l0 * S + ha, c0 * S:c0 * S + la] += t_ * p[..., None]
        tot[l0 * S:l0 * S + ha, c0 * S:c0 * S + la] += p
    plein = tot > 0
    acc[plein] /= tot[plein][:, None]
    clair = float(np.percentile(acc[::9, ::9][plein[::9, ::9]], 98))
    if clair < 200:  # photos sombres : on éclaircit un peu
        acc *= min(200 / max(clair, 1), 1.5)
    image = np.clip(acc, 0, 255).astype("uint8")[..., ::-1]
    plein = plein.astype("uint8")
    l, c_ = np.flatnonzero(plein.any(1)), np.flatnonzero(plein.any(0))
    l0, l1, c0, c1 = l[0], l[-1] + 1, c_[0], c_[-1] + 1
    ecart = cam[bons, :2] - xy[bons]
    geo = lambda x, y: (float(lat0 + y / m[1]), float(lon0 + x / m[0]))
    X0, Y1 = x0 + c0 * pas, y1 - l0 * pas
    coupe = lambda a, l_: a[l_[0]:l_[1], l_[2]:l_[3]]
    avance(1., "Terminé")
    altitude = lambda x, y: float(R[min(max(int((y1 - y) / gz), 0), ny - 1), min(max(int((x - x0) / gz), 0), nx - 1)])
    return {"altitude": altitude, "image": np.ascontiguousarray(coupe(image, (l0, l1, c0, c1))), "plein": np.ascontiguousarray(coupe(plein, (l0, l1, c0, c1))), "pas": pas, "geo": geo, "x0": X0, "y1": Y1, "origine": (lat0, lon0),
            "coins": [geo(X0 + a * (c1 - c0) * pas, Y1 - b * (l1 - l0) * pas) for b in (0, 1) for a in (0, 1)],
            "recues": len(photos), "utilisees": len(bons), "sans_gps": sans_gps, "penchees": penchees, "erreur_px": float(np.sqrt(np.mean(e ** 2)) * demi), "erreur_cm": float(np.sqrt(np.mean(e ** 2)) * demi * gsd * 100),
            "gps_m": float(np.sqrt(np.mean(np.sum((ecart - np.median(ecart, 0)) ** 2, 1)))), "hectares": float(plein.sum() * pas ** 2 / 1e4), "recouvrement": float(np.median(nb[nb > 0])),
            "faible": float(np.mean(nb[nb > 0] < 3)), "relief": float(np.ptp(np.percentile(X[:, 2], [2, 98]))), "points": len(X), "cameras": (cam, base, k, ids), "places": [geo(*c[:2]) for c in cam[bons]],
            "date": min((infos[i]["heure"] for i in ids if infos[i]["heure"]), default="")}


def _gains(ordre, petits, grilles, infos, ids, l8, c8):
    """Corrige les écarts de luminosité entre photos voisines."""
    n, lum = len(ordre), {}
    for i in ordre:
        (l0, l1, c0, c1), a, d = grilles[i]
        k = petits[i].shape[1] / infos[ids[i]]["w"]
        v = cv2.remap(petits[i].astype("float32"), a[..., 0] * k, a[..., 1] * k, cv2.INTER_LINEAR).mean(2)
        v[d >= 9] = np.nan
        lum[i] = v
    N, B = np.eye(n) * .5, np.zeros(n)
    for x in range(n):
        for y in range(x + 1, n):
            (a0, a1, b0, b1), (c0, c1, d0, d1) = grilles[ordre[x]][0], grilles[ordre[y]][0]
            l0, l1, m0, m1 = max(a0, c0), min(a1, c1), max(b0, d0), min(b1, d1)
            if l1 - l0 < 3 or m1 - m0 < 3:
                continue
            u, v = lum[ordre[x]][l0 - a0:l1 - a0, m0 - b0:m1 - b0], lum[ordre[y]][l0 - c0:l1 - c0, m0 - d0:m1 - d0]
            ok = np.isfinite(u) & np.isfinite(v) & (u > 8) & (v > 8) & (u < 245) & (v < 245)
            if ok.sum() < 30:
                continue
            r = float(np.median(np.log(v[ok]) - np.log(u[ok])))  # g_x − g_y = r
            N[x, x] += 1
            N[y, y] += 1
            N[x, y] -= 1
            N[y, x] -= 1
            B[x] += r
            B[y] -= r
    return {i: float(np.clip(np.exp(g), .6, 1.6)) for i, g in zip(ordre, np.linalg.solve(N, B))}


# ---------- Calcul à part : il ne bloque pas l'application et rend sa mémoire à la fin ----------
def _processus(dossier):
    import json
    import pickle
    import sys
    from pathlib import Path
    cv2.setNumThreads(1)
    d = Path(dossier)
    photos = [(n, (d / f"{i}.jpg").read_bytes()) for i, n in enumerate(json.loads((d / "noms.json").read_text()))]
    dire = lambda x: (sys.stdout.write(json.dumps(x, ensure_ascii=False) + "\n"), sys.stdout.flush())
    try:
        r = assembler(photos, lambda x, t: dire({"part": x, "texte": t}))
    except Echec as e:
        dire({"echec": str(e)})
        return
    r = {k: v for k, v in r.items() if k not in ("geo", "altitude", "cameras")}
    (d / "resultat.pkl").write_bytes(pickle.dumps(r))
    dire({"fini": True})


if __name__ == "__main__":
    import sys
    _processus(sys.argv[1])
