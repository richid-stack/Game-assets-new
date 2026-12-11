extends Node3D
## Tessera-4: alien dusk on a rust-colored plain, giant gas planet in the sky.
## Playable slice: walk to the supply cache, refill your suit air, reach the beacon before you run out.
## Ground, rocks and metal use CC0 Poly Haven PBR textures (colour, normal, roughness, AO, metal).
## Run game/fetch_textures.sh first; the textures are not stored in git.
##
## Test switches (after "--" on the command line):
##   --bot            a bot plays the slice and prints what happened (use with --headless)
##   --shot=NAME      puts the player in a spot for a screenshot: start, cache, lowair, beacon, dead

const Planets := preload("res://planets.gd")
const PlayerScript := preload("res://player.gd")
const HudScript := preload("res://hud.gd")
const EnemyScript := preload("res://enemy.gd")
const AudioScript := preload("res://audio.gd")
const WeaponScript := preload("res://weapon.gd")
const PrologueScript := preload("res://prologue.gd")
const Kit := preload("res://kit.gd")
const Voice := preload("res://voice.gd")


const SKY_CODE := """
shader_type sky;

float hash(vec3 p) {
	p = fract(p * 0.3183099 + 0.1);
	p *= 17.0;
	return fract(p.x * p.y * p.z * (p.x + p.y + p.z));
}

void sky() {
	vec3 dir = EYEDIR;
	float h = clamp(dir.y, 0.0, 1.0);
	vec3 horizon = vec3(0.95, 0.50, 0.32);
	vec3 zenith = vec3(0.02, 0.03, 0.10);
	vec3 col = mix(horizon, zenith, pow(h, 0.40));
	if (dir.y < 0.0) {
		col = horizon * 0.12;
	}

	// stars
	vec3 sp = dir * 240.0;
	vec3 id = floor(sp);
	vec3 f = fract(sp) - 0.5;
	float r = hash(id);
	float star = step(0.985, r) * smoothstep(0.30, 0.0, length(f)) * (r - 0.985) * 70.0;
	col += vec3(star) * smoothstep(0.08, 0.45, h) * 2.5;

	// giant gas planet
	vec3 pdir = normalize(vec3(-0.35, 0.30, -0.9));
	float ang = acos(clamp(dot(dir, pdir), -1.0, 1.0));
	float radius = 0.20;
	if (ang < radius) {
		vec3 right = normalize(cross(pdir, vec3(0.0, 1.0, 0.0)));
		vec3 upv = cross(right, pdir);
		vec2 uv = vec2(dot(dir, right), dot(dir, upv)) / sin(radius);
		float z = sqrt(max(0.0, 1.0 - dot(uv, uv)));
		vec3 n = vec3(uv, z);
		float lat = uv.y;
		float bands = sin(lat * 20.0 + sin(uv.x * 3.0 + lat * 6.0) * 0.9) * 0.5 + 0.5;
		float fine = sin(lat * 70.0 + uv.x * 2.0) * 0.5 + 0.5;
		vec3 base = mix(vec3(0.80, 0.58, 0.36), vec3(0.40, 0.26, 0.20), bands);
		base = mix(base, base * 1.15, fine * 0.25);
		float light = clamp(dot(n, normalize(vec3(0.85, 0.25, 0.55))), 0.0, 1.0);
		col = base * (0.04 + 1.5 * pow(light, 0.8));
		// thin atmosphere rim
		float rim = pow(1.0 - z, 3.0);
		col += vec3(0.9, 0.55, 0.35) * rim * 0.6 * light;
	} else {
		float halo = smoothstep(radius * 1.5, radius, ang);
		col += vec3(0.9, 0.5, 0.3) * halo * 0.12;
	}

	// sun disc
	if (LIGHT0_ENABLED) {
		float d = dot(dir, LIGHT0_DIRECTION);
		col += LIGHT0_COLOR * LIGHT0_ENERGY * smoothstep(0.9993, 0.9998, d) * 4.0;
		col += LIGHT0_COLOR * pow(max(d, 0.0), 64.0) * 0.35;
	}
	COLOR = col;
}
"""

var noise := FastNoiseLite.new()
var rock_meshes: Array[ArrayMesh] = []
var planet := Planets.TESSERA_4
var pads: Array = []          # flat landing pads: {c: Vector2, r: float, h: float}

var player: PlayerScript
var hud: HudScript
var audio: Node
var weapon: Node3D
var cache_pos := Vector3.ZERO
var beacon_pos := Vector3.ZERO
var beacon_light: OmniLight3D
var beacon_shaft: MeshInstance3D
var pebble_mm: MultiMesh
var enemies: Array = []
var pebble_offsets: Array[Vector2] = []
var pebble_scales: Array[Vector3] = []
var pebble_basis: Array[Basis] = []
var pebble_center := Vector2(1e9, 1e9)
var metal_mat: StandardMaterial3D
var rust_mat: StandardMaterial3D

# survival state
var o2 := 1.0                 # 0..1
var cache_used := false
var cache_in_range := false
var suit := 1.0               # suit integrity 0..1; the Left tear it, and every tear leaks air
var kills := 0
var shots := 0
var hits := 0
var head_hits := 0
var _wake_cache_at := -1.0
var _suit_log_shown := false
var state := "playing"        # playing | dead | won
var _log_timer := 0.0

# test helpers
var bot_on := false
var shot_name := ""
var _bot_t := 0.0
var _bot_last_pos := Vector3.ZERO
var _bot_stuck_t := 0.0
var _bot_turn := 0.0
var _bot_interact := false
var _bot_refilled := false
var _elapsed := 0.0
var enemies_on := true
# story
const INTRO_SECONDS := 12.0
var named_left: Node3D                # the Left with the name tape (VOSS E.)
var _prologue: Node3D                 # chapter one on Earth while it is running
var _intro_t := -1.0                  # >= 0 while the opening card is up
var _mission_t := 0.0                 # recorder clock: seconds since you could first move
var _beats := {}                      # story beats already shown
var _story_t := 0.0


func _ready() -> void:
	noise.noise_type = FastNoiseLite.TYPE_SIMPLEX_SMOOTH
	noise.frequency = 0.012
	noise.fractal_octaves = 5
	noise.seed = 7
	var want_prologue := true
	for a in OS.get_cmdline_user_args():
		if a == "--bot":
			bot_on = true
		elif a == "--no-enemies":
			enemies_on = false
		elif a == "--skip-prologue":
			want_prologue = false
		elif a.begins_with("--shot="):
			shot_name = a.substr(7)
	# The game opens on Earth. The test bot and the planet screenshots go straight to Tessera-4,
	# unless asked for the prologue (--prologue, or a pad_* shot).
	var forced := OS.get_cmdline_user_args().has("--prologue") or shot_name.begins_with("pad_") or shot_name.begins_with("launch")
	if (bot_on or shot_name != "") and not forced:
		want_prologue = false
	if want_prologue and ResourceLoader.exists("res://models/crew/Pilot_Female_01/Export/Pilot_Female_01.fbx"):
		_prologue = PrologueScript.new()
		_prologue.finished.connect(_on_prologue_finished)
		add_child(_prologue)
		return
	_start_planet()


func _on_prologue_finished() -> void:
	if _prologue:
		_prologue.queue_free()
		_prologue = null
	_start_planet()


## Everything on Tessera-4, built once the prologue is over (or straight away without it).
func _start_planet() -> void:
	_setup_pads()
	_build_environment()
	_build_terrain()
	_build_rocks()
	_build_light()
	_build_pois()
	_spawn_player()
	_build_hud()
	_build_audio()
	_spawn_weapon()
	if enemies_on and not shot_name.begins_with("zombie") and shot_name != "pistol":
		_spawn_enemies()
	if shot_name != "" and not shot_name.begins_with("pad_") and not shot_name.begins_with("launch"):
		_setup_shot(shot_name)
	elif bot_on:
		player.bot_active = true
	else:
		Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
		_begin_intro()
	if shot_name == "":
		audio.begin_ambience()


func _setup_pads() -> void:
	var cp: Vector2 = planet["cache_pos"]
	var bp: Vector2 = planet["beacon_pos"]
	for c in [Vector2.ZERO, cp, bp]:
		pads.append({"c": c, "r": 15.0, "h": _raw_height(c.x, c.y)})
	cache_pos = Vector3(cp.x, _height(cp.x, cp.y), cp.y)
	beacon_pos = Vector3(bp.x, _height(bp.x, bp.y), bp.y)


func _raw_height(x: float, z: float) -> float:
	var dist := Vector2(x, z).length()
	var amp := lerpf(0.9, 34.0, smoothstep(14.0, 170.0, dist))
	# the trail between the start, the cache and the beacon is walkable: far gentler than the hills around it
	amp *= lerpf(0.14, 1.0, smoothstep(10.0, 45.0, _route_dist(x, z)))
	var h := noise.get_noise_2d(x, z) * amp
	h += noise.get_noise_2d(x * 4.0, z * 4.0) * 0.30
	h += noise.get_noise_2d(x * 17.0, z * 17.0) * 0.06
	return h


func _height(x: float, z: float) -> float:
	var h := _raw_height(x, z)
	for p in pads:
		var d := Vector2(x, z).distance_to(p["c"])
		var w := 1.0 - smoothstep(p["r"] * 0.5, p["r"], d)
		if w > 0.0:
			h = lerpf(h, p["h"], w)
	return h


func _build_environment() -> void:
	var sky_mat := ShaderMaterial.new()
	var sh := Shader.new()
	sh.code = SKY_CODE
	sky_mat.shader = sh
	var sky := Sky.new()
	sky.sky_material = sky_mat

	var env := Environment.new()
	env.background_mode = Environment.BG_SKY
	env.sky = sky
	env.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	env.ambient_light_energy = 0.8
	env.reflected_light_source = Environment.REFLECTION_SOURCE_SKY
	env.tonemap_mode = Environment.TONE_MAPPER_ACES
	env.tonemap_exposure = 0.85
	env.glow_enabled = true
	env.glow_intensity = 0.6
	env.glow_bloom = 0.04
	env.glow_hdr_threshold = 1.3
	env.ssao_enabled = true
	env.ssao_radius = 1.3
	env.ssao_intensity = 2.2
	env.ssao_detail = 0.6
	env.volumetric_fog_enabled = true
	env.volumetric_fog_density = 0.005
	env.volumetric_fog_albedo = Color(0.90, 0.60, 0.45)
	env.volumetric_fog_length = 200.0
	env.volumetric_fog_anisotropy = 0.45
	env.fog_enabled = true
	env.fog_light_color = Color(0.80, 0.48, 0.33)
	env.fog_density = 0.0022
	env.fog_sky_affect = 0.2
	env.fog_aerial_perspective = 0.35
	env.adjustment_enabled = true
	env.adjustment_contrast = 1.06
	env.adjustment_saturation = 1.04

	var we := WorldEnvironment.new()
	we.environment = env
	add_child(we)


func _pbr(set_name: String, per_metre: float, tint: Color, rough_mul: float = 1.0, normal_strength: float = 1.0, metal := false) -> StandardMaterial3D:
	return Kit.pbr(set_name, per_metre, tint, rough_mul, normal_strength, metal)


func _build_terrain() -> void:
	var n := 330
	var size := 700.0
	var step := size / n
	var half := size * 0.5
	var cz := -110.0   # terrain is centred down the trail, so the beacon is nowhere near an edge
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for zi in range(n + 1):
		for xi in range(n + 1):
			var x := -half + xi * step
			var z := cz - half + zi * step
			st.set_uv(Vector2(xi, zi) / n * 40.0)
			st.add_vertex(Vector3(x, _height(x, z), z))
	for zi in range(n):
		for xi in range(n):
			var a := zi * (n + 1) + xi
			var b := a + 1
			var c := a + (n + 1)
			var d := c + 1
			st.add_index(a)
			st.add_index(b)
			st.add_index(c)
			st.add_index(b)
			st.add_index(d)
			st.add_index(c)
	st.generate_normals()
	st.generate_tangents()
	var mi := MeshInstance3D.new()
	mi.mesh = st.commit()
	# rust-tinted so the grey rock reads as alien soil
	mi.material_override = _pbr("rocky_terrain_02", 0.45, Color(1.0, 0.72, 0.58), 1.0, 1.1)
	add_child(mi)
	mi.create_trimesh_collision()


## A lumpy, angular boulder: smooth noise for the shape plus ridged noise for sharp edges.
## Flat underside so it sits on the ground.
func _make_rock(seed_val: int, ridge_amount: float, squash: float) -> ArrayMesh:
	var n1 := FastNoiseLite.new()
	n1.noise_type = FastNoiseLite.TYPE_SIMPLEX_SMOOTH
	n1.seed = seed_val
	n1.frequency = 1.0
	n1.fractal_octaves = 3
	var n2 := FastNoiseLite.new()
	n2.noise_type = FastNoiseLite.TYPE_SIMPLEX_SMOOTH
	n2.seed = seed_val + 101
	n2.frequency = 1.0
	n2.fractal_octaves = 3
	var seg := 72
	var rings := 40
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for ri in range(rings + 1):
		var v := float(ri) / rings
		var phi := v * PI
		for si in range(seg + 1):
			var u := float(si) / seg
			var th := u * TAU
			var dir := Vector3(sin(phi) * cos(th), cos(phi), sin(phi) * sin(th))
			var base := n1.get_noise_3dv(dir * 1.3)
			var ridge := 1.0 - absf(n2.get_noise_3dv(dir * 2.4))
			var r := 1.0 + 0.30 * base + ridge_amount * ridge * ridge
			var p := dir * r
			if p.y < -0.25:
				p.y = -0.25 + (p.y + 0.25) * 0.30
			p.y *= squash
			st.set_uv(Vector2(u, v))
			st.add_vertex(p)
	for ri in range(rings):
		for si in range(seg):
			var a := ri * (seg + 1) + si
			var b := a + 1
			var c := a + (seg + 1)
			var d := c + 1
			st.add_index(a)
			st.add_index(c)
			st.add_index(b)
			st.add_index(b)
			st.add_index(c)
			st.add_index(d)
	st.generate_normals()
	st.generate_tangents()
	return st.commit()


## Distance in metres from (x, z) to the walking route start -> cache -> beacon.
func _route_dist(x: float, z: float) -> float:
	var pts := [Vector2.ZERO, planet["cache_pos"], planet["beacon_pos"]]
	var p := Vector2(x, z)
	var best := 1e9
	for i in range(pts.size() - 1):
		var a: Vector2 = pts[i]
		var b: Vector2 = pts[i + 1]
		var t := clampf((p - a).dot(b - a) / (b - a).length_squared(), 0.0, 1.0)
		best = minf(best, p.distance_to(a + (b - a) * t))
	return best


## True if (x, z) is within `clear` metres of the walking route.
func _near_route(x: float, z: float, clear: float) -> bool:
	return _route_dist(x, z) < clear


func _add_static_shape(pos: Vector3, shape: Shape3D) -> void:
	var body := StaticBody3D.new()
	body.position = pos
	var cs := CollisionShape3D.new()
	cs.shape = shape
	body.add_child(cs)
	add_child(body)


func _build_rocks() -> void:
	var rng := RandomNumberGenerator.new()
	rng.seed = 11
	for i in range(5):
		rock_meshes.append(_make_rock(30 + i * 7, 0.16 + 0.03 * i, 0.75 + 0.06 * i))
	var boulder_mat := _pbr("rock_boulder_dry", 0.55, Color(0.74, 0.52, 0.42), 1.0, 1.2)
	var cliff_mat := _pbr("rock_face_03", 0.22, Color(1.0, 0.76, 0.62), 1.0, 1.3)

	# boulders across the playable area, kept off the walking route and the landing pads
	var placed := 0
	var tries := 0
	while placed < 230 and tries < 4000:
		tries += 1
		var x := rng.randf_range(-190.0, 190.0)
		var z := rng.randf_range(-225.0, 40.0)
		if Vector2(x, z).length() < 7.0 or _near_route(x, z, 5.5):
			continue
		var s := rng.randf_range(0.4, 2.4)
		var sx := s * rng.randf_range(0.9, 1.5)
		var sy := s * rng.randf_range(0.7, 1.1)
		var sz := s * rng.randf_range(0.9, 1.4)
		var mi := MeshInstance3D.new()
		mi.mesh = rock_meshes[rng.randi() % rock_meshes.size()]
		mi.material_override = boulder_mat
		mi.scale = Vector3(sx, sy, sz)
		mi.rotation = Vector3(rng.randf_range(-0.2, 0.2), rng.randf_range(0.0, TAU), rng.randf_range(-0.2, 0.2))
		var gy := _height(x, z)
		mi.position = Vector3(x, gy + s * 0.05, z)
		add_child(mi)
		var sph := SphereShape3D.new()
		sph.radius = 0.8 * (sx + sz) * 0.5
		_add_static_shape(Vector3(x, gy + sy * 0.15, z), sph)
		placed += 1

	# tall cliff formations framing the view
	var cliffs := [
		Vector3(-26.0, 0.0, -48.0), Vector3(-44.0, 0.0, -80.0), Vector3(30.0, 0.0, -62.0),
		Vector3(52.0, 0.0, -100.0), Vector3(-70.0, 0.0, -120.0), Vector3(8.0, 0.0, -140.0),
		Vector3(-12.0, 0.0, -36.0), Vector3(-90.0, 0.0, -170.0), Vector3(80.0, 0.0, -170.0),
		Vector3(-5.0, 0.0, -200.0), Vector3(95.0, 0.0, -60.0), Vector3(-110.0, 0.0, -40.0),
	]
	for c in cliffs:
		if _near_route(c.x, c.z, 12.0):
			continue
		var h := rng.randf_range(9.0, 22.0)
		var w := rng.randf_range(5.0, 11.0)
		var mi := MeshInstance3D.new()
		mi.mesh = rock_meshes[rng.randi() % rock_meshes.size()]
		mi.material_override = cliff_mat
		mi.scale = Vector3(w, h, w * rng.randf_range(0.7, 1.2))
		mi.rotation = Vector3(0.0, rng.randf_range(0.0, TAU), 0.0)
		var gy := _height(c.x, c.z)
		mi.position = Vector3(c.x, gy - h * 0.06, c.z)
		add_child(mi)
		var cyl := CylinderShape3D.new()
		cyl.radius = w * 0.85
		cyl.height = h
		_add_static_shape(Vector3(c.x, gy + h * 0.45, c.z), cyl)

	# pebbles around the player so the ground has detail at eye level (re-centred as you walk)
	pebble_mm = MultiMesh.new()
	pebble_mm.transform_format = MultiMesh.TRANSFORM_3D
	pebble_mm.mesh = _make_pebble()
	pebble_mm.instance_count = 460
	for i in range(pebble_mm.instance_count):
		pebble_offsets.append(Vector2(rng.randf_range(-24.0, 24.0), rng.randf_range(-24.0, 24.0)))
		var ps := rng.randf_range(0.04, 0.22)
		pebble_scales.append(Vector3(ps * rng.randf_range(0.9, 1.5), ps * rng.randf_range(0.6, 1.0), ps * rng.randf_range(0.9, 1.4)))
		pebble_basis.append(Basis.from_euler(Vector3(rng.randf_range(-0.4, 0.4), rng.randf_range(0.0, TAU), rng.randf_range(-0.4, 0.4))))
	var mmi := MultiMeshInstance3D.new()
	mmi.multimesh = pebble_mm
	mmi.material_override = boulder_mat
	mmi.extra_cull_margin = 60.0
	add_child(mmi)
	_update_pebbles(Vector2.ZERO)


## Each pebble keeps a fixed offset and hops by a whole 48 m tile when it falls out of the 24 m radius,
## so the ring of pebbles follows the player without any visible popping nearby.
func _update_pebbles(center: Vector2) -> void:
	pebble_center = center
	for i in range(pebble_mm.instance_count):
		var o := pebble_offsets[i]
		var wp := o + ((center - o) / 48.0).round() * 48.0
		var basis := pebble_basis[i].scaled(pebble_scales[i])
		pebble_mm.set_instance_transform(i, Transform3D(basis, Vector3(wp.x, _height(wp.x, wp.y) + pebble_scales[i].y * 0.1, wp.y)))


func _make_pebble() -> ArrayMesh:
	return _make_rock(77, 0.12, 0.8)


func _build_light() -> void:
	var sun := DirectionalLight3D.new()
	sun.light_color = Color(1.0, 0.72, 0.50)
	sun.light_energy = 2.2
	sun.light_angular_distance = 0.5
	sun.shadow_enabled = true
	sun.shadow_blur = 1.2
	sun.directional_shadow_max_distance = 220.0
	sun.light_volumetric_fog_energy = 0.9
	var toward_sun := Vector3(0.45, 0.10, -0.85).normalized()
	sun.transform = Transform3D(Basis.looking_at(-toward_sun, Vector3.UP), Vector3.ZERO)
	add_child(sun)




# --- points of interest -------------------------------------------------------------------------

func _box(parent: Node3D, size: Vector3, pos: Vector3, mat: Material) -> MeshInstance3D:
	return Kit.box(parent, size, pos, mat)


func _emissive(col: Color, energy: float) -> StandardMaterial3D:
	return Kit.emissive(col, energy)


func _build_pois() -> void:
	metal_mat = _pbr("metal_plate", 0.6, Color(0.66, 0.68, 0.70), 1.0, 1.0, true)
	rust_mat = _pbr("rusty_metal_02", 0.8, Color(0.88, 0.74, 0.64), 1.0, 1.0, true)
	_build_cache()
	_build_beacon()


## Supply cache: a tank rack on a slab with an amber console. Stand next to it and hold E.
func _build_cache() -> void:
	var root := Node3D.new()
	root.position = cache_pos
	add_child(root)
	_box(root, Vector3(4.4, 0.1, 4.4), Vector3(0, 0.05, 0), metal_mat)   # thin plate: walk straight over it
	# main tank
	var cm := CylinderMesh.new()
	cm.top_radius = 0.8
	cm.bottom_radius = 0.8
	cm.height = 2.5
	cm.radial_segments = 40
	var tank := MeshInstance3D.new()
	tank.mesh = cm
	tank.material_override = rust_mat
	tank.position = Vector3(-0.6, 1.55, -0.4)
	root.add_child(tank)
	var cyl := CylinderShape3D.new()
	cyl.radius = 0.85
	cyl.height = 2.5
	_add_static_shape(cache_pos + tank.position, cyl)
	# two smaller canisters
	for i in range(2):
		var sm := CylinderMesh.new()
		sm.top_radius = 0.38
		sm.bottom_radius = 0.38
		sm.height = 1.5
		var c := MeshInstance3D.new()
		c.mesh = sm
		c.material_override = metal_mat
		c.position = Vector3(1.1 + i * 0.85, 1.05, -0.5)
		root.add_child(c)
	# frame, console and indicator
	_box(root, Vector3(0.12, 2.9, 0.12), Vector3(-1.7, 1.75, 0.5), metal_mat)
	_box(root, Vector3(0.12, 2.9, 0.12), Vector3(1.9, 1.75, 0.5), metal_mat)
	_box(root, Vector3(3.8, 0.12, 0.12), Vector3(0.1, 3.15, 0.5), metal_mat)
	_box(root, Vector3(1.0, 1.0, 0.5), Vector3(0.2, 0.8, 1.4), metal_mat)
	_add_static_shape(cache_pos + Vector3(0.2, 0.8, 1.4), _box_shape(Vector3(1.0, 1.0, 0.5)))
	_add_static_shape(cache_pos + Vector3(1.5, 1.05, -0.5), _box_shape(Vector3(1.6, 1.5, 0.8)))
	_box(root, Vector3(0.7, 0.4, 0.04), Vector3(0.2, 1.05, 1.66), _emissive(Color(1.0, 0.66, 0.22), 3.0))
	_box(root, Vector3(0.1, 1.7, 0.05), Vector3(-0.6, 1.6, 0.42), _emissive(Color(1.0, 0.66, 0.22), 2.5))
	var lamp := OmniLight3D.new()
	lamp.light_color = Color(1.0, 0.66, 0.30)
	lamp.light_energy = 2.2
	lamp.omni_range = 11.0
	lamp.light_volumetric_fog_energy = 1.6
	lamp.position = Vector3(0.2, 2.4, 1.2)
	root.add_child(lamp)


func _box_shape(size: Vector3) -> BoxShape3D:
	var b := BoxShape3D.new()
	b.size = size
	return b


## Beacon: a tall mast with a cold light and a thin shaft of light you can see from far away.
func _build_beacon() -> void:
	var root := Node3D.new()
	root.position = beacon_pos
	add_child(root)
	_box(root, Vector3(8.0, 0.1, 8.0), Vector3(0, 0.05, 0), metal_mat)
	var mast := CylinderMesh.new()
	mast.top_radius = 0.14
	mast.bottom_radius = 0.38
	mast.height = 30.0
	var mi := MeshInstance3D.new()
	mi.mesh = mast
	mi.material_override = metal_mat
	mi.position = Vector3(0, 15.4, 0)
	root.add_child(mi)
	var cyl := CylinderShape3D.new()
	cyl.radius = 0.45
	cyl.height = 30.0
	_add_static_shape(beacon_pos + Vector3(0, 15.4, 0), cyl)
	for y in [6.0, 12.0, 18.0, 24.0]:
		_box(root, Vector3(3.2 - y * 0.08, 0.1, 0.1), Vector3(0, y, 0), metal_mat)
		_box(root, Vector3(0.1, 0.1, 3.2 - y * 0.08), Vector3(0, y + 0.4, 0), metal_mat)
	var lamp_mesh := SphereMesh.new()
	lamp_mesh.radius = 0.65
	lamp_mesh.height = 1.3
	var lamp := MeshInstance3D.new()
	lamp.mesh = lamp_mesh
	lamp.material_override = _emissive(Color(0.62, 0.86, 1.0), 9.0)
	lamp.position = Vector3(0, 30.9, 0)
	root.add_child(lamp)
	beacon_light = OmniLight3D.new()
	beacon_light.light_color = Color(0.62, 0.86, 1.0)
	beacon_light.light_energy = 5.0
	beacon_light.omni_range = 90.0
	beacon_light.light_volumetric_fog_energy = 4.0
	beacon_light.position = Vector3(0, 30.0, 0)
	root.add_child(beacon_light)
	var shaft := CylinderMesh.new()
	shaft.top_radius = 0.3
	shaft.bottom_radius = 0.3
	shaft.height = 600.0
	shaft.radial_segments = 12
	var sm := StandardMaterial3D.new()
	sm.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	sm.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	sm.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	sm.albedo_color = Color(0.55, 0.82, 1.0, 0.10)
	sm.cull_mode = BaseMaterial3D.CULL_DISABLED
	beacon_shaft = MeshInstance3D.new()
	beacon_shaft.mesh = shaft
	beacon_shaft.material_override = sm
	beacon_shaft.position = Vector3(0, 300.0, 0)
	beacon_shaft.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root.add_child(beacon_shaft)


# --- player, HUD and the survival loop --------------------------------------------------------------

func _spawn_player() -> void:
	player = PlayerScript.new()
	player.name = "Player"
	player.gravity = planet["gravity"]
	player.position = Vector3(0.0, _height(0.0, 0.0) + 0.4, 0.0)
	add_child(player)


func _build_hud() -> void:
	hud = HudScript.new()
	hud.name = "Hud"
	add_child(hud)


func _air_seconds() -> float:
	return planet["air_seconds"]


func _physics_process(delta: float) -> void:
	if player == null:
		return                       # still in the prologue
	_elapsed += delta
	if bot_on and shot_name == "":
		_bot_step(delta)
	if state != "playing" or shot_name != "":
		return
	if _intro_t >= 0.0:
		_intro_t += delta
		if _intro_t >= INTRO_SECONDS:
			_end_intro()
		return           # no air is used while the opening card is up
	_mission_t += delta
	_story_tick(delta)

	var drain := 1.0
	if player.sprinting:
		drain = 2.5
	elif not player.moving:
		drain = 0.7
	drain *= 1.0 + (1.0 - suit) * 2.5     # a torn suit leaks
	o2 = maxf(0.0, o2 - drain * delta / _air_seconds())
	player.can_sprint = o2 > 0.0
	if o2 <= 0.0:
		_die()
		return

	var held := Input.is_action_pressed("interact") or _bot_interact
	cache_in_range = player.global_position.distance_to(cache_pos) < 3.8
	if cache_in_range and held and o2 < 1.0:
		o2 = minf(1.0, o2 + delta * 0.5)
		if not cache_used:
			cache_used = true
			weapon.add_ammo(12)
			_wake_cache_at = _elapsed + 2.5
			_say(planet["log_cache"], 12.0)
			if bot_on:
				print("[bot] t=%.1fs reached the cache, refilling (air %.0f%%)" % [_elapsed, o2 * 100.0])

	if cache_in_range and held:
		suit = minf(1.0, suit + delta * 0.06)     # the cache has patches: slow, but it helps
	if _wake_cache_at > 0.0 and _elapsed >= _wake_cache_at:
		_wake_cache_at = -1.0
		for e in enemies:
			if is_instance_valid(e) and e.trigger == "cache":
				e.wake(true)

	if player.global_position.distance_to(beacon_pos) < 6.5:
		_win()


func _process(delta: float) -> void:
	if player == null:
		return
	if state != "playing" and not bot_on and Input.is_action_just_pressed("restart"):
		get_tree().reload_current_scene()
		return
	hud.set_oxygen(o2, o2 * _air_seconds())
	hud.set_suit(suit)
	hud.set_heading(player.rotation.y)
	if shot_name == "":
		audio.tick(delta, {
			"alive": state == "playing", "moving": player.moving, "sprinting": player.sprinting,
			"o2": o2, "suit": suit, "fear": _fear(),
			"refilling": state == "playing" and cache_in_range and (Input.is_action_pressed("interact") or _bot_interact) and o2 < 0.999,
		})
	if state == "playing":
		hud.set_markers(_marker_list())
	var prompt := ""
	if state == "playing" and cache_in_range and o2 < 0.99:
		prompt = "HOLD  E    REFILL SUIT AIR"
	hud.set_prompt(prompt)
	if beacon_light:
		var pulse := 0.5 + 0.5 * sin(_elapsed * 2.2)
		beacon_light.light_energy = 4.0 + 2.5 * pulse
	var pp := Vector2(player.global_position.x, player.global_position.z)
	if pp.distance_to(pebble_center) > 7.0:
		_update_pebbles(pp)


func _marker_list() -> Array:
	var list := []
	var cam := player.cam
	var vp := get_viewport().get_visible_rect().size
	var targets := []
	if not cache_used:
		targets.append([cache_pos + Vector3(0, 3.6, 0), "CACHE", HudScript.AMBER, cache_pos])
	targets.append([beacon_pos + Vector3(0, 33.0, 0), "BEACON", HudScript.COLD, beacon_pos])
	for t in targets:
		var wp: Vector3 = t[0]
		var p := cam.unproject_position(wp)
		if cam.is_position_behind(wp):
			p = Vector2(70.0 if p.x > vp.x * 0.5 else vp.x - 70.0, vp.y * 0.55)
		p = Vector2(clampf(p.x, 70.0, vp.x - 70.0), clampf(p.y, 70.0, vp.y - 130.0))
		var d := int(player.global_position.distance_to(t[3]))
		list.append({"pos": p, "label": "%s  %d m" % [t[1], d], "color": t[2]})
	return list


# --- story ------------------------------------------------------------------------------------------------

## "VOSS  T+01:12" : every log is spoken into the suit recorder and stamped with the mission clock.
func _stamp() -> String:
	var t := int(_mission_t)
	return "%s   T+%02d:%02d" % [planet["player_tag"], t / 60, t % 60]


## Voss speaks into the suit recorder. A new log cuts the one before it, as the recorder would be switched on again.
func _say(text: String, secs: float) -> void:
	if shot_name == "" and audio != null:
		var v := Voice.line("VOSS", text)
		if not v.is_empty():
			audio.stop_voices(0.2)
			audio.say(v["stream"], null, 1.0)
			secs = maxf(secs, float(v["len"]) + 1.2)
	hud.show_log("%s\n%s" % [_stamp(), text], secs)
	if bot_on:
		print("[bot] log %s: %s" % [_stamp().replace("   ", " "), text.substr(0, 48)])


func _begin_intro() -> void:
	_intro_t = 0.0
	player.frozen = true
	weapon.enabled = false
	hud.show_intro(planet["intro"])


func _end_intro() -> void:
	_intro_t = -1.0
	player.frozen = false
	weapon.enabled = true
	hud.hide_intro()
	_say(planet["log_start"], 9.0)


func _input(event: InputEvent) -> void:
	if _intro_t > 1.5 and state == "playing":
		if (event is InputEventKey and event.pressed and not event.echo) or (event is InputEventMouseButton and event.pressed):
			_end_intro()


func _can_see(e: Node3D, up := 1.2) -> bool:
	var q := PhysicsRayQueryParameters3D.create(player.cam.global_position, e.global_position + Vector3(0, up, 0), 1, [player.get_rid()])
	var r := get_world_3d().direct_space_state.intersect_ray(q)
	return r.is_empty() or r["collider"] == e


## Story beats that depend on where you are and what you can see. Checked a few times a second.
func _story_tick(delta: float) -> void:
	_story_t += delta
	if _story_t < 0.25:
		return
	_story_t = 0.0
	var pp := player.global_position
	# the first of the Left you can see and that is up and walking
	if not _beats.has("contact"):
		for e in enemies:
			if not is_instance_valid(e) or e == named_left:
				continue
			var st: String = e.state
			if st == "dead" or st == "lying":
				continue
			if e.global_position.distance_to(pp) < 30.0 and _can_see(e):
				_beats["contact"] = true
				_say(planet["log_contact"], 8.0)
				break
	# the name tape: you have to be looking at its front, near enough for the visor zoom
	if not _beats.has("patch") and is_instance_valid(named_left) and named_left.state != "dead":
		var chest: Vector3 = named_left.global_position + Vector3(0, 1.35, 0)
		var to := chest - player.cam.global_position
		var d := to.length()
		if d < 16.0:
			var looking := (-player.cam.global_transform.basis.z).dot(to / d) > 0.9
			var fwd: Vector3 = -named_left.global_transform.basis.z
			var facing := fwd.dot(-to / d) > 0.2          # it is turned toward you, so the tape is on the side you see
			if looking and facing and _can_see(named_left, 1.35):
				_beats["patch"] = true
				_say(planet["log_patch"], 9.0)
	if not _beats.has("approach") and pp.distance_to(beacon_pos) < 70.0:
		_beats["approach"] = true
		_say(planet["log_approach"], 7.0)


func _on_named_died() -> void:
	if _beats.has("named_dead"):
		return
	_beats["named_dead"] = true
	get_tree().create_timer(2.2).timeout.connect(func() -> void:
		if state == "playing":
			_say(planet["log_named_dead"], 8.0))


func _die(torn := false) -> void:
	state = "dead"
	player.frozen = true
	weapon.enabled = false
	hud.set_prompt("")
	if torn:
		hud.show_end(planet["death_suit_title"], planet["death_suit_body"], HudScript.RED)
	else:
		hud.show_end("SUIT AIR DEPLETED", "Press R to try again", HudScript.RED)
	if bot_on:
		print("[bot] t=%.1fs DIED (%s) at %s, kills %d, shots %d, hits %d" % [_elapsed, "suit torn" if torn else "no air", str(player.global_position), kills, shots, hits])
		get_tree().quit(1)


func _win() -> void:
	state = "won"
	player.frozen = true
	weapon.enabled = false
	hud.set_prompt("")
	_say(planet["log_beacon"], 8.0)
	get_tree().create_timer(6.5).timeout.connect(func() -> void:
		hud.show_end(planet["end_title"], planet["end_body"] + "\n\nPress R to walk it again", HudScript.COLD))
	if bot_on:
		print("[bot] t=%.1fs REACHED THE BEACON (air %.0f%%, suit %.0f%%, cache used: %s, kills %d, shots %d, hits %d (%d to the head), ammo %d+%d)" % [_elapsed, o2 * 100.0, suit * 100.0, str(cache_used), kills, shots, hits, head_hits, weapon.mag, weapon.reserve])
		get_tree().quit(0)


# --- test bot and screenshot spots ----------------------------------------------------------------------

func _bot_step(delta: float) -> void:
	if state != "playing":
		player.bot_move = Vector2.ZERO
		return
	_bot_t += delta
	if enemies_on and _bot_fight(delta):
		_bot_interact = false
		player.bot_move = Vector2.ZERO
		return
	if cache_used and o2 > 0.99:
		_bot_refilled = true   # latch: once topped up, head for the beacon
	var refilled := _bot_refilled
	var tgt := beacon_pos if refilled else cache_pos
	var to := tgt - player.global_position
	to.y = 0.0
	var near_cache := (not refilled) and to.length() < 2.6
	_bot_interact = near_cache
	player.bot_move = Vector2.ZERO if near_cache else Vector2(0.0, 1.0)
	player.bot_jump = false
	var want_yaw := atan2(-to.x, -to.z) + _bot_turn
	player.rotation.y = lerp_angle(player.rotation.y, want_yaw, minf(1.0, 5.0 * delta))
	# if the bot stops making progress, jump and steer around for a moment
	_bot_stuck_t += delta
	if _bot_stuck_t >= 1.0:
		if not near_cache and player.global_position.distance_to(_bot_last_pos) < 1.2:
			_bot_turn = 1.0 if _bot_turn <= 0.0 else -1.0
			player.bot_jump = true
			print("[bot] t=%.1fs stuck near %s, steering around" % [_elapsed, str(player.global_position.snapped(Vector3.ONE))])
		else:
			_bot_turn = 0.0
		_bot_last_pos = player.global_position
		_bot_stuck_t = 0.0
	if int(_elapsed) % 10 == 0 and absf(_elapsed - roundf(_elapsed)) < delta:
		print("[bot] t=%.0fs at %s air %.0f%%" % [_elapsed, str(player.global_position.snapped(Vector3.ONE)), o2 * 100.0])
	if _elapsed > 400.0:
		print("[bot] gave up after 400 s")
		get_tree().quit(2)


func _build_audio() -> void:
	audio = AudioScript.new()
	audio.name = "Audio"
	add_child(audio)
	audio.player = player
	player.stepped.connect(audio.footstep)
	player.landed.connect(audio.landing)


func _spawn_weapon() -> void:
	weapon = WeaponScript.new()
	weapon.name = "Weapon"
	weapon.player = player
	weapon.audio = audio
	weapon.hud = hud
	weapon.gravity = planet["gravity"]
	player.cam.add_child(weapon)
	weapon.fired.connect(_on_shot)
	weapon.hit_enemy.connect(func(_e, head, killed) -> void:
		hits += 1
		if head:
			head_hits += 1
		if killed:
			kills += 1)
	hud.set_ammo(weapon.mag, weapon.reserve, false)


func _spawn_enemies() -> void:
	if not ResourceLoader.exists(EnemyScript.MODEL):
		push_warning("No enemy model found (run game/fetch_models.sh): playing without the Left.")
		return
	for d in planet["enemies"]:
		var p: Vector2 = d["pos"]
		var e := _spawn_enemy(p.x, p.y, d["state"], d.get("patch", ""))
		e.trigger = d.get("trigger", "")
		if d.get("named", false):
			named_left = e
			e.died.connect(_on_named_died)


func _on_shot(origin: Vector3) -> void:
	shots += 1
	for e in enemies:
		if is_instance_valid(e):
			e.hear_shot_at(origin)


func _on_bitten(dmg: float) -> void:
	if state != "playing":
		return
	suit = maxf(0.0, suit - dmg / 100.0)
	hud.flash_damage(clampf(dmg / 25.0, 0.2, 1.0))
	player.kick(0.05, randf_range(-0.05, 0.05))
	audio.hurt(1.0 - suit)
	if not _suit_log_shown:
		_suit_log_shown = true
		_say("Suit breach. Air is leaking. Halcyon's cache has patches, if I can reach it.", 6.0)
	if bot_on:
		print("[bot] t=%.1fs bitten, suit %.0f%%" % [_elapsed, suit * 100.0])
	if suit <= 0.0:
		_die(true)


## 0..1: how close the Left are and how awake they are. Drives the heartbeat and the drone.
func _fear() -> float:
	var f := 0.0
	for e in enemies:
		if not is_instance_valid(e):
			continue
		var st: String = e.state
		if st == "dead" or st == "lying":
			continue
		var d: float = player.global_position.distance_to(e.global_position)
		if st == "chase" or st == "attack":
			f = maxf(f, clampf(1.0 - d / 32.0, 0.0, 1.0))
		else:
			f = maxf(f, clampf(1.0 - d / 16.0, 0.0, 1.0) * 0.4)
	return f


## The test bot shoots the nearest awake Left within 22 m, aiming at the head. Returns true while it is busy.
func _bot_fight(delta: float) -> bool:
	var best: Node3D = null
	var bd := 22.0
	for e in enemies:
		if not is_instance_valid(e):
			continue
		var st: String = e.state
		if st == "dead" or st == "lying" or st == "rising":
			continue
		var d: float = player.global_position.distance_to(e.global_position)
		# only fight what is coming for it (or close), and only what it can actually see
		if st == "idle" and d > 10.0:
			continue
		if d < bd and _bot_can_see(e):
			bd = d
			best = e
	if best == null or (weapon.mag == 0 and weapon.reserve == 0 and not weapon.reloading):
		return false
	var aim := best.global_position + Vector3(0, 1.62, 0)
	var to: Vector3 = aim - player.cam.global_position
	var want_yaw := atan2(-to.x, -to.z)
	var want_pitch := atan2(to.y, Vector2(to.x, to.z).length())
	player.rotation.y = lerp_angle(player.rotation.y, want_yaw, minf(1.0, 14.0 * delta))
	player.look_pitch(lerpf(player.aim_pitch(), want_pitch, minf(1.0, 14.0 * delta)))
	var yaw_err := absf(angle_difference(player.rotation.y, want_yaw))
	if weapon.mag == 0:
		weapon.try_reload()
	elif yaw_err < 0.03 and absf(player.aim_pitch() - want_pitch) < 0.04:
		weapon.bot_fire = true
	return true


func _bot_can_see(e: Node3D) -> bool:
	var q := PhysicsRayQueryParameters3D.create(player.cam.global_position, e.global_position + Vector3(0, 1.2, 0), 1, [player.get_rid()])
	var r := get_world_3d().direct_space_state.intersect_ray(q)
	return r.is_empty() or r["collider"] == e


func _spawn_enemy(x: float, z: float, start_state := "idle", patch := "") -> Node3D:
	var e: CharacterBody3D = EnemyScript.new()
	e.set_meta("start_state", start_state)
	e.patch = patch
	e.position = Vector3(x, _height(x, z) + 0.15, z)
	e.rotation.y = randf() * TAU
	e.player = player
	e.audio = audio
	e.bit_player.connect(_on_bitten)
	add_child(e)
	enemies.append(e)
	return e


func _face(from: Vector3, to: Vector3) -> float:
	var d := to - from
	return atan2(-d.x, -d.z)


func _setup_shot(shot: String) -> void:
	var pos := Vector3.ZERO
	var yaw := 0.0
	var pitch := 0.0
	var text := ""
	match shot:
		"cache", "lowair":
			pos = cache_pos + Vector3(7.0, 0.0, 10.0)
			yaw = _face(pos, cache_pos + Vector3(0, 1.5, 0))
			text = planet["log_start"] if shot == "lowair" else planet["log_cache"]
			_mission_t = 63.0
			if shot == "lowair":
				o2 = 0.17
		"beacon":
			pos = beacon_pos + Vector3(-22.0, 0.0, 30.0)
			yaw = _face(pos, beacon_pos + Vector3(0, 9.0, 0))
			pitch = 0.18
			o2 = 0.52
			text = planet["log_beacon"]
			_mission_t = 171.0
		"intro":
			pos = Vector3(0, 0, 0)
			hud.show_intro_instant(planet["intro"])
		"patch", "patch_close":
			# the named Left, turned to face you, seen from the distance the visor zoom reads its tape
			if named_left:
				named_left.set_physics_process(false)
				named_left.rotation.y = PI
				var np := named_left.global_position
				pos = Vector3(np.x + 0.1, 0, np.z + (2.0 if shot == "patch_close" else 7.0))
				yaw = _face(pos, np + Vector3(0, 1.35, 0))
				pitch = -0.02
			text = planet["log_patch"]
			_mission_t = 151.0
		"end":
			pos = beacon_pos + Vector3(-22.0, 0.0, 30.0)
			yaw = _face(pos, beacon_pos + Vector3(0, 9.0, 0))
			pitch = 0.18
			state = "won"
			player.frozen = true
		"dead":
			pos = Vector3(0, 0, 0)
			o2 = 0.0
		"pistol", "pistol_close", "fire", "hurt":
			pos = Vector3(0.6, 0, -10.6)
			yaw = PI
			pitch = 0.02
			if shot == "pistol_close":
				player.cam.fov = 34.0
			if shot != "pistol" and shot != "pistol_close":
				var z := _spawn_enemy(0.6, -1.4, "idle")
				z.set_physics_process(false)
				z.rotation.y = 0.2
				z.anim.play("run")
				z.anim.seek(0.3, true)
				z.anim.pause()
			if shot == "fire":
				weapon.flash.visible = true
				weapon.flash.rotation.z = 0.7
				weapon._recoil = 1.6
				weapon.mag = 7
				hud.set_ammo(7, 12, false)
			if shot == "hurt":
				suit = 0.42
				o2 = 0.31
				hud.flash_damage(1.0)
				hud.damage_flash.color.a = 0.45
				hud.set_ammo(0, 12, false)
		"lying":
			pos = Vector3(0.6, 0, -10.6)
			yaw = PI
			pitch = -0.25
			var l := _spawn_enemy(0.6, -6.0, "lying")
			l.set_physics_process(false)
			l.rotation.y = 0.2
		"zombie", "zombie_run", "zombie_bite", "zombie_die", "zombie_rise":
			pos = Vector3(0.6, 0, -10.6)
			yaw = PI                                    # look back toward +z so the sun lights his front
			pitch = 0.04
			var clip := {"zombie": "walk", "zombie_run": "run", "zombie_bite": "bite", "zombie_die": "die_a", "zombie_rise": "rise"}[shot] as String
			var e := _spawn_enemy(0.6, -7.6, "idle")
			e.set_physics_process(false)
			e.rotation.y = 0.2           # facing the player
			e.anim.play(clip)
			e.anim.seek({"walk": 0.5, "run": 0.3, "bite": 0.5, "die_a": 1.2, "rise": 1.0}[clip], true)
			e.anim.pause()
			text = ""
		_:
			text = planet["log_start"]
	player.global_position = Vector3(pos.x, _height(pos.x, pos.z) + 0.4, pos.z)
	player.rotation.y = yaw
	player.look_pitch(pitch)
	if text != "":
		_say(text, 60.0)
		hud.log_label.modulate.a = 1.0
	if shot == "end":
		hud.show_end(planet["end_title"], planet["end_body"] + "\n\nPress R to walk it again", HudScript.COLD)
		hud.end_dim.color.a = 0.62
		hud.end_title.modulate.a = 1.0
		hud.end_body.modulate.a = 1.0
	if shot == "dead":
		state = "dead"
		player.frozen = true
		hud.show_end("SUIT AIR DEPLETED", "Press R to try again", HudScript.RED)
		hud.end_dim.color.a = 0.62
		hud.end_title.modulate.a = 1.0
		hud.end_body.modulate.a = 1.0
	hud.set_oxygen(o2, o2 * _air_seconds())
