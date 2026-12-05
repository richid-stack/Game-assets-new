extends Node3D
## The pistol: first-person view model, hitscan shot, recoil, reload, ammunition.
##
## The public build draws a plain pistol made of boxes. The private build adds a real, detailed model at
## res://private/weapons/pistol.glb, which is used instead when it exists.

const HumanView := preload("res://humanview.gd")

const PISTOL_SCENE := "res://private/weapons/pistol.glb"
const MODEL_SCALE := 1.0           # the model file already carries its own 0.01 scale: it is in metres once loaded
const MODEL_YAW := 90.0            # degrees: turns the model's length axis onto -Z
const MODEL_PIVOT := Vector3(0.020, -0.022, 0.0)   # model point (metres) that sits in the hand

const MAG_SIZE := 12
const RELOAD_TIME := 1.9
const FIRE_GAP := 0.16
const DAMAGE := 30.0
const RANGE := 160.0
const HEAD_HEIGHT := 1.48          # a hit above this many metres over an enemy's feet is a headshot

signal fired(origin: Vector3)
signal hit_enemy(enemy: Node, headshot: bool, killed: bool)

var player: CharacterBody3D
var audio: Node
var hud: Node
var mag := MAG_SIZE
var reserve := 12
var reloading := false
var enabled := true            # main turns it off when the player is dead or done
var bot_fire := false          # the test bot pulls the trigger through this

var view: Node3D               # everything you see of the pistol and arm
var model: Node3D
var human: Node3D              # a real human's arms on the pistol (private build); null in the public build
var muzzle: Marker3D
var flash: Node3D
var flash_light: OmniLight3D
var _cd := 0.0
var _recoil := 0.0
var _reload_t := 0.0
var _sway := Vector2.ZERO
var _lower := 0.0              # 0 ready, 1 lowered (sprinting)
var _t := 0.0
var _was_captured := false
var _rng := RandomNumberGenerator.new()
var _flash_t := 0.0
var gravity := 8.0


func _ready() -> void:
	_rng.randomize()
	view = Node3D.new()
	view.name = "View"
	add_child(view)
	_build_model()
	_build_hands()
	_build_flash()
	_push_hud()


# --- view model --------------------------------------------------------------------------------------------

func _build_model() -> void:
	model = Node3D.new()
	view.add_child(model)
	if ResourceLoader.exists(PISTOL_SCENE):
		var inst := (load(PISTOL_SCENE) as PackedScene).instantiate() as Node3D
		var holder := Node3D.new()
		holder.scale = Vector3.ONE * MODEL_SCALE
		holder.rotation_degrees.y = MODEL_YAW
		holder.position = -(Basis(Vector3.UP, deg_to_rad(MODEL_YAW)) * (MODEL_PIVOT * MODEL_SCALE))
		inst.position = Vector3.ZERO
		holder.add_child(inst)
		model.add_child(holder)
		muzzle = Marker3D.new()
		muzzle.position = holder.position + Basis(Vector3.UP, deg_to_rad(MODEL_YAW)) * (Vector3(0.136, 0.076, 0.0) * MODEL_SCALE)
		model.add_child(muzzle)
		return
	# stand-in pistol: blued steel slide, polymer frame
	var steel := StandardMaterial3D.new()
	steel.albedo_color = Color(0.09, 0.095, 0.10)
	steel.metallic = 0.85
	steel.roughness = 0.38
	var poly := StandardMaterial3D.new()
	poly.albedo_color = Color(0.05, 0.05, 0.055)
	poly.roughness = 0.75
	_part(model, Vector3(0.030, 0.034, 0.175), Vector3(0, 0.030, -0.04), steel)        # slide
	_part(model, Vector3(0.026, 0.020, 0.150), Vector3(0, 0.004, -0.035), poly)        # frame
	var grip := _part(model, Vector3(0.030, 0.100, 0.048), Vector3(0, -0.045, 0.030), poly)
	grip.rotation_degrees.x = -14.0
	_part(model, Vector3(0.006, 0.026, 0.040), Vector3(0, -0.010, -0.015), poly)       # trigger guard
	_part(model, Vector3(0.012, 0.010, 0.010), Vector3(0, 0.052, 0.040), steel)        # rear sight
	_part(model, Vector3(0.006, 0.008, 0.008), Vector3(0, 0.052, -0.120), steel)       # front sight
	muzzle = Marker3D.new()
	muzzle.position = Vector3(0, 0.030, -0.130)
	model.add_child(muzzle)


func _part(parent: Node3D, size: Vector3, pos: Vector3, mat: Material) -> MeshInstance3D:
	var m := MeshInstance3D.new()
	var b := BoxMesh.new()
	b.size = size
	m.mesh = b
	m.material_override = mat
	m.position = pos
	parent.add_child(m)
	return m


## The private build has a real human model and animation: use them. Otherwise draw the stand-in hand.
func _build_hands() -> void:
	if ResourceLoader.exists(PISTOL_SCENE) and HumanView.available():
		var h := HumanView.new()
		add_child(h)          # not under the view node: the body stays with the eyes while the pistol moves
		if h.build():
			human = h
			return
		h.queue_free()
	_build_arm()


## A gloved hand wrapped round the grip and a suit sleeve, so the pistol is not floating.
func _build_arm() -> void:
	var cloth := StandardMaterial3D.new()
	cloth.albedo_color = Color(0.56, 0.55, 0.51)
	cloth.roughness = 0.95
	var glove := StandardMaterial3D.new()
	glove.albedo_color = Color(0.13, 0.12, 0.11)
	glove.roughness = 0.8
	var arm := Node3D.new()
	view.add_child(arm)
	# palm behind the grip
	var palm := MeshInstance3D.new()
	var pm := CapsuleMesh.new()
	pm.radius = 0.022
	pm.height = 0.085
	palm.mesh = pm
	palm.material_override = glove
	palm.position = Vector3(0.010, -0.006, 0.076)
	palm.rotation_degrees = Vector3(-12.0, 0.0, 0.0)
	arm.add_child(palm)
	# three fingers across the front of the grip (below the trigger guard), wrapping to the left side
	for k in range(3):
		var f := MeshInstance3D.new()
		var fm := CapsuleMesh.new()
		fm.radius = 0.0088
		fm.height = 0.044
		f.mesh = fm
		f.material_override = glove
		f.rotation_degrees = Vector3(0.0, 0.0, 90.0)
		f.position = Vector3(-0.004, 0.006 - 0.0175 * k, -0.012 + 0.002 * k)
		arm.add_child(f)
	# thumb along the left of the frame
	var th := MeshInstance3D.new()
	var tm := CapsuleMesh.new()
	tm.radius = 0.0095
	tm.height = 0.068
	th.mesh = tm
	th.material_override = glove
	th.rotation_degrees = Vector3(90.0, 0.0, 0.0)
	th.position = Vector3(-0.024, 0.030, 0.026)
	arm.add_child(th)
	# sleeve running back and down towards the shoulder
	var dir := Vector3(0.38, -0.42, 0.82).normalized()
	var sleeve := MeshInstance3D.new()
	var sm := CapsuleMesh.new()
	sm.radius = 0.040
	sm.height = 0.60
	sleeve.mesh = sm
	sleeve.material_override = cloth
	sleeve.basis = Basis(Quaternion(Vector3.UP, dir))
	sleeve.position = Vector3(0.012, -0.010, 0.118) + dir * 0.31
	arm.add_child(sleeve)
	var cuff := MeshInstance3D.new()
	var cm := CylinderMesh.new()
	cm.top_radius = 0.0415
	cm.bottom_radius = 0.0415
	cm.height = 0.05
	cuff.mesh = cm
	cuff.material_override = glove
	cuff.basis = Basis(Quaternion(Vector3.UP, dir))
	cuff.position = Vector3(0.012, -0.010, 0.118) + dir * 0.03
	arm.add_child(cuff)


func _build_flash() -> void:
	flash = Node3D.new()
	muzzle.add_child(flash)
	var tex := GradientTexture2D.new()
	tex.fill = GradientTexture2D.FILL_RADIAL
	tex.fill_from = Vector2(0.5, 0.5)
	tex.fill_to = Vector2(1.0, 0.5)
	var g := Gradient.new()
	# additive blending: black adds nothing, so the flash fades out to black at its edge
	g.colors = PackedColorArray([Color(1.0, 0.93, 0.7), Color(0.65, 0.32, 0.08), Color(0.0, 0.0, 0.0)])
	g.offsets = PackedFloat32Array([0.0, 0.3, 1.0])
	tex.gradient = g
	tex.width = 128
	tex.height = 128
	var mat := StandardMaterial3D.new()
	mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	mat.albedo_texture = tex
	mat.billboard_mode = BaseMaterial3D.BILLBOARD_ENABLED
	mat.no_depth_test = true
	var q := QuadMesh.new()
	q.size = Vector2(0.20, 0.20)
	var mi := MeshInstance3D.new()
	mi.mesh = q
	mi.material_override = mat
	flash.add_child(mi)
	flash_light = OmniLight3D.new()
	flash_light.light_color = Color(1.0, 0.72, 0.4)
	flash_light.light_energy = 6.0
	flash_light.omni_range = 9.0
	flash.add_child(flash_light)
	flash.visible = false


# --- ammunition -----------------------------------------------------------------------------------------------

func add_ammo(n: int) -> void:
	reserve += n
	_push_hud()


func _push_hud() -> void:
	if hud and hud.has_method("set_ammo"):
		hud.set_ammo(mag, reserve, reloading)


func try_reload() -> void:
	if reloading or mag >= MAG_SIZE or reserve <= 0 or not enabled:
		return
	reloading = true
	_reload_t = 0.0
	if audio:
		audio.play("reload", -4.0)
	_push_hud()


func _finish_reload() -> void:
	reloading = false
	var need := MAG_SIZE - mag
	var take := mini(need, reserve)
	mag += take
	reserve -= take
	_push_hud()


# --- shooting ---------------------------------------------------------------------------------------------------

func try_fire() -> bool:
	if not enabled or reloading or _cd > 0.0 or player == null:
		return false
	if player.get("sprinting"):
		return false
	_cd = FIRE_GAP
	if mag <= 0:
		if audio:
			audio.play("dry_click", -6.0)
		if reserve > 0:
			try_reload()
		return false
	mag -= 1
	_push_hud()
	_shoot()
	return true


func _shoot() -> void:
	var cam: Camera3D = player.cam
	var from := cam.global_position
	var basis_ := cam.global_transform.basis
	var speed := Vector2(player.velocity.x, player.velocity.z).length()
	var spread := 0.0025 + 0.016 * clampf(speed / 7.0, 0.0, 1.0) + 0.004 * _recoil
	var ang := _rng.randf() * TAU
	var off := tan(_rng.randf() * spread)
	var dir := (-basis_.z + basis_.x * cos(ang) * off + basis_.y * sin(ang) * off).normalized()
	var to := from + dir * RANGE
	var q := PhysicsRayQueryParameters3D.create(from, to, 1, [player.get_rid()])
	var res := get_world_3d().direct_space_state.intersect_ray(q)

	if audio:
		audio.play("gunshot", 0.0, 1.0, 0.04)
	_recoil = minf(_recoil + 1.0, 2.2)
	player.kick(0.028 + _rng.randf() * 0.012, _rng.randf_range(-0.006, 0.006))
	_flash_t = 0.05
	flash.visible = true
	flash.rotation.z = _rng.randf() * TAU
	fired.emit(from)

	if res.is_empty():
		return
	var pos: Vector3 = res["position"]
	var nrm: Vector3 = res["normal"]
	var col: Object = res["collider"]
	if col and col.has_method("take_hit"):
		var head: bool = (pos.y - (col as Node3D).global_position.y) > HEAD_HEIGHT
		var was_alive: bool = col.get("state") != "dead"
		col.take_hit(DAMAGE, head)
		var killed: bool = was_alive and col.get("state") == "dead"
		_impact(pos, nrm, "flesh")
		hit_enemy.emit(col, head, killed)
		if hud and hud.has_method("hit_marker"):
			hud.hit_marker(head, killed)
		if audio:
			audio.play_at("flesh_hit", pos, 2.0, 1.0, 0.1, 5.0, 90.0)
	else:
		_impact(pos, nrm, "rock")
		if audio:
			audio.play_at("rock_hit", pos, 2.0, 1.0, 0.1, 5.0, 90.0)


## Dust, grit and sparks where a bullet lands.
func _impact(pos: Vector3, nrm: Vector3, kind: String) -> void:
	var root := get_tree().current_scene
	var dust := CPUParticles3D.new()
	dust.one_shot = true
	dust.amount = 18 if kind == "rock" else 12
	dust.lifetime = 0.9
	dust.explosiveness = 1.0
	dust.direction = nrm
	dust.spread = 50.0
	dust.initial_velocity_min = 0.8
	dust.initial_velocity_max = 3.2
	dust.gravity = Vector3(0, -gravity, 0)
	dust.damping_min = 1.5
	dust.damping_max = 3.0
	dust.scale_amount_min = 0.5
	dust.scale_amount_max = 1.4
	var sm := SphereMesh.new()
	sm.radius = 0.035
	sm.height = 0.07
	sm.radial_segments = 6
	sm.rings = 3
	var mat := StandardMaterial3D.new()
	mat.albedo_color = Color(0.42, 0.34, 0.27, 0.8) if kind == "rock" else Color(0.22, 0.05, 0.04, 0.9)
	mat.roughness = 1.0
	mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	sm.material = mat
	dust.mesh = sm
	root.add_child(dust)
	dust.global_position = pos + nrm * 0.03
	dust.emitting = true
	get_tree().create_timer(1.3).timeout.connect(dust.queue_free)
	if kind == "rock":
		var sp := CPUParticles3D.new()
		sp.one_shot = true
		sp.amount = 7
		sp.lifetime = 0.35
		sp.explosiveness = 1.0
		sp.direction = nrm
		sp.spread = 65.0
		sp.initial_velocity_min = 3.0
		sp.initial_velocity_max = 7.0
		sp.gravity = Vector3(0, -gravity, 0)
		var s2 := SphereMesh.new()
		s2.radius = 0.008
		s2.height = 0.016
		s2.radial_segments = 4
		s2.rings = 2
		var m2 := StandardMaterial3D.new()
		m2.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		m2.albedo_color = Color(1.0, 0.8, 0.4)
		s2.material = m2
		sp.mesh = s2
		root.add_child(sp)
		sp.global_position = pos + nrm * 0.03
		sp.emitting = true
		get_tree().create_timer(0.8).timeout.connect(sp.queue_free)


# --- every frame ------------------------------------------------------------------------------------------------

func _process(delta: float) -> void:
	if player == null:
		return
	_t += delta
	_cd = maxf(0.0, _cd - delta)
	_recoil = maxf(0.0, _recoil - delta * 6.0)
	if _flash_t > 0.0:
		_flash_t -= delta
		if _flash_t <= 0.0:
			flash.visible = false

	var captured := Input.mouse_mode == Input.MOUSE_MODE_CAPTURED
	if enabled and not player.get("frozen"):
		if captured and _was_captured and Input.is_action_just_pressed("fire"):
			try_fire()
		if Input.is_action_just_pressed("reload"):
			try_reload()
		if bot_fire:
			bot_fire = false
			try_fire()
	_was_captured = captured

	if reloading:
		_reload_t += delta
		if _reload_t >= RELOAD_TIME:
			_finish_reload()

	# sway: the pistol lags behind the way you turn
	var look: Vector2 = player.get("look_delta")
	player.set("look_delta", Vector2.ZERO)
	var target := Vector2(-look.x, look.y) * 0.00035
	target = target.clamp(Vector2(-0.035, -0.035), Vector2(0.035, 0.035))
	_sway = _sway.lerp(target, 1.0 - exp(-delta * 10.0))

	var spd := Vector2(player.velocity.x, player.velocity.z).length()
	var moving := spd > 0.5 and player.is_on_floor()
	var bob_t := _t * (9.0 if player.get("sprinting") else 6.5)
	var bob := Vector3(sin(bob_t * 0.5) * 0.006, -absf(sin(bob_t * 0.5)) * 0.007, 0.0) if moving else Vector3(0.0, sin(_t * 1.4) * 0.0016, 0.0)
	_lower = lerpf(_lower, 1.0 if player.get("sprinting") else 0.0, 1.0 - exp(-delta * 9.0))

	var pos := Vector3(0.175, -0.205, -0.52) + bob + Vector3(_sway.x, _sway.y, 0.0)
	var rot := Vector3(0.0, 0.05, 0.0)      # the muzzle points a little toward the centre of the screen
	pos.z += _recoil * 0.025
	rot.x += _recoil * 0.07
	pos.y += _recoil * 0.004
	# sprinting: pistol drops to the hip, muzzle down and in
	pos += Vector3(-0.03, -0.07, 0.04) * _lower
	rot += Vector3(-0.55, -0.35, 0.15) * _lower
	if reloading:
		var u := _reload_t / RELOAD_TIME
		var amt := smoothstep(0.0, 0.18, u) * (1.0 - smoothstep(0.82, 1.0, u))
		pos += Vector3(-0.02, -0.07, 0.03) * amt
		rot += Vector3(0.45, 0.25, -0.65) * amt
		# two small knocks as the magazine seats and the slide goes forward
		var knock := exp(-absf(u - 0.59) * 40.0) * 0.012 + exp(-absf(u - 0.84) * 40.0) * 0.015
		pos.y -= knock
	view.position = pos
	view.rotation = rot
	if human:
		human.sync(model)
