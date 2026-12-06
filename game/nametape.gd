extends Node3D
## A name tape sewn on the right breast of a Rocketbox avatar (used by the Left and by the launch-day crew).
##
## It is placed every time the skeleton updates, from where the shoulders, the spine and the pelvis actually are
## in that pose, so it follows the chest through any animation and does not depend on this rig's bone axes
## (retargeted clips do not keep the rest-pose bone frames).
##
## Never give the tape material a culling override: CULL_DISABLED stalls the software renderer used in CI.

const DEFAULT_DEPTH := 0.17         # how far in front of the spine bones the jacket front sits

var skeleton: Skeleton3D
var depth := DEFAULT_DEPTH
var from_neck := false              # anchor the tape on the line from the upper chest to the neck (slimmer, shorter torsos)
var _bones := PackedInt32Array()    # right shoulder, left shoulder, pelvis, lower chest, upper chest, neck


## Sews `text` onto `skeleton`'s wearer. `holder` is any node that lives as long as the skeleton does.
static func attach(holder: Node, sk: Skeleton3D, text: String, jacket_depth := DEFAULT_DEPTH, neck_anchor := false) -> Node3D:
	var t := (load("res://nametape.gd") as GDScript).new() as Node3D
	t.name = "NameTape"
	t.skeleton = sk
	t.depth = jacket_depth
	t.from_neck = neck_anchor
	t.top_level = true                       # placed in world space by _place
	holder.add_child(t)
	if not t._build(text):
		t.queue_free()
		return null
	return t


func _build(text: String) -> bool:
	_bones = PackedInt32Array([
		skeleton.find_bone("Bip01 R UpperArm"), skeleton.find_bone("Bip01 L UpperArm"),
		skeleton.find_bone("Bip01 Pelvis"), skeleton.find_bone("Bip01 Spine1"), skeleton.find_bone("Bip01 Spine2"),
		skeleton.find_bone("Bip01 Neck")])
	for i in _bones:
		if i < 0:
			return false
	var cloth := MeshInstance3D.new()
	var quad := QuadMesh.new()
	# a quad faces +Z, the way the tape's own z axis points (out of the chest); longer names get a longer tape
	quad.size = Vector2(0.19 * maxf(1.0, text.length() / 7.0), 0.055)
	var mat := StandardMaterial3D.new()
	mat.albedo_color = Color(0.58, 0.59, 0.53)
	mat.roughness = 1.0
	quad.material = mat
	cloth.mesh = quad
	add_child(cloth)
	var label := Label3D.new()
	label.text = text
	label.font_size = 38
	label.pixel_size = 0.0011
	label.modulate = Color(0.05, 0.05, 0.05)
	label.outline_size = 0
	label.double_sided = false
	label.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
	label.position = Vector3(0, 0, 0.002)
	add_child(label)
	skeleton.skeleton_updated.connect(_place)
	return true


func _place() -> void:
	if not is_instance_valid(skeleton):
		return
	var sx := skeleton.global_transform
	var p: Array[Vector3] = []
	for i in _bones:
		p.append(sx * skeleton.get_bone_global_pose(i).origin)
	var right := (p[0] - p[1]).normalized()                  # to the wearer's right, along the shoulders
	var spine := (p[4] - p[2]).normalized()                  # up the torso
	var out := spine.cross(right).normalized()               # out of the chest
	var up := right.cross(out).normalized()
	# the right breast: a little above the lower chest, towards the right shoulder, on the front of the jacket
	var centre := p[3].lerp(p[4], 0.55) + right * 0.085 + out * depth
	if from_neck:
		centre = p[4].lerp(p[5], 0.14) + right * 0.085 + out * depth
	# x is the reading direction (the wearer's left, to someone facing them), y up, z out of the cloth
	global_transform = Transform3D(Basis(-right, up, out), centre)
