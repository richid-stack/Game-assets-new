extends Node3D
## Prologue, chapter one: Earth, Pad 3, dawn. You walk the last few hundred metres to the vehicle with the crew,
## watch the ship being named and stencilled, ride the tower lift up to the access arm and board.
## Everything here is the public stand-in version: primitive pad and rocket, Poly Haven concrete and asphalt,
## Rocketbox crew. (The private build may swap in better models; see the status doc.)
##
## Coordinates: the vehicle's axis is the origin; +Z is south (the road comes in from there), -Z is north,
## +X is east (the sun). Metres.

signal finished

const CrewScript := preload("res://crew.gd")
const PlayerScript := preload("res://player.gd")
const AudioScript := preload("res://audio.gd")
const Kit := preload("res://kit.gd")
const LaunchScript := preload("res://launch.gd")
const Voice := preload("res://voice.gd")

const HULL_R := 4.4
const HULL_TOP := 84.0
const TABLE_R := 6.2
const TABLE_H := 3.2
const TOWER_X := -22.0
const CAR_X := -17.4                  # lift car centre (east face of the tower)
const TOP_Y := 60.0                   # access arm level
const RIDE_SECS := 24.0
const LETTER_SECS := 5.0              # the painter does one letter this often
const NAME := "MERIDIAN"
const STENCIL_TOP := 31.0
const STENCIL_STEP := 2.8
const SKY_DIR := "res://models/sky/"
const SKY_FILE := "kloppenheim_06_puresky_2k"       # Poly Haven HDRI, CC0 (staged by the "Stage game models" workflow)
const SKY_SUN := Vector2(0.608, 0.459)              # where the sun is in that picture (u across, v down)
const SKY_ENERGY := 0.5
const SKY_TURN := 1.0                               # +1 or -1: which way Environment.sky_rotation turns the picture
const HULL_FACE := Vector3(-0.7071, 0.0, 0.7071)   # the side of the hull the name goes on: toward the road, away from the sun

const START := Vector3(0.0, 0.0, 178.0)
const VAN_POS := Vector3(5.4, 0.0, 152.0)
const GATE_Z := 100.0
const BASE_GROUP := Vector3(-10.5, 0.0, 9.0)

var bot_on := false
var film := false                     # --film: a slower, looking-around bot for recording a video (the game quits at the end)
var shot_name := ""
var launch_only := false              # --launch: start in the capsule (chapter two), e.g. with --film to record it
var state := "walk"                   # walk | ride | arm | board | done
var player: CharacterBody3D
var audio: Node

var _t := 0.0
var _beats := {}
var _lines: Array = []
var _line_left := 0.0
var _log_queue: Array = []            # Voss's recorder logs wait their turn so that they are not spoken over somebody
var _log_voice_left := 0.0
var _mouth_who := ""                  # whose mouth moves to the voice that is playing, and to what
var _mouth_env := ""
var _mouth_t := 0.0
var _log_left := 0.0
var _stencil_t := -1.0                # < 0 until the ship is named
var _letters: Array[Label3D] = []
var _paint_lift: Node3D
var _painter: Node3D
var _paint_mast: MeshInstance3D
var _paint_arm: MeshInstance3D
var _car: Node3D
var _gate_s: StaticBody3D
var _gate_e: StaticBody3D
var _ride_t := 0.0
var _ride_off := Vector3.ZERO
var _board_t := 0.0
var _crew := {}                       # name -> crew node
var _env: Environment                 # the world's environment and sun, so chapter two can take them over
var _sun: DirectionalLight3D
var _speaker := ""                    # who is talking now (their gesture stops when the line ends)
var _launch                           # chapter two, once it has begun
var _intro_t := -1.0                 # >= 0 while the opening card is up
var _bot_step := 0

# HUD
var _hud: CanvasLayer
var _fade: ColorRect
var _card_title: Label
var _card_body: Label
var _sub_name: Label
var _sub_text: Label
var _log_label: Label
var _prompt: Label
var _hint: Label
var _font: Font


func _ready() -> void:
	for a in OS.get_cmdline_user_args():
		if a == "--bot":
			bot_on = true
		elif a == "--film":
			film = true
		elif a == "--launch":
			launch_only = true
		elif a == "--blink-test":
			CrewScript.blink_test = true
		elif a == "--mouth-test":
			CrewScript.mouth_test = true
		elif a.begins_with("--shot="):
			shot_name = a.substr(7)
	_build_environment()
	_build_ground()
	_build_horizon()
	_build_pad_props()
	_build_vehicle()
	_build_tower()
	_build_lift()
	_build_arm()
	_build_painter()
	_build_crew()
	_build_player()
	_build_hud()
	_build_audio()
	if launch_only and shot_name == "":
		_start_launch()
	elif shot_name != "":
		_setup_shot(shot_name)
	elif film:
		player.bot_active = true
		_hint.visible = false
		_start_intro()
	elif bot_on:
		player.bot_active = true
	else:
		Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
		_start_intro()


# --- the world ---------------------------------------------------------------------------------------------

## The photographed sky, or null (not staged, or no renderer to read it: the headless bot runs on the procedural sky).
func _sky_texture() -> Texture2D:
	if DisplayServer.get_name() == "headless":
		return null
	var path := SKY_DIR + SKY_FILE + ".hdr"
	if not ResourceLoader.exists(path):
		return null
	return load(path) as Texture2D


func _build_environment() -> void:
	var sky := Sky.new()
	var toward_sun := Vector3(0.80, 0.14, -0.45).normalized()       # a few degrees above the east-north-east horizon
	var pano := _sky_texture()
	var sky_yaw := 0.0
	if pano:
		# a real photographed dawn sky (Poly Haven, CC0), turned so its sun sits where the sun light shines from
		var pm := PanoramaSkyMaterial.new()
		pm.panorama = pano
		pm.energy_multiplier = SKY_ENERGY
		sky.sky_material = pm
		var th := SKY_SUN.x * TAU
		var ph := SKY_SUN.y * PI
		var d := Vector3(sin(th) * sin(ph), cos(ph), -cos(th) * sin(ph))
		var want_az := atan2(toward_sun.x, -toward_sun.z)
		sky_yaw = (atan2(d.x, -d.z) - want_az) * SKY_TURN
		var flat := Vector2(d.x, d.z).length()
		toward_sun = Vector3(sin(want_az) * flat, d.y, -cos(want_az) * flat)      # same height as the sun in the picture
	else:
		var sky_mat := ProceduralSkyMaterial.new()
		sky_mat.sky_top_color = Color(0.17, 0.27, 0.48)
		sky_mat.sky_horizon_color = Color(0.96, 0.66, 0.48)
		sky_mat.sky_curve = 0.22
		sky_mat.ground_horizon_color = Color(0.70, 0.52, 0.42)
		sky_mat.ground_bottom_color = Color(0.20, 0.17, 0.17)
		sky_mat.ground_curve = 0.06
		sky_mat.sun_angle_max = 28.0
		sky_mat.sun_curve = 0.12
		sky.sky_material = sky_mat

	var env := Environment.new()
	env.background_mode = Environment.BG_SKY
	env.sky = sky
	env.sky_rotation = Vector3(0.0, sky_yaw, 0.0)
	env.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	env.ambient_light_energy = 0.9
	env.reflected_light_source = Environment.REFLECTION_SOURCE_SKY
	env.tonemap_mode = Environment.TONE_MAPPER_ACES
	env.tonemap_exposure = 0.9
	env.glow_enabled = true
	env.glow_intensity = 0.5
	env.glow_bloom = 0.03
	env.glow_hdr_threshold = 1.2
	env.ssao_enabled = true
	env.ssao_radius = 1.2
	env.ssao_intensity = 1.8
	env.volumetric_fog_enabled = true
	env.volumetric_fog_density = 0.004
	env.volumetric_fog_albedo = Color(0.92, 0.72, 0.62)
	env.volumetric_fog_length = 260.0
	env.volumetric_fog_anisotropy = 0.5
	env.fog_enabled = true
	env.fog_light_color = Color(0.82, 0.60, 0.50)
	env.fog_density = 0.0011
	env.fog_sky_affect = 0.35
	env.fog_aerial_perspective = 0.4
	env.adjustment_enabled = true
	env.adjustment_contrast = 1.05
	env.adjustment_saturation = 1.04
	var we := WorldEnvironment.new()
	we.environment = env
	add_child(we)
	_env = env

	# the sun
	var sun := DirectionalLight3D.new()
	sun.light_color = Color(1.0, 0.70, 0.47)
	sun.light_energy = 2.1
	sun.light_angular_distance = 0.5
	sun.shadow_enabled = true
	sun.shadow_blur = 1.4
	sun.directional_shadow_max_distance = 260.0
	sun.light_volumetric_fog_energy = 1.0
	sun.transform = Transform3D(Basis.looking_at(-toward_sun, Vector3.UP), Vector3.ZERO)
	add_child(sun)
	_sun = sun


func _build_ground() -> void:
	# dry scrub all round
	var scrub := MeshInstance3D.new()
	var pm := PlaneMesh.new()
	pm.size = Vector2(3200.0, 3200.0)
	scrub.mesh = pm
	scrub.material_override = Kit.pbr("rocky_terrain_02", 0.16, Color(0.62, 0.52, 0.40), 1.0, 0.7)
	scrub.position = Vector3(0.0, -0.06, 0.0)
	add_child(scrub)

	# the apron: worn concrete, with expansion joints
	var concrete := Kit.pbr("concrete_floor_worn_001", 0.16, Color(0.80, 0.78, 0.74))
	var slab := Kit.solid(self, Vector3(170.0, 0.5, 180.0), Vector3(0.0, -0.25, 10.0), concrete)
	slab.name = "Apron"
	var joint := Kit.flat(Color(0.10, 0.10, 0.10), 1.0)
	for i in range(-6, 7):
		Kit.box(self, Vector3(0.04, 0.012, 180.0), Vector3(i * 12.0, 0.004, 10.0), joint)
	for j in range(-7, 8):
		Kit.box(self, Vector3(170.0, 0.012, 0.04), Vector3(0.0, 0.004, 10.0 + j * 12.0), joint)

	# the road in from the south
	var asphalt := Kit.pbr("asphalt_02", 0.22, Color(0.60, 0.60, 0.60))
	Kit.solid(self, Vector3(16.0, 0.5, 260.0), Vector3(0.0, -0.25, 230.0), asphalt)
	var paint := Kit.flat(Color(0.86, 0.85, 0.80), 0.9)
	var yellow := Kit.flat(Color(0.88, 0.70, 0.12), 0.9)
	for k in range(0, 36):
		Kit.box(self, Vector3(0.16, 0.012, 2.8), Vector3(0.0, 0.008, 104.0 + k * 7.0), paint)
	Kit.box(self, Vector3(0.18, 0.012, 260.0), Vector3(-7.4, 0.008, 230.0), paint)
	Kit.box(self, Vector3(0.18, 0.012, 260.0), Vector3(7.4, 0.008, 230.0), paint)
	# hatching in front of the lift
	for h in range(6):
		Kit.box(self, Vector3(0.35, 0.012, 7.0), Vector3(-22.0 + h * 1.4, 0.008, 12.0), yellow).rotation.y = 0.5

	# walls you cannot see: the walkable ground is the apron and the road
	Kit.wall(self, Vector3(2.0, 20.0, 400.0), Vector3(-86.0, 10.0, 130.0))
	Kit.wall(self, Vector3(2.0, 20.0, 400.0), Vector3(86.0, 10.0, 130.0))
	Kit.wall(self, Vector3(180.0, 20.0, 2.0), Vector3(0.0, 10.0, -82.0))
	Kit.wall(self, Vector3(180.0, 20.0, 2.0), Vector3(0.0, 10.0, 346.0))
	# along the road, beyond the shoulder
	Kit.wall(self, Vector3(2.0, 20.0, 160.0), Vector3(-10.0, 10.0, 260.0))
	Kit.wall(self, Vector3(2.0, 20.0, 160.0), Vector3(10.0, 10.0, 260.0))


## A low ridge of hills round the horizon, so the sky has something to sit on.
func _build_horizon() -> void:
	var noise := FastNoiseLite.new()
	noise.noise_type = FastNoiseLite.TYPE_SIMPLEX_SMOOTH
	noise.frequency = 0.9
	noise.seed = 21
	var seg := 96
	var verts := PackedVector3Array()
	var idx := PackedInt32Array()
	for i in range(seg + 1):
		var a := TAU * float(i) / seg
		var h := 40.0 + 110.0 * (0.5 + 0.5 * noise.get_noise_2d(cos(a) * 3.0, sin(a) * 3.0))
		var r0 := 1500.0
		var r1 := 1560.0
		verts.append(Vector3(cos(a) * r0, -2.0, sin(a) * r0))
		verts.append(Vector3(cos(a) * r1, h, sin(a) * r1))
	for i in range(seg):
		var o := i * 2
		idx.append_array(PackedInt32Array([o, o + 1, o + 2, o + 1, o + 3, o + 2]))
	var arr := []
	arr.resize(Mesh.ARRAY_MAX)
	arr[Mesh.ARRAY_VERTEX] = verts
	arr[Mesh.ARRAY_INDEX] = idx
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
	var mi := MeshInstance3D.new()
	mi.mesh = mesh
	var m := Kit.flat(Color(0.30, 0.25, 0.26), 1.0)
	m.cull_mode = BaseMaterial3D.CULL_FRONT      # seen from inside the ring
	mi.material_override = m
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(mi)


func _sign(text: String, pos: Vector3, yaw: float, size := 0.3) -> void:
	var board := Kit.box(self, Vector3(1.6, 0.9, 0.06), pos, Kit.flat(Color(0.88, 0.86, 0.80), 0.6))
	board.rotation.y = yaw
	var l := Label3D.new()
	l.text = text
	l.font_size = 64
	l.pixel_size = size / 64.0
	l.modulate = Color(0.08, 0.08, 0.08)
	l.outline_size = 0
	l.position = Vector3(0, 0, 0.04)
	board.add_child(l)
	Kit.box(self, Vector3(0.1, pos.y, 0.1), Vector3(pos.x, pos.y * 0.5 - 0.45, pos.z), Kit.flat(Color(0.35, 0.35, 0.36), 0.5, 0.6))


func _build_pad_props() -> void:
	var white := Kit.flat(Color(0.82, 0.82, 0.80), 0.55)
	var grey := Kit.flat(Color(0.52, 0.54, 0.56), 0.6, 0.4)
	var dark := Kit.flat(Color(0.12, 0.12, 0.13), 0.7)

	# the gate house and barrier at the apron
	var shack := Kit.solid(self, Vector3(3.4, 2.7, 3.0), Vector3(-10.5, 1.35, GATE_Z + 3.0), white)
	Kit.box(shack, Vector3(2.4, 1.0, 0.06), Vector3(0, 0.3, 1.52), Kit.flat(Color(0.12, 0.16, 0.2), 0.1, 0.0))
	# the barrier is up: the crew bus has already gone through
	Kit.solid(self, Vector3(0.3, 1.1, 0.3), Vector3(-7.7, 0.55, GATE_Z), Kit.flat(Color(0.85, 0.85, 0.85), 0.6))
	var arm := Kit.box(self, Vector3(0.12, 5.6, 0.12), Vector3(-7.7, 3.7, GATE_Z), Kit.flat(Color(0.9, 0.2, 0.15), 0.6))
	arm.rotation.x = 0.0
	_sign("PAD 3\nAUTHORISED\nPERSONNEL ONLY", Vector3(9.5, 2.4, GATE_Z - 2.0), -0.2, 0.26)
	_sign("HARD HAT\nAREA", Vector3(-30.0, 2.4, 62.0), 0.4, 0.3)
	_sign("NO NAKED LIGHTS\nBEYOND THIS POINT", Vector3(26.0, 2.4, 40.0), -0.5, 0.24)

	# two containers, a tank and the umbilical cabins on the east side
	Kit.solid(self, Vector3(12.0, 2.6, 2.5), Vector3(24.0, 1.3, 24.0), Kit.flat(Color(0.35, 0.42, 0.46), 0.7, 0.3))
	Kit.solid(self, Vector3(12.0, 2.6, 2.5), Vector3(24.0, 3.9, 24.0), Kit.flat(Color(0.55, 0.28, 0.20), 0.7, 0.3))
	Kit.solid(self, Vector3(8.0, 3.0, 4.0), Vector3(34.0, 1.5, 6.0), white)
	var tank := MeshInstance3D.new()
	var sm := SphereMesh.new()
	sm.radius = 7.0
	sm.height = 14.0
	tank.mesh = sm
	tank.material_override = Kit.flat(Color(0.88, 0.88, 0.86), 0.35, 0.5)
	tank.position = Vector3(46.0, 11.0, -14.0)
	add_child(tank)
	for lx: float in [-4.0, 4.0]:
		for lz: float in [-4.0, 4.0]:
			Kit.solid(self, Vector3(0.7, 5.0, 0.7), Vector3(46.0 + lx, 2.5, -14.0 + lz), grey)
	Kit.wall(self, Vector3(13.0, 8.0, 13.0), Vector3(46.0, 4.0, -14.0))

	# a long low hangar and a taller assembly building for scale
	Kit.solid(self, Vector3(90.0, 22.0, 34.0), Vector3(-120.0, 11.0, -150.0), Kit.flat(Color(0.64, 0.64, 0.62), 0.8, 0.2))
	Kit.solid(self, Vector3(40.0, 70.0, 40.0), Vector3(110.0, 35.0, -170.0), Kit.flat(Color(0.74, 0.73, 0.70), 0.8, 0.2))
	Kit.box(self, Vector3(10.0, 55.0, 0.4), Vector3(110.0, 28.0, -149.7), dark)

	# floodlight masts (the pad is still lit): a pole, a lamp and a little real light
	var lamp := Kit.emissive(Color(1.0, 0.78, 0.45), 3.0)
	for p: Vector2 in [Vector2(-34.0, 28.0), Vector2(32.0, 30.0), Vector2(-30.0, -34.0), Vector2(34.0, -36.0)]:
		Kit.solid(self, Vector3(0.4, 26.0, 0.4), Vector3(p.x, 13.0, p.y), grey)
		Kit.box(self, Vector3(2.4, 0.5, 0.8), Vector3(p.x, 26.2, p.y), lamp)
		var o := OmniLight3D.new()
		o.light_color = Color(1.0, 0.74, 0.45)
		o.light_energy = 1.2
		o.omni_range = 30.0
		o.light_volumetric_fog_energy = 0.3
		o.shadow_enabled = false
		o.position = Vector3(p.x, 24.0, p.y)
		add_child(o)

	# lamps on the road, so the walk in is not dark
	for z: float in [160.0, 128.0]:
		Kit.solid(self, Vector3(0.25, 9.0, 0.25), Vector3(-9.0, 4.5, z), grey)
		Kit.box(self, Vector3(1.6, 0.3, 0.5), Vector3(-8.2, 9.0, z), lamp)
		var o2 := OmniLight3D.new()
		o2.light_color = Color(1.0, 0.76, 0.5)
		o2.light_energy = 1.4
		o2.omni_range = 22.0
		o2.light_volumetric_fog_energy = 0.3
		o2.position = Vector3(-8.2, 8.5, z)
		add_child(o2)

	# the transport van
	var van := Node3D.new()
	van.position = VAN_POS
	van.rotation.y = 0.12
	add_child(van)
	var body := Kit.solid(van, Vector3(2.3, 2.0, 5.6), Vector3(0, 1.2, 0), white)
	body.name = "VanBody"
	Kit.box(van, Vector3(2.32, 0.7, 1.4), Vector3(0, 1.55, -2.1), Kit.flat(Color(0.10, 0.13, 0.16), 0.08))     # windscreen, front is -Z
	Kit.box(van, Vector3(2.34, 0.12, 5.62), Vector3(0, 0.72, 0), Kit.flat(Color(0.12, 0.30, 0.55), 0.6))        # a blue stripe
	for sx: float in [-1.0, 1.0]:
		for sz: float in [-1.8, 1.8]:
			var w := MeshInstance3D.new()
			var cm := CylinderMesh.new()
			cm.top_radius = 0.42
			cm.bottom_radius = 0.42
			cm.height = 0.3
			w.mesh = cm
			w.material_override = dark
			w.rotation.z = PI / 2.0
			w.position = Vector3(sx * 1.1, 0.42, sz)
			van.add_child(w)
	var vl := Label3D.new()
	vl.text = "CREW TRANSPORT 2"
	vl.font_size = 40
	vl.pixel_size = 0.0045
	vl.modulate = Color(0.1, 0.2, 0.4)
	vl.outline_size = 0
	vl.position = Vector3(1.16, 1.35, 0.4)
	vl.rotation.y = PI / 2.0
	van.add_child(vl)


func _build_vehicle() -> void:
	var white := Kit.hull(Color(0.92, 0.92, 0.90), 3.2, 3.2)                  # welded tank sections
	var white_srb := Kit.hull(Color(0.92, 0.92, 0.90), 6.5, 3.2, 1.0, 0.5)
	var white_nose := Kit.hull(Color(0.92, 0.92, 0.90), 2.4, 2.4, 1.0, 0.3)
	var dark := Kit.flat(Color(0.10, 0.10, 0.11), 0.6, 0.3)
	var orange := Kit.hull(Color(0.80, 0.37, 0.13), 3.0, 3.0, 0.0, 0.4, 1.0)    # sprayed foam
	var steel := Kit.pbr("metal_plate", 0.5, Color(0.55, 0.56, 0.58), 1.0, 1.0, true)

	# the launch table: a round concrete stub the vehicle stands on
	var table := StaticBody3D.new()
	add_child(table)
	var tm := MeshInstance3D.new()
	var tc := CylinderMesh.new()
	tc.top_radius = TABLE_R
	tc.bottom_radius = TABLE_R + 0.6
	tc.height = TABLE_H
	tm.mesh = tc
	tm.material_override = Kit.pbr("concrete_floor_worn_001", 0.2, Color(0.84, 0.82, 0.78))
	tm.position.y = TABLE_H * 0.5
	table.add_child(tm)
	var tcs := CollisionShape3D.new()
	var tshape := CylinderShape3D.new()
	tshape.radius = TABLE_R + 0.5
	tshape.height = TABLE_H
	tcs.shape = tshape
	tcs.position.y = TABLE_H * 0.5
	table.add_child(tcs)

	# engines under the core stage
	for e in range(4):
		var a := TAU * e / 4.0 + PI / 4.0
		var bell := MeshInstance3D.new()
		var bm := CylinderMesh.new()
		bm.top_radius = 0.7
		bm.bottom_radius = 1.5
		bm.height = 2.6
		bell.mesh = bm
		bell.material_override = dark
		bell.position = Vector3(cos(a) * 2.2, TABLE_H + 1.3, sin(a) * 2.2)
		add_child(bell)

	# core stage: white, with a dark interstage band and an orange upper tank
	var core := MeshInstance3D.new()
	var cm := CylinderMesh.new()
	cm.top_radius = HULL_R
	cm.bottom_radius = HULL_R
	cm.height = HULL_TOP - TABLE_H - 2.6
	cm.radial_segments = 64
	core.mesh = cm
	core.material_override = white
	core.position.y = TABLE_H + 2.6 + cm.height * 0.5
	add_child(core)
	var hull_col := StaticBody3D.new()
	add_child(hull_col)
	var hcs := CollisionShape3D.new()
	var hshape := CylinderShape3D.new()
	hshape.radius = HULL_R
	hshape.height = 12.0
	hcs.shape = hshape
	hcs.position.y = 9.0
	hull_col.add_child(hcs)

	var band := MeshInstance3D.new()
	var bandm := CylinderMesh.new()
	bandm.top_radius = HULL_R + 0.03
	bandm.bottom_radius = HULL_R + 0.03
	bandm.height = 3.0
	bandm.radial_segments = 64
	band.mesh = bandm
	band.material_override = dark
	band.position.y = 40.0
	add_child(band)

	# the frost: a rough, pale skin on the cold lower tank
	var frost := MeshInstance3D.new()
	var fm := CylinderMesh.new()
	fm.top_radius = HULL_R + 0.05
	fm.bottom_radius = HULL_R + 0.05
	fm.height = 24.0
	fm.radial_segments = 64
	frost.mesh = fm
	var frost_mat := Kit.flat(Color(0.97, 0.98, 1.0, 0.55), 0.95)
	frost_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	frost.material_override = frost_mat
	frost.position.y = TABLE_H + 2.6 + 12.0
	frost.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(frost)

	var upper := MeshInstance3D.new()
	var um := CylinderMesh.new()
	um.top_radius = 3.0
	um.bottom_radius = HULL_R
	um.height = 12.0
	upper.mesh = um
	upper.material_override = orange
	upper.position.y = HULL_TOP + 6.0
	add_child(upper)
	var nose := MeshInstance3D.new()
	var nm := CylinderMesh.new()
	nm.top_radius = 0.0
	nm.bottom_radius = 3.0
	nm.height = 14.0
	nose.mesh = nm
	nose.material_override = white_nose
	nose.position.y = HULL_TOP + 12.0 + 7.0
	add_child(nose)

	# two boosters, on the east side so the tower arm on the west side has a clear run to the hatch
	for sz: float in [-1.0, 1.0]:
		var bx := (HULL_R + 2.1) * 0.7071
		var bz := sz * (HULL_R + 2.1) * 0.7071
		var booster := MeshInstance3D.new()
		var bom := CylinderMesh.new()
		bom.top_radius = 2.0
		bom.bottom_radius = 2.0
		bom.height = 52.0
		bom.radial_segments = 40
		booster.mesh = bom
		booster.material_override = white_srb
		booster.position = Vector3(bx, TABLE_H + 26.0 + 0.4, bz)
		add_child(booster)
		var cone := MeshInstance3D.new()
		var com := CylinderMesh.new()
		com.top_radius = 0.0
		com.bottom_radius = 2.0
		com.height = 7.0
		cone.mesh = com
		cone.material_override = white_nose
		cone.position = Vector3(bx, TABLE_H + 52.4 + 3.5, bz)
		add_child(cone)
		Kit.wall(self, Vector3(4.2, 8.0, 4.2), Vector3(bx, 4.0, bz))

	# the name goes on later: one label per letter, top to bottom
	var face_yaw := atan2(HULL_FACE.x, HULL_FACE.z)
	for i in range(NAME.length()):
		var l := Label3D.new()
		l.text = NAME[i]
		l.font_size = 256
		l.pixel_size = 0.012
		l.modulate = Color(0.03, 0.03, 0.035)
		l.outline_size = 0
		l.double_sided = false
		l.no_depth_test = false
		l.position = HULL_FACE * (HULL_R + 0.15) + Vector3(0, STENCIL_TOP - i * STENCIL_STEP, 0)
		l.rotation.y = face_yaw
		l.visible = false
		add_child(l)
		_letters.append(l)

	# vapour streaming off the vent valve and off the cold tank
	_vapour(Vector3(2.0, TABLE_H + 4.0, 5.0), 1.0, 2.2)
	_vapour(Vector3(-3.6, TABLE_H + 14.0, 3.0), 0.8, 2.0)
	_vapour(Vector3(4.0, 60.0, 0.0), 0.7, 1.8)
	_vapour(Vector3(3.2, 1.0, -2.0), 1.1, 2.6)
	steel.resource_name = "unused"


func _vapour(pos: Vector3, rate: float, size: float) -> void:
	var p := GPUParticles3D.new()
	p.position = pos
	p.amount = int(36.0 * rate)
	p.lifetime = 7.0
	p.preprocess = 7.0
	p.local_coords = false
	p.visibility_aabb = AABB(Vector3(-30, -10, -30), Vector3(60, 80, 60))
	var pm := ParticleProcessMaterial.new()
	pm.direction = Vector3(0.25, 0.7, 0.2)
	pm.spread = 28.0
	pm.initial_velocity_min = 0.8
	pm.initial_velocity_max = 2.2
	pm.gravity = Vector3(0.25, 0.12, 0.05)
	pm.damping_min = 0.2
	pm.damping_max = 0.5
	pm.scale_min = size
	pm.scale_max = size * 2.0
	var ramp := Gradient.new()
	ramp.colors = PackedColorArray([Color(1, 1, 1, 0.0), Color(1, 1, 1, 0.5), Color(1, 1, 1, 0.0)])
	ramp.offsets = PackedFloat32Array([0.0, 0.25, 1.0])
	var ramp_tex := GradientTexture1D.new()
	ramp_tex.gradient = ramp
	pm.color_ramp = ramp_tex
	p.process_material = pm
	var quad := QuadMesh.new()
	quad.size = Vector2(1.0, 1.0)
	var mat := StandardMaterial3D.new()
	var soft := Gradient.new()
	soft.colors = PackedColorArray([Color(1, 1, 1, 0.9), Color(1, 1, 1, 0.0)])
	var tex := GradientTexture2D.new()
	tex.gradient = soft
	tex.fill = GradientTexture2D.FILL_RADIAL
	tex.fill_from = Vector2(0.5, 0.5)
	tex.fill_to = Vector2(1.0, 0.5)
	tex.width = 128
	tex.height = 128
	mat.albedo_texture = tex
	mat.albedo_color = Color(0.97, 0.94, 0.92)
	mat.vertex_color_use_as_albedo = true
	mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	mat.billboard_mode = BaseMaterial3D.BILLBOARD_PARTICLES
	mat.billboard_keep_scale = true
	mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	mat.cull_mode = BaseMaterial3D.CULL_BACK
	quad.material = mat
	p.draw_pass_1 = quad
	p.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(p)


## A steel lattice service tower west of the vehicle, with the lift on its east face.
func _build_tower() -> void:
	var steel := Kit.pbr("metal_plate", 0.4, Color(0.78, 0.30, 0.22), 1.0, 1.0, true)    # signal red-orange paint
	var w := 5.0
	var h := 92.0
	var half := w * 0.5
	for sx: float in [-1.0, 1.0]:
		for sz: float in [-1.0, 1.0]:
			Kit.box(self, Vector3(0.55, h, 0.55), Vector3(TOWER_X + sx * half, h * 0.5, sz * half), steel)
	var bay := 6.0
	var bays := int(h / bay)
	for b in range(bays + 1):
		var y := b * bay
		Kit.box(self, Vector3(w, 0.25, 0.25), Vector3(TOWER_X, y, half), steel)
		Kit.box(self, Vector3(w, 0.25, 0.25), Vector3(TOWER_X, y, -half), steel)
		Kit.box(self, Vector3(0.25, 0.25, w), Vector3(TOWER_X + half, y, 0), steel)
		Kit.box(self, Vector3(0.25, 0.25, w), Vector3(TOWER_X - half, y, 0), steel)
		if b < bays:
			var yy := y + bay * 0.5
			var len := sqrt(w * w + bay * bay)
			var ang := atan2(bay, w)
			for face in range(4):
				var d := Kit.box(self, Vector3(len, 0.2, 0.2), Vector3.ZERO, steel)
				match face:
					0:
						d.position = Vector3(TOWER_X, yy, half)
						d.rotation.z = ang * (1.0 if b % 2 == 0 else -1.0)
					1:
						d.position = Vector3(TOWER_X, yy, -half)
						d.rotation.z = ang * (-1.0 if b % 2 == 0 else 1.0)
					2:
						d.position = Vector3(TOWER_X + half, yy, 0)
						d.rotation.y = PI / 2.0
						d.rotation.z = ang * (1.0 if b % 2 == 0 else -1.0)
					3:
						d.position = Vector3(TOWER_X - half, yy, 0)
						d.rotation.y = PI / 2.0
						d.rotation.z = ang * (-1.0 if b % 2 == 0 else 1.0)
	# the lightning mast on top, with a red lamp
	Kit.box(self, Vector3(0.2, 14.0, 0.2), Vector3(TOWER_X, h + 7.0, 0), steel)
	Kit.box(self, Vector3(0.5, 0.5, 0.5), Vector3(TOWER_X, h + 14.2, 0), Kit.emissive(Color(1.0, 0.1, 0.05), 4.0))
	Kit.wall(self, Vector3(w + 0.6, 12.0, w + 0.6), Vector3(TOWER_X, 6.0, 0.0))
	# umbilical lines running to the vehicle: a few cables swung across at 40 m
	for k in range(3):
		var cable := Kit.box(self, Vector3(TOWER_X * -1.0 - HULL_R - 2.0, 0.18, 0.18), Vector3(TOWER_X * 0.5 - 2.5, 41.0 + k * 0.5, -1.0 + k), Kit.flat(Color(0.1, 0.1, 0.1), 0.8))
		cable.name = "Cable%d" % k
	Kit.box(self, Vector3(8.0, 0.7, 2.0), Vector3(-9.0, 40.0, 0.0), steel)       # the umbilical arm itself


func _build_lift() -> void:
	var cage := Kit.flat(Color(0.30, 0.31, 0.33), 0.45, 0.8)
	var floor_m := Kit.pbr("metal_plate", 0.5, Color(0.55, 0.56, 0.58), 1.0, 1.0, true)
	_car = Node3D.new()
	_car.name = "LiftCar"
	_car.position = Vector3(CAR_X, 0.0, 0.0)
	add_child(_car)
	var floor_b := Kit.solid(_car, Vector3(3.6, 0.2, 3.0), Vector3(0, -0.1, 0), floor_m)
	floor_b.name = "CarFloor"
	for sx: float in [-1.0, 1.0]:
		for sz: float in [-1.0, 1.0]:
			Kit.box(_car, Vector3(0.1, 2.8, 0.1), Vector3(sx * 1.75, 1.4, sz * 1.45), cage)
	Kit.box(_car, Vector3(3.6, 0.12, 3.0), Vector3(0, 2.8, 0), cage)
	Kit.box(_car, Vector3(3.6, 0.06, 0.06), Vector3(0, 1.1, -1.45), cage)
	Kit.box(_car, Vector3(0.06, 0.06, 3.0), Vector3(-1.75, 1.1, 0), cage)
	Kit.box(_car, Vector3(3.6, 0.06, 0.06), Vector3(0, 0.55, -1.45), cage)
	Kit.box(_car, Vector3(0.06, 0.06, 3.0), Vector3(-1.75, 0.55, 0), cage)
	var lamp := OmniLight3D.new()
	lamp.light_color = Color(1.0, 0.85, 0.65)
	lamp.light_energy = 0.8
	lamp.omni_range = 7.0
	lamp.light_volumetric_fog_energy = 0.0
	lamp.position = Vector3(0, 2.5, 0)
	_car.add_child(lamp)
	Kit.box(_car, Vector3(0.5, 0.08, 0.2), Vector3(0, 2.72, 0), Kit.emissive(Color(1.0, 0.95, 0.85), 3.0))
	# guide rails on the tower face, floor to the top
	Kit.box(self, Vector3(0.14, TOP_Y + 4.0, 0.14), Vector3(TOWER_X + 2.6, (TOP_Y + 4.0) * 0.5, -1.2), cage)
	Kit.box(self, Vector3(0.14, TOP_Y + 4.0, 0.14), Vector3(TOWER_X + 2.6, (TOP_Y + 4.0) * 0.5, 1.2), cage)

	# gates: the east side is shut until the top; the south side shuts for the ride
	_gate_e = _gate(Vector3(1.8, 0, 0), true)
	_gate_s = _gate(Vector3(0, 0, 1.5), false)
	_gate_s.process_mode = Node.PROCESS_MODE_DISABLED
	_gate_s.visible = false


func _gate(local_pos: Vector3, along_z: bool) -> StaticBody3D:
	var size := Vector3(0.08, 1.2, 3.0) if along_z else Vector3(3.6, 1.2, 0.08)
	var g := Kit.wall(_car, size, local_pos + Vector3(0, 0.6, 0))
	var bar := Kit.flat(Color(0.88, 0.70, 0.12), 0.5, 0.2)
	for h in [0.45, 0.85, 1.2]:
		var rail := Kit.box(g, Vector3(0.05, 0.05, 3.0) if along_z else Vector3(3.6, 0.05, 0.05), Vector3(0, h - 0.6, 0), bar)
		rail.name = "Rail"
	for k in [-1.0, 0.0, 1.0]:
		var post_pos := Vector3(0, 0, k * 1.5) if along_z else Vector3(k * 1.75, 0, 0)
		Kit.box(g, Vector3(0.07, 1.2, 0.07), post_pos, bar)
	return g


## The white room and the access arm out to the hatch.
func _build_arm() -> void:
	var white := Kit.flat(Color(0.90, 0.90, 0.88), 0.5)
	var steel := Kit.pbr("metal_plate", 0.5, Color(0.62, 0.63, 0.65), 1.0, 1.0, true)
	var x0 := CAR_X + 1.8
	var x1 := -HULL_R
	var x_mid := (x0 + x1) * 0.5
	var length := absf(x1 - x0)
	Kit.solid(self, Vector3(length, 0.25, 2.6), Vector3(x_mid, TOP_Y - 0.125, 0.0), steel)
	# open railings for the walkway, the room for the last four metres
	var room_x := -HULL_R - 1.6
	var walk_len := absf((room_x - 1.6) - x0)
	var walk_mid := x0 + walk_len * 0.5
	for sz: float in [-1.25, 1.25]:
		Kit.solid(self, Vector3(walk_len, 0.06, 0.06), Vector3(walk_mid, TOP_Y + 1.05, sz), steel)
		Kit.solid(self, Vector3(walk_len, 0.06, 0.06), Vector3(walk_mid, TOP_Y + 0.55, sz), steel)
		Kit.solid(self, Vector3(walk_len, 1.1, 0.04), Vector3(walk_mid, TOP_Y + 0.55, sz), Kit.flat(Color(0.2, 0.2, 0.2, 0.0), 1.0)).visible = false
		for k in range(int(walk_len / 1.5) + 1):
			Kit.box(self, Vector3(0.06, 1.1, 0.06), Vector3(x0 + k * 1.5, TOP_Y + 0.55, sz), steel)
	# the white room
	var rx := -HULL_R - 1.6
	var rlen := 3.2
	for sz: float in [-1.3, 1.3]:
		Kit.solid(self, Vector3(rlen, 2.6, 0.1), Vector3(rx, TOP_Y + 1.3, sz), white)
	Kit.solid(self, Vector3(rlen, 0.12, 2.7), Vector3(rx, TOP_Y + 2.66, 0.0), white)
	Kit.box(self, Vector3(0.9, 0.7, 0.04), Vector3(rx - 0.4, TOP_Y + 1.6, -1.36), Kit.flat(Color(0.10, 0.13, 0.17), 0.1))
	Kit.box(self, Vector3(0.9, 0.7, 0.04), Vector3(rx - 0.4, TOP_Y + 1.6, 1.36), Kit.flat(Color(0.10, 0.13, 0.17), 0.1))
	var room_light := OmniLight3D.new()
	room_light.light_color = Color(1.0, 0.92, 0.80)
	room_light.light_energy = 1.2
	room_light.omni_range = 6.0
	room_light.light_volumetric_fog_energy = 0.0
	room_light.position = Vector3(rx, TOP_Y + 2.3, 0)
	add_child(room_light)
	Kit.box(self, Vector3(1.2, 0.06, 0.25), Vector3(rx, TOP_Y + 2.58, 0), Kit.emissive(Color(1.0, 0.96, 0.88), 3.0))
	# the hatch: a dark opening in the hull with a warm glow, the door swung back
	var hx := -HULL_R - 0.06
	Kit.box(self, Vector3(0.1, 1.5, 1.1), Vector3(hx, TOP_Y + 1.15, 0.0), Kit.flat(Color(0.02, 0.02, 0.03), 0.9))
	Kit.box(self, Vector3(0.14, 1.7, 0.1), Vector3(hx - 0.02, TOP_Y + 1.15, -0.65), Kit.flat(Color(0.55, 0.55, 0.55), 0.4, 0.8))
	Kit.box(self, Vector3(0.14, 1.7, 0.1), Vector3(hx - 0.02, TOP_Y + 1.15, 0.65), Kit.flat(Color(0.55, 0.55, 0.55), 0.4, 0.8))
	Kit.box(self, Vector3(0.14, 0.1, 1.4), Vector3(hx - 0.02, TOP_Y + 2.0, 0.0), Kit.flat(Color(0.55, 0.55, 0.55), 0.4, 0.8))
	var glow := OmniLight3D.new()
	glow.light_color = Color(1.0, 0.66, 0.40)
	glow.light_energy = 1.4
	glow.omni_range = 5.0
	glow.light_volumetric_fog_energy = 0.0
	glow.position = Vector3(hx + 0.4, TOP_Y + 1.2, 0)
	add_child(glow)
	var tape_l := Label3D.new()
	tape_l.text = "MERIDIAN CREW ACCESS  LEVEL 9"
	tape_l.font_size = 40
	tape_l.pixel_size = 0.0036
	tape_l.modulate = Color(0.05, 0.05, 0.05)
	tape_l.outline_size = 0
	tape_l.position = Vector3(rx - 0.2, TOP_Y + 2.45, -1.31)
	tape_l.rotation.y = PI
	add_child(tape_l)


func _build_painter() -> void:
	var yellow := Kit.flat(Color(0.88, 0.70, 0.12), 0.6, 0.2)
	var grey := Kit.flat(Color(0.45, 0.46, 0.48), 0.5, 0.6)
	var radial_out := HULL_FACE * 7.8
	var radial_in := HULL_FACE * 5.9
	# the carrier on the ground
	var carrier := Kit.solid(self, Vector3(2.4, 1.0, 3.6), Vector3(radial_out.x, 0.5, radial_out.z), yellow)
	carrier.rotation.y = atan2(HULL_FACE.x, HULL_FACE.z)
	_paint_lift = Node3D.new()
	add_child(_paint_lift)
	_paint_mast = Kit.box(self, Vector3(0.5, 1.0, 0.5), radial_out, grey)
	_paint_arm = Kit.box(self, Vector3(0.35, 0.3, 2.0), Vector3.ZERO, grey)
	_paint_arm.rotation.y = atan2(HULL_FACE.x, HULL_FACE.z)
	# platform with rails, a Node3D that moves up and down
	var platform := Kit.box(_paint_lift, Vector3(1.8, 0.14, 1.2), Vector3.ZERO, grey)
	platform.rotation.y = atan2(HULL_FACE.x, HULL_FACE.z)
	for sx: float in [-0.9, 0.9]:
		var r := Kit.box(_paint_lift, Vector3(0.05, 1.0, 0.05), Vector3(0, 0.55, 0), yellow)
		r.position = Vector3(HULL_FACE.z * sx * 1.0 + 0.0, 0.55, -HULL_FACE.x * sx * 1.0)
	_paint_lift.position = Vector3(radial_in.x, STENCIL_TOP, radial_in.z)
	_update_painter_lift()


func _update_painter_lift() -> void:
	var y := _paint_lift.position.y
	var radial_out := HULL_FACE * 7.8
	var radial_in := HULL_FACE * 5.9
	_paint_mast.mesh.size = Vector3(0.5, y, 0.5)
	_paint_mast.position = Vector3(radial_out.x, y * 0.5, radial_out.z)
	var mid := (radial_out + radial_in) * 0.5
	_paint_arm.position = Vector3(mid.x, y - 0.15, mid.z)


func _build_crew() -> void:
	# MERIDIAN's crew (J. Voss is you). Names are provisional.
	_crew["ABARA"] = _person("Pilot_Male_02", "ABARA", "talk", Vector3(VAN_POS.x - 2.6, 0, VAN_POS.z - 1.2), Vector3(VAN_POS.x - 4.2, 0, VAN_POS.z - 1.0), ["fold"])
	_crew["HOLLIS"] = _person("Pilot_Male_03", "HOLLIS", "fold", Vector3(VAN_POS.x - 4.2, 0, VAN_POS.z - 1.0), Vector3(VAN_POS.x - 2.6, 0, VAN_POS.z - 1.2), ["talk"])
	_crew["MENDES"] = _person("Medical_Female_01", "MENDES", "talk", Vector3(-5.0, 0, GATE_Z - 5.0), Vector3(-7.2, 0, GATE_Z - 5.4), ["idle"])
	_crew["OBI"] = _person("Medical_Male_04", "OBI", "idle", Vector3(-7.2, 0, GATE_Z - 5.4), Vector3(-5.0, 0, GATE_Z - 5.0), ["talk"])
	# the pad lead, walking the base with a radio, and the commander at the foot of the lift
	_crew["NAIR"] = _person("Construction_Female_01", "NAIR", "radio", BASE_GROUP + Vector3(1.6, 0, 1.4), BASE_GROUP + Vector3(-0.4, 0, 0.2), ["idle", "talk"])
	_crew["LINDQVIST"] = _person("Pilot_Female_01", "LINDQVIST", "fold", BASE_GROUP + Vector3(-0.4, 0, 0.2), BASE_GROUP + Vector3(1.6, 0, 1.4), ["talk"])
	# the painter on the lift platform, working
	var painter := CrewScript.new() as Node3D
	painter.who = "Construction_Male_01"
	painter.tape = "RAMOS"
	painter.clip = "work"
	_paint_lift.add_child(painter)
	painter.position = Vector3(0, 0.07, 0)
	painter.rotation.y = atan2(-(-HULL_FACE.x), -(-HULL_FACE.z))
	_painter = painter
	# the closeout technician in the white room
	var park := _person("Pilot_Female_02", "PARK", "radio", Vector3(-HULL_R - 2.6, TOP_Y, -0.8), Vector3(-HULL_R - 4.2, TOP_Y, 3.0), [])
	_crew["PARK"] = park
	# MERIDIAN's own people waiting in the lift car: the commander is down on the pad, so only these two ride up
	# (the commander meets you at the lift and steps in with you)


func _person(who: String, tape_text: String, clip: String, pos: Vector3, look_at_pos: Vector3, more: Array) -> Node3D:
	var c := CrewScript.new() as Node3D
	c.who = who
	c.tape = tape_text
	c.clip = clip
	c.extra_clips = more
	add_child(c)
	c.global_position = pos
	c.face_point(look_at_pos)
	return c


func _build_player() -> void:
	player = PlayerScript.new() as CharacterBody3D
	player.gravity = 9.8
	add_child(player)
	player.global_position = START + Vector3(0, 0.4, 0)
	player.rotation.y = 0.0       # facing north, up the road toward the vehicle
	player.stepped.connect(_on_step)


func _on_step(sprint: bool) -> void:
	if audio:
		audio.footstep(sprint)


func _build_audio() -> void:
	audio = AudioScript.new()
	add_child(audio)
	audio.player = player
	audio.start_loop("wind", "wind_loop", -25.0)
	audio.start_loop("drone", "drone_loop", -22.0)
	audio.start_loop("leak", "leak_loop", -34.0)


# --- HUD ----------------------------------------------------------------------------------------------------

func _build_hud() -> void:
	var f := SystemFont.new()
	f.font_names = PackedStringArray(["Bahnschrift", "Segoe UI", "DejaVu Sans", "Arial"])
	_font = f
	_hud = CanvasLayer.new()
	_hud.layer = 5
	add_child(_hud)
	var root := Control.new()
	root.set_anchors_preset(Control.PRESET_FULL_RECT)
	root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_hud.add_child(root)

	_sub_name = _label(root, "", 15, Color(1.0, 0.74, 0.34))
	_sub_text = _label(root, "", 22, Color(0.95, 0.95, 0.93))
	for l in [_sub_name, _sub_text]:
		l.set_anchors_and_offsets_preset(Control.PRESET_BOTTOM_WIDE)
		l.offset_left = 200.0
		l.offset_right = -200.0
		l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		l.modulate.a = 0.0
	_sub_name.offset_top = -152.0
	_sub_name.offset_bottom = -128.0
	_sub_text.offset_top = -128.0
	_sub_text.offset_bottom = -90.0

	_log_label = _label(root, "", 18, Color(0.66, 0.88, 1.0))
	_log_label.set_anchors_and_offsets_preset(Control.PRESET_BOTTOM_WIDE)
	_log_label.offset_left = 300.0
	_log_label.offset_right = -300.0
	_log_label.offset_top = -250.0
	_log_label.offset_bottom = -170.0
	_log_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_log_label.vertical_alignment = VERTICAL_ALIGNMENT_BOTTOM
	_log_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_log_label.modulate.a = 0.0

	_prompt = _label(root, "", 24, Color(1.0, 0.92, 0.75))
	_prompt.set_anchors_and_offsets_preset(Control.PRESET_CENTER)
	_prompt.offset_left = -300.0
	_prompt.offset_right = 300.0
	_prompt.offset_top = 90.0
	_prompt.offset_bottom = 130.0
	_prompt.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER

	_hint = _label(root, "Enter: skip the prologue", 14, Color(1, 1, 1, 0.55))
	_hint.set_anchors_and_offsets_preset(Control.PRESET_BOTTOM_RIGHT)
	_hint.offset_left = -300.0
	_hint.offset_right = -18.0
	_hint.offset_top = -34.0
	_hint.offset_bottom = -10.0
	_hint.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	_hint.modulate.a = 0.0

	_fade = ColorRect.new()
	_fade.color = Color(0, 0, 0, 0)
	_fade.set_anchors_preset(Control.PRESET_FULL_RECT)
	_fade.mouse_filter = Control.MOUSE_FILTER_IGNORE
	root.add_child(_fade)

	var card := VBoxContainer.new()
	card.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	card.alignment = BoxContainer.ALIGNMENT_CENTER
	card.add_theme_constant_override("separation", 34)
	card.mouse_filter = Control.MOUSE_FILTER_IGNORE
	root.add_child(card)
	_card_title = _label(card, "", 44, Color(1.0, 0.95, 0.85))
	_card_body = _label(card, "", 20, Color(0.86, 0.9, 0.95))
	for l in [_card_title, _card_body]:
		l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		l.custom_minimum_size = Vector2(1000.0, 0.0)
		l.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
		l.modulate.a = 0.0


func _label(parent: Control, text: String, size: int, col: Color) -> Label:
	var l := Label.new()
	l.text = text
	l.add_theme_font_override("font", _font)
	l.add_theme_font_size_override("font_size", size)
	l.add_theme_color_override("font_color", col)
	l.add_theme_color_override("font_shadow_color", Color(0, 0, 0, 0.7))
	l.add_theme_constant_override("shadow_offset_x", 1)
	l.add_theme_constant_override("shadow_offset_y", 1)
	l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	parent.add_child(l)
	return l


# --- story --------------------------------------------------------------------------------------------------

## The opening: black, a title card, then the dawn comes up.
func _start_intro() -> void:
	_intro_t = 0.0
	_fade.color.a = 1.0
	_card_title.text = "EARTH"
	_card_body.text = "PAD 3   ·   05:52 LOCAL   ·   T−03:10\n\nRelief mission to Tessera-4. Crew of six. Launch window opens 09:02.\nHALCYON has been silent for eleven years."
	player.frozen = true


func _tick_intro(delta: float) -> void:
	_intro_t += delta
	var t := _intro_t
	var card := clampf(t / 1.2, 0.0, 1.0) * clampf((9.0 - t) / 1.2, 0.0, 1.0)
	_card_title.modulate.a = card
	_card_body.modulate.a = card * clampf((t - 0.8) / 1.0, 0.0, 1.0)
	_fade.color.a = clampf((9.5 - t) / 2.5, 0.0, 1.0) if t > 7.0 else 1.0
	if t > 8.0 and player.frozen:
		player.frozen = false
		_hint.modulate.a = 1.0
		_log("VOSS  T−03:10", "Pad 3. Walking in. E.'s photo is in my left sleeve pocket. The HALCYON file is in the right.", 11.0)
	if t > 10.0:
		_intro_t = -1.0
		_card_title.modulate.a = 0.0
		_card_body.modulate.a = 0.0


## Voss speaking into the suit recorder. If the log is spoken it waits until nobody else is talking.
func _log(stamp: String, text: String, secs: float) -> void:
	if shot_name == "" and audio != null and Voice.has("VOSS", text):
		_log_queue.append([stamp, text, secs])
	else:
		_show_log(stamp, text, secs)


func _show_log(stamp: String, text: String, secs: float) -> void:
	_log_label.text = stamp + "\n" + text
	_log_left = secs
	if bot_on:
		print("[bot] prologue log ", stamp, " ", text)
	if shot_name == "" and audio != null:
		var v := Voice.line("VOSS", text)
		if not v.is_empty():
			audio.say(v["stream"], null, 1.0)
			_log_voice_left = float(v["len"])
			_log_left = maxf(secs, float(v["len"]) + 1.2)


func _say(speaker: String, text: String, secs: float = 3.8) -> void:
	_lines.append([speaker, text, secs])


## A line that cannot wait its turn: a countdown is spoken on the second it belongs to.
func _say_now(speaker: String, text: String, secs: float = 1.2) -> void:
	_lines.push_front([speaker, text, secs])
	_line_left = 0.0


## Plays the voice of a line that has just come up, and starts the speaker's mouth moving. Returns its length (0 if unspoken).
func _speak(speaker: String, text: String) -> float:
	_mouth_who = ""
	if shot_name != "" or audio == null:
		return 0.0
	var v := Voice.line(speaker, text)
	if v.is_empty():
		return 0.0
	var who: Node3D = _crew.get(speaker) as Node3D
	audio.say(v["stream"], who, -1.0 if speaker == "LAUNCH CONTROL" else 0.0)
	if who != null:
		_mouth_who = speaker
		_mouth_env = String(v["env"])
		_mouth_t = 0.0
	return float(v["len"])


## Whoever is speaking gestures; the one who was speaking goes back to what they were doing.
func _set_speaker(who: String) -> void:
	if who == _speaker:
		return
	var old: Node3D = _crew.get(_speaker) as Node3D
	if old and old.has_method("speak"):
		old.call("speak", false)
	_speaker = who
	var c: Node3D = _crew.get(who) as Node3D
	if c and c.has_method("speak"):
		c.call("speak", true)


func _once(key: String) -> bool:
	if _beats.has(key):
		return false
	_beats[key] = true
	return true


func _dist2(a: Vector3, b: Vector3) -> float:
	return Vector2(a.x - b.x, a.z - b.z).length()


func _tick_walk(delta: float) -> void:
	var p := player.global_position
	# the crew by the van
	if _dist2(p, VAN_POS) < 30.0 and _once("van"):
		_say("ABARA", "Transport says forty minutes to the hatch.")
		_say("HOLLIS", "I had an egg. A real one. Two years of powder after this.")
		_say("ABARA", "Four, counting the way back.")
	if _dist2(p, VAN_POS) < 9.0 and _once("van2"):
		_say("HOLLIS", "Voss. We'll take the second car. Go on.", 3.4)
	# the gate house
	if _dist2(p, Vector3(-6.0, 0, GATE_Z - 5.0)) < 22.0 and _once("gate"):
		_say("MENDES", "Heart rate's fine this morning. Everyone else's is not.")
		_say("OBI", "Mine's ninety-eight. I counted.")
		_say("MENDES", "You look like you slept, Voss. Good. Nobody else did.")
	# the ship is named at the foot of the lift
	if _dist2(p, BASE_GROUP) < 46.0 and _once("naming"):
		_say("NAIR", "Commander. Vehicle name field is still blank. Range wants it before they fuel.")
		_say("LINDQVIST", "MERIDIAN.", 2.6)
		_say("NAIR", "One word?", 2.2)
		_say("LINDQVIST", "One word. Capitals.", 2.8)
		_say("NAIR", "Paint crew, go. M-E-R-I-D-I-A-N. Top of the stack, mast lift.", 4.4)
	if _stencil_t < 0.0 and _beats.has("naming") and _lines.is_empty() and _line_left <= 0.0 and _once("stencil_go"):
		_stencil_t = 0.0
		_log("VOSS  T−03:05", "Vehicle named 05:57 local. I was standing there.", 9.0)
	# the commander meets you at the lift
	var near_lift := _dist2(p, Vector3(CAR_X, 0, 0)) < 10.0
	if near_lift and _once("lift_call"):
		_say("LINDQVIST", "Voss. Last on the list. Come up.", 3.0)
	if _can_ride():
		_prompt.text = "[E]   Ride the lift up"
	elif _can_board():
		_prompt.text = "[E]   Board MERIDIAN"
	else:
		_prompt.text = ""
	if Input.is_action_just_pressed("interact") and not bot_on:
		_interact()


func _can_ride() -> bool:
	if state != "walk":
		return false
	var p := player.global_position
	return p.y < 3.0 and absf(p.x - CAR_X) < 2.4 and p.z > -1.5 and p.z < 4.2


func _can_board() -> bool:
	if state != "arm":
		return false
	var p := player.global_position
	return p.y > TOP_Y - 1.0 and p.x > -HULL_R - 3.6 and absf(p.z) < 1.4      # inside the white room, at the hatch


func _interact() -> void:
	if _can_ride():
		_start_ride()
	elif _can_board():
		_start_board()


func _start_ride() -> void:
	state = "ride"
	_ride_t = 0.0
	_prompt.text = ""
	_lines.clear()                     # anything still queued is about the walk, not the ride
	_line_left = minf(_line_left, 0.6)
	if audio:
		audio.stop_voices(0.3)
	_mouth_who = ""
	# step in, and take the crew with you
	player.global_position = Vector3(CAR_X - 0.2, 0.05, 0.7)
	player.velocity = Vector3.ZERO
	player.set_physics_process(false)
	_ride_off = player.global_position - _car.global_position
	_gate_s.visible = true
	_gate_s.process_mode = Node.PROCESS_MODE_INHERIT
	var lind: Node3D = _crew["LINDQVIST"]
	lind.reparent(_car)
	lind.position = Vector3(-0.9, 0.0, -0.9)
	lind.face_point(_car.global_position + Vector3(0, 0, 3))
	lind.play("fold")
	var mend: Node3D = _crew["MENDES"]
	mend.reparent(_car)
	mend.position = Vector3(0.6, 0.0, -1.0)
	mend.face_point(_car.global_position + Vector3(0, 0, 3))
	mend.play("idle")
	_say("MENDES", "Eighteen seconds.", 2.4)
	_say("LINDQVIST", "Look at the hull on the way up.", 3.2)
	if bot_on:
		print("[bot] prologue: ride started")


func _tick_ride(delta: float) -> void:
	_ride_t += delta
	var u := clampf(_ride_t / RIDE_SECS, 0.0, 1.0)
	var s := u * u * (3.0 - 2.0 * u)
	_car.position.y = TOP_Y * s
	player.global_position = _car.global_position + _ride_off
	player.velocity = Vector3.ZERO
	var snd := lerpf(-22.0, -13.0, sin(u * PI))
	audio.loop_db("drone", snd)
	if u > 0.5 and _once("ride_line"):
		_say("LINDQVIST", "I read her file too, Voss. We go and look. That is all this is.", 5.0)
	if u >= 1.0:
		state = "arm"
		_gate_e.process_mode = Node.PROCESS_MODE_DISABLED
		_gate_e.visible = false
		player.set_physics_process(true)
		player.global_position = _car.global_position + _ride_off + Vector3(0, 0.1, 0)
		audio.loop_db("drone", -22.0)
		# the name should be on the hull by the time you are up here
		if _stencil_t >= 0.0 and _stencil_t < LETTER_SECS * NAME.length():
			_stencil_t = LETTER_SECS * NAME.length()
		if bot_on:
			print("[bot] prologue: at the top")


func _tick_arm(delta: float) -> void:
	var p := player.global_position
	if p.x > -10.0 and _once("park"):
		_say("PARK", "Watch your head. Hatch is nine steps and the last one is low.", 4.5)
	if p.x > -14.0 and _once("sky"):
		_log("VOSS  T−02:21", "Level nine. One more look at the sky. It is the right colour for it.", 8.0)
	if _can_board():
		_prompt.text = "[E]   Board MERIDIAN"
	else:
		_prompt.text = ""
	if Input.is_action_just_pressed("interact") and not bot_on:
		_interact()


func _start_board() -> void:
	state = "board"
	_board_t = 0.0
	player.frozen = true
	_prompt.text = ""
	_card_title.text = "HATCH CLOSED"
	_card_body.text = "06:41 LOCAL   ·   T−02:21\n\nLaunch 09:02. Main engine cutoff 8 min 31 s after.\nThen the long way out."
	if bot_on:
		print("[bot] prologue: boarding")


func _tick_board(delta: float) -> void:
	_board_t += delta
	var t := _board_t
	_fade.color.a = clampf(t / 2.6, 0.0, 1.0)
	var card := clampf((t - 2.6) / 1.2, 0.0, 1.0) * clampf((10.0 - t) / 1.2, 0.0, 1.0)
	_card_title.modulate.a = card
	_card_body.modulate.a = card * clampf((t - 3.4) / 1.0, 0.0, 1.0)
	audio.master_db = -clampf(t - 7.0, 0.0, 3.0) * 6.0
	if t >= 10.5:
		_start_launch()


## Chapter two: the pad is put away, the cabin is built, and the launch runs until it hands back to us.
func _start_launch() -> void:
	if state == "launch" or state == "done":
		return
	state = "launch"
	player.frozen = true
	player.set_process(false)
	player.set_physics_process(false)
	# put the pad away in one piece (nothing in it is needed again)
	var pad := Node3D.new()
	pad.name = "PadWorld"
	add_child(pad)
	for c in get_children():
		if c is Node3D and c != pad and c != player and c != _sun:
			c.reparent(pad, false)
	pad.visible = false
	pad.process_mode = Node.PROCESS_MODE_DISABLED
	player.hide()
	_lines.clear()
	_line_left = 0.0
	_log_queue.clear()
	_log_voice_left = 0.0
	_mouth_who = ""
	if audio:
		audio.stop_voices(0.3)
		audio.set_voice_room(true)       # a small hard room
	_crew = {}
	_launch = LaunchScript.new()
	_launch.host = self
	_launch.audio = audio
	_launch.env = _env
	_launch.sun = _sun
	_launch.film = film
	_launch.bot_on = bot_on
	_launch.shot_name = shot_name
	add_child(_launch)
	_launch.finished.connect(_finish)
	audio.master_db = 0.0
	if bot_on:
		print("[bot] launch begins")


func _finish() -> void:
	if state == "done":
		return
	state = "done"
	if bot_on:
		print("[bot] prologue done")
	if audio:
		audio.stop_all()
		audio.stop_voices(0.0)
		audio.set_voice_room(false)
	if film:
		print("[film] done t=%.1f" % _t)
		get_tree().quit()
		return
	finished.emit()


func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventKey and event.pressed and event.keycode == KEY_ENTER and shot_name == "" and state != "done":
		_finish()


# --- per frame ----------------------------------------------------------------------------------------------

func _process(delta: float) -> void:
	_t += delta
	if _intro_t >= 0.0:
		_tick_intro(delta)
	# the painter works down the name
	if _stencil_t >= 0.0:
		_stencil_t += delta * (2.5 if state == "ride" or state == "arm" else 1.0)     # the painter keeps up while you ride
		var total := LETTER_SECS * NAME.length()
		for i in range(_letters.size()):
			_letters[i].visible = _stencil_t > i * LETTER_SECS + 1.5
		var u := clampf(_stencil_t / total, 0.0, 1.0)
		_paint_lift.position.y = lerpf(STENCIL_TOP, STENCIL_TOP - (NAME.length() - 1) * STENCIL_STEP, u)
		_update_painter_lift()
	# subtitles
	if _line_left > 0.0:
		_line_left -= delta
	if _line_left <= 0.0 and not _lines.is_empty():
		var l: Array = _lines.pop_front()
		_sub_name.text = String(l[0])
		_sub_text.text = String(l[1])
		_line_left = float(l[2])
		if bot_on:
			print("[bot] prologue line ", l[0], ": ", l[1])
		_set_speaker(String(l[0]))
		var spoken := _speak(String(l[0]), String(l[1]))
		if spoken > 0.0:
			_line_left = spoken + 0.5                  # the subtitle follows the voice, with a breath after it
	if _line_left <= 0.0 and _lines.is_empty() and _speaker != "":
		_set_speaker("")
	# a mouth moves while its voice plays
	if _mouth_who != "":
		_mouth_t += delta
		var c: Node3D = _crew.get(_mouth_who) as Node3D
		if c != null and is_instance_valid(c):
			c.set("mouth", Voice.mouth(_mouth_env, _mouth_t))
		if _mouth_t * Voice.RATE >= _mouth_env.length():
			if c != null and is_instance_valid(c):
				c.set("mouth", 0.0)
			_mouth_who = ""
	# Voss's logs wait for a pause in the talking
	if _log_voice_left > 0.0:
		_log_voice_left -= delta
	if not _log_queue.is_empty() and _lines.is_empty() and _line_left <= 0.0 and _log_voice_left <= 0.0 and state != "done":
		var q: Array = _log_queue.pop_front()
		_show_log(String(q[0]), String(q[1]), float(q[2]))
	var sub_a := 1.0 if _line_left > 0.25 else 0.0
	_sub_name.modulate.a = move_toward(_sub_name.modulate.a, sub_a, delta * 4.0)
	_sub_text.modulate.a = _sub_name.modulate.a
	if _log_left > 0.0:
		_log_left -= delta
	var log_a := 1.0 if _log_left > 0.6 else 0.0
	_log_label.modulate.a = move_toward(_log_label.modulate.a, log_a, delta * 2.0)
	if _t > 18.0 and _hint.modulate.a > 0.0 and shot_name == "":
		_hint.modulate.a = move_toward(_hint.modulate.a, 0.0, delta * 0.5)
	# the venting hiss swells as you come close to the vehicle
	if audio and state == "walk":
		var d := _dist2(player.global_position, Vector3.ZERO)
		audio.loop_db("leak", lerpf(-12.0, -34.0, clampf((d - 8.0) / 90.0, 0.0, 1.0)))
		audio.loop_db("wind", -25.0)


func _physics_process(delta: float) -> void:
	if player == null:
		return
	match state:
		"walk":
			_tick_walk(delta)
		"ride":
			_tick_ride(delta)
		"arm":
			_tick_arm(delta)
		"board":
			_tick_board(delta)
	if state == "launch":
		return
	if film and shot_name == "":
		_film(delta)
	elif bot_on and shot_name == "":
		_bot(delta)


# --- the test bot ----------------------------------------------------------------------------------------------

func _bot(delta: float) -> void:
	var p := player.global_position
	var targets := [
		Vector3(0, 0, 112),
		Vector3(-8, 0, 40),
		Vector3(CAR_X, 0, 3.2),
	]
	player.bot_sprint = true
	match state:
		"walk":
			if _bot_step < targets.size():
				var tgt: Vector3 = targets[_bot_step]
				_bot_steer(tgt)
				if _dist2(p, tgt) < (0.7 if _bot_step == targets.size() - 1 else 2.5):
					_bot_step += 1
			else:
				player.bot_move = Vector2.ZERO
				if _can_ride():
					_interact()
		"ride":
			player.bot_move = Vector2.ZERO
		"arm":
			var tgt2 := Vector3(-HULL_R - 2.2, TOP_Y, 0.0)
			_bot_steer(tgt2)
			if _can_board():
				player.bot_move = Vector2.ZERO
				_interact()
		_:
			player.bot_move = Vector2.ZERO


func _bot_steer(tgt: Vector3) -> void:
	var p := player.global_position
	var d := tgt - p
	player.rotation.y = atan2(-d.x, -d.z)
	player.bot_move = Vector2(0, 1)


# --- the filming bot -----------------------------------------------------------------------------------------------
# Walks at a normal pace, looks at the people and the ship, and waits for what is being said. For recording a video.

var _film_step := 0
var _film_wait := 0.0
var _film_clock := 0.0


var _film_last := ""


func _film(delta: float) -> void:
	_film_clock += delta
	var tag := "%s/%d" % [state, _film_step]
	if tag != _film_last:
		_film_last = tag
		print("[film] t=%.1f %s at %s" % [_t, tag, player.global_position.snapped(Vector3(0.1, 0.1, 0.1))])
	var p := player.global_position
	player.bot_sprint = false
	if _intro_t >= 0.0:
		player.bot_move = Vector2.ZERO
		return
	var go := Vector3.INF
	var gaze := p + Vector3(0, 1.6, 0) - player.global_transform.basis.z * 10.0
	match state:
		"walk":
			var talking := not _lines.is_empty() or _line_left > 0.0
			match _film_step:
				0:
					go = Vector3(0, 0, 112)
					gaze = Vector3(0, 38, 0)
					if _dist2(p, VAN_POS) < 34.0 and p.z > VAN_POS.z - 6.0:
						gaze = (_crew["ABARA"] as Node3D).global_position + Vector3(0, 1.5, 0)
					elif _dist2(p, Vector3(-6.0, 0, GATE_Z - 5.0)) < 26.0:
						gaze = (_crew["MENDES"] as Node3D).global_position + Vector3(0, 1.5, 0)
					if _dist2(p, go) < 2.0:
						_film_step = 1
				1:
					go = Vector3(-8, 0, 40)
					gaze = Vector3(-3.0, 18.0, 3.0)
					if _dist2(p, go) < 2.0:
						_film_step = 2
				2:
					go = Vector3(-13, 0, 17)
					gaze = (_crew["NAIR"] as Node3D).global_position + Vector3(0, 1.5, 0)
					if _dist2(p, go) < 1.5:
						_film_step = 3
						_film_wait = 0.0
				3:
					# stand with the crew while the ship is named, then look at the hull and the painter
					_film_wait += delta
					var who: String = ["NAIR", "LINDQVIST", "NAIR", "LINDQVIST", "NAIR"][clampi(int(_film_wait / 4.0), 0, 4)]
					gaze = (_crew[who] as Node3D).global_position + Vector3(0, 1.5, 0)
					if _film_wait > 18.0:
						gaze = Vector3(-3.1, 26.0, 3.1)
					if _beats.has("stencil_go") and not talking and _film_wait > 20.0:
						_film_step = 4
				4:
					go = Vector3(CAR_X, 0, 3.2)
					gaze = (_crew["LINDQVIST"] as Node3D).global_position + Vector3(0, 1.5, 0)
					if _dist2(p, go) < 0.7:
						_film_step = 5
						_film_wait = 0.0
				5:
					_film_wait += delta
					gaze = _car.global_position + Vector3(-1.0, 1.5, -0.8)
					if _film_wait > 3.0 and not talking and _can_ride():
						_interact()
		"ride":
			var u := clampf(_ride_t / RIDE_SECS, 0.0, 1.0)
			if _ride_t < 4.0:
				gaze = (_crew["MENDES"] as Node3D).global_position + Vector3(0, 1.5, 0)
			elif u < 0.85:
				gaze = Vector3(-3.1, _car.position.y + 1.0 - 8.0 * (1.0 - u), 3.1)
			else:
				gaze = Vector3(-HULL_R - 2.0, TOP_Y + 2.0, 0.0)
		"arm":
			go = Vector3(-HULL_R - 2.2, TOP_Y, 0.0)
			gaze = Vector3(-HULL_R, TOP_Y + 1.3, 0.0)
			if p.x > -14.5 and p.x < -11.5:
				gaze = Vector3(-60.0, TOP_Y + 3.0, 60.0)       # the sky, once
			if _can_board():
				go = Vector3.INF
				_film_wait += delta
				gaze = (_crew["PARK"] as Node3D).global_position + Vector3(0, 1.5, 0) if _film_wait < 3.0 else Vector3(-HULL_R, TOP_Y + 1.2, 0.0)
				if _film_wait > 6.0:
					_interact()
		_:
			pass

	# movement follows the waypoint, the camera follows the gaze (strafing as a person would)
	var yaw := player.rotation.y
	var move := Vector2.ZERO
	var yaw_goal := yaw
	var gd := gaze - (p + Vector3(0, 1.65, 0))
	var yg := atan2(-gd.x, -gd.z)
	if go != Vector3.INF:
		var d := go - p
		d.y = 0.0
		if d.length() > 0.05:
			var yd := atan2(-d.x, -d.z)
			yaw_goal = yd + clampf(angle_difference(yd, yg), -1.0, 1.0)
			var dl := player.transform.basis.inverse() * d.normalized()
			move = Vector2(dl.x, -dl.z)
	else:
		yaw_goal = yg
	player.bot_move = move
	player.rotation.y = lerp_angle(yaw, yaw_goal, 1.0 - exp(-delta * 2.2))
	var pitch_goal := clampf(atan2(gd.y, Vector2(gd.x, gd.z).length()), -0.9, 1.0)
	player.look_pitch(lerpf(player.aim_pitch(), pitch_goal, 1.0 - exp(-delta * 2.2)))


# --- screenshots -----------------------------------------------------------------------------------------------

func _setup_shot(shot: String) -> void:
	if shot.begins_with("launch"):
		_start_launch()
		return
	player.frozen = true
	player.set_physics_process(false)
	_hint.visible = false
	var pos := START
	var look := Vector3(0, 25, 0)
	match shot:
		"pad_start":
			pos = START
			look = Vector3(0, 12, 0)
		"pad_van":
			pos = Vector3(-1.5, 0.0, 168.0)
			look = VAN_POS + Vector3(-3.0, 1.4, 0)
		"pad_gate":
			pos = Vector3(-3.0, 0.0, 116.0)
			look = Vector3(-6.0, 1.4, GATE_Z - 5.0)
		"pad_rocket":
			pos = Vector3(-6.0, 0.0, 62.0)
			look = Vector3(-1.0, 28.0, 0.0)
			_stencil_t = LETTER_SECS * NAME.length() + 2.0
		"pad_naming":
			pos = Vector3(-4.0, 0.0, 34.0)
			look = Vector3(-6.0, 4.0, 4.0)
			_stencil_t = LETTER_SECS * 3.0
		"pad_crew":
			var lp := (_crew["LINDQVIST"] as Node3D).global_position
			pos = lp + Vector3(1.6, 0.0, 3.0)
			look = lp + Vector3(0.0, 1.35, 0.0)
		"pad_tape":
			_start_ride_for_shot()
			var mp := (_crew["MENDES"] as Node3D).global_position
			pos = mp + Vector3(0.0, 0.0, 2.6)
			look = mp + Vector3(0.0, 1.3, 0.0)
			player.cam.fov = 32.0
		"pad_face":                                   # a face, close: to look at the mouth and eyelids (--mouth-test, --blink-test)
			var fp := (_crew["NAIR"] as Node3D).global_position
			pos = fp + Vector3(-1.2, 0.0, -2.0)
			look = fp + Vector3(0.0, 1.6, 0.0)
			player.cam.fov = 16.0
		"pad_crew2":
			var np := (_crew["NAIR"] as Node3D).global_position
			pos = np + Vector3(0.0, 0.0, 3.4)
			look = np + Vector3(0.0, 1.3, 0.0)
		"pad_base":
			pos = Vector3(-8.0, 0.0, 24.0)
			look = BASE_GROUP + Vector3(1.0, 1.4, 0.4)
			_stencil_t = LETTER_SECS * 5.0
		"pad_lift":
			_start_ride_for_shot()
			pos = _car.global_position + Vector3(-0.2, 0.0, 0.7)
			look = Vector3(CAR_X + 0.4, 1.35, -1.0)
		"pad_ride":
			_start_ride_for_shot()
			_car.position.y = 34.0
			pos = _car.global_position + Vector3(-0.2, 0.0, 0.7)
			look = Vector3(0, 30.0, 0)
			_stencil_t = LETTER_SECS * NAME.length() + 2.0
		"pad_top":
			_start_ride_for_shot()
			_car.position.y = TOP_Y
			pos = Vector3(-HULL_R - 9.5, TOP_Y, 0.0)
			look = Vector3(-HULL_R - 1.5, TOP_Y + 1.3, 0.0)
			state = "arm"
			_stencil_t = LETTER_SECS * NAME.length() + 2.0
		"pad_hatch":
			pos = Vector3(-HULL_R - 5.3, TOP_Y, 0.0)
			look = Vector3(-HULL_R + 0.2, TOP_Y + 1.2, 0.0)
			state = "arm"
			_prompt.text = "[E]   Board MERIDIAN"
			_log("VOSS  T−02:21", "Level nine. One more look at the sky. It is the right colour for it.", 60.0)
			_log_label.modulate.a = 1.0
		"pad_sky":
			pos = Vector3(-HULL_R - 9.5, TOP_Y, 1.0)
			look = Vector3(-60.0, TOP_Y + 6.0, 40.0)
			state = "arm"
		"pad_card":
			_card_title.text = "EARTH"
			_card_body.text = "PAD 3   ·   05:52 LOCAL   ·   T−03:10\n\nRelief mission to Tessera-4. Crew of six. Launch window opens 09:02.\nHALCYON has been silent for eleven years."
			_card_title.modulate.a = 1.0
			_card_body.modulate.a = 1.0
			_fade.color.a = 0.85
		_:
			pass
	player.global_position = pos + Vector3(0, 0.05, 0)
	var d := look - (pos + Vector3(0, 1.65, 0))
	player.rotation.y = atan2(-d.x, -d.z)
	player.look_pitch(atan2(d.y, Vector2(d.x, d.z).length()))
	if shot in ["pad_naming", "pad_base", "pad_van", "pad_gate"]:
		var who := {"pad_naming": "NAIR", "pad_base": "LINDQVIST", "pad_van": "ABARA", "pad_gate": "MENDES"}[shot] as String
		var lines := {"pad_naming": "Paint crew, go. M-E-R-I-D-I-A-N. Top of the stack, mast lift.", "pad_base": "MERIDIAN.", "pad_van": "Transport says forty minutes to the hatch.", "pad_gate": "You look like you slept, Voss. Good. Nobody else did."}
		_sub_name.text = who
		_sub_text.text = lines[shot]
		_sub_name.modulate.a = 1.0
		_sub_text.modulate.a = 1.0
		_line_left = 60.0
	if shot == "pad_start":
		_log("VOSS  T−03:10", "Pad 3. Walking in. E.'s photo is in my left sleeve pocket. The HALCYON file is in the right.", 60.0)
		_log_label.modulate.a = 1.0
	if shot == "pad_lift" or shot == "pad_ride":
		_sub_name.text = "LINDQVIST"
		_sub_text.text = "Look at the hull on the way up."
		_sub_name.modulate.a = 1.0
		_sub_text.modulate.a = 1.0
		_line_left = 60.0


func _start_ride_for_shot() -> void:
	var lind: Node3D = _crew["LINDQVIST"]
	lind.reparent(_car)
	lind.position = Vector3(-0.9, 0.0, -0.9)
	lind.face_point(_car.global_position + Vector3(0, 0, 3))
	var mend: Node3D = _crew["MENDES"]
	mend.reparent(_car)
	mend.position = Vector3(0.6, 0.0, -1.0)
	mend.face_point(_car.global_position + Vector3(0, 0, 3))
	_gate_s.visible = true
	_gate_s.process_mode = Node.PROCESS_MODE_INHERIT
