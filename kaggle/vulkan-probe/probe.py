"""Kaggle probe: can this GPU machine do real Vulkan (needed for Unreal Nanite/Lumen)?
Prints hardware, disk, docker availability and vulkaninfo results. Writes report.txt to /kaggle/working."""
import os, subprocess, sys

REPORT = "/kaggle/working/report.txt"
os.makedirs("/kaggle/working", exist_ok=True)
log = open(REPORT, "w")

def run(cmd, timeout=900):
    print(f"\n$ {cmd}", flush=True); log.write(f"\n$ {cmd}\n")
    try:
        p = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
        out = (p.stdout + p.stderr)[-6000:]
    except Exception as e:
        out = f"ERR {e}"
    print(out, flush=True); log.write(out + "\n"); log.flush()
    return out

run("nvidia-smi; nvidia-smi -q | grep -iE 'driver version|product name|memory' | head")
run("cat /etc/os-release | head -3; nproc; free -g | head -2")
run("df -h / /tmp /kaggle/working /dev/shm 2>&1")
run("which docker podman skopeo crane; ls /usr/share/vulkan/icd.d /etc/vulkan/icd.d 2>&1; ls /usr/lib/x86_64-linux-gnu | grep -iE 'nvidia|vulkan|libGLX_nvidia|libnvidia-gl' | head -20")
run("find / -name 'nvidia_icd*.json' -o -name 'libGLX_nvidia*' -o -name 'libnvidia-glcore*' 2>/dev/null | head")
run("apt-get update -qq >/dev/null 2>&1; apt-get install -y -qq vulkan-tools libvulkan1 mesa-vulkan-drivers >/dev/null 2>&1; echo apt-exit=$?")
run("vulkaninfo --summary 2>&1 | head -40")
# Try pointing at an NVIDIA ICD if the driver libs exist but no ICD json is registered
run("ls /usr/lib/x86_64-linux-gnu/libnvidia-glvkspirv* /usr/lib/x86_64-linux-gnu/libGLX_nvidia* 2>&1 | head")
icd = '{"file_format_version":"1.0.0","ICD":{"library_path":"libGLX_nvidia.so.0","api_version":"1.3.0"}}'
open("/tmp/nv_icd.json", "w").write(icd)
run("VK_ICD_FILENAMES=/tmp/nv_icd.json vulkaninfo --summary 2>&1 | head -30")
run("pip download --no-deps -q nvidia-vulkan 2>&1 | tail -2")
run("python3 -c \"import torch;print(torch.__version__, torch.cuda.is_available(), torch.cuda.get_device_name(0))\" 2>&1 | tail -2")
log.close()
