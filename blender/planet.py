"""Procedural photoreal-style planet from orbit, rendered with Cycles on CPU.
Run: blender -b -P planet.py -- /path/to/out.png [samples]
Everything is procedural (no external textures needed).
"""
import sys
import math
import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = argv[0] if argv else "/tmp/planet.png"
SAMPLES = int(argv[1]) if len(argv) > 1 else 80

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


# ---------- helpers ----------
def new_mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    t = m.node_tree
    for n in list(t.nodes):
        t.nodes.remove(n)
    return m, t


def node(t, kind, **attrs):
    n = t.nodes.new(kind)
    for k, v in attrs.items():
        setattr(n, k, v)
    return n


def link(t, a, b):
    t.links.new(a, b)


def noise(t, vec, scale, detail, rough, dist=0.0):
    n = node(t, "ShaderNodeTexNoise", noise_dimensions="3D")
    n.inputs["Scale"].default_value = scale
    n.inputs["Detail"].default_value = detail
    n.inputs["Roughness"].default_value = rough
    n.inputs["Distortion"].default_value = dist
    link(t, vec, n.inputs["Vector"])
    return n


def ramp(t, fac, stops, interp="LINEAR"):
    r = node(t, "ShaderNodeValToRGB")
    r.color_ramp.interpolation = interp
    el = r.color_ramp.elements
    while len(el) > 1:
        el.remove(el[-1])
    el[0].position = stops[0][0]
    el[0].color = stops[0][1]
    for pos, col in stops[1:]:
        e = el.new(pos)
        e.color = col
    link(t, fac, r.inputs["Fac"])
    return r


def math_node(t, op, a=None, b=None, c=None, clamp=False):
    m = node(t, "ShaderNodeMath", operation=op)
    m.use_clamp = clamp
    for i, v in enumerate((a, b, c)):
        if v is None:
            continue
        if isinstance(v, (int, float)):
            m.inputs[i].default_value = v
        else:
            link(t, v, m.inputs[i])
    return m


def mix_rgb(t, blend, fac, c1, c2):
    m = node(t, "ShaderNodeMixRGB", blend_type=blend)
    if isinstance(fac, (int, float)):
        m.inputs["Fac"].default_value = fac
    else:
        link(t, fac, m.inputs["Fac"])
    for name, v in (("Color1", c1), ("Color2", c2)):
        if isinstance(v, tuple):
            m.inputs[name].default_value = v
        else:
            link(t, v, m.inputs[name])
    return m


# ---------- planet ----------
bpy.ops.mesh.primitive_uv_sphere_add(segments=160, ring_count=80, radius=1.0, location=(0, 0, 0))
planet = bpy.context.object
planet.name = "Planet"
bpy.ops.object.shade_smooth()

m, t = new_mat("PlanetSurface")
out = node(t, "ShaderNodeOutputMaterial")
tc = node(t, "ShaderNodeTexCoord")
obj = tc.outputs["Object"]

cont = noise(t, obj, 1.5, 8, 0.55, 0.25)
det = noise(t, obj, 7.0, 12, 0.6)

land_mask = ramp(t, cont.outputs["Fac"], [
    (0.0, (0, 0, 0, 1)), (0.505, (0, 0, 0, 1)), (0.515, (1, 1, 1, 1))])
land_ramp = ramp(t, cont.outputs["Fac"], [
    (0.50, (0.60, 0.50, 0.32, 1)),
    (0.53, (0.16, 0.28, 0.07, 1)),
    (0.60, (0.11, 0.21, 0.05, 1)),
    (0.67, (0.33, 0.25, 0.16, 1)),
    (0.76, (0.75, 0.75, 0.75, 1))])
detail_mod = ramp(t, det.outputs["Fac"], [
    (0.30, (0.55, 0.55, 0.55, 1)), (0.70, (1.0, 1.0, 1.0, 1))])
land_col = mix_rgb(t, "MULTIPLY", 0.7, land_ramp.outputs["Color"], detail_mod.outputs["Color"])

ocean_col = ramp(t, cont.outputs["Fac"], [
    (0.30, (0.004, 0.015, 0.06, 1)), (0.50, (0.02, 0.11, 0.20, 1))])

sep = node(t, "ShaderNodeSeparateXYZ")
link(t, obj, sep.inputs["Vector"])
absz = math_node(t, "ABSOLUTE", sep.outputs["Z"])
jit = math_node(t, "SUBTRACT", det.outputs["Fac"], 0.5)
jit2 = math_node(t, "MULTIPLY", jit.outputs[0], 0.14)
polar = math_node(t, "ADD", absz.outputs[0], jit2.outputs[0])
ice = ramp(t, polar.outputs[0], [(0.80, (0, 0, 0, 1)), (0.87, (1, 1, 1, 1))])

land_final = mix_rgb(t, "MIX", ice.outputs["Color"], land_col.outputs["Color"], (0.92, 0.92, 0.94, 1))
ocean_final = mix_rgb(t, "MIX", ice.outputs["Color"], ocean_col.outputs["Color"], (0.90, 0.93, 0.97, 1))

bump = node(t, "ShaderNodeBump")
bump.inputs["Strength"].default_value = 0.55
bump.inputs["Distance"].default_value = 0.05
link(t, det.outputs["Fac"], bump.inputs["Height"])

land_bsdf = node(t, "ShaderNodeBsdfPrincipled")
link(t, land_final.outputs["Color"], land_bsdf.inputs["Base Color"])
land_bsdf.inputs["Roughness"].default_value = 0.85
link(t, bump.outputs["Normal"], land_bsdf.inputs["Normal"])

ocean_rough = math_node(t, "MULTIPLY_ADD", ice.outputs["Color"], 0.75, 0.05)
# ice.outputs["Color"] is a color; math node takes its average, which is fine for a grayscale mask
ocean_bsdf = node(t, "ShaderNodeBsdfPrincipled")
link(t, ocean_final.outputs["Color"], ocean_bsdf.inputs["Base Color"])
link(t, ocean_rough.outputs[0], ocean_bsdf.inputs["Roughness"])

mix = node(t, "ShaderNodeMixShader")
link(t, land_mask.outputs["Color"], mix.inputs["Fac"])
link(t, ocean_bsdf.outputs["BSDF"], mix.inputs[1])
link(t, land_bsdf.outputs["BSDF"], mix.inputs[2])
link(t, mix.outputs["Shader"], out.inputs["Surface"])
planet.data.materials.append(m)

# ---------- clouds ----------
bpy.ops.mesh.primitive_uv_sphere_add(segments=128, ring_count=64, radius=1.010, location=(0, 0, 0))
clouds = bpy.context.object
clouds.name = "Clouds"
bpy.ops.object.shade_smooth()
m, t = new_mat("Clouds")
out = node(t, "ShaderNodeOutputMaterial")
tc = node(t, "ShaderNodeTexCoord")
warp = noise(t, tc.outputs["Object"], 2.5, 2, 0.5)
warp_s = node(t, "ShaderNodeVectorMath", operation="SCALE")
warp_s.inputs["Scale"].default_value = 0.55
link(t, warp.outputs["Color"], warp_s.inputs[0])
warped = node(t, "ShaderNodeVectorMath", operation="ADD")
link(t, tc.outputs["Object"], warped.inputs[0])
link(t, warp_s.outputs["Vector"], warped.inputs[1])
cn = noise(t, warped.outputs["Vector"], 3.4, 14, 0.62)
cmask = ramp(t, cn.outputs["Fac"], [(0.50, (0, 0, 0, 1)), (0.72, (0.92, 0.92, 0.92, 1))])
cl = node(t, "ShaderNodeBsdfPrincipled")
cl.inputs["Base Color"].default_value = (0.95, 0.96, 0.98, 1)
cl.inputs["Roughness"].default_value = 0.9
trans = node(t, "ShaderNodeBsdfTransparent")
cmix = node(t, "ShaderNodeMixShader")
link(t, cmask.outputs["Color"], cmix.inputs["Fac"])
link(t, trans.outputs["BSDF"], cmix.inputs[1])
link(t, cl.outputs["BSDF"], cmix.inputs[2])
link(t, cmix.outputs["Shader"], out.inputs["Surface"])
clouds.data.materials.append(m)

# ---------- atmosphere shell ----------
SUN_DIR = Vector((1.0, -0.45, 0.35)).normalized()
bpy.ops.mesh.primitive_uv_sphere_add(segments=128, ring_count=64, radius=1.045, location=(0, 0, 0))
atmo = bpy.context.object
atmo.name = "Atmosphere"
bpy.ops.object.shade_smooth()
m, t = new_mat("Atmosphere")
out = node(t, "ShaderNodeOutputMaterial")
lw = node(t, "ShaderNodeLayerWeight")
lw.inputs["Blend"].default_value = 0.5
rim = math_node(t, "POWER", lw.outputs["Facing"], 3.0)
tc = node(t, "ShaderNodeTexCoord")
nrm = node(t, "ShaderNodeVectorMath", operation="NORMALIZE")
link(t, tc.outputs["Object"], nrm.inputs[0])
dot = node(t, "ShaderNodeVectorMath", operation="DOT_PRODUCT")
link(t, nrm.outputs["Vector"], dot.inputs[0])
dot.inputs[1].default_value = tuple(SUN_DIR)
lit = ramp(t, dot.outputs["Value"], [(-0.05, (0, 0, 0, 1)), (0.45, (1, 1, 1, 1))])
strength = math_node(t, "MULTIPLY", rim.outputs[0], lit.outputs["Color"], clamp=True)
emi = node(t, "ShaderNodeEmission")
emi.inputs["Color"].default_value = (0.28, 0.52, 1.0, 1)
emi.inputs["Strength"].default_value = 3.5
trans = node(t, "ShaderNodeBsdfTransparent")
amix = node(t, "ShaderNodeMixShader")
link(t, strength.outputs[0], amix.inputs["Fac"])
link(t, trans.outputs["BSDF"], amix.inputs[1])
link(t, emi.outputs["Emission"], amix.inputs[2])
link(t, amix.outputs["Shader"], out.inputs["Surface"])
atmo.data.materials.append(m)

# ---------- moon ----------
bpy.ops.mesh.primitive_uv_sphere_add(segments=96, ring_count=48, radius=0.22, location=(1.55, -0.85, 0.55))
moon = bpy.context.object
moon.name = "Moon"
bpy.ops.object.shade_smooth()
m, t = new_mat("Moon")
out = node(t, "ShaderNodeOutputMaterial")
tc = node(t, "ShaderNodeTexCoord")
mn = noise(t, tc.outputs["Object"], 9.0, 10, 0.6)
vo = node(t, "ShaderNodeTexVoronoi", voronoi_dimensions="3D")
vo.inputs["Scale"].default_value = 14.0
link(t, tc.outputs["Object"], vo.inputs["Vector"])
crater = ramp(t, vo.outputs["Distance"], [(0.0, (0.0, 0.0, 0.0, 1)), (0.35, (1, 1, 1, 1))])
height = mix_rgb(t, "ADD", 0.6, mn.outputs["Fac"], crater.outputs["Color"])
mb = node(t, "ShaderNodeBump")
mb.inputs["Strength"].default_value = 1.0
mb.inputs["Distance"].default_value = 0.02
link(t, height.outputs["Color"], mb.inputs["Height"])
shade = ramp(t, mn.outputs["Fac"], [(0.3, (0.20, 0.19, 0.18, 1)), (0.7, (0.42, 0.40, 0.38, 1))])
mb_bsdf = node(t, "ShaderNodeBsdfPrincipled")
link(t, shade.outputs["Color"], mb_bsdf.inputs["Base Color"])
mb_bsdf.inputs["Roughness"].default_value = 0.95
link(t, mb.outputs["Normal"], mb_bsdf.inputs["Normal"])
link(t, mb_bsdf.outputs["BSDF"], out.inputs["Surface"])
moon.data.materials.append(m)

# ---------- sun ----------
sun_data = bpy.data.lights.new("Sun", "SUN")
sun_data.energy = 4.5
sun_data.angle = math.radians(0.53)
sun_data.color = (1.0, 0.96, 0.90)
sun = bpy.data.objects.new("Sun", sun_data)
scene.collection.objects.link(sun)
sun.rotation_euler = (-SUN_DIR).to_track_quat("-Z", "Y").to_euler()

# ---------- star field ----------
world = bpy.data.worlds.new("Space")
scene.world = world
world.use_nodes = True
t = world.node_tree
for n in list(t.nodes):
    t.nodes.remove(n)
wout = node(t, "ShaderNodeOutputWorld")
bg = node(t, "ShaderNodeBackground")
tc = node(t, "ShaderNodeTexCoord")
vo = node(t, "ShaderNodeTexVoronoi", voronoi_dimensions="3D")
vo.inputs["Scale"].default_value = 160.0
link(t, tc.outputs["Generated"], vo.inputs["Vector"])
sep = node(t, "ShaderNodeSeparateColor")
link(t, vo.outputs["Color"], sep.inputs["Color"])
pick = math_node(t, "GREATER_THAN", sep.outputs["Red"], 0.92)
bright = math_node(t, "SUBTRACT", sep.outputs["Red"], 0.92)
bright2 = math_node(t, "MULTIPLY_ADD", bright.outputs[0], 12.0, 0.25)
dot_ramp = ramp(t, vo.outputs["Distance"], [(0.0, (1, 1, 1, 1)), (0.15, (0, 0, 0, 1))])
s1 = math_node(t, "MULTIPLY", dot_ramp.outputs["Color"], pick.outputs[0])
s2 = math_node(t, "MULTIPLY", s1.outputs[0], bright2.outputs[0])
s3 = math_node(t, "MULTIPLY", s2.outputs[0], 7.0)
link(t, s3.outputs[0], bg.inputs["Strength"])
bg.inputs["Color"].default_value = (0.85, 0.9, 1.0, 1)
link(t, bg.outputs["Background"], wout.inputs["Surface"])

# ---------- camera ----------
cam_data = bpy.data.cameras.new("Cam")
cam_data.lens = 40
cam = bpy.data.objects.new("Cam", cam_data)
scene.collection.objects.link(cam)
cam.location = (0.0, -4.6, 0.55)
tt = cam.constraints.new("TRACK_TO")
tt.target = planet
tt.track_axis = "TRACK_NEGATIVE_Z"
tt.up_axis = "UP_Y"
scene.camera = cam

# ---------- render settings ----------
scene.render.engine = "CYCLES"
import os
if os.environ.get("DEVICE", "CPU") == "GPU":
    # Used by the Kaggle GPU job. Tries OptiX first (RTX/T4), then CUDA.
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = kind
            prefs.get_devices()
            gpus = [d for d in prefs.devices if d.type == kind]
            if gpus:
                for d in prefs.devices:
                    d.use = d.type in (kind, "CPU")
                scene.cycles.device = "GPU"
                print("Rendering on GPU with", kind, [d.name for d in gpus])
                break
        except Exception as e:
            print("GPU setup", kind, "failed:", e)
    else:
        print("No GPU found, falling back to CPU")
        scene.cycles.device = "CPU"
else:
    scene.cycles.device = "CPU"
scene.cycles.samples = SAMPLES
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = 0.02
scene.cycles.max_bounces = 4
scene.cycles.transparent_max_bounces = 12
# Denoising needs a Blender build with OpenImageDenoise (the official builds have it;
# Ubuntu's apt build does not). Set DENOISE=1 to turn it on.
import os
scene.cycles.use_denoising = os.environ.get("DENOISE", "0") == "1"
if scene.cycles.use_denoising:
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = 0.01
scene.cycles.sample_clamp_indirect = 10.0
scene.cycles.filter_width = 1.2
scene.render.resolution_x = int(os.environ.get("RES_X", "1280"))
scene.render.resolution_y = int(os.environ.get("RES_Y", "720"))
scene.render.resolution_percentage = 100
scene.view_settings.view_transform = "AgX"
try:
    scene.view_settings.look = "AgX - Punchy"
except Exception as e:
    print("look not set:", e)
scene.render.image_settings.file_format = "PNG"
scene.render.filepath = OUT
bpy.ops.render.render(write_still=True)
print("DONE", OUT)
