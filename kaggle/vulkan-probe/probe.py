"""Kaggle probe 2: get NVIDIA Vulkan working headless and list the features Unreal Nanite/Lumen need."""
import os, subprocess, sys, json

if os.environ.get("KAGGLE_DRY_RUN"):
    print("dry run ok"); sys.exit(0)

REPORT = "/kaggle/working/report.txt"
os.makedirs("/kaggle/working", exist_ok=True)
log = open(REPORT, "w")

def run(cmd, timeout=900):
    log.write(f"\n$ {cmd}\n"); print(f"\n$ {cmd}", flush=True)
    try:
        p = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
        out = (p.stdout + p.stderr)[-5000:]
    except Exception as e:
        out = f"ERR {e}"
    print(out, flush=True); log.write(out + "\n"); log.flush()
    return out

L = "/usr/local/nvidia/lib64"
os.environ["XDG_RUNTIME_DIR"] = "/tmp"
run(f"ls {L}")
run("apt-get update -qq >/dev/null 2>&1; apt-get install -y -qq vulkan-tools libvulkan1 libx11-6 libxext6 libegl1 libgl1 >/dev/null 2>&1; echo apt-exit=$?")

def attempt(name, libdir, lib):
    icd = f"/tmp/{name}.json"
    json.dump({"file_format_version": "1.0.0", "ICD": {"library_path": f"{libdir}/{lib}", "api_version": "1.3.0"}}, open(icd, "w"))
    env = f"LD_LIBRARY_PATH={libdir}:{L} VK_ICD_FILENAMES={icd}"
    print(f"== attempt {name}"); log.write(f"== attempt {name}\n")
    out = run(f"{env} VK_LOADER_DEBUG=error vulkaninfo --summary 2>&1 | grep -iE 'deviceName|deviceType|apiVersion|driverName|error' | head -30")
    if "Tesla" in out:
        print("RESULT VULKAN_WORKS " + name); log.write("RESULT VULKAN_WORKS " + name + "\n")
        run(f"{env} vulkaninfo 2>/dev/null | grep -E 'shaderImageInt64Atomics|shaderBufferInt64Atomics|shaderInt64 |VK_EXT_mesh_shader|VK_KHR_ray_tracing_pipeline|VK_KHR_ray_query|VK_EXT_descriptor_indexing|runtimeDescriptorArray' | sort | uniq")
        return True
    return False

ok = attempt("glx", L, "libGLX_nvidia.so.0") or attempt("egl", L, "libEGL_nvidia.so.0")
if not ok:
    run(f"for f in {L}/libGLX_nvidia.so.0 {L}/libEGL_nvidia.so.0; do echo $f; LD_LIBRARY_PATH={L} ldd $f | grep 'not found'; done")
    # Fetch the full user-space driver of the same version and use its libraries.
    v = run("nvidia-smi --query-gpu=driver_version --format=csv,noheader | head -1").strip()
    for base in ("tesla", "XFree86/Linux-x86_64"):
        url = f"https://us.download.nvidia.com/{base}/{v}/NVIDIA-Linux-x86_64-{v}.run"
        run(f"cd /tmp && curl -fsSL -o nv.run {url} && echo got {url}")
        if os.path.exists("/tmp/nv.run"):
            break
    run("cd /tmp && sh nv.run --extract-only --target /tmp/nvx >/dev/null 2>&1; echo extract=$?")
    run(f"cd /tmp/nvx 2>/dev/null && for f in *.so.{v}; do b=${{f%.{v}}}; ln -sf $f $b.0; ln -sf $f $b.1; done; ls /tmp/nvx | grep -iE 'GLX|EGL|vk|glcore' | head -30")
    ok = attempt("glx-full", "/tmp/nvx", "libGLX_nvidia.so.0") or attempt("egl-full", "/tmp/nvx", "libEGL_nvidia.so.0")
print("RESULT", "works" if ok else "no vulkan"); log.write(f"RESULT {'works' if ok else 'no vulkan'}\n")
log.close()
