extends SkeletonModifier3D
## Runs after the animation each frame: hides the head and puts the left (support) hand on the pistol with a
## two-bone solve (upper arm and forearm), keeping the hand shape the animation gave it.
## humanview.gd fills in the targets (in skeleton space) before each update.

var head_bone := -1
var left_enabled := true
var left_target := Vector3.ZERO        # where the left wrist should be
var left_basis := Basis.IDENTITY       # how the left hand should be turned
var left_pole := Vector3(0, -1, 0)     # a point the left elbow should lean towards
var right_enabled := false
var right_target := Vector3.ZERO
var right_basis := Basis.IDENTITY
var right_pole := Vector3(0, -1, 0)
var debug := {}                        # last solve: hand position and error per side (for tests)
var reach := 0.0                       # 0..1 after solving: how fully the arm could reach (1 = reached)
var finger_curl := {}                  # bone name -> Vector3 (radians about the bone's own x, y, z) added on top of the clip's pose
var _finger_idx := {}


func _process_modification() -> void:
	var sk := get_skeleton()
	if sk == null:
		return
	if head_bone >= 0:
		sk.set_bone_pose_scale(head_bone, Vector3.ONE * 0.001)
	if right_enabled:
		_solve(sk, "Right", right_target, right_basis, right_pole)
	if left_enabled:
		_solve(sk, "Left", left_target, left_basis, left_pole)
	for n in finger_curl:
		if not _finger_idx.has(n):
			_finger_idx[n] = sk.find_bone(n)
		var i: int = _finger_idx[n]
		if i >= 0:
			var e: Vector3 = finger_curl[n]
			sk.set_bone_pose_rotation(i, sk.get_bone_pose_rotation(i) * Quaternion.from_euler(e))


func _solve(sk: Skeleton3D, side: String, target: Vector3, hand_basis: Basis, pole: Vector3) -> void:
	var ia := sk.find_bone("mixamorig_%sArm" % side)
	var ifa := sk.find_bone("mixamorig_%sForeArm" % side)
	var ih := sk.find_bone("mixamorig_%sHand" % side)
	if ia < 0 or ifa < 0 or ih < 0:
		return
	var pa := sk.get_bone_global_pose(ia)
	var pf := sk.get_bone_global_pose(ifa)
	var ph := sk.get_bone_global_pose(ih)
	var s := pa.origin
	var a := (pf.origin - s).length()
	var b := (ph.origin - pf.origin).length()
	var to_t := target - s
	var dist := to_t.length()
	if dist < 0.02 or a < 0.01 or b < 0.01:
		return
	var d := clampf(dist, absf(a - b) + 0.01, a + b - 0.002)
	reach = clampf((a + b) / maxf(dist, 0.001), 0.0, 1.0)
	var dir := to_t / dist
	# elbow: the point at distance a from the shoulder and b from the wrist target, leaning toward the pole
	var x := (a * a - b * b + d * d) / (2.0 * d)
	var y := sqrt(maxf(a * a - x * x, 0.0))
	var pv := pole - s
	pv -= dir * pv.dot(dir)
	if pv.length() < 0.001:
		pv = Vector3.DOWN - dir * Vector3.DOWN.dot(dir)
	pv = pv.normalized()
	var elbow := s + dir * x + pv * y
	var wrist := s + dir * d

	# 1. turn the upper arm so it points at the elbow
	_aim(sk, ia, pa, (pf.origin - s), (elbow - s))
	# 2. turn the forearm so it points at the wrist target
	var pf2 := sk.get_bone_global_pose(ifa)
	var ph2 := sk.get_bone_global_pose(ih)
	_aim(sk, ifa, pf2, (ph2.origin - pf2.origin), (wrist - pf2.origin))
	# 3. turn the hand to the wanted orientation
	var pf3 := sk.get_bone_global_pose(ifa)
	var local := (pf3.basis.orthonormalized().inverse() * hand_basis.orthonormalized()).get_rotation_quaternion()
	sk.set_bone_pose_rotation(ih, local)
	var hp := sk.get_bone_global_pose(ih).origin
	debug[side] = {"hand": hp, "target": target, "err": (hp - target).length(), "dist": dist, "reach": a + b}


## Rotates bone `i` (global pose `g`) by the shortest turn that takes direction `from` onto `to`.
func _aim(sk: Skeleton3D, i: int, g: Transform3D, from: Vector3, to: Vector3) -> void:
	var f := from.normalized()
	var t := to.normalized()
	if f.dot(t) > 0.99999:
		return
	var q := Quaternion(f, t)
	var new_basis := Basis(q) * g.basis
	var parent := sk.get_bone_parent(i)
	var pg := sk.get_bone_global_pose(parent) if parent >= 0 else Transform3D.IDENTITY
	var local := (pg.basis.orthonormalized().inverse() * new_basis.orthonormalized()).get_rotation_quaternion()
	sk.set_bone_pose_rotation(i, local)
