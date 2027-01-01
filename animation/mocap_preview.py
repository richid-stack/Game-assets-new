"""Put CMU motion capture on the MPFB human. usage: mocap_preview.py MPFB2_DIR OUT_DIR CLIP.bvh [...]
Motion data: mocap.cs.cmu.edu (free to use, may not be resold on its own)."""
import bpy, addon_utils, shutil, os, sys, importlib, math
from mathutils import Vector, Matrix

mpfb_dir, out = sys.argv[1], os.path.abspath(sys.argv[2]); clips = sys.argv[3:]
os.makedirs(out + "/frames", exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
base = bpy.utils.user_resource('EXTENSIONS', path='user_default', create=True)
shutil.copytree(os.path.join(mpfb_dir, 'src/mpfb'), os.path.join(base, 'mpfb'), dirs_exist_ok=True)
bpy.ops.extensions.repo_refresh_all(); addon_utils.modules_refresh()
addon_utils.enable('bl_ext.user_default.mpfb', default_set=True)
H = importlib.import_module('bl_ext.user_default.mpfb.services.humanservice').HumanService
body = H.create_human(); rig = H.add_builtin_rig(body, 'game_engine')
sc = bpy.context.scene; P = rig.pose.bones

sc = bpy.context.scene; P = rig.pose.bones
sc.render.fps = 24
from mathutils import Quaternion
rest = {b.name: b.matrix_local.copy() for b in rig.data.bones}
MAP = [('pelvis','Hips'),('spine_01','LowerBack'),('spine_02','Spine'),('spine_03','Spine1'),('neck_01','Neck1'),('head','Head')]
for s, S_ in (('l','Left'),('r','Right')):
    MAP += [('clavicle_'+s,S_+'Shoulder'),('upperarm_'+s,S_+'Arm'),('lowerarm_'+s,S_+'ForeArm'),('hand_'+s,S_+'Hand'),
            ('thigh_'+s,S_+'UpLeg'),('calf_'+s,S_+'Leg'),('foot_'+s,S_+'Foot')]
order = [b.name for b in rig.data.bones]            # parents come first
MAP.sort(key=lambda m: order.index(m[0]))
for t, _ in MAP: P[t].rotation_mode = 'QUATERNION'
for b in P:
    if any(f in b.name for f in ('index','middle','ring','pinky')):
        b.rotation_mode = 'XYZ'; b.rotation_euler.x = 0.6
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
for i in range(-17, 18):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, i * 0.35, 0.001))
    o = bpy.context.object; o.scale = (3, 0.008, 0.001); o.data.materials.append(line)
w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True
w.node_tree.nodes['Background'].inputs['Color'].default_value = (0.12, 0.15, 0.22, 1)
for name, energy, rot, col in (('key', 3.5, (0.8, 0.6, 0), (1, .85, .7)), ('rim', 4.0, (-1.0, -0.7, 0), (.5, .65, 1))):
    l = bpy.data.lights.new(name, 'SUN'); l.energy = energy; l.color = col
    o = bpy.data.objects.new(name, l); sc.collection.objects.link(o); o.rotation_euler = rot


cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); sc.collection.objects.link(cam); sc.camera = cam
cam.data.lens = 50
sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = 4; sc.cycles.use_denoising = True
sc.render.use_persistent_data = True; sc.render.resolution_x, sc.render.resolution_y = 400, 300
floor_rest = rest['foot_l'].translation.z
for clip in clips:
    name = os.path.splitext(os.path.basename(clip))[0]
    os.makedirs(f"{out}/frames/{name}", exist_ok=True)
    bpy.ops.import_anim.bvh(filepath=os.path.abspath(clip), axis_forward='-Z', axis_up='Y', rotate_mode='QUATERNION')
    src = bpy.context.object; S_ = src.data.bones
    step = 5                                           # 120 fps capture -> 24 fps
    last = int(src.animation_data.action.frame_range[1])
    frames = list(range(2, last + 1, step))[:144]      # at most 6 seconds
    scale = rest['pelvis'].translation.z / (S_['Hips'].head_local.z - S_['LeftFoot'].head_local.z + floor_rest)
    # align each target bone's rest direction with the source's, then copy the captured rotation
    fix = {t: (rig.data.bones[t].tail_local - rig.data.bones[t].head_local).rotation_difference(
               S_[s].tail_local - S_[s].head_local).to_matrix() for t, s in MAP}
    for t in ('pelvis', 'spine_01', 'spine_02', 'spine_03', 'neck_01', 'head', 'foot_l', 'foot_r'):
        fix[t] = Matrix.Identity(3)                    # these bones are laid out differently at rest
    hips, low = [], []
    for f in frames:
        sc.frame_set(f); hips.append((src.matrix_world @ src.pose.bones['Hips'].head) * scale)
        low.append(min((src.matrix_world @ src.pose.bones[n].head).z for n in ('LeftFoot', 'RightFoot')) * scale)
    lift = floor_rest - sorted(low)[len(low) // 20]
    start = Vector((hips[0].x, hips[0].y, 0))
    baked = []
    for i, f in enumerate(frames):
        sc.frame_set(f)
        for b in ('pelvis',): P[b].matrix_basis = Matrix()
        pose = {}
        for t, s in MAP:
            pb = src.pose.bones[s]
            D = (src.matrix_world @ pb.matrix).to_3x3() @ (src.matrix_world @ S_[s].matrix_local).to_3x3().inverted()
            R = (D.normalized() @ fix[t] @ rest[t].to_3x3()).to_4x4()
            bpy.context.view_layer.update()
            pos = hips[i] - start + Vector((0, 0, lift)) if t == 'pelvis' else P[t].head.copy()
            P[t].matrix = Matrix.Translation(pos) @ R
            bpy.context.view_layer.update()
            pose[t] = (P[t].location.copy(), P[t].rotation_quaternion.copy())
        baked.append(pose)
    bpy.data.objects.remove(src)
    for i, pose in enumerate(baked):
        for t, (l, q) in pose.items():
            P[t].location = l; P[t].rotation_quaternion = q
        bpy.context.view_layer.update()
        p = P['pelvis'].head
        travel = (hips[-1] - hips[0]); travel.z = 0
        fwd = travel.normalized() if travel.length > 0.5 else Vector((0, -1, 0))
        side = fwd.cross(Vector((0, 0, 1)))
        centre = Vector((p.x, p.y, 0.8))
        cam.location = centre + side * 3.4 + fwd * 1.8 + Vector((0, 0, 0.35))
        cam.rotation_euler = (centre - cam.location).to_track_quat('-Z', 'Y').to_euler()
        sc.render.filepath = f"{out}/frames/{name}/{i:04d}.png"
        if not os.path.exists(sc.render.filepath): bpy.ops.render.render(write_still=True)
    os.system(f'ffmpeg -loglevel error -y -framerate 24 -i "{out}/frames/{name}/%04d.png" -c:v libx264 -pix_fmt yuv420p "{out}/{name}.mp4"')
    print("CLIP DONE", name, len(frames), flush=True)
print("DONE")
