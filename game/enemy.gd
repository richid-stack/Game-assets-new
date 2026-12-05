extends CharacterBody3D
## "The Left": a lost crew member. Realistic Rocketbox pilot model, Quaternius zombie animations
## moved onto his skeleton at load time (retarget.gd).
##
## States: lying (on the ground until woken) -> rising -> idle (shuffling, unaware) -> chase (heard or saw you)
## -> attack (bite, tears the suit) -> dead.

const Retarget := preload("res://retarget.gd")

const MODEL := "res://models/pilot_m/Export/Pilot_Male_01.fbx"
const TEX_DIR := "res://models/pilot_m/Textures/"
const UAL1 := "res://models/ual/UAL1.glb"
const UAL2 := "res://models/ual/UAL2.glb"

# animation name in the library -> source name in the UAL files
const CLIPS := {
	"idle": ["UAL2", "Zombie_Idle"],
	"walk": ["UAL2", "Zombie_Walk_Fwd"],
	"run": ["UAL2", "Zombie_Run_Fwd"],
	"bite": ["UAL2", "Zombie_Bite"],
	"scratch": ["UAL2", "Zombie_Scratch"],
	"rise": ["UAL2", "Zombie_Spawn"],
	"stagger": ["UAL2", "Hit_Knockback"],
	"hit_chest": ["UAL1", "Hit_Chest"],
	"hit_head": ["UAL1", "Hit_Head"],
	"die_a": ["UAL1", "Death01"],
	"die_b": ["UAL1", "Death02"],
}

static var _library: AnimationLibrary
static var _yaw_fix := Quaternion.IDENTITY

signal died
signal bit_player(damage: float)

var player: Node3D
var audio: Node                    # the sound manager, set by main
var trigger := ""                  # "cache": wakes when the player starts refilling at the cache
const PATCH_DEPTH := 0.17               # how far in front of the spine bones the jacket front sits
var patch := ""                    # a name tape sewn on the chest (the story's named Left); "" for the others
var state := "idle"
var health := 100.0
var model: Node3D
var anim: AnimationPlayer
var skeleton: Skeleton3D
var _t := 0.0
var _attack_cd := 0.0
var _sense := 0.0
var _wander_dir := Vector3.ZERO
var _wander_t := 0.0
var _rng := RandomNumberGenerator.new()
var _hit_flash := 0.0
var _voice_t := 0.0
var _stride := 0.0
var _chase_after_rise := false

var walk_speed := 1.1
var run_speed := 3.4
var sight_range := 28.0
var hear_walk := 9.0
var hear_sprint := 26.0
var hear_shot := 70.0


func _ready() -> void:
	_rng.randomize()
	var cs := CollisionShape3D.new()
	var cap := CapsuleShape3D.new()
	cap.radius = 0.38
	cap.height = 1.8
	cs.shape = cap
	cs.position.y = 0.9
	add_child(cs)
	_build_model()
	if patch != "":
		_build_patch()
	_voice_t = _rng.randf_range(2.0, 9.0)
	match String(get_meta("start_state", "idle")):
		"lying":
			_enter("lying")
		"rise":
			_enter("rising")
		_:
			_enter("idle")


# --- model and animation ----------------------------------------------------------------------------

func _build_model() -> void:
	var ps := load(MODEL) as PackedScene
	model = ps.instantiate() as Node3D
	add_child(model)
	skeleton = model.find_child("Skeleton3D", true, false) as Skeleton3D
	# the FBX ships its own empty "Take 001" player: not needed
	for c in model.get_children():
		if c is AnimationPlayer:
			c.queue_free()
	_set_materials()
	if _library == null:
		_library = _make_library()
	anim = AnimationPlayer.new()
	anim.name = "Anim"
	model.add_child(anim)
	anim.add_animation_library("", _library)
	# the library is built facing the model's own forward; turn the model so forward is -Z
	model.rotation.y = _model_yaw()
	anim.animation_finished.connect(_on_anim_finished)


## A name tape on the right breast. It is placed every time the skeleton updates, from where the shoulders, the
## spine and the pelvis actually are in that pose, so it follows the chest through the shamble and the fall
## and does not depend on this rig's bone axes (the retargeted clips do not keep the rest-pose bone frames).
var _tape: Node3D
var _tape_bones := PackedInt32Array()      # right shoulder, left shoulder, pelvis, lower chest, upper chest


func _build_patch() -> void:
	_tape_bones = PackedInt32Array([
		skeleton.find_bone("Bip01 R UpperArm"), skeleton.find_bone("Bip01 L UpperArm"),
		skeleton.find_bone("Bip01 Pelvis"), skeleton.find_bone("Bip01 Spine1"), skeleton.find_bone("Bip01 Spine2")])
	for i in _tape_bones:
		if i < 0:
			return
	_tape = Node3D.new()
	_tape.name = "NameTape"
	_tape.top_level = true                 # placed in world space by _place_patch
	add_child(_tape)
	var cloth := MeshInstance3D.new()
	var quad := QuadMesh.new()
	quad.size = Vector2(0.19, 0.055)       # a quad faces +Z, the way the tape's own z axis points (out of the chest)
	var mat := StandardMaterial3D.new()
	mat.albedo_color = Color(0.58, 0.59, 0.53)
	mat.roughness = 1.0
	quad.material = mat
	cloth.mesh = quad
	_tape.add_child(cloth)
	var text := Label3D.new()
	text.text = patch
	text.font_size = 38
	text.pixel_size = 0.0011
	text.modulate = Color(0.05, 0.05, 0.05)
	text.outline_size = 0
	text.double_sided = false
	text.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
	text.position = Vector3(0, 0, 0.002)
	_tape.add_child(text)
	skeleton.skeleton_updated.connect(_place_patch)


func _place_patch() -> void:
	if _tape == null or not is_instance_valid(skeleton):
		return
	var sx := skeleton.global_transform
	var p: Array[Vector3] = []
	for i in _tape_bones:
		p.append(sx * skeleton.get_bone_global_pose(i).origin)
	var right := (p[0] - p[1]).normalized()                  # to the wearer's right, along the shoulders
	var spine := (p[4] - p[2]).normalized()                  # up the torso
	var out := spine.cross(right).normalized()               # out of the chest
	var up := right.cross(out).normalized()
	# the right breast: a little above the lower chest, towards the right shoulder, on the front of the jacket
	var centre := p[3].lerp(p[4], 0.55) + right * 0.085 + out * PATCH_DEPTH
	# x is the reading direction (the wearer's left, to someone facing them), y up, z out of the cloth
	_tape.global_transform = Transform3D(Basis(-right, up, out), centre)


func _model_yaw() -> float:
	var foot := skeleton.find_bone("Bip01 L Foot")
	var toe := skeleton.find_bone("Bip01 L Toe0")
	var rig := Retarget.Rig.new(skeleton, model)
	var f := rig.pos_m[toe] - rig.pos_m[foot]
	f.y = 0.0
	if f.length() < 1e-5:
		return 0.0
	return f.signed_angle_to(Vector3(0, 0, -1), Vector3.UP)


func _skeleton_of(scene: Node) -> Skeleton3D:
	return scene.find_child("Skeleton3D", true, false) as Skeleton3D


func _make_library() -> AnimationLibrary:
	var lib := AnimationLibrary.new()
	var dst_rig := Retarget.Rig.new(skeleton, model)
	var bone_map := Retarget.ual_to_bip01()
	var skel_path := String(model.get_path_to(skeleton))
	for which in ["UAL1", "UAL2"]:
		var scene := (load(UAL1 if which == "UAL1" else UAL2) as PackedScene).instantiate()
		var src_sk := _skeleton_of(scene)
		var src_ap := scene.find_child("AnimationPlayer", true, false) as AnimationPlayer
		var yaw := Retarget.yaw_between(src_sk, scene, skeleton, model, "foot_l", "ball_l", "Bip01 L Foot", "Bip01 L Toe0")
		var src_rig := Retarget.Rig.new(src_sk, scene, yaw)
		for key in CLIPS:
			var spec: Array = CLIPS[key]
			if spec[0] != which:
				continue
			var a := src_ap.get_animation(spec[1])
			if a == null:
				push_warning("missing animation " + spec[1])
				continue
			var out := Retarget.convert(src_rig, dst_rig, bone_map, a, skel_path, "pelvis", "Bip01 Pelvis")
			if key in ["die_a", "die_b", "bite", "rise", "stagger", "hit_chest", "hit_head", "scratch"]:
				out.loop_mode = Animation.LOOP_NONE
			lib.add_animation(key, out)
		scene.free()
	return lib


static var _tex_cache := {}

## Loads an avatar texture and gives it mipmaps (imported scene textures come without them, which shimmers).
func _tex(name: String) -> Texture2D:
	if _tex_cache.has(name):
		return _tex_cache[name]
	var p := TEX_DIR + name
	if not ResourceLoader.exists(p):
		return null
	var t := load(p) as Texture2D
	var img := t.get_image()
	if img.is_compressed():
		img.decompress()
	img.generate_mipmaps(name.contains("_normal"))
	var out := ImageTexture.create_from_image(img)
	_tex_cache[name] = out
	return out


const SKIN_SHADER := """
shader_type spatial;
uniform sampler2D albedo_tex : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D normal_tex : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform float lift = 0.62;          // below 1 brightens the dark parts more than the light ones
uniform vec3 tint = vec3(1.0);
uniform float rough = 0.9;
uniform float spec = 0.3;
uniform float sss = 0.0;
uniform float dust = 0.55;          // how much grey-brown dust the lower body wears
uniform float grime = 0.25;         // blotchy dirt everywhere
varying vec3 wpos;
void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}
float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float vnoise(vec2 p) {
	vec2 i = floor(p); vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
}
void fragment() {
	vec3 c = texture(albedo_tex, UV).rgb;
	c = pow(c, vec3(lift)) * tint;
	float h = wpos.y - NODE_POSITION_WORLD.y;
	float low = smoothstep(1.3, 0.0, h);
	float blotch = vnoise(UV * 38.0) * 0.6 + vnoise(UV * 9.0) * 0.4;
	vec3 dust_col = vec3(0.30, 0.20, 0.14);
	c = mix(c, dust_col, clamp(low * dust * (0.55 + 0.6 * blotch), 0.0, 0.85));
	c = mix(c, c * vec3(0.45, 0.42, 0.40), grime * smoothstep(0.35, 0.75, blotch));
	ALBEDO = c;
	NORMAL_MAP = texture(normal_tex, UV).rgb;
	ROUGHNESS = rough;
	SPECULAR = spec;
	SSS_STRENGTH = sss;
}
"""

static var _skin_shader: Shader


## Real skin and cloth from the avatar's own textures, drained of colour, dusty and dirty.
func _set_materials() -> void:
	if _skin_shader == null:
		_skin_shader = Shader.new()
		_skin_shader.code = SKIN_SHADER
	for mi in model.find_children("*", "MeshInstance3D", true, false):
		var m := mi as MeshInstance3D
		for i in range(m.mesh.get_surface_count()):
			var old := m.mesh.surface_get_material(i) as BaseMaterial3D
			var is_head := String(old.resource_name).contains("head") if old else (i == 1)
			var prefix := "m150_head" if is_head else "m150_body"
			var sm := ShaderMaterial.new()
			sm.shader = _skin_shader
			sm.set_shader_parameter("albedo_tex", _tex(prefix + "_color.tga"))
			sm.set_shader_parameter("normal_tex", _tex(prefix + "_normal.tga"))
			if is_head:
				sm.set_shader_parameter("lift", 0.9)
				sm.set_shader_parameter("tint", Vector3(0.88, 0.93, 0.84))   # a little grey: bloodless, not dead white
				sm.set_shader_parameter("rough", 0.55)
				sm.set_shader_parameter("spec", 0.4)
				sm.set_shader_parameter("sss", 0.35)
				sm.set_shader_parameter("dust", 0.25)
				sm.set_shader_parameter("grime", 0.45)
			else:
				sm.set_shader_parameter("lift", 0.6)
				sm.set_shader_parameter("rough", 0.92)
				sm.set_shader_parameter("spec", 0.25)
			m.set_surface_override_material(i, sm)


# --- behaviour --------------------------------------------------------------------------------------------

func _enter(s: String) -> void:
	state = s
	_t = 0.0
	match s:
		"lying":
			_play("rise", 0.0)
			anim.seek(0.0, true)
			anim.pause()
		"rising":
			_play("rise", 0.05)
			if audio:
				audio.play_at("drop_thud", global_position, -2.0, 0.8, 0.1, 5.0, 70.0)
				audio.play_at("zombie_groan", global_position + Vector3(0, 0.6, 0), 0.0, 0.85, 0.05)
		"idle":
			_play("idle", 0.4)
		"chase":
			_play("run" if _rng.randf() < 0.35 else "walk", 0.3)
		"attack":
			_play("bite", 0.15)
			_attack_cd = 0.0
			if audio:
				audio.play_at("zombie_rasp", global_position + Vector3(0, 1.5, 0), 3.0, 1.0, 0.08, 6.0)
		"stagger":
			_play("stagger", 0.1)
		"dead":
			_play("die_a" if _rng.randf() < 0.5 else "die_b", 0.1)
			collision_layer = 0
			collision_mask = 1
			if audio:
				if audio.has_slot("zombie_death"):
					audio.play_at("zombie_death", global_position + Vector3(0, 1.2, 0), 2.0, 1.0, 0.05)
				else:
					audio.play_at("zombie_groan", global_position + Vector3(0, 1.4, 0), 0.0, 0.7, 0.05)
				get_tree().create_timer(1.1).timeout.connect(func() -> void:
					if is_inside_tree():
						audio.play_at("drop_thud", global_position, -3.0, 0.9, 0.1, 5.0, 70.0))
			died.emit()


func _play(clip: String, blend := 0.2) -> void:
	if anim and anim.has_animation(clip):
		anim.play(clip, blend)


## Gets up off the ground. `angry` sends it straight after the player.
func wake(angry := true) -> void:
	if state != "lying":
		return
	_chase_after_rise = angry
	_enter("rising")


func _on_anim_finished(clip: StringName) -> void:
	match state:
		"rising":
			_enter("chase" if _chase_after_rise else "idle")
		"stagger":
			_enter("chase")
		"attack":
			_enter("chase" if _player_dist() < 14.0 else "idle")


func _player_dist() -> float:
	if player == null:
		return 1e9
	return global_position.distance_to(player.global_position)


## How loud the player is right now, in metres: how far away a shuffling Left will notice you.
func _noise_radius() -> float:
	if player == null:
		return 0.0
	var r := 2.5
	if player.get("moving"):
		r = hear_walk
	if player.get("sprinting"):
		r = hear_sprint
	return r


func hear_shot_at(pos: Vector3) -> void:
	var d := global_position.distance_to(pos)
	if state == "idle" and d < hear_shot:
		_enter("chase")
	elif state == "lying" and d < 35.0:
		wake(true)


func take_hit(damage: float, headshot: bool) -> void:
	if state == "dead":
		return
	health -= damage * (4.0 if headshot else 1.0)
	_hit_flash = 0.15
	if health <= 0.0:
		_enter("dead")
	elif state == "lying":
		wake(true)
	elif state == "rising":
		pass
	elif state != "attack":
		_play("hit_head" if headshot else "hit_chest", 0.05)
		if state == "idle":
			_enter("chase")
		elif _rng.randf() < 0.25:
			_enter("stagger")


func _physics_process(delta: float) -> void:
	_t += delta
	if state == "dead" or state == "rising" or state == "lying":
		velocity.x = 0.0
		velocity.z = 0.0
		_ground(delta, Vector3.ZERO)
		if state == "lying" and _player_dist() < 4.5:
			wake(true)      # you walked right up to it
		return
	var d := _player_dist()
	_voice(delta)
	var to := Vector3.ZERO
	if player:
		to = player.global_position - global_position
		to.y = 0.0

	match state:
		"idle":
			# wander slowly; notice the player by sound or by sight
			_wander_t -= delta
			if _wander_t <= 0.0:
				_wander_t = _rng.randf_range(3.0, 7.0)
				_wander_dir = Vector3.ZERO if _rng.randf() < 0.45 else Vector3(_rng.randf_range(-1, 1), 0, _rng.randf_range(-1, 1)).normalized()
				_play("walk" if _wander_dir != Vector3.ZERO else "idle", 0.5)
			_face(_wander_dir, delta, 1.5)
			_ground(delta, _wander_dir * walk_speed * 0.6)
			var facing := -global_transform.basis.z
			var in_view := to.normalized().dot(facing) > 0.3
			if d < _noise_radius() or (d < sight_range and in_view and d < 14.0):
				_sense += delta
				if _sense > 0.8:
					_enter("chase")
			else:
				_sense = maxf(0.0, _sense - delta * 0.5)
		"chase":
			_face(to, delta, 4.0)
			var speed := run_speed if anim.current_animation == "run" else walk_speed * 1.3
			_ground(delta, to.normalized() * speed)
			if d < 1.5:
				_enter("attack")
			elif d > 60.0:
				_enter("idle")
		"attack":
			_face(to, delta, 6.0)
			_ground(delta, Vector3.ZERO)
			_attack_cd += delta
			# the bite lands partway through the animation
			if _attack_cd > 0.55 and _attack_cd - delta <= 0.55 and d < 1.9:
				bit_player.emit(14.0)
		"stagger":
			_ground(delta, Vector3.ZERO)


func _voice(delta: float) -> void:
	if audio == null:
		return
	_voice_t -= delta
	if _voice_t <= 0.0:
		var chasing := state == "chase" or state == "attack"
		_voice_t = _rng.randf_range(2.5, 5.5) if chasing else _rng.randf_range(8.0, 17.0)
		audio.play_at("zombie_groan", global_position + Vector3(0, 1.5, 0), 3.0 if chasing else 0.0, _rng.randf_range(0.85, 1.1))
	# footsteps by distance covered
	var v := Vector2(velocity.x, velocity.z).length()
	if is_on_floor() and v > 0.4:
		_stride += v * delta
		if _stride > 1.05:
			_stride = 0.0
			audio.play_at("step", global_position, -2.0 if v > 2.0 else -6.0, _rng.randf_range(0.75, 0.95), 0.08, 5.0, 60.0)


func _face(dir: Vector3, delta: float, turn_speed: float) -> void:
	if dir.length() < 0.01:
		return
	var want := atan2(-dir.x, -dir.z)
	rotation.y = lerp_angle(rotation.y, want, minf(1.0, turn_speed * delta))


func _ground(delta: float, wish: Vector3) -> void:
	velocity.x = move_toward(velocity.x, wish.x, 6.0 * delta)
	velocity.z = move_toward(velocity.z, wish.z, 6.0 * delta)
	velocity.y -= 8.0 * delta
	move_and_slide()
	if is_on_floor():
		velocity.y = 0.0
