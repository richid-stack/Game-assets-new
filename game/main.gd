extends Node3D
## Test scene: alien dusk on a rust-colored plain, giant gas planet in the sky.
## Purpose: check what Godot's Forward+ renderer (volumetric fog, SSAO, glow,
## filmic tonemapping, shadows) looks like in this workspace.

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
		col += LIGHT0_COLOR * LIGHT0_ENERGY * smoothstep(0.9993, 0.9998, d) * 6.0;
		col += LIGHT0_COLOR * pow(max(d, 0.0), 64.0) * 0.5;
	}
	COLOR = col;
}
"""

var noise := FastNoiseLite.new()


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
	var amp := lerpf(1.2, 34.0, smoothstep(12.0, 170.0, dist))
	var h := noise.get_noise_2d(x, z) * amp
	h += noise.get_noise_2d(x * 4.0, z * 4.0) * 0.25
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
	env.ambient_light_energy = 0.7
	env.reflected_light_source = Environment.REFLECTION_SOURCE_SKY
	env.tonemap_mode = Environment.TONE_MAPPER_ACES
	env.tonemap_exposure = 1.0
	env.glow_enabled = true
	env.glow_intensity = 0.9
	env.glow_bloom = 0.08
	env.glow_hdr_threshold = 1.0
	env.ssao_enabled = true
	env.ssao_radius = 1.6
	env.ssao_intensity = 2.0
	env.volumetric_fog_enabled = true
	env.volumetric_fog_density = 0.012
	env.volumetric_fog_albedo = Color(0.95, 0.62, 0.45)
	env.volumetric_fog_length = 160.0
	env.volumetric_fog_anisotropy = 0.6
	env.fog_enabled = true
	env.fog_light_color = Color(0.85, 0.50, 0.34)
	env.fog_density = 0.003
	env.fog_sky_affect = 0.25
	env.fog_aerial_perspective = 0.4

	var we := WorldEnvironment.new()
	we.environment = env
	add_child(we)


func _make_rock_material(tint: Color, scale: float) -> StandardMaterial3D:
	var tex_noise := FastNoiseLite.new()
	tex_noise.noise_type = FastNoiseLite.TYPE_SIMPLEX_SMOOTH
	tex_noise.frequency = 0.02
	tex_noise.fractal_octaves = 6
	var ramp := Gradient.new()
	ramp.colors = PackedColorArray([
		Color(0.16, 0.09, 0.065) * tint,
		Color(0.52, 0.27, 0.15) * tint,
		Color(0.78, 0.58, 0.40) * tint,
	])
	ramp.offsets = PackedFloat32Array([0.0, 0.55, 1.0])
	var albedo := NoiseTexture2D.new()
	albedo.noise = tex_noise
	albedo.width = 1024
	albedo.height = 1024
	albedo.seamless = true
	albedo.color_ramp = ramp
	var normal_tex := NoiseTexture2D.new()
	normal_tex.noise = tex_noise
	normal_tex.width = 1024
	normal_tex.height = 1024
	normal_tex.seamless = true
	normal_tex.as_normal_map = true
	normal_tex.bump_strength = 6.0

	var m := StandardMaterial3D.new()
	m.albedo_texture = albedo
	m.normal_enabled = true
	m.normal_texture = normal_tex
	m.normal_scale = 1.2
	m.roughness = 0.92
	m.uv1_triplanar = true
	m.uv1_scale = Vector3(scale, scale, scale)
	return m


func _build_terrain() -> void:
	var n := 220
	var size := 460.0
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
	mi.material_override = _make_rock_material(Color(1, 1, 1), 0.08)
	add_child(mi)


func _build_rocks() -> void:
	var rng := RandomNumberGenerator.new()
	rng.seed = 11
	var mat := _make_rock_material(Color(0.55, 0.5, 0.5), 0.35)
	for i in range(70):
		var x := rng.randf_range(-45.0, 45.0)
		var z := rng.randf_range(-110.0, -4.0)
		if absf(x) < 1.5 and z > -6.0:
			continue
		var s := rng.randf_range(0.35, 2.6)
		var mesh := SphereMesh.new()
		mesh.radial_segments = 28
		mesh.rings = 16
		var mi := MeshInstance3D.new()
		mi.mesh = mesh
		mi.material_override = mat
		mi.scale = Vector3(s * rng.randf_range(0.8, 1.6), s * rng.randf_range(0.5, 0.9), s * rng.randf_range(0.8, 1.4))
		mi.rotation = Vector3(rng.randf_range(-0.3, 0.3), rng.randf_range(0.0, TAU), rng.randf_range(-0.3, 0.3))
		mi.position = Vector3(x, _height(x, z) + s * 0.1, z)
		add_child(mi)


func _build_light() -> void:
	var sun := DirectionalLight3D.new()
	sun.light_color = Color(1.0, 0.74, 0.52)
	sun.light_energy = 2.6
	sun.light_angular_distance = 0.5
	sun.shadow_enabled = true
	sun.directional_shadow_max_distance = 220.0
	sun.light_volumetric_fog_energy = 1.6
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
