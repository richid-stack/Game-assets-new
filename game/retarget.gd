extends RefCounted
## Moves animations from one humanoid skeleton onto another at load time, so any character can use
## the Quaternius animation libraries (zombie walk, bite, death, hit reactions...).
##
## Works bone by bone on the final world direction of each bone, so it copes with characters whose
## rest pose differs (A-pose vs T-pose) and whose skeletons use different axes.

const BIP_NAMES := {
	"pelvis": "Bip01 Pelvis", "spine_01": "Bip01 Spine", "spine_02": "Bip01 Spine1", "spine_03": "Bip01 Spine2",
	"neck_01": "Bip01 Neck", "Head": "Bip01 Head",
}
const SIDES := {"l": "L", "r": "R"}
const FINGERS := {"thumb": "Finger0", "index": "Finger1", "middle": "Finger2", "ring": "Finger3", "pinky": "Finger4"}


## Bone name map from the Quaternius (Unreal mannequin) skeleton to a Rocketbox "Bip01" skeleton.
static func ual_to_bip01() -> Dictionary:
	var m := BIP_NAMES.duplicate()
	for s in SIDES:
		var S: String = SIDES[s]
		m["clavicle_" + s] = "Bip01 %s Clavicle" % S
		m["upperarm_" + s] = "Bip01 %s UpperArm" % S
		m["lowerarm_" + s] = "Bip01 %s Forearm" % S
		m["hand_" + s] = "Bip01 %s Hand" % S
		m["thigh_" + s] = "Bip01 %s Thigh" % S
		m["calf_" + s] = "Bip01 %s Calf" % S
		m["foot_" + s] = "Bip01 %s Foot" % S
		m["ball_" + s] = "Bip01 %s Toe0" % S
		for f in FINGERS:
			var base: String = FINGERS[f]
			for i in range(3):
				m["%s_%02d_%s" % [f, i + 1, s]] = "Bip01 %s %s%s" % [S, base, ("" if i == 0 else str(i))]
	return m


class Rig:
	var sk: Skeleton3D
	var count := 0
	var tq := Quaternion.IDENTITY          # skeleton space -> model space rotation
	var tfull := Transform3D.IDENTITY      # same, with scale (for positions)
	var parent := PackedInt32Array()
	var rest_local: Array[Quaternion] = []
	var rest_sk: Array[Quaternion] = []    # global rest rotation, skeleton space
	var rest_m: Array[Quaternion] = []     # global rest rotation, model space
	var pos_m: Array[Vector3] = []         # global rest position, model space

	func _init(skeleton: Skeleton3D, root: Node, yaw_fix: Quaternion = Quaternion.IDENTITY) -> void:
		sk = skeleton
		count = sk.get_bone_count()
		var t := Transform3D.IDENTITY
		var n: Node = sk
		while n != null and n != root:
			t = (n as Node3D).transform * t
			n = n.get_parent()
		tfull = Transform3D(Basis(yaw_fix) * t.basis, Basis(yaw_fix) * t.origin)
		tq = Quaternion(yaw_fix) * t.basis.orthonormalized().get_rotation_quaternion()
		for i in range(count):
			parent.append(sk.get_bone_parent(i))
			rest_local.append(sk.get_bone_rest(i).basis.orthonormalized().get_rotation_quaternion())
			var g := sk.get_bone_global_rest(i)
			var gq := g.basis.orthonormalized().get_rotation_quaternion()
			rest_sk.append(gq)
			rest_m.append(tq * gq)
			pos_m.append(tfull * g.origin)

	func first_child(i: int, among: Dictionary) -> int:
		for c in range(i + 1, count):
			if parent[c] == i and among.has(c):
				return c
		return -1


## Horizontal angle that turns the source rig's forward onto the target rig's forward.
static func yaw_between(src_sk: Skeleton3D, src_root: Node, dst_sk: Skeleton3D, dst_root: Node, src_foot: String, src_toe: String, dst_foot: String, dst_toe: String) -> Quaternion:
	var a := Rig.new(src_sk, src_root)
	var b := Rig.new(dst_sk, dst_root)
	var fa := a.pos_m[src_sk.find_bone(src_toe)] - a.pos_m[src_sk.find_bone(src_foot)]
	var fb := b.pos_m[dst_sk.find_bone(dst_toe)] - b.pos_m[dst_sk.find_bone(dst_foot)]
	fa.y = 0.0
	fb.y = 0.0
	if fa.length() < 1e-5 or fb.length() < 1e-5:
		return Quaternion.IDENTITY
	var ang := fa.signed_angle_to(fb, Vector3.UP)
	return Quaternion(Vector3.UP, ang)


## Converts one animation. `bone_map` maps source bone names to target bone names.
## `skel_path` is the path from the target AnimationPlayer's root node to the target Skeleton3D.
static func convert(src: Rig, dst: Rig, bone_map: Dictionary, anim: Animation, skel_path: String, hips_src: String, hips_dst: String, rate := 30.0) -> Animation:
	var out := Animation.new()
	out.length = anim.length
	out.loop_mode = anim.loop_mode

	# source bone index -> target bone index, for bones present in both
	var pair := {}
	for sname in bone_map:
		var si := src.sk.find_bone(sname)
		var di := dst.sk.find_bone(bone_map[sname])
		if si >= 0 and di >= 0:
			pair[si] = di

	# per-bone correction for differing rest poses
	var pb := {}
	var order := pair.keys()
	order.sort()
	for si in order:
		var di: int = pair[si]
		var sc := src.first_child(si, pair)
		if src.sk.get_bone_name(si).begins_with("hand_"):
			var mid := src.sk.find_bone("middle_01_" + src.sk.get_bone_name(si).substr(5))
			if mid >= 0 and pair.has(mid):
				sc = mid
		if sc >= 0:
			var ds := (src.pos_m[sc] - src.pos_m[si]).normalized()
			var dt := (dst.pos_m[pair[sc]] - dst.pos_m[di]).normalized()
			pb[si] = Quaternion(ds, dt) if ds.dot(dt) > -0.999 else Quaternion.IDENTITY
		else:
			var sp := src.parent[si]
			pb[si] = pb[sp] if pb.has(sp) else Quaternion.IDENTITY

	# source tracks by bone
	var rot_track := {}
	var pos_track := {}
	for t in range(anim.get_track_count()):
		var bname := String(anim.track_get_path(t).get_concatenated_subnames())
		var bi := src.sk.find_bone(bname)
		if bi < 0:
			continue
		if anim.track_get_type(t) == Animation.TYPE_ROTATION_3D:
			rot_track[bi] = t
		elif anim.track_get_type(t) == Animation.TYPE_POSITION_3D:
			pos_track[bi] = t

	# output tracks
	var out_track := {}
	for si in order:
		var di: int = pair[si]
		var t := out.add_track(Animation.TYPE_ROTATION_3D)
		out.track_set_path(t, NodePath("%s:%s" % [skel_path, dst.sk.get_bone_name(di)]))
		out_track[di] = t
	var hips_si := src.sk.find_bone(hips_src)
	var hips_di := dst.sk.find_bone(hips_dst)
	var hip_pos_t := -1
	if hips_si >= 0 and hips_di >= 0 and pos_track.has(hips_si):
		hip_pos_t = out.add_track(Animation.TYPE_POSITION_3D)
		out.track_set_path(hip_pos_t, NodePath("%s:%s" % [skel_path, hips_dst]))
	var hip_ratio := 1.0
	if hips_si >= 0 and hips_di >= 0:
		var hs := absf(src.pos_m[hips_si].y)
		var hd := absf(dst.pos_m[hips_di].y)
		if hs > 0.01:
			hip_ratio = hd / hs

	var frames := int(ceil(anim.length * rate)) + 1
	var prev := {}
	for f in range(frames):
		var time := minf(f / rate, anim.length)
		# source pose in model space
		var gs_sk: Array[Quaternion] = []
		gs_sk.resize(src.count)
		for b in range(src.count):
			var q := src.rest_local[b]
			if rot_track.has(b):
				q = anim.rotation_track_interpolate(rot_track[b], time)
			var p := src.parent[b]
			gs_sk[b] = q if p < 0 else gs_sk[p] * q
		# target pose in model space
		var gt: Array[Quaternion] = []
		gt.resize(dst.count)
		for b in range(dst.count):
			var p := dst.parent[b]
			gt[b] = dst.tq * dst.rest_local[b] if p < 0 else gt[p] * dst.rest_local[b]
		var locals := {}
		for si in order:
			var di: int = pair[si]
			var d: Quaternion = (src.tq * gs_sk[si]) * src.rest_m[si].inverse()
			var g: Quaternion = d * (pb[si] as Quaternion).inverse() * dst.rest_m[di]
			gt[di] = g
		for si in order:
			var di: int = pair[si]
			var p := dst.parent[di]
			var local: Quaternion = (dst.tq.inverse() * gt[di]) if p < 0 else (gt[p].inverse() * gt[di])
			local = local.normalized()
			if prev.has(di) and (prev[di] as Quaternion).dot(local) < 0.0:
				local = -local
			prev[di] = local
			out.rotation_track_insert_key(out_track[di], time, local)
		if hip_pos_t >= 0:
			var sp := src.sk.get_bone_parent(hips_si)
			var rest_pos := src.sk.get_bone_rest(hips_si).origin
			var cur: Vector3 = anim.position_track_interpolate(pos_track[hips_si], time)
			var delta_sk := cur - rest_pos
			var parent_rot_sk := src.rest_sk[sp] if sp >= 0 else Quaternion.IDENTITY
			var delta_m := src.tfull.basis * (Basis(parent_rot_sk) * delta_sk) * hip_ratio
			var dp := dst.parent[hips_di]
			var parent_sk := dst.rest_sk[dp] if dp >= 0 else Quaternion.IDENTITY
			var v_sk := dst.tfull.basis.inverse() * delta_m
			var v_loc := Basis(parent_sk).inverse() * v_sk
			out.position_track_insert_key(hip_pos_t, time, dst.sk.get_bone_rest(hips_di).origin + v_loc)
	return out
