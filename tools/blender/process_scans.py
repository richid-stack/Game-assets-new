"""Run inside Blender: blender -b -P process_scans.py -- <models_dir> <out_dir>
For every glTF under models_dir (Poly Haven folders and unzipped Sketchfab models): import, measure, put the origin at the
bottom centre, render a Workbench thumbnail, export a clean GLB. Writes <out_dir>/scan_stats.json, thumbs/<id>.png, clean/<id>.glb.
One bad model never stops the batch."""
import bpy, sys, os, json, glob, math, traceback
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
SRC, OUT = argv[0], argv[1]
os.makedirs(f"{OUT}/thumbs", exist_ok=True); os.makedirs(f"{OUT}/clean", exist_ok=True)

def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)

def meshes():
    return [o for o in bpy.context.scene.objects if o.type == "MESH"]

def bounds(objs):
    pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi

def render_thumb(path, lo, hi):
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_WORKBENCH"; sc.render.resolution_x = sc.render.resolution_y = 384
    sc.display.shading.light = "STUDIO"; sc.display.shading.color_type = "TEXTURE"
    sc.world = bpy.data.worlds.new("w"); sc.world.color = (0.5, 0.5, 0.5)
    c = (lo + hi) / 2; r = max((hi - lo).length, 0.01)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
    cam.location = c + Vector((0.9, -1.2, 0.7)) * r * 0.9
    d = c - cam.location; cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    sc.render.filepath = path; bpy.ops.render.render(write_still=True)

stats = {}
files = sorted(glob.glob(f"{SRC}/**/*.gltf", recursive=True) + glob.glob(f"{SRC}/**/*.glb", recursive=True))
seen = set()
for f in files:
    rel = os.path.relpath(f, SRC).split(os.sep)
    mid = "-".join(rel[:2]) if rel[0] in ("polyhaven", "sketchfab") and len(rel) > 2 else rel[0]
    if mid in seen: continue
    seen.add(mid)
    s = {"file": os.path.relpath(f, SRC)}
    try:
        reset(); bpy.ops.import_scene.gltf(filepath=f)
        ms = meshes()
        if not ms: s["error"] = "no mesh"; stats[mid] = s; continue
        s["objects"] = len(ms); s["tris"] = sum(len(o.data.polygons) for o in ms)  # polygons; ngons counted once
        s["materials"] = len({m.name for o in ms for m in o.data.materials if m})
        s["images"] = len(bpy.data.images)
        lo, hi = bounds(ms); size = hi - lo
        s["size_m"] = [round(v, 3) for v in size]
        s["has_uv"] = all(o.data.uv_layers for o in ms)
        # origin to bottom centre
        shift = Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))
        for o in bpy.context.scene.objects:
            if o.parent is None: o.location -= shift
        bpy.context.view_layer.update()
        lo, hi = bounds(meshes())
        render_thumb(f"{OUT}/thumbs/{mid}.png", lo, hi)
        bpy.ops.export_scene.gltf(filepath=f"{OUT}/clean/{mid}.glb", export_format="GLB")
        s["glb_mb"] = round(os.path.getsize(f"{OUT}/clean/{mid}.glb") / 1048576, 2)
    except Exception as e:
        s["error"] = f"{type(e).__name__}: {e}"[:300]
    stats[mid] = s
    print("DONE", mid, s.get("tris"), s.get("error", ""), flush=True)
json.dump(stats, open(f"{OUT}/scan_stats.json", "w"), indent=1)
print("TOTAL", len(stats), "ok", sum(1 for v in stats.values() if "error" not in v))
