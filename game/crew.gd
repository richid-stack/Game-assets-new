extends Node3D
## A living person on the pad: a Microsoft Rocketbox profession avatar (MIT) with Quaternius Universal Animation
## Library clips (CC0) moved onto its skeleton at load time (retarget.gd), a name tape, and an optional walk route.
##
## Animations are in place (no root motion): this node moves itself along `route` when it has one.

const Retarget := preload("res://retarget.gd")
const NameTape := preload("res://nametape.gd")

const UAL1 := "res://models/ual/UAL1.glb"
const UAL2 := "res://models/ual/UAL2.glb"
const DIR := "res://models/crew/"

# animation name in the library -> [file, clip in that file]
const CLIPS := {
	"idle": ["UAL1", "Idle"],
	"talk": ["UAL1", "Idle_Talking"],
	"look": ["UAL1", "Idle_LookAround"],
	"tired": ["UAL1", "Idle_Tired"],
	"work": ["UAL1", "Interact"],
	"walk": ["UAL1", "Walk"],
	"fold": ["UAL2", "Idle_FoldArms"],
	"radio": ["UAL2", "Idle_TalkingPhone"],
	"sit": ["UAL1", "Sitting_Idle"],
	"sit_talk": ["UAL1", "Sitting_Talking"],
	"sit_nod": ["UAL1", "Sitting_Nodding"],
	"sit_look": ["UAL1", "Sitting_Idle02"],
}

var who := "Pilot_Female_01"                 # folder under res://models/crew/ (also the fbx name)
var tape := ""                               # text on the chest tape, "" for none
var tape_depth := 0.10                       # crew jackets sit closer to the body than the Left's does
var clip := "idle"                           # the clip playing when nothing else is going on
var extra_clips: Array = []                  # other clips to prepare (clip and "walk" are added for you)
var route: Array = []                        # Vector3 waypoints (world space); the crew member walks them in a loop
var walk_speed := 1.25
var pause_at_points := 4.0                   # seconds standing at each waypoint
var stand_clip := "idle"                     # what to do while paused at a waypoint
var talk_clip := "talk"                      # what to play while this person speaks (a seated crew member uses "sit_talk")
var seated := false                          # no route, no collision capsule: strapped into a couch
var model: Node3D
var anim: AnimationPlayer
var skeleton: Skeleton3D

var mouth := 0.0                             # 0 closed .. 1 wide open: set by whoever plays this person's voice
var _mouth_now := 0.0
var _jaw := -1
var _jaw_rest := Quaternion()
var _jaw_frame := Basis()                    # the jaw's parent in skeleton space, to turn "open" into a local rotation
var _lids: Array = []                        # [bone, rest origin, parent frame, direction] for each eyelid bone
var _blink_t := 2.5
var _blink := 0.0
var _voice_node: Node3D

var _leg := 0
var _wait := 0.0
var _yaw_target := 0.0
var _walking := false

static var _tex_cache := {}
static var blink_test := false               # --blink-test and --mouth-test: eyes shut or mouth wide open, to look at the face in a still
static var mouth_test := false

const JAW_OPEN := 0.30                       # radians at full open (about 17 degrees)
const BLINK_SECS := 0.16
const LID_TOP := 0.0085                      # metres the upper lid comes down in a blink
const LID_BOTTOM := 0.0035                   # and the lower lid comes up


func _ready() -> void:
	var path := DIR + who + "/Export/" + who + ".fbx"
	var ps := load(path) as PackedScene
	if ps == null:
		push_warning("crew model missing: " + path)
		return
	model = ps.instantiate() as Node3D
	add_child(model)
	# you cannot walk through a person
	if not seated:
		var body := StaticBody3D.new()
		var cs := CollisionShape3D.new()
		var cap := CapsuleShape3D.new()
		cap.radius = 0.3
		cap.height = 1.75
		cs.shape = cap
		cs.position.y = 0.875
		body.add_child(cs)
		add_child(body)
	skeleton = model.find_child("Skeleton3D", true, false) as Skeleton3D
	for c in model.get_children():
		if c is AnimationPlayer:
			c.queue_free()
	_set_materials()
	anim = AnimationPlayer.new()
	anim.name = "Anim"
	model.add_child(anim)
	anim.add_animation_library("", _make_library())
	model.rotation.y = _model_yaw()
	anim.play(clip)
	anim.seek(randf() * maxf(0.1, anim.current_animation_length), true)     # so neighbours are not in step
	if tape != "":
		NameTape.attach(self, skeleton, tape, tape_depth, true)
	_setup_face()
	if not route.is_empty():
		_yaw_target = rotation.y
		_wait = 0.1


func _wanted() -> Array:
	var w: Array = [clip, stand_clip, talk_clip]
	w.append_array(extra_clips)
	if not route.is_empty():
		w.append("walk")
	return w


func _model_yaw() -> float:
	var foot := skeleton.find_bone("Bip01 L Foot")
	var toe := skeleton.find_bone("Bip01 L Toe0")
	var rig := Retarget.Rig.new(skeleton, model)
	var f := rig.pos_m[toe] - rig.pos_m[foot]
	f.y = 0.0
	if f.length() < 1e-5:
		return 0.0
	return f.signed_angle_to(Vector3(0, 0, -1), Vector3.UP)


func _make_library() -> AnimationLibrary:
	var lib := AnimationLibrary.new()
	var dst_rig := Retarget.Rig.new(skeleton, model)
	var bone_map := Retarget.ual_to_bip01()
	var skel_path := String(model.get_path_to(skeleton))
	var wanted := _wanted()
	for which in ["UAL1", "UAL2"]:
		var scene: Node = null
		var src_rig = null
		for key in CLIPS:
			var spec: Array = CLIPS[key]
			if spec[0] != which or not (key in wanted) or lib.has_animation(key):
				continue
			if scene == null:
				scene = (load(UAL1 if which == "UAL1" else UAL2) as PackedScene).instantiate()
				var src_sk := scene.find_child("Skeleton3D", true, false) as Skeleton3D
				var yaw := Retarget.yaw_between(src_sk, scene, skeleton, model, "foot_l", "ball_l", "Bip01 L Foot", "Bip01 L Toe0")
				src_rig = Retarget.Rig.new(src_sk, scene, yaw)
			var ap := scene.find_child("AnimationPlayer", true, false) as AnimationPlayer
			var a := ap.get_animation(spec[1])
			if a == null:
				push_warning("missing animation " + String(spec[1]))
				continue
			var out := Retarget.convert(src_rig, dst_rig, bone_map, a, skel_path, "pelvis", "Bip01 Pelvis")
			out.loop_mode = Animation.LOOP_LINEAR
			lib.add_animation(key, out)
		if scene:
			scene.free()
	return lib


## Loads an avatar texture (jpg or png, see tools/shrink_crew_textures.py) and gives it mipmaps (imported textures
## come without them, which shimmers).
func _tex(base: String, normal := false) -> Texture2D:
	if _tex_cache.has(base):
		return _tex_cache[base]
	var t: Texture2D = null
	for ext in [".jpg", ".png"]:
		if ResourceLoader.exists(base + ext):
			t = load(base + ext) as Texture2D
			break
	if t == null:
		_tex_cache[base] = null
		return null
	var img := t.get_image()
	if img.is_compressed():
		img.decompress()
	img.generate_mipmaps(normal)
	var out := ImageTexture.create_from_image(img)
	_tex_cache[base] = out
	return out


## The avatar's own textures on plain PBR materials. Surface names look like "f168_body", "f168_head", "m111_helmet".
func _set_materials() -> void:
	var dir := DIR + who + "/Textures/"
	for mi in model.find_children("*", "MeshInstance3D", true, false):
		var m := mi as MeshInstance3D
		for i in range(m.mesh.get_surface_count()):
			var old := m.mesh.surface_get_material(i) as BaseMaterial3D
			if old == null:
				continue
			var key := String(old.resource_name)
			var color := _tex(dir + key + "_color")
			if color == null:
				continue
			var sm := StandardMaterial3D.new()
			sm.albedo_texture = color
			var nrm := _tex(dir + key + "_normal", true)
			if nrm:
				sm.normal_enabled = true
				sm.normal_texture = nrm
			sm.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
			sm.roughness = 0.85
			sm.metallic_specular = 0.3
			if key.contains("head"):
				sm.roughness = 0.55
				sm.metallic_specular = 0.4
				sm.subsurf_scatter_enabled = true
				sm.subsurf_scatter_strength = 0.2
			elif key.contains("opacity"):
				sm.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR
				sm.alpha_scissor_threshold = 0.5
			m.set_surface_override_material(i, sm)


# --- behaviour --------------------------------------------------------------------------------------------

func play(name: String, blend := 0.3) -> void:
	if anim and anim.has_animation(name) and anim.current_animation != name:
		anim.play(name, blend)


## Starts or stops this person's speaking gesture. Falls back to the idle clip when they stop.
func speak(on: bool) -> void:
	play(talk_clip if on else clip)


## Turns on the spot to face a point (world space).
func face_point(p: Vector3) -> void:
	var d := p - global_position
	d.y = 0.0
	if d.length() > 0.01:
		rotation.y = atan2(-d.x, -d.z)
		_yaw_target = rotation.y


## Where this person's voice comes from: their head.
func voice_anchor() -> Node3D:
	if _voice_node == null:
		var ba := BoneAttachment3D.new()
		ba.bone_name = "Bip01 Head"
		skeleton.add_child(ba)
		_voice_node = ba
	return _voice_node


# The avatars have the bones of a face (jaw, lips, eyelids). No clip uses them, so they stay where we put them.

func _setup_face() -> void:
	if skeleton == null:
		return
	_jaw = skeleton.find_bone("Bip01 MJaw")
	if _jaw >= 0:
		_jaw_rest = skeleton.get_bone_rest(_jaw).basis.get_rotation_quaternion()
		_jaw_frame = skeleton.get_bone_global_rest(skeleton.get_bone_parent(_jaw)).basis.orthonormalized()
	for n in ["LEyeBlinkTop", "REyeBlinkTop", "LEyeBlinkBottom", "REyeBlinkBottom"]:
		var b := skeleton.find_bone("Bip01 " + n)
		if b >= 0:
			var down := -1.0 if n.ends_with("Top") else 1.0
			_lids.append([b, skeleton.get_bone_rest(b).origin, skeleton.get_bone_global_rest(skeleton.get_bone_parent(b)).basis.orthonormalized(), down])
	_blink_t = randf_range(1.0, 4.0)


## Opens the jaw (about the avatar's own left-right axis) and closes the eyelids when blinking.
func _update_face(delta: float) -> void:
	if skeleton == null:
		return
	if _jaw >= 0:
		_mouth_now = lerpf(_mouth_now, 1.0 if mouth_test else mouth, 1.0 - exp(-delta * 24.0))
		var open := Basis(Vector3.RIGHT, _mouth_now * JAW_OPEN)
		var q := (_jaw_frame.inverse() * open * _jaw_frame).get_rotation_quaternion() * _jaw_rest
		skeleton.set_bone_pose_rotation(_jaw, q)
	_blink_t -= delta
	if _blink_t <= 0.0:
		_blink = BLINK_SECS
		_blink_t = randf_range(2.5, 6.0)
	_blink = maxf(0.0, _blink - delta)
	var closed := sin(clampf(1.0 - _blink / BLINK_SECS, 0.0, 1.0) * PI) if _blink > 0.0 else 0.0
	if blink_test:
		closed = 1.0
	for l in _lids:
		var d: Vector3 = (l[2] as Basis).inverse() * Vector3(0.0, l[3] * closed * (LID_TOP if l[3] < 0.0 else LID_BOTTOM), 0.0)
		skeleton.set_bone_pose_position(l[0], (l[1] as Vector3) + d)


func _process(delta: float) -> void:
	_update_face(delta)
	if route.is_empty() or anim == null:
		return
	if _wait > 0.0:
		_wait -= delta
		if _walking:
			_walking = false
			play(stand_clip)
		return
	var target: Vector3 = route[_leg]
	var d := target - global_position
	d.y = 0.0
	if d.length() < 0.15:
		_leg = (_leg + 1) % route.size()
		_wait = pause_at_points
		return
	if not _walking:
		_walking = true
		play("walk")
	_yaw_target = atan2(-d.x, -d.z)
	rotation.y = lerp_angle(rotation.y, _yaw_target, 1.0 - exp(-delta * 6.0))
	global_position += d.normalized() * minf(walk_speed * delta, d.length())
