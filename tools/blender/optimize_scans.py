"""Run inside Blender: blender -b -P optimize_scans.py -- <clean_dir> <out_dir> [max_polys] [max_tex]
Game-ready pass on the clean GLBs: decimate heavy meshes to max_polys, shrink textures to max_tex px, flag scale outliers.
Writes <out_dir>/game/<id>.glb and <out_dir>/optimize_stats.json. One bad model never stops the batch."""
import bpy, sys, os, json, glob
from mathutils import Vector

a = sys.argv[sys.argv.index("--") + 1:]
SRC, OUT = a[0], a[1]
MAXP = int(a[2]) if len(a) > 2 else 40000
MAXT = int(a[3]) if len(a) > 3 else 2048
os.makedirs(f"{OUT}/game", exist_ok=True)
stats = {}

def meshes(): return [o for o in bpy.context.scene.objects if o.type == "MESH"]

for f in sorted(glob.glob(f"{SRC}/*.glb")):
    mid = os.path.splitext(os.path.basename(f))[0]; s = {}
    try:
        bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=f)
        ms = meshes(); before = sum(len(o.data.polygons) for o in ms); s["polys_before"] = before
        if before > MAXP:
            ratio = MAXP / before
            for o in ms:
                n = len(o.data.polygons)
                if n < 500: continue
                bpy.context.view_layer.objects.active = o
                m = o.modifiers.new("dec", "DECIMATE"); m.ratio = max(ratio, 0.02)
                bpy.ops.object.modifier_apply(modifier=m.name)
        s["polys_after"] = sum(len(o.data.polygons) for o in meshes())
        for im in bpy.data.images:
            if im.size[0] > MAXT or im.size[1] > MAXT:
                k = MAXT / max(im.size); im.scale(max(1, int(im.size[0] * k)), max(1, int(im.size[1] * k))); s["tex_shrunk"] = True
        pts = [o.matrix_world @ Vector(c) for o in meshes() for c in o.bound_box]
        dims = [max(p[i] for p in pts) - min(p[i] for p in pts) for i in range(3)]
        s["size_m"] = [round(d, 3) for d in dims]
        mx = max(dims)
        if mx < 0.03 or mx > 60: s["scale_flag"] = f"largest side {mx:.3f} m looks wrong, check scale"
        bpy.ops.export_scene.gltf(filepath=f"{OUT}/game/{mid}.glb", export_format="GLB", export_image_format="JPEG", export_jpeg_quality=88)
        s["glb_mb"] = round(os.path.getsize(f"{OUT}/game/{mid}.glb") / 1048576, 2)
    except Exception as e:
        s["error"] = f"{type(e).__name__}: {e}"[:300]
    stats[mid] = s; print("DONE", mid, s.get("polys_before"), s.get("polys_after"), s.get("error", ""), flush=True)
json.dump(stats, open(f"{OUT}/optimize_stats.json", "w"), indent=1)
print("TOTAL", len(stats), "errors", sum(1 for v in stats.values() if "error" in v), "flags", sum(1 for v in stats.values() if "scale_flag" in v))
