extends Node3D
# Lays out every GLB in res://props on a grid under the game's sunset look and saves screenshots (--shots=<dir>).
const PER_SHOT := 12
const COLS := 4

func _ready() -> void:
	var out := ""
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--shots="): out = a.substr(8)
	var files: Array = []
	var d := DirAccess.open("res://props")
	if d:
		for f in d.get_files():
			var n: String = f.trim_suffix(".import")
			if n.ends_with(".glb") and not files.has(n): files.append(n)
	files.sort()
	print("PROPS ", files.size())
	_environment()
	var cam := Camera3D.new(); cam.fov = 38; add_child(cam)
	var idx := 0; var shot := 0
	while idx < files.size():
		var holder := Node3D.new(); add_child(holder)
		var labels := []
		for i in range(PER_SHOT):
			if idx >= files.size(): break
			var res = load("res://props/" + files[idx])
			var node: Node3D = res.instantiate() if res is PackedScene else null
			if node == null: idx += 1; continue
			holder.add_child(node)
			var aabb := _aabb(node)
			var m: float = max(aabb.size.x, max(aabb.size.y, aabb.size.z))
			var s: float = 1.7 / max(m, 0.001)
			node.scale = Vector3.ONE * s
			var col := i % COLS; var row := i / COLS
			node.position = Vector3(col * 2.4, -aabb.position.y * s, -row * 2.4)
			labels.append("%s  %.2fm" % [files[idx].trim_suffix(".glb").right(28), m])
			idx += 1
		var rows := int(ceil(float(labels.size()) / COLS))
		cam.position = Vector3((COLS - 1) * 1.2, 5.2, 4.8 - (rows - 1) * 0.6)
		cam.look_at(Vector3((COLS - 1) * 1.2, 0.6, -(rows - 1) * 1.2), Vector3.UP)
		for _k in range(6): await get_tree().process_frame
		if out != "":
			var img := get_viewport().get_texture().get_image()
			img.save_png("%s/props_%02d.png" % [out, shot])
			FileAccess.open("%s/props_%02d.txt" % [out, shot], FileAccess.WRITE).store_string("\n".join(labels))
		shot += 1
		holder.queue_free()
		await get_tree().process_frame
	print("SHOTS ", shot)
	get_tree().quit()

func _aabb(n: Node) -> AABB:
	var box := AABB(); var first := true
	for c in n.find_children("*", "MeshInstance3D", true, false):
		var mi := c as MeshInstance3D
		var b: AABB = mi.global_transform * mi.get_aabb()
		if first: box = b; first = false
		else: box = box.merge(b)
	return box

func _environment() -> void:
	var sun := DirectionalLight3D.new(); sun.light_color = Color(1.0, 0.84, 0.68); sun.light_energy = 1.6
	sun.rotation_degrees = Vector3(-38, -35, 0); sun.shadow_enabled = true; add_child(sun)
	var env := Environment.new(); env.background_mode = Environment.BG_SKY
	var sky := Sky.new(); var pm := ProceduralSkyMaterial.new()
	pm.sky_top_color = Color(0.32, 0.45, 0.65); pm.sky_horizon_color = Color(0.85, 0.72, 0.6); pm.ground_horizon_color = Color(0.5, 0.45, 0.4)
	sky.sky_material = pm; env.sky = sky; env.ambient_light_source = Environment.AMBIENT_SOURCE_SKY; env.ambient_light_energy = 0.8
	env.tonemap_mode = Environment.TONE_MAPPER_FILMIC; env.ssao_enabled = true
	var we := WorldEnvironment.new(); we.environment = env; add_child(we)
	var ground := MeshInstance3D.new(); var pl := PlaneMesh.new(); pl.size = Vector2(60, 60); ground.mesh = pl
	var gm := StandardMaterial3D.new(); gm.albedo_color = Color(0.38, 0.34, 0.3); gm.roughness = 0.95; ground.material_override = gm
	ground.position = Vector3(0, 0, 0); add_child(ground)
