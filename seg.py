import numpy as np, random, time, os, sys, torch, torch.nn.functional as F
import segmentation_models_pytorch as smp
from pathlib import Path
from PIL import Image
R = Path("/content/oem"); T = 1024
CL = np.array([255, 4, 3, 1, 1, 2, 5, 3, 0] + [255] * 247, "uint8")
AFR = ("daressalaam", "kagera", "khartoum", "monrovia", "ngaoundere", "zanzibar", "niamey")

from huggingface_hub import snapshot_download
import pyarrow.parquet as pq, io
def octets(v): return Image.open(io.BytesIO(v["bytes"] if isinstance(v, dict) else v))
def charge():
    """Télécharge les données et les range dans un tableau sur disque : image (3) + classe (1)."""
    d = Path(snapshot_download("EVER-Z/open_earth_map", repo_type="dataset", allow_patterns="data/*")) / "data"; r = {}
    for lot in ("train", "val"):
        F = sorted(d.glob(lot + "-*.parquet")); n = sum(pq.ParquetFile(f).metadata.num_rows for f in F); print(lot, n, flush=True)
        M = np.memmap(f"/content/{lot}.dat", "uint8", "w+", shape=(n, T, T, 4)); H = []; N = []; k = 0
        for f in F:
            for l in pq.ParquetFile(f).iter_batches(32, columns=["image", "mask", "image_name"]):
                for e in l.to_pylist():
                    i = np.array(octets(e["image"]).convert("RGB")); m = np.array(octets(e["mask"])); m = m[..., 0] if m.ndim > 2 else m
                    if k == 0: print(e["image_name"], i.shape, m.dtype, np.unique(m), flush=True)
                    h, w = min(T, m.shape[0]), min(T, m.shape[1]); M[k] = 255; M[k, :h, :w, :3] = i[:h, :w]; M[k, :h, :w, 3] = CL[m[:h, :w]]
                    H.append((h, w)); N.append(Path(e["image_name"]).name); k += 1
        r[lot] = (M, np.array(H), N)
    return r
class Modele(torch.nn.Module):
    def __init__(s):
        super().__init__(); s.u = smp.Unet("resnet34", encoder_weights="imagenet", classes=6)
        s.register_buffer("mo", torch.tensor([.485, .456, .406])); s.register_buffer("ec", torch.tensor([.229, .224, .225]))
    def logits(s, x): return s.u(((x - s.mo) / s.ec).permute(0, 3, 1, 2))
    def forward(s, x): return s.logits(x).softmax(1).permute(0, 2, 3, 1)
if __name__ == "__main__":
    MIN = float(sys.argv[1]); B, C = 24, 640
    d = charge(); M, H, N = d["train"]; VM, VH, VN = d["val"]
    poids = np.array([0. if n.startswith("accra") else 5. if n.startswith(AFR) else 1. for n in N]); print("Accra écartées :", int((poids == 0).sum()), "Afrique :", int((poids == 5).sum()), flush=True); poids /= poids.sum()
    r = lambda a, b, *s: torch.empty(*s, device="cuda").uniform_(a, b)
    def lot():
        X = np.empty((B, C, C, 4), "uint8")
        for j, k in enumerate(np.random.choice(len(N), B, p=poids)):
            a, b = np.random.randint(0, max(1, H[k][0] - C + 1)), np.random.randint(0, max(1, H[k][1] - C + 1)); X[j] = M[k, a:a+C, b:b+C]
        z = torch.from_numpy(X).cuda(non_blocking=True); x = z[..., :3].permute(0, 3, 1, 2).float() / 255; y = z[..., 3:].permute(0, 3, 1, 2).float()
        s = torch.exp(r(np.log(.27), 0., B)); th = torch.randint(0, 4, (B,), device="cuda") * np.pi / 2 + r(-.2, .2, B); f = (r(0, 1, B) < .5).float() * 2 - 1
        d = 1 - s; A = torch.zeros(B, 2, 3, device="cuda"); A[:, 0, 0] = s * th.cos() * f; A[:, 0, 1] = -s * th.sin(); A[:, 1, 0] = s * th.sin() * f; A[:, 1, 1] = s * th.cos(); A[:, 0, 2] = r(-1, 1, B) * d; A[:, 1, 2] = r(-1, 1, B) * d
        g = F.affine_grid(A, (B, 1, 384, 384), align_corners=False)
        x = F.grid_sample(x, g, mode="bilinear", padding_mode="reflection", align_corners=False); y = F.grid_sample(y - 255, g, mode="nearest", padding_mode="zeros", align_corners=False)[:, 0] + 255
        e = lambda: r(0, 1, B, 1, 1, 1)
        x = x * r(.85, 1.15, B, 3, 1, 1) * r(.75, 1.25, B, 1, 1, 1) + r(-.06, .06, B, 1, 1, 1); m = x.mean((1, 2, 3), keepdim=True)
        x = ((x - m) * r(.7, 1.3, B, 1, 1, 1) + m).clamp(0, 1) ** r(.75, 1.3, B, 1, 1, 1)
        lo, hi = x.amin((2, 3), keepdim=True), x.amax((2, 3), keepdim=True); q = (x - lo) / (hi - lo).clamp(min=.05); x = torch.where(e() < .5, q, x)
        fl = F.avg_pool2d(F.pad(x, (1, 1, 1, 1), mode="replicate"), 3, 1); x = torch.where(e() < .2, fl, x)
        return x.permute(0, 2, 3, 1), y.round().long()
    net = Modele().cuda(); ema = Modele().cuda(); ema.load_state_dict(net.state_dict())
    opt = torch.optim.AdamW(net.parameters(), 1e-5, weight_decay=1e-3); sc = torch.amp.GradScaler("cuda"); dice = smp.losses.DiceLoss("multiclass", ignore_index=255)
    def evalue(n_, L):
        c = torch.zeros(6, 6).cuda(); n_.eval()
        with torch.no_grad(), torch.autocast("cuda"):
            for n in L:
                h, w = VH[n] // 32 * 32; i, m = VM[n, :h, :w, :3], VM[n, :h, :w, 3]
                p = n_.logits(torch.tensor(i[None, :h, :w].astype("float32") / 255).cuda()).argmax(1)[0]; m = torch.tensor(m[:h, :w].astype("int64")).cuda(); v = m < 6
                c += torch.bincount(m[v] * 6 + p[v], minlength=36).reshape(6, 6)
        d = c.diag(); return (d / (c.sum(0) + c.sum(1) - d)).cpu().numpy().round(3)
    random.seed(0); vv = random.sample([k for k, n in enumerate(VN) if not n.startswith("accra")], 100); t0 = time.time(); s = 0; best = 0; prochain = 6
    while True:
        u = (time.time() - t0) / 60 / MIN
        if u >= 1: break
        for g in opt.param_groups: g["lr"] = 6e-4 * min(1, s / 300) * (.5 * (1 + np.cos(np.pi * min(u, 1))) * .99 + .01)
        x, y = lot()
        with torch.autocast("cuda"): l = net.logits(x); L = F.cross_entropy(l, y, ignore_index=255, label_smoothing=.05) + dice(l, y)
        opt.zero_grad(); sc.scale(L).backward(); sc.unscale_(opt); torch.nn.utils.clip_grad_norm_(net.parameters(), 1.); sc.step(opt); sc.update(); s += 1
        with torch.no_grad():
            k = min(.998, (s + 1) / (s + 20))
            for a, b in zip(ema.state_dict().values(), net.state_dict().values()): a.copy_(b) if not a.is_floating_point() else a.mul_(k).add_(b, alpha=1 - k)
        if u * MIN > prochain or u > .995 and prochain < 1e8:
            prochain = u * MIN + 8 if u < .9 else (MIN * .995 if u < .995 else 1e9); e = evalue(ema, vv); print(round(u * MIN), "min, pas", s, e, "moyenne", e.mean().round(3), flush=True)
            if e.mean() > best: best = e.mean(); torch.save(ema.state_dict(), "/content/sol.pt")
    net = Modele(); net.load_state_dict(torch.load("/content/sol.pt")); net.eval()
    torch.onnx.export(net, torch.rand(1, 256, 256, 3), "/content/sol32.onnx", input_names=["x"], output_names=["p"], opset_version=13, dynamic_axes={"x": {0: "n"}, "p": {0: "n"}}, dynamo=False)
    import onnx
    from onnxconverter_common import float16
    onnx.save(float16.convert_float_to_float16(onnx.load("/content/sol32.onnx"), keep_io_types=True), "/content/sol_gpu.onnx"); print("FINI", best, os.path.getsize("/content/sol_gpu.onnx"), flush=True)
