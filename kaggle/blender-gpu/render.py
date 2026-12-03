"""Runs on a Kaggle GPU notebook (started by the "Kaggle GPU job" workflow).

Installs Blender as a Python module, fetches blender/planet.py from this repo, and renders it
with Cycles on the GPU. The PNG is left in /kaggle/working so the workflow can download it.

EXPERIMENTAL: not yet run end to end. If the pip install of bpy fails on Kaggle's Python
version, the log printed by the workflow says so.
"""
import os
import runpy
import subprocess
import sys
import urllib.request

REPO_RAW = os.environ.get(
    "SCRIPT_URL",
    "https://raw.githubusercontent.com/richid-stack/Game-assets-new/main/blender/planet.py",
)
OUT = "/kaggle/working/planet_gpu.png"
SAMPLES = os.environ.get("SAMPLES", "256")

print("== GPU ==", flush=True)
subprocess.run(["nvidia-smi"], check=False)

print("== installing bpy ==", flush=True)
subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", "bpy"])

print("== fetching scene script ==", flush=True)
urllib.request.urlretrieve(REPO_RAW, "/kaggle/working/planet.py")

os.environ["DEVICE"] = "GPU"
os.environ["DENOISE"] = "1"
os.environ.setdefault("RES_X", "1920")
os.environ.setdefault("RES_Y", "1080")
sys.argv = ["planet.py", "--", OUT, SAMPLES]

print("== rendering ==", flush=True)
runpy.run_path("/kaggle/working/planet.py", run_name="__main__")
print("== done ==", OUT, flush=True)
