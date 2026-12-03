"""Render one small thumbnail per model. Run headless:

    blender -b -P tools/blender_render.py -- jobs.json

jobs.json is a list of {"path": <model file>, "out": <png path>}. A model that fails to import or render is
reported and skipped; the run carries on. CPU Cycles is used on purpose: it needs no GPU and no display.
"""
import json
import math
import sys

import bpy
from mathutils import Vector

SIZE = 320


def _import_fbx(path: str) -> None:
    """Blender 5 moved FBX import to wm.fbx_import (C++/ufbx); older builds use import_scene.fbx."""
    import os
    attempts = []
    if hasattr(bpy.ops.wm, "fbx_import"):
        attempts.append(lambda: bpy.ops.wm.fbx_import(filepath=path))
    attempts.append(lambda: bpy.ops.import_scene.fbx(filepath=path))
    attempts.append(lambda: bpy.ops.import_scene.fbx(directory=os.path.dirname(path) + os.sep,
                                                     files=[{"name": os.path.basename(path)}]))
    last = None
    for attempt in attempts:
        try:
            attempt()
            return
        except Exception as exc:  # noqa: BLE001 - try the next importer
            last = exc
    raise last


def _import(path: str) -> None:
    low = path.lower()
    if low.endswith((".glb", ".gltf")):
        bpy.ops.import_scene.gltf(filepath=path)
    elif low.endswith(".fbx"):
        _import_fbx(path)
    elif low.endswith(".obj"):
        bpy.ops.wm.obj_import(filepath=path)
    else:
        raise ValueError(f"unsupported model type: {path}")


def _bounds() -> tuple[Vector, float] | None:
    pts = []
    for ob in bpy.context.scene.objects:
        if ob.type == "MESH":
            pts += [ob.matrix_world @ Vector(c) for c in ob.bound_box]
    if not pts:
        return None
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return (lo + hi) / 2, max((hi - lo).length / 2, 1e-4)


def render_one(path: str, out: str) -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    _import(path)
    found = _bounds()
    if found is None:
        raise ValueError("no mesh in file")
    centre, radius = found

    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 24
    scene.cycles.use_denoising = False
    scene.render.resolution_x = scene.render.resolution_y = SIZE
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = out

    world = bpy.data.worlds.new("w")
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.62, 0.64, 0.68, 1)
    bg.inputs[1].default_value = 1.0
    scene.world = world

    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    sun.data.energy = 3.0
    sun.rotation_euler = (math.radians(50), math.radians(10), math.radians(35))
    scene.collection.objects.link(sun)

    cam_data = bpy.data.cameras.new("cam")
    cam_data.lens = 50
    cam = bpy.data.objects.new("cam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam
    half_fov = 2 * math.atan(cam_data.sensor_width / (2 * cam_data.lens)) / 2
    dist = radius / math.sin(half_fov) * 1.15
    az, el = math.radians(35), math.radians(20)
    cam.location = centre + Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el))) * dist
    cam.rotation_euler = (centre - cam.location).to_track_quat("-Z", "Y").to_euler()
    bpy.ops.render.render(write_still=True)


def main() -> None:
    jobs = json.load(open(sys.argv[sys.argv.index("--") + 1]))
    ok = 0
    for job in jobs:
        try:
            render_one(job["path"], job["out"])
            ok += 1
        except Exception as exc:  # noqa: BLE001 - report and carry on
            print(f"RENDER-FAIL {job['path']}: {exc}")
    print(f"RENDERED {ok}/{len(jobs)}")


main()
