extends CharacterBody3D
## First-person walker: WASD, Shift to sprint, Space to jump, mouse to look.
## The test bot (main.gd --bot) can drive it through the bot_* fields instead of the keyboard.

const WALK_SPEED := 4.2
const SPRINT_SPEED := 7.0
const JUMP_SPEED := 4.0
const ACCEL := 14.0
const EYE_HEIGHT := 1.65

signal stepped(sprint: bool)
signal landed(speed: float)

var gravity := 8.0
var sensitivity := 0.0022
var frozen := false          # true when dead or finished
var can_sprint := true       # false when the suit is out of air
var sprinting := false
var moving := false
var cam: Camera3D

var bot_active := false
var bot_move := Vector2.ZERO # x = strafe, y = forward (+1)
var bot_sprint := false
var bot_jump := false

var look_delta := Vector2.ZERO   # mouse movement since the weapon last read it (used for sway)
var _pitch := 0.0
var _bob := 0.0
var _kick := 0.0                 # camera recoil that eases back
var _step_phase := 0
var _was_on_floor := true
var _prev_vy := 0.0


func _ready() -> void:
	_ensure_actions()
	var shape := CapsuleShape3D.new()
	shape.radius = 0.35
	shape.height = 1.8
	var cs := CollisionShape3D.new()
	cs.shape = shape
	cs.position.y = 0.9
	add_child(cs)
	cam = Camera3D.new()
	cam.fov = 72.0
	cam.near = 0.05
	cam.far = 3000.0
	cam.position = Vector3(0.0, EYE_HEIGHT, 0.0)
	add_child(cam)
	cam.make_current()
	floor_max_angle = deg_to_rad(50.0)
	floor_snap_length = 0.45


func _ensure_actions() -> void:
	var keys := {
		"move_forward": KEY_W, "move_back": KEY_S, "move_left": KEY_A, "move_right": KEY_D,
		"sprint": KEY_SHIFT, "jump": KEY_SPACE, "interact": KEY_E, "restart": KEY_R, "reload": KEY_R,
	}
	for a in keys:
		if not InputMap.has_action(a):
			InputMap.add_action(a)
			var ev := InputEventKey.new()
			ev.physical_keycode = keys[a]
			InputMap.action_add_event(a, ev)
	if not InputMap.has_action("fire"):
		InputMap.add_action("fire")
		var mb := InputEventMouseButton.new()
		mb.button_index = MOUSE_BUTTON_LEFT
		InputMap.action_add_event("fire", mb)


func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventMouseMotion and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED and not frozen:
		rotation.y -= event.relative.x * sensitivity
		_pitch = clampf(_pitch - event.relative.y * sensitivity, -1.45, 1.45)
		cam.rotation.x = _pitch + _kick
		look_delta += event.relative
	elif event is InputEventMouseButton and event.pressed:
		Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
	elif event is InputEventKey and event.pressed and event.keycode == KEY_ESCAPE:
		Input.mouse_mode = Input.MOUSE_MODE_VISIBLE


func aim_pitch() -> float:
	return _pitch


func look_pitch(p: float) -> void:
	_pitch = p
	cam.rotation.x = p + _kick


## A jolt to the view: weapon recoil, or a bite. Part of the pitch stays, so you have to bring the muzzle back down.
func kick(pitch: float, yaw: float = 0.0) -> void:
	_kick += pitch * 0.55
	_pitch = clampf(_pitch + pitch * 0.45, -1.45, 1.45)
	rotation.y += yaw
	cam.rotation.x = _pitch + _kick


func _process(delta: float) -> void:
	_kick = lerpf(_kick, 0.0, 1.0 - exp(-delta * 9.0))
	cam.rotation.x = _pitch + _kick


func _physics_process(delta: float) -> void:
	var input := Vector2.ZERO
	var want_sprint := false
	var want_jump := false
	if not frozen:
		if bot_active:
			input = bot_move
			want_sprint = bot_sprint
			want_jump = bot_jump
		else:
			input = Vector2(Input.get_axis("move_left", "move_right"), Input.get_axis("move_back", "move_forward"))
			want_sprint = Input.is_action_pressed("sprint")
			want_jump = Input.is_action_just_pressed("jump")

	sprinting = want_sprint and can_sprint and input.y > 0.1
	var speed := SPRINT_SPEED if sprinting else WALK_SPEED
	if not can_sprint:
		speed = WALK_SPEED * 0.7   # no air left: you labour
	var dir := (transform.basis * Vector3(input.x, 0.0, -input.y))
	if dir.length() > 1.0:
		dir = dir.normalized()
	var target := dir * speed
	velocity.x = move_toward(velocity.x, target.x, ACCEL * delta)
	velocity.z = move_toward(velocity.z, target.z, ACCEL * delta)
	if is_on_floor():
		if want_jump:
			velocity.y = JUMP_SPEED
	else:
		velocity.y -= gravity * delta
	_prev_vy = velocity.y
	move_and_slide()

	if is_on_floor() and not _was_on_floor and _prev_vy < -2.5:
		landed.emit(-_prev_vy)
	_was_on_floor = is_on_floor()

	moving = input.length() > 0.1 and is_on_floor()
	var flat := Vector2(velocity.x, velocity.z).length()
	if is_on_floor():
		_bob += flat * delta
		var phase := int(floor(_bob * 2.3 / PI))
		if phase != _step_phase:
			_step_phase = phase
			if flat > 0.8:
				stepped.emit(sprinting)
	var amp := clampf(flat / WALK_SPEED, 0.0, 1.4) * 0.03
	cam.position.y = lerpf(cam.position.y, EYE_HEIGHT + sin(_bob * 2.3) * amp, 0.4)
