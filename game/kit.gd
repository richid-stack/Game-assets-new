extends RefCounted
## Small builders shared by the scenes: PBR materials from the Poly Haven sets, boxes, emissive materials.

const TEX := "res://textures/"


## A PBR material from a Poly Haven set in res://textures/<set>/. Triplanar in world space, so the texture keeps the
## same size on any surface.
static func pbr(set_name: String, per_metre: float, tint: Color, rough_mul := 1.0, normal_strength := 1.0, metal := false) -> StandardMaterial3D:
	var base := TEX + set_name + "/" + set_name
	var m := StandardMaterial3D.new()
	m.albedo_texture = load(base + "_Diffuse_2k.jpg")
	m.albedo_color = tint
	if metal and ResourceLoader.exists(base + "_Metal_2k.jpg"):
		m.metallic = 1.0
		m.metallic_texture = load(base + "_Metal_2k.jpg")
		m.metallic_texture_channel = BaseMaterial3D.TEXTURE_CHANNEL_RED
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


## A plain painted surface.
static func flat(col: Color, rough := 0.7, metallic := 0.0) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.albedo_color = col
	m.roughness = rough
	m.metallic = metallic
	return m


## The vehicle's painted skin (hull.gdshader): welded panels, weather streaks, soot, or sprayed foam.
static func hull(paint: Color, panel_h := 3.0, panel_w := 3.0, seams := 1.0, grime := 0.6, foam := 0.0, rough := 0.42) -> ShaderMaterial:
	var m := ShaderMaterial.new()
	m.shader = load("res://hull.gdshader")
	m.set_shader_parameter("paint", Vector3(paint.r, paint.g, paint.b))
	m.set_shader_parameter("panel_h", panel_h)
	m.set_shader_parameter("panel_w", panel_w)
	m.set_shader_parameter("seams", seams)
	m.set_shader_parameter("grime", grime)
	m.set_shader_parameter("foam", foam)
	m.set_shader_parameter("base_roughness", rough)
	return m


static func emissive(col: Color, energy: float) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.albedo_color = col
	m.emission_enabled = true
	m.emission = col
	m.emission_energy_multiplier = energy
	return m


static func box(parent: Node3D, size: Vector3, pos: Vector3, mat: Material) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	var bm := BoxMesh.new()
	bm.size = size
	mi.mesh = bm
	mi.material_override = mat
	mi.position = pos
	parent.add_child(mi)
	return mi


## A visible box that you also cannot walk through.
static func solid(parent: Node3D, size: Vector3, pos: Vector3, mat: Material) -> StaticBody3D:
	var body := StaticBody3D.new()
	body.position = pos
	parent.add_child(body)
	var cs := CollisionShape3D.new()
	var shape := BoxShape3D.new()
	shape.size = size
	cs.shape = shape
	body.add_child(cs)
	box(body, size, Vector3.ZERO, mat)
	return body


## A wall you cannot see.
static func wall(parent: Node3D, size: Vector3, pos: Vector3) -> StaticBody3D:
	var body := StaticBody3D.new()
	body.position = pos
	parent.add_child(body)
	var cs := CollisionShape3D.new()
	var shape := BoxShape3D.new()
	shape.size = size
	cs.shape = shape
	body.add_child(cs)
	return body
