"""Stealth crouch walk on an MPFB human. usage: crouch_walk.py MPFB2_DIR OUT_DIR [--still]"""
import bpy, addon_utils, shutil, os, sys, importlib, math
from mathutils import Vector, Matrix

mpfb_dir, out = sys.argv[1], os.path.abspath(sys.argv[2]); still = "--still" in sys.argv
os.makedirs(out + "/frames", exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
base = bpy.utils.user_resource('EXTENSIONS', path='user_default', create=True)
shutil.copytree(os.path.join(mpfb_dir, 'src/mpfb'), os.path.join(base, 'mpfb'), dirs_exist_ok=True)
bpy.ops.extensions.repo_refresh_all(); addon_utils.modules_refresh()
addon_utils.enable('bl_ext.user_default.mpfb', default_set=True)
H = importlib.import_module('bl_ext.user_default.mpfb.services.humanservice').HumanService
body = H.create_human(); rig = H.add_builtin_rig(body, 'game_engine')
sc = bpy.context.scene; P = rig.pose.bones

T, CYCLES, FPS = 48, 2, 24          # frames per gait cycle (slow sneak)
S, DUTY, LIFT = 0.70, 0.66, 0.09    # stride (m), fraction of cycle planted, foot lift
sc.render.fps = FPS; sc.frame_start = 1; sc.frame_end = T * CYCLES

def empty(name, loc):
    e = bpy.data.objects.new(name, None); sc.collection.objects.link(e); e.location = loc; return e

def ik(bone, target, pole, angle):
    c = P[bone].constraints.new('IK'); c.target = target; c.pole_target = pole
    c.pole_angle = math.radians(angle); c.chain_count = 2; c.use_stretch = False

def solve_pole(bone, target, pole, mid, want):
    """add IK and pick the pole angle that bends the joint towards `want`"""
    ik(bone, target, pole, 0); c = P[bone].constraints[-1]; best = None
    for a in range(-180, 180, 15):
        c.pole_angle = math.radians(a); bpy.context.view_layer.update()
        err = (P[mid].head - want).length
        if best is None or err < best[0]: best = (err, a)
    c.pole_angle = math.radians(best[1])

rest = {b.name: b.matrix_local.copy() for b in rig.data.bones}
hip = rest['pelvis'].translation.copy(); ankle_z = rest['foot_l'].translation.z
feet, hands = {}, {}
for side, sx, off in (('l', 1, 0.0), ('r', -1, 0.5)):
    t = empty('ankle_' + side, (sx * 0.13, 0, ankle_z))
    k = empty('knee_' + side, (sx * 0.22, -1.2, 0.5))
    rot = empty('footrot_' + side, t.location); rot.rotation_mode = 'QUATERNION'
    feet[side] = (t, k, rot, off, sx)
    h = empty('wrist_' + side, (sx * 0.1, -0.35, 0.9)); e = empty('elbow_' + side, (sx * 0.8, 0.3, 0.4))
    hands[side] = (h, e, sx)

def set_world(name, matrix):
    P[name].matrix = matrix; bpy.context.view_layer.update()

def lean(name, ax, ay=0.0, az=0.0):
    """rotate a bone about world axes, keeping its current head position"""
    m = P[name].matrix.copy(); p = m.translation.copy()
    R = Matrix.Rotation(az, 4, 'Z') @ Matrix.Rotation(ay, 4, 'Y') @ Matrix.Rotation(ax, 4, 'X')
    set_world(name, Matrix.Translation(p) @ R @ Matrix.Translation(-p) @ m)

smooth = lambda s: s * s * (3 - 2 * s)

def pose(frame):
    t = (frame - 1) / T; yb = -S * t
    for side, (tgt, knee, rot, off, sx) in feet.items():
        u = t + off; n = math.floor(u); p = u - n
        y = -S * (n - off) - S * DUTY / 2; z = ankle_z; pitch = 0.0
        if p >= DUTY:
            s = (p - DUTY) / (1 - DUTY); y -= S * smooth(s); z += LIFT * math.sin(math.pi * s)
            pitch = 0.35 * math.sin(2 * math.pi * s)
        tgt.location = (sx * 0.13, y, z)
        knee.location = (sx * 0.28, y - 1.2, 0.5)
        rot.location = tgt.location
        rot.rotation_quaternion = (Matrix.Rotation(pitch, 4, 'X') @ rest['foot_' + side]).to_quaternion()
    a = 2 * math.pi * t
    sway = 0.035 * math.sin(a + 0.3); bob = 0.018 * math.cos(2 * a)
    pelvis = Vector((sway, yb + 0.04, 0.63 + bob))
    for n in ('pelvis', 'spine_01', 'spine_02', 'spine_03', 'neck_01', 'head', 'clavicle_l', 'clavicle_r'):
        P[n].matrix_basis = Matrix()
    bpy.context.view_layer.update()
    set_world('pelvis', Matrix.Translation(pelvis) @ rest['pelvis'].to_3x3().to_4x4())
    twist = 0.07 * math.sin(a)
    lean('pelvis', 0.20, 0, -twist)
    lean('spine_01', 0.18); lean('spine_02', 0.14, 0, twist); lean('spine_03', 0.08, 0, twist)
    lean('neck_01', -0.25, 0, -twist * .5); lean('head', -0.30, 0, -twist * .5)
    for side, (h, e, sx) in hands.items():
        lag = 0.012 * math.sin(a - 0.8)
        # two-handed low ready: hands together ahead of the chest
        h.location = (sx * 0.05 + sway * .5, yb - 0.42 + lag, 0.84 + bob * .6 + (0.015 if side == 'r' else -0.01))
        e.location = (sx * 0.9, yb + 0.35, 0.35)

# constraints are solved once on the first pose, then kept
pose(1)
for side, (tgt, knee, rot, off, sx) in feet.items():
    hp = P['thigh_' + side].head
    solve_pole('calf_' + side, tgt, knee, 'calf_' + side, (hp + tgt.location) / 2 + Vector((sx * .05, -0.6, 0)))
    c = P['foot_' + side].constraints.new('COPY_ROTATION'); c.target = rot
for side, (h, e, sx) in hands.items():
    sh = P['upperarm_' + side].head
    solve_pole('lowerarm_' + side, h, e, 'lowerarm_' + side, (sh + h.location) / 2 + Vector((sx * .4, .15, -.3)))

# fingers: relaxed curl
for b in P:
    if any(f in b.name for f in ('index', 'middle', 'ring', 'pinky')):
        b.rotation_mode = 'XYZ'; b.rotation_euler.x = 0.7

keyed = ['pelvis', 'spine_01', 'spine_02', 'spine_03', 'neck_01', 'head']
for n in keyed: P[n].rotation_mode = 'QUATERNION'
drift, last = 0.0, {}
for f in range(1, T * CYCLES + 1):
    sc.frame_set(f); pose(f)
    for n in keyed:
        P[n].keyframe_insert('location', frame=f); P[n].keyframe_insert('rotation_quaternion', frame=f)
    for group in (feet, hands):
        for v in group.values():
            for o in v[:2]: o.keyframe_insert('location', frame=f)
    for v in feet.values():
        v[2].keyframe_insert('location', frame=f); v[2].keyframe_insert('rotation_quaternion', frame=f)
# measure foot sliding while planted
for f in range(1, T * CYCLES + 1):
    sc.frame_set(f)
    for side, v in feet.items():
        u = (f - 1) / T + v[3]
        if u % 1 < DUTY:
            key = (side, math.floor(u)); pos = (rig.matrix_world @ P['foot_' + side].head).copy()
            last.setdefault(key, pos); drift = max(drift, (pos - last[key]).length)
print(f"CHECK max planted-foot drift: {drift * 100:.2f} cm")

def mat(name, rgb, rough=0.7):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']; b.inputs['Base Color'].default_value = (*rgb, 1)
    b.inputs['Roughness'].default_value = rough; return m

# simple dark tactical suit: skin on head and hands only
body.data.materials.clear()
for m in (mat('suit', (0.018, 0.022, 0.028)), mat('skin', (0.35, 0.18, 0.11)), mat('boots', (0.006, 0.006, 0.006), .5)):
    body.data.materials.append(m)
names = {g.index: g.name for g in body.vertex_groups}
def part(v):
    w = [(g.weight, names[g.group]) for g in v.groups if names[g.group] in rest]
    n = max(w)[1] if w else ''
    if n.startswith(('foot', 'ball')): return 2
    return 1 if n.startswith(('head', 'hand', 'thumb', 'index', 'middle', 'ring', 'pinky', 'neck')) else 0
parts = [part(v) for v in body.data.vertices]
for poly in body.data.polygons: poly.material_index = parts[poly.vertices[0]]

bpy.ops.mesh.primitive_plane_add(size=12); bpy.context.object.data.materials.append(mat('floor', (0.09, 0.09, 0.09)))
line = mat('line', (0.3, 0.3, 0.3))
for i in range(-16, 9):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, i * 0.35, 0.001))
    o = bpy.context.object; o.scale = (3, 0.008, 0.001); o.data.materials.append(line)
w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True
w.node_tree.nodes['Background'].inputs['Color'].default_value = (0.12, 0.15, 0.22, 1)
for name, energy, rot, col in (('key', 3.5, (0.8, 0.6, 0), (1, .85, .7)), ('rim', 4.0, (-1.0, -0.7, 0), (.5, .65, 1))):
    l = bpy.data.lights.new(name, 'SUN'); l.energy = energy; l.color = col
    o = bpy.data.objects.new(name, l); sc.collection.objects.link(o); o.rotation_euler = rot

cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); sc.collection.objects.link(cam); sc.camera = cam
cam.data.lens = 55
sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = 12; sc.cycles.use_denoising = True
sc.render.use_persistent_data = True
sc.render.resolution_x, sc.render.resolution_y = 480, 480
views = {'side': Vector((4.0, 0, 0.95)), 'front34': Vector((2.4, -3.2, 1.3))}
for f in ([7, 31] if still else range(1, T * CYCLES + 1)):
    sc.frame_set(f); centre = Vector((0, -S * (f - 1) / T - 0.05, 0.65))
    for name, offset in views.items():
        cam.location = centre + offset - Vector((0, 0, .65))
        cam.rotation_euler = (centre - cam.location).to_track_quat('-Z', 'Y').to_euler()
        sc.render.filepath = f"{out}/frames/{name}_{f:04d}.png"
        if not os.path.exists(sc.render.filepath): bpy.ops.render.render(write_still=True)
if not still:
    bpy.ops.wm.save_as_mainfile(filepath=out + '/crouch_walk.blend')
    bpy.ops.object.select_all(action='DESELECT'); rig.select_set(True); body.select_set(True)
    bpy.ops.export_scene.gltf(filepath=out + '/crouch_walk.glb', use_selection=True)
print("DONE")
