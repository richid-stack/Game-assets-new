extends Node3D
## A real human's arms holding the pistol (private build only).
##
## A Mixamo character plays a Mixamo "aiming" clip, so the hand shapes, the breathing and the way the
## shoulders sit are all a real person's. The pistol is the master: every frame this node is moved so the
## character's right hand sits on the pistol's grip exactly, and the left hand is brought to the grip with a
## two-bone solve so both hands hold the gun. The head is hidden (it is where the camera is).
##
## Everything it needs lives under res://private/ and is licensed for the private build only. When any of it
## is missing, available() is false and the weapon keeps its plain stand-in hand.

const ArmIK := preload("res://arm_ik.gd")

const CHARACTER := "res://private/humans/Swat.fbx"
const CLIP := "res://private/anims/Idle_Aiming.fbx"
const CLIP_TIME := 0.5            # seconds into the clip the pose is frozen at (the arms hold, the fingers keep their grip)
const BREATHE := true             # keep the clip playing (a slow chest and shoulder movement) instead of freezing it

# Where the pistol's origin sits in the RIGHT hand bone's space, and how the pistol is turned there.
# Hand axes: X runs across the palm (thumb side positive), Y out along the fingers, Z out of the palm.
var grip_pos := Vector3(-0.040, 0.100, 0.045)
var grip_euler := Vector3(0.0, 0.0, 0.0)          # degrees, extra turn on top of the base mapping below
# The left (support) hand: where its wrist goes, in the pistol's space, and how it is turned.
var left_pos := Vector3(-0.048, -0.012, 0.082)
var left_euler := Vector3.ZERO
var left_pole := Vector3(-0.30, -0.50, 0.60)       # which way the left elbow points, in the pistol's space
var left_enabled := true
# Extra finger curl (degrees about each finger bone's own X axis, on top of the clip's pose). The support hand's
# fingers wrap the front of the grip under the trigger guard instead of lying out flat along it.
var left_finger_curl := 40.0
var right_pole := Vector3(0.40, -0.50, 0.60)       # which way the right elbow points, in the pistol's space
var eye_offset := Vector3(0.0, 0.10, 0.09)         # eyes relative to the head bone (character's own space)

# The left hand's axes written in the pistol's space: fingers forward along the left side, palm facing the
# frame (towards +X), thumb up. (Left hand: thumb on -X, so X points down the grip.)
const LEFT_BASE := Basis(Vector3(0, -1, 0), Vector3(0, 0, -1), Vector3(1, 0, 0))

var skel: Skeleton3D
var anim: AnimationPlayer
var _right := -1
var _head := -1
var _ik: Node
var _placed := false
var _frames := 0


static func available() -> bool:
	return ResourceLoader.exists(CHARACTER) and ResourceLoader.exists(CLIP)


func build() -> bool:
	if not available():
		return false
	var inst := (load(CHARACTER) as PackedScene).instantiate() as Node3D
	add_child(inst)
	var sks := inst.find_children("*", "Skeleton3D", true, false)
	var aps := inst.find_children("*", "AnimationPlayer", true, false)
	if sks.is_empty() or aps.is_empty():
		push_warning("humanview: character has no skeleton or animation player")
		inst.queue_free()
		return false
	skel = sks[0] as Skeleton3D
	anim = aps[0] as AnimationPlayer
	_right = skel.find_bone("mixamorig_RightHand")
	_head = skel.find_bone("mixamorig_Head")
	if _right < 0 or _head < 0:
		push_warning("humanview: expected Mixamo bone names")
		inst.queue_free()
		return false
	var src := (load(CLIP) as PackedScene).instantiate()
	var src_aps := src.find_children("*", "AnimationPlayer", true, false)
	if src_aps.is_empty():
		src.free()
		inst.queue_free()
		return false
	var clip := ((src_aps[0] as AnimationPlayer).get_animation("mixamo_com")).duplicate() as Animation
	src.free()
	clip.loop_mode = Animation.LOOP_LINEAR
	var lib := AnimationLibrary.new()
	lib.add_animation("hold", clip)
	anim.add_animation_library("gun", lib)
	anim.play("gun/hold")
	anim.seek(CLIP_TIME, true)
	if not BREATHE:
		anim.pause()
	_ik = ArmIK.new()
	skel.add_child(_ik)
	for f in ["Index", "Middle", "Ring", "Pinky"]:
		for j in ["1", "2", "3"]:
			_ik.finger_curl["mixamorig_LeftHand%s%s" % [f, j]] = Vector3(deg_to_rad(left_finger_curl), 0.0, 0.0)
	return true


## Called every frame. The body stays where the eyes are (the camera); both arms reach for the pistol.
## `gun` is the pistol model node, a child of the weapon's view node.
func sync(gun: Node3D) -> void:
	if skel == null:
		return
	_frames += 1
	if not _placed:
		if _frames < 3:
			return            # wait until the animation has posed the skeleton
		_place()
	var to_skel := skel.global_transform.affine_inverse() * gun.global_transform
	_ik.head_bone = _head
	# right hand: the pistol's grip sits exactly where the hand's fingers wrap, so the wrist goes where that puts it
	var hand_in_gun := Transform3D(_hand_to_gun_basis(), grip_pos).affine_inverse()
	var right_hand := to_skel * hand_in_gun
	_ik.right_enabled = true
	_ik.right_target = right_hand.origin
	_ik.right_basis = right_hand.basis
	_ik.right_pole = to_skel * right_pole
	# left hand: a support hand along the left of the grip
	_ik.left_enabled = left_enabled
	_ik.left_target = to_skel * left_pos
	_ik.left_basis = to_skel.basis * LEFT_BASE * Basis.from_euler(Vector3(deg_to_rad(left_euler.x), deg_to_rad(left_euler.y), deg_to_rad(left_euler.z)))
	_ik.left_pole = to_skel * left_pole


## Puts the character so its eyes are exactly at this node's origin (the camera), looking down -Z, with the
## shoulders square to the view (the clip stands bladed to the target, which would put one shoulder out of reach).
func _place() -> void:
	_placed = true
	rotation = Vector3.ZERO
	position = Vector3.ZERO
	var st := global_transform.affine_inverse() * skel.global_transform
	var rs: Vector3 = (st * skel.get_bone_global_pose(skel.find_bone("mixamorig_RightArm"))).origin
	var ls: Vector3 = (st * skel.get_bone_global_pose(skel.find_bone("mixamorig_LeftArm"))).origin
	var d := rs - ls
	var twist := atan2(-d.z, -d.x)             # how far the shoulder line is turned from "right shoulder on -X"
	rotation = Vector3(0, PI + twist, 0)
	var head: Vector3 = (st * skel.get_bone_global_pose(_head)).origin
	position = -(Basis(Vector3.UP, rotation.y) * (head + eye_offset))


## The pistol's axes (right, up, back) written in right-hand bone space.
## The index finger lies along the frame and the other three wrap the grip, so the hand's Y axis is "forward"
## and the palm's X axis is "up the grip". That gives: pistol right = -hand Z, up = hand X, back = -hand Y.
func _hand_to_gun_basis() -> Basis:
	var base := Basis(Vector3(0, 0, -1), Vector3(1, 0, 0), Vector3(0, -1, 0))
	return base * Basis.from_euler(Vector3(deg_to_rad(grip_euler.x), deg_to_rad(grip_euler.y), deg_to_rad(grip_euler.z)))
