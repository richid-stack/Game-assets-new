"""Batch photo -> 3D mesh on Kaggle. Self-contained (sibling files are not importable on Kaggle).
Stage 1 test: each model is tried independently; a failure of one never stops the others, and every
step is logged so one queue always yields a diagnosis. Inputs: latest public 'pipeline-harvest' photo zips
(licence-checked) plus anything in INPUT_URLS. Output: /kaggle/working/meshes/<model>/<id>.glb + sheet + report.json
"""
import os, sys, json, time, glob, io, zipfile, subprocess, traceback, urllib.request
OUT = os.environ.get("IMG2_OUT", "/kaggle/working"); LIMIT = int(os.environ.get("IMG2_LIMIT", "30"))
MODELS = os.environ.get("IMG2_MODELS", "triposr,triposg").split(",")
REPO = os.environ.get("IMG2_REPO", "richid-stack/Game-assets-new"); DRY = os.environ.get("KAGGLE_DRY_RUN") == "1"
REPORT = {"started": time.strftime("%F %T"), "models": {}, "inputs": 0}
def sh(cmd, **k):
    print("$", cmd, flush=True); return subprocess.run(cmd, shell=True, text=True, capture_output=True, **k)
def save_report():
    json.dump(REPORT, open(f"{OUT}/report.json", "w"), indent=1)
def get(url, hdr=None):
    req = urllib.request.Request(url, headers={"User-Agent": "img2d", **(hdr or {})}); return urllib.request.urlopen(req, timeout=120).read()
def fetch_inputs():
    d = f"{OUT}/inputs"; os.makedirs(d, exist_ok=True)
    rel = json.loads(get(f"https://api.github.com/repos/{REPO}/releases/tags/pipeline-harvest"))
    for a in rel["assets"]:
        if a["name"].endswith("photos.zip") or a["name"].endswith("-photos.zip"):
            zipfile.ZipFile(io.BytesIO(get(a["browser_download_url"]))).extractall(d)
    files = sorted(glob.glob(f"{d}/**/*.jpg", recursive=True))
    # object-centric first: skip very wide aspect (panoramas / skylines)
    from PIL import Image
    ok = []
    for f in files:
        try:
            w, h = Image.open(f).size
            if 0.6 < w / h < 1.8: ok.append(f)
        except Exception: pass
    return ok[:LIMIT]

def install_shims():
    """Kaggle runs Python 3.13 where torchmcubes and diso (compiled CUDA helpers) do not build. Both only do marching cubes,
    so provide drop-in replacements built on scikit-image (CPU, slower but fine for a few hundred meshes)."""
    import types, numpy as np, torch
    from skimage import measure
    def _mc(vol, thresh=0.0):
        v = vol.detach().float().cpu().numpy(); v = np.nan_to_num(v, nan=float(np.nanmax(v)) if np.isfinite(v).any() else 1.0)
        lo, hi = float(v.min()), float(v.max()); t = min(max(thresh, lo + 1e-6), hi - 1e-6)
        verts, faces, _, _ = measure.marching_cubes(v, level=t)
        return torch.from_numpy(verts.copy()).float(), torch.from_numpy(faces.astype("int64").copy())
    tm = types.ModuleType("torchmcubes"); tm.marching_cubes = _mc; sys.modules["torchmcubes"] = tm
    class DiffDMC:
        def __init__(self, dtype=None): pass
        def to(self, *a, **k): return self
        def __call__(self, sdf, deform=None, return_quads=False, normalize=False):
            v, f = _mc(sdf, 0.0); return v.to(sdf.device), f.to(sdf.device)
    dm = types.ModuleType("diso"); dm.DiffDMC = DiffDMC; sys.modules["diso"] = dm
def cutout(path):
    from rembg import remove
    from PIL import Image
    im = remove(Image.open(path).convert("RGB")); bg = Image.new("RGBA", im.size, (127, 127, 127, 255)); bg.alpha_composite(im)
    return im, bg.convert("RGB")
def run_triposr(files):
    sh("pip install -q rembg onnxruntime-gpu omegaconf einops 'transformers<5' trimesh xatlas typeguard opencv-python-headless imageio scipy scikit-image 2>&1 | tail -2")
    if not os.path.isdir("/kaggle/TripoSR"): sh("git clone -q https://github.com/VAST-AI-Research/TripoSR /kaggle/TripoSR")
    install_shims(); sys.path.insert(0, "/kaggle/TripoSR"); import torch
    from tsr.system import TSR
    m = TSR.from_pretrained("stabilityai/TripoSR", config_name="config.yaml", weight_name="model.ckpt").to("cuda"); m.renderer.set_chunk_size(8192)
    od = f"{OUT}/meshes/triposr"; os.makedirs(od, exist_ok=True); done = 0
    for f in files:
        iid = os.path.splitext(os.path.basename(f))[0]
        if os.path.exists(f"{od}/{iid}.glb"): continue
        try:
            rgba, _ = cutout(f)
            import numpy as np; from PIL import Image
            a = np.array(rgba).astype(np.float32) / 255; img = a[..., :3] * a[..., 3:] + (1 - a[..., 3:]) * 0.5
            img = Image.fromarray((img * 255).astype(np.uint8))
            with torch.no_grad(): codes = m([img], device="cuda")
            mesh = m.extract_mesh(codes, True, resolution=256)[0]; mesh.export(f"{od}/{iid}.glb"); done += 1
        except Exception as e: print("triposr fail", iid, e); REPORT["models"].setdefault("triposr", {}).setdefault("fails", []).append(f"{iid}: {e}")
    return done
def run_triposg(files):
    sh("pip install -q diffusers 'transformers<5' accelerate rembg onnxruntime-gpu trimesh pymeshlab scikit-image einops omegaconf peft jaxtyping typeguard opencv-python-headless imageio scipy 2>&1 | tail -2")
    if not os.path.isdir("/kaggle/TripoSG"): sh("git clone -q https://github.com/VAST-AI-Research/TripoSG /kaggle/TripoSG")
    install_shims(); sys.path.insert(0, "/kaggle/TripoSG"); import torch
    from huggingface_hub import snapshot_download
    w = snapshot_download("VAST-AI/TripoSG", local_dir="/kaggle/triposg_w")
    from triposg.pipelines.pipeline_triposg import TripoSGPipeline
    pipe = TripoSGPipeline.from_pretrained(w).to("cuda", torch.float16)
    od = f"{OUT}/meshes/triposg"; os.makedirs(od, exist_ok=True); done = 0
    for f in files:
        iid = os.path.splitext(os.path.basename(f))[0]
        if os.path.exists(f"{od}/{iid}.glb"): continue
        try:
            _, img = cutout(f); img.save(f"{OUT}/_t.png")
            out = pipe(image=img, generator=torch.Generator("cuda").manual_seed(0), num_inference_steps=50, guidance_scale=7.0).samples[0]
            import trimesh; trimesh.Trimesh(out[0].astype("float32"), out[1]).export(f"{od}/{iid}.glb"); done += 1
        except Exception as e: print("triposg fail", iid, e); REPORT["models"].setdefault("triposg", {}).setdefault("fails", []).append(f"{iid}: {e}")
    return done
def sheet():
    try:
        import trimesh, numpy as np; from PIL import Image
        rows = []
        for m in MODELS:
            for g in sorted(glob.glob(f"{OUT}/meshes/{m}/*.glb"))[:12]:
                try:
                    sc = trimesh.load(g, force="mesh"); REPORT.setdefault("stats", {})[f"{m}/{os.path.basename(g)}"] = {"verts": len(sc.vertices), "faces": len(sc.faces), "watertight": bool(sc.is_watertight)}
                except Exception as e: REPORT.setdefault("stats", {})[g] = str(e)
    except Exception as e: print("sheet", e)
def main():
    os.makedirs(OUT, exist_ok=True)
    REPORT["gpu"] = sh("nvidia-smi --query-gpu=name,memory.total --format=csv,noheader").stdout
    if DRY: print("dry run ok"); return
    files = fetch_inputs(); REPORT["inputs"] = len(files); print("inputs", len(files)); save_report()
    for m in MODELS:
        t = time.time()
        try:
            n = {"triposr": run_triposr, "triposg": run_triposg}[m](files); REPORT["models"].setdefault(m, {})["meshes"] = n
        except Exception as e:
            REPORT["models"].setdefault(m, {})["error"] = (lambda t: t[:700] + " ... " + t[-700:])(traceback.format_exc()); print(m, "FAILED", e)
        REPORT["models"][m]["seconds"] = round(time.time() - t); save_report()
    sheet(); REPORT["finished"] = time.strftime("%F %T"); save_report()
main()
