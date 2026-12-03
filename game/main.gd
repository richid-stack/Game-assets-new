extends Node3D
## Alien dusk on a rust-colored plain, giant gas planet in the sky.
## Ground, boulders and cliffs use CC0 Poly Haven PBR textures (colour, normal, roughness, AO).
## Run game/fetch_textures.sh first; the textures are not stored in git.

const TEX := "res://textures/"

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


func _ready() -> void:
	noise.noise_type = FastNoiseLite.TYPE_SIMPLEX_SMOOTH
	noise.frequency = 0.012
	noise.fractal_octaves = 5
	noise.seed = 7
	_build_environment()
	_build_terrain()
	_build_rocks()
	_build_light()
	_build_camera()


func _height(x: float, z: float) -> float:
	var dist := Vector2(x, z).length()
	var amp := lerpf(0.9, 34.0, smoothstep(14.0, 170.0, dist))
	var h := noise.get_noise_2d(x, z) * amp
	h += noise.get_noise_2d(x * 4.0, z * 4.0) * 0.30
	h += noise.get_noise_2d(x * 17.0, z * 17.0) * 0.06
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


## Builds a PBR material from a Poly Haven set in res://textures/<set>/.
## Triplanar in world space, so the texture keeps the same size on any rock or slope.
func _pbr(set_name: String, per_metre: float, tint: Color, rough_mul: float = 1.0, normal_strength: float = 1.0) -> StandardMaterial3D:
	var base := TEX + set_name + "/" + set_name
	var m := StandardMaterial3D.new()
	m.albedo_texture = load(base + "_Diffuse_2k.jpg")
	m.albedo_color = tint
	m.normal_enabled = true
	m.normal_texture = load(base + "_nor_gl_2k.jpg")
	m.normal_scale = normal_strength
	m.roughness_texture = load(base + "_Rough_2k.jpg")
	m.roughness_texture_channel = BaseMaterial3D.TEXTURE_CHANNEL_RED
	m.roughness = rough_mul
	m.ao_enabled = true
	m.ao_texture = load(base + "_AO_2k.jpg")
	m.ao_texture_channel = BaseMaterial3D.TEXTURE_CHANNEL_RED
	m.ao_light_affect = 0.7
	m.uv1_triplanar = true
	m.uv1_world_triplanar = true
	m.uv1_triplanar_sharpness = 5.0
	m.uv1_scale = Vector3(per_metre, per_metre, per_metre)
	m.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
	return m


func _build_terrain() -> void:
	var n := 260
	var size := 480.0
	var step := size / n
	var half := size * 0.5
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for zi in range(n + 1):
		for xi in range(n + 1):
			var x := -half + xi * step
			var z := -half + zi * step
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


func _build_rocks() -> void:
	var rng := RandomNumberGenerator.new()
	rng.seed = 11
	for i in range(5):
		rock_meshes.append(_make_rock(30 + i * 7, 0.16 + 0.03 * i, 0.75 + 0.06 * i))
	var boulder_mat := _pbr("rock_boulder_dry", 0.55, Color(0.74, 0.52, 0.42), 1.0, 1.2)
	var cliff_mat := _pbr("rock_face_03", 0.22, Color(1.0, 0.76, 0.62), 1.0, 1.3)

	# boulders scattered ahead of the camera
	for i in range(55):
		var x := rng.randf_range(-45.0, 45.0)
		var z := rng.randf_range(-110.0, -5.0)
		if absf(x) < 1.2 and z > -7.0:
			continue
		var s := rng.randf_range(0.4, 2.4)
		var mi := MeshInstance3D.new()
		mi.mesh = rock_meshes[rng.randi() % rock_meshes.size()]
		mi.material_override = boulder_mat
		mi.scale = Vector3(s * rng.randf_range(0.9, 1.5), s * rng.randf_range(0.7, 1.1), s * rng.randf_range(0.9, 1.4))
		mi.rotation = Vector3(rng.randf_range(-0.2, 0.2), rng.randf_range(0.0, TAU), rng.randf_range(-0.2, 0.2))
		mi.position = Vector3(x, _height(x, z) + s * 0.05, z)
		add_child(mi)

	# tall cliff formations framing the view
	var cliffs := [
		Vector3(-26.0, 0.0, -48.0), Vector3(-44.0, 0.0, -80.0), Vector3(30.0, 0.0, -62.0),
		Vector3(52.0, 0.0, -100.0), Vector3(-70.0, 0.0, -120.0), Vector3(8.0, 0.0, -140.0),
		Vector3(-12.0, 0.0, -36.0),
	]
	for c in cliffs:
		var h := rng.randf_range(9.0, 22.0)
		var w := rng.randf_range(5.0, 11.0)
		var mi := MeshInstance3D.new()
		mi.mesh = rock_meshes[rng.randi() % rock_meshes.size()]
		mi.material_override = cliff_mat
		mi.scale = Vector3(w, h, w * rng.randf_range(0.7, 1.2))
		mi.rotation = Vector3(0.0, rng.randf_range(0.0, TAU), 0.0)
		mi.position = Vector3(c.x, _height(c.x, c.z) - h * 0.06, c.z)
		add_child(mi)

	# pebbles close to the camera so the ground has detail at eye level
	var pebble_mesh := _make_pebble()
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.mesh = pebble_mesh
	mm.instance_count = 420
	for i in range(mm.instance_count):
		var px := rng.randf_range(-22.0, 22.0)
		var pz := rng.randf_range(-40.0, 4.0)
		var ps := rng.randf_range(0.04, 0.22)
		var basis := Basis.from_euler(Vector3(rng.randf_range(-0.4, 0.4), rng.randf_range(0.0, TAU), rng.randf_range(-0.4, 0.4)))
		basis = basis.scaled(Vector3(ps * rng.randf_range(0.9, 1.5), ps * rng.randf_range(0.6, 1.0), ps * rng.randf_range(0.9, 1.4)))
		mm.set_instance_transform(i, Transform3D(basis, Vector3(px, _height(px, pz) + ps * 0.1, pz)))
	var mmi := MultiMeshInstance3D.new()
	mmi.multimesh = mm
	mmi.material_override = boulder_mat
	add_child(mmi)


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


func _build_camera() -> void:
	var cam := Camera3D.new()
	cam.fov = 60.0
	cam.near = 0.05
	cam.far = 3000.0
	cam.position = Vector3(0.0, _height(0.0, 0.0) + 1.8, 0.0)
	cam.rotation_degrees = Vector3(4.0, 0.0, 0.0)
	add_child(cam)
	cam.make_current()
