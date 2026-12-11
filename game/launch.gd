extends Node3D
## Chapter two: the launch, seen from the couch. The player and the crew lie on their backs in a ring, heads toward the middle,
## inside the capsule at the top of the vehicle. The ride is cut into five short scenes (countdown, liftoff, max-Q, booster
## separation, the last burn and main engine cutoff) with a grey-out between them, then the long cruise is told as cards.
##
## Everything that changes (g, shake, telemetry, sky, sound, the sun) is a function of the mission clock T, which comes from
## the scene and the time into it, so the scenes need no state of their own. The cabin is built in code. The crew are the
## same Rocketbox avatars as on the pad, seated and tipped onto their backs. Sound is synthesised (tools/make_sounds.py).
##
## The prologue (host) owns the subtitles, the log line, the black fade and the card; this node borrows them.

signal finished

const CrewScript := preload("res://crew.gd")
const Kit := preload("res://kit.gd")

# --- the cabin (metres; +Y is the way the vehicle points) ---
const R_IN := 2.9                 # inner radius of the straight wall
const FLOOR_Y := -0.2
const SLOPE_Y := 2.0              # the wall turns inward here and meets the flat top at TOP_Y
const TOP_Y := 3.0
const SLOPE_R := 1.3
const HEAD_R := 1.15              # how far from the axis the head lies
const PELVIS_R := 1.80
const EYE_Y := 0.34
const PELVIS_Y := 0.26
const PELVIS_LOCAL := Vector3(0.0, 0.55, 0.08)    # where the seated avatar's pelvis is, in the avatar's own frame
const VOSS_DEG := 180.0           # your couch; the commander is opposite
const CREW := [
	["OBI", "Medical_Male_04", 120.0],            # beside you
	["LINDQVIST", "Pilot_Female_01", 240.0],      # beside you on the other side
	["MENDES", "Medical_Female_01", 60.0],
	["ABARA", "Pilot_Male_02", 300.0],
	["HOLLIS", "Pilot_Male_03", 0.0],             # across the ring
]
const WINDOW_DEG := 210.0         # two side windows, either side of your feet
const WINDOW2_DEG := 150.0
const WINDOW_R := 2.1

# --- the timeline: [length in seconds, mission clock at the start] ---
const SCENES := [
	[40.0, -141.0],       # in the couch, comm check
	[44.0, -31.0],        # terminal count, ignition, liftoff
	[22.0, 55.0],         # max-Q
	[24.0, 120.0],        # booster separation
	[64.0, 470.0],        # the last burn, main engine cutoff, weightlessness
]
const GAP := 0.4
const CARD_SECS := 6.0
const MECO := 511.0
const FADE := 0.8

# felt acceleration in g by mission clock, and what the telemetry shows: [T, g], [T, altitude km, speed m/s], [T, shake 0..1], [T, rumble dB]
const G_TAB := [[-141.0, 1.0], [-6.6, 1.0], [0.0, 1.15], [3.0, 1.4], [10.0, 1.45], [40.0, 1.6], [55.0, 1.8], [62.0, 1.45],
	[75.0, 1.7], [120.0, 2.9], [123.9, 3.0], [124.1, 1.1], [200.0, 1.4], [300.0, 1.7], [400.0, 2.1], [470.0, 2.6],
	[510.0, 3.0], [511.0, 3.0], [511.8, 0.0], [999.0, 0.0]]
const FLIGHT_TAB := [[-141.0, 0.0, 0.0], [0.0, 0.0, 0.0], [10.0, 0.25, 35.0], [30.0, 2.5, 170.0], [55.0, 8.5, 350.0],
	[70.0, 13.0, 470.0], [120.0, 45.0, 1700.0], [124.0, 47.0, 1750.0], [200.0, 100.0, 2800.0], [300.0, 140.0, 4400.0],
	[400.0, 160.0, 5900.0], [470.0, 176.0, 6900.0], [511.0, 185.0, 7700.0], [999.0, 185.0, 7700.0]]
const SHAKE_TAB := [[-141.0, 0.02], [-7.0, 0.02], [-5.0, 0.3], [0.0, 0.45], [8.0, 0.85], [45.0, 0.6], [62.0, 1.0], [75.0, 0.8],
	[120.0, 0.7], [123.9, 0.7], [124.1, 0.2], [200.0, 0.25], [470.0, 0.35], [510.9, 0.4], [511.3, 0.0], [999.0, 0.0]]
const RUMBLE_TAB := [[-141.0, -80.0], [-7.0, -80.0], [-6.6, -42.0], [-2.0, -20.0], [0.0, -9.0], [10.0, -5.0], [55.0, -4.0],
	[62.0, -7.0], [75.0, -3.0], [123.9, -2.0], [124.2, -13.0], [200.0, -11.0], [400.0, -9.0], [510.9, -6.0], [511.5, -70.0],
	[999.0, -80.0]]

var host                       # the prologue
var audio: Node
var env: Environment
var sun: DirectionalLight3D
var film := false
var bot_on := false
var shot_name := ""

var cabin: Node3D              # everything that shakes with the vehicle
var rig: Node3D                # the player's head
var cam: Camera3D
var _crew := {}
var _starts: Array = []
var _fired := {}
var _t := 0.0
var _scene := 0
var _local := 0.0
var _T := -141.0
var _g := 1.0
var _shake := 0.0
var _impulse := 0.0
var _yaw := 0.0
var _pitch := 0.0
var _done := false
var _zero_t := -1.0
var _creak_t := 6.0
var _speaker_last := ""
var _sky_base := Vector3.ZERO
var _pano: Sky
var _pano_mat: Material
var _star_mat: Material
var _stars_on := false
var _vignette: ColorRect
var _vig_mat: ShaderMaterial
var _earth: Node3D
var _earth_mat: ShaderMaterial
var _halo_mat: ShaderMaterial
var _earth_dir := Vector3(-0.87, 0.49, 0.0)
var _pen: MeshInstance3D
var _photo: MeshInstance3D
var _screen_tex: Texture2D
var _lbl := {}
var _lbl_t := 0.0
var _font: Font
var _shot_gaze := Vector2.ZERO
var _use_shot_gaze := false

var _cards := [
	["ORBIT", "Ship clock   0 d 09 h\nHome clock   0 d 09 h", "Departure burn at 18:02. Hollis has checked the numbers four times.\nThey were the same four times."],
	["DAY 3", "Ship clock   3 d 02 h\nHome clock   3 d 02 h", "Burn complete. Cruise begins. Six-hour shifts.\nMendes watches the rest of us sleep."],
	["MONTH 5", "Ship clock   0 y 152 d\nHome clock   1 y 164 d", "Hollis has stopped saying \"nearly\".\nLindqvist reads E.'s file at night. So do I. We have never said so."],
	["YEAR 1", "Ship clock   1 y 060 d\nHome clock   4 y 019 d", "Every day out costs three and a half at home.\nWe stopped doing that sum in the spring."],
	["YEAR 2", "Ship clock   2 y 000 d\nHome clock   6 y 350 d", "A carrier tone from the beacon. Steady, narrow, eleven years old.\nHollis cannot decode it. It does not need decoding to be heard."],
	["TESSERA-4", "Ship clock   2 y 041 d\nHome clock   7 y 118 d", "MERIDIAN is in orbit. The lander is ready.\nOne of us goes down."],
]


func _ready() -> void:
	var s := 0.0
	for sc in SCENES:
		_starts.append(s)
		s += float(sc[0]) + GAP
	_starts.append(s)                       # the cards
	var f := SystemFont.new()
	f.font_names = PackedStringArray(["DejaVu Sans Mono", "Consolas", "Courier New", "Liberation Mono"])
	_font = f
	_setup_environment()
	_build_cabin()
	_build_couches()
	_build_crew()
	_build_screens()
	_build_air()
	_build_lights()
	_build_dust()
	_build_loose_things()
	_build_space()
	_build_view()
	_build_overlay()
	host._crew = _crew
	if audio:
		audio.loop_db("wind", -80.0)
		audio.loop_db("leak", -80.0)
		audio.loop_db("drone", -34.0)
		audio.start_loop("hum", "cabin_hum_loop", -80.0)
		audio.start_loop("rumble", "rumble_loop", -80.0)
		audio.start_loop("beacon", "beacon_loop", -80.0)
	host._card_title.modulate.a = 0.0
	host._card_body.modulate.a = 0.0
	_apply_shot()
	_update(0.0)


# --- the world ----------------------------------------------------------------------------------------------

func _setup_environment() -> void:
	_sky_base = env.sky_rotation
	_pano = env.sky
	_pano_mat = _pano.sky_material
	env.fog_enabled = false
	env.volumetric_fog_enabled = true
	env.volumetric_fog_density = 0.0                  # the air is only inside the cabin (a fog volume), so the windows look out on clear sky
	env.volumetric_fog_length = 14.0
	env.volumetric_fog_albedo = Color(1.0, 1.0, 1.0)
	env.volumetric_fog_anisotropy = 0.7
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.ambient_light_color = Color(0.62, 0.66, 0.74)
	env.ambient_light_energy = 0.26
	env.reflected_light_source = Environment.REFLECTION_SOURCE_DISABLED
	env.tonemap_exposure = 1.0
	env.ssao_radius = 0.6
	env.ssao_intensity = 1.4
	sun.sky_mode = DirectionalLight3D.SKY_MODE_LIGHT_ONLY      # the photograph already has its own sun in it
	sun.directional_shadow_max_distance = 14.0
	sun.shadow_blur = 0.7
	sun.light_angular_distance = 0.3
	if DisplayServer.get_name() != "headless":
		_star_mat = _make_star_sky()


func _make_star_sky() -> Material:
	var w := 4096
	var h := 2048
	var img := Image.create(w, h, false, Image.FORMAT_L8)
	img.fill(Color(0, 0, 0))
	var rng := RandomNumberGenerator.new()
	rng.seed = 4242
	for i in range(9000):
		# a few more stars along a band, so there is a Milky Way to see
		var u := rng.randf()
		var v := rng.randf()
		if i % 3 == 0:
			v = clampf(0.5 + 0.06 * rng.randfn() + 0.10 * sin(u * TAU * 1.0), 0.02, 0.98)
		var m := pow(rng.randf(), 5.0)                    # most are faint
		var b := 0.18 + 0.82 * m
		var x := int(u * (w - 1))
		var y := int(v * (h - 1))
		var c := img.get_pixel(x, y).r
		img.set_pixel(x, y, Color(maxf(c, b), 0, 0))
		if b > 0.7:
			img.set_pixel(mini(x + 1, w - 1), y, Color(b * 0.5, 0, 0))
	img.generate_mipmaps()
	var pm := PanoramaSkyMaterial.new()
	pm.panorama = ImageTexture.create_from_image(img)
	pm.energy_multiplier = 0.0
	return pm


func _build_cabin() -> void:
	cabin = Node3D.new()
	cabin.name = "Cabin"
	add_child(cabin)
	var paint := Kit.hull(Color(0.56, 0.56, 0.55), 1.0, 1.1, 1.0, 0.15, 0.0, 0.5)
	paint.set_shader_parameter("pad_y", -100.0)
	var dark := Kit.flat(Color(0.10, 0.10, 0.11), 0.55, 0.3)
	var steel := Kit.pbr("metal_plate", 0.6, Color(0.46, 0.47, 0.50), 1.0, 1.0, true)

	# the shell: the inside of the wall, the sloping ceiling and the flat top, with the hatch window and the side window cut out
	var shell := CSGCombiner3D.new()
	shell.use_collision = false
	cabin.add_child(shell)
	var poly := CSGPolygon3D.new()
	poly.mode = CSGPolygon3D.MODE_SPIN
	poly.spin_degrees = 360.0
	poly.spin_sides = 48
	poly.polygon = PackedVector2Array([
		Vector2(R_IN, FLOOR_Y), Vector2(R_IN, SLOPE_Y), Vector2(SLOPE_R, TOP_Y), Vector2(0.02, TOP_Y),
		Vector2(0.02, TOP_Y + 0.16), Vector2(SLOPE_R + 0.07, TOP_Y + 0.16), Vector2(R_IN + 0.15, SLOPE_Y + 0.1), Vector2(R_IN + 0.15, FLOOR_Y - 0.15)])
	poly.material = paint
	shell.add_child(poly)
	var hatch := CSGCylinder3D.new()
	hatch.operation = CSGShape3D.OPERATION_SUBTRACTION
	hatch.radius = 0.36
	hatch.height = 1.0
	hatch.sides = 24
	hatch.position = Vector3(0, TOP_Y + 0.08, 0)
	shell.add_child(hatch)
	var slope_n := Vector2(TOP_Y - SLOPE_Y, R_IN - SLOPE_R).normalized()     # (radial, vertical) outward normal of the slope
	var slope_t := (R_IN - WINDOW_R) / (R_IN - SLOPE_R)
	for wd in [WINDOW_DEG, WINDOW2_DEG]:
		var wdir := _dir(wd)
		var wpos := wdir * WINDOW_R + Vector3(0, SLOPE_Y + (TOP_Y - SLOPE_Y) * slope_t, 0)
		var waxis := (wdir * slope_n.x + Vector3.UP * slope_n.y).normalized()
		var wbasis := Basis(Quaternion(Vector3.UP, waxis))
		var win := CSGCylinder3D.new()
		win.operation = CSGShape3D.OPERATION_SUBTRACTION
		win.radius = 0.30
		win.height = 0.8
		win.sides = 24
		win.transform = Transform3D(wbasis, wpos)
		shell.add_child(win)
		var bez2 := TorusMesh.new()
		bez2.inner_radius = 0.28
		bez2.outer_radius = 0.40
		var wb := MeshInstance3D.new()
		wb.mesh = bez2
		wb.material_override = dark
		wb.transform = Transform3D(wbasis, wpos - waxis * 0.04)
		cabin.add_child(wb)

	# the hatch bezel
	var bez := TorusMesh.new()
	bez.inner_radius = 0.34
	bez.outer_radius = 0.48
	var hb := MeshInstance3D.new()
	hb.mesh = bez
	hb.material_override = dark
	hb.position = Vector3(0, TOP_Y - 0.03, 0)
	cabin.add_child(hb)
	# the light ring around the hatch
	var ring := TorusMesh.new()
	ring.inner_radius = 0.56
	ring.outer_radius = 0.62
	var rm := MeshInstance3D.new()
	rm.mesh = ring
	rm.material_override = Kit.emissive(Color(0.95, 0.97, 1.0), 2.5)
	rm.position = Vector3(0, TOP_Y - 0.02, 0)
	cabin.add_child(rm)

	# the floor
	var fl := MeshInstance3D.new()
	var fc := CylinderMesh.new()
	fc.top_radius = R_IN
	fc.bottom_radius = R_IN
	fc.height = 0.12
	fl.mesh = fc
	fl.material_override = steel
	fl.position = Vector3(0, FLOOR_Y - 0.06, 0)
	cabin.add_child(fl)

	# lockers and trunking round the wall
	var panel_a := Kit.flat(Color(0.74, 0.75, 0.74), 0.5)
	var panel_b := Kit.flat(Color(0.62, 0.64, 0.66), 0.5)
	var orange := Kit.flat(Color(0.85, 0.36, 0.08), 0.5)
	var names := ["O2 / N2", "MEDICAL", "EVA KIT 2", "BATTERY B", "COMM 1", "CO2 SCRUB", "SPARES", "FIRE EXT", "WATER", "SURVEY 3", "COMM 2", "FOOD 1"]
	for i in range(24):
		var a := float(i) * 15.0 + 7.5
		var d := _dir(a)
		var b := Basis(Vector3(d.z, 0, -d.x), Vector3.UP, d)
		for row in range(2):
			var y := 0.55 if row == 0 else 1.5
			var h := 0.95 if row == 0 else 0.7
			var mi := MeshInstance3D.new()
			var bm := BoxMesh.new()
			bm.size = Vector3(0.7, h, 0.07)
			mi.mesh = bm
			mi.material_override = panel_a if (i + row) % 2 == 0 else panel_b
			mi.transform = Transform3D(b, d * (R_IN - 0.03) + Vector3(0, y, 0))
			cabin.add_child(mi)
			var hd := MeshInstance3D.new()
			var hm := BoxMesh.new()
			hm.size = Vector3(0.18, 0.025, 0.03)
			hd.mesh = hm
			hd.material_override = dark if (i + row) % 3 != 0 else orange
			hd.transform = Transform3D(b, d * (R_IN - 0.09) + Vector3(0, y + h * 0.28, 0))
			cabin.add_child(hd)
			if row == 0 and i % 2 == 0:
				var lb := Label3D.new()
				lb.text = names[(i / 2) % names.size()]
				lb.font_size = 22
				lb.pixel_size = 0.0035
				lb.modulate = Color(0.1, 0.1, 0.12)
				lb.outline_size = 0
				lb.shaded = false
				lb.transform = Transform3D(Basis(Vector3(-d.z, 0, d.x), Vector3.UP, -d), d * (R_IN - 0.075) + Vector3(0, y - h * 0.3, 0))
				cabin.add_child(lb)
	# a cable trunk round the join of wall and ceiling
	var trunk := MeshInstance3D.new()
	var tm := TorusMesh.new()
	tm.inner_radius = R_IN - 0.12
	tm.outer_radius = R_IN - 0.02
	tm.rings = 48
	tm.ring_segments = 8
	trunk.mesh = tm
	trunk.material_override = orange
	trunk.position = Vector3(0, SLOPE_Y - 0.03, 0)
	cabin.add_child(trunk)


func _dir(deg: float) -> Vector3:
	var a := deg_to_rad(deg)
	return Vector3(cos(a), 0.0, sin(a))


## The frame of a person lying on their back with the head toward the middle: +Y of the avatar points at the axis, its
## front (-Z) points up the vehicle.
func _seat_basis(deg: float) -> Basis:
	var a := deg_to_rad(deg)
	return Basis(Vector3(-sin(a), 0, cos(a)), Vector3(-cos(a), 0, -sin(a)), Vector3(0, -1, 0))


func _eye_pos(deg: float) -> Vector3:
	return _dir(deg) * HEAD_R + Vector3(0, EYE_Y, 0)


func _build_couches() -> void:
	var fabric := Kit.flat(Color(0.17, 0.19, 0.25), 0.9)
	var frame := Kit.flat(Color(0.34, 0.35, 0.38), 0.45, 0.5)
	var seats := [["VOSS", VOSS_DEG]]
	for c in CREW:
		seats.append([c[0], c[2]])
	for e in seats:
		var a: float = e[1]
		var d := _dir(a)
		var b := Basis(Vector3(sin(deg_to_rad(a)), 0, -cos(deg_to_rad(a))), Vector3.UP, d)    # local +Z points outward
		var couch := Node3D.new()
		couch.transform = Transform3D(b, Vector3.ZERO)
		cabin.add_child(couch)
		Kit.box(couch, Vector3(0.62, 0.10, 1.35), Vector3(0, 0.05, 1.5), fabric)           # back
		Kit.box(couch, Vector3(0.36, 0.15, 0.30), Vector3(0, 0.12, 0.96), fabric)          # head rest
		Kit.box(couch, Vector3(0.52, 0.08, 0.50), Vector3(0, 0.52, 2.30), fabric)          # calf rest
		Kit.box(couch, Vector3(0.08, 0.06, 1.7), Vector3(-0.36, 0.14, 1.65), frame)         # arm rails
		Kit.box(couch, Vector3(0.08, 0.06, 1.7), Vector3(0.36, 0.14, 1.65), frame)
		Kit.box(couch, Vector3(0.06, 0.62, 0.06), Vector3(-0.2, 0.2, 2.45), frame)          # struts to the floor
		Kit.box(couch, Vector3(0.06, 0.62, 0.06), Vector3(0.2, 0.2, 2.45), frame)
		Kit.box(couch, Vector3(0.1, 0.3, 1.3), Vector3(0, -0.07, 1.5), frame)               # spine
		# the harness: two shoulder straps and a lap belt (orange webbing)
		if e[0] != "VOSS":                  # (you would only see your own straps at the edge of sight)
			var web := Kit.flat(Color(0.85, 0.36, 0.08), 0.8)
			Kit.box(couch, Vector3(0.05, 0.012, 0.62), Vector3(-0.13, 0.30, 1.45), web)
			Kit.box(couch, Vector3(0.05, 0.012, 0.62), Vector3(0.13, 0.30, 1.45), web)
			Kit.box(couch, Vector3(0.50, 0.012, 0.06), Vector3(0, 0.30, 1.85), web)
			Kit.box(couch, Vector3(0.10, 0.03, 0.08), Vector3(0, 0.31, 1.74), frame)         # the buckle


func _build_crew() -> void:
	for c in CREW:
		var p := CrewScript.new() as Node3D
		p.who = c[1]
		p.tape = c[0]
		p.clip = "sit"
		p.talk_clip = "sit_talk"
		p.extra_clips = ["sit_nod", "sit_look"]
		p.seated = true
		cabin.add_child(p)
		var b := _seat_basis(c[2])
		var pel := _dir(c[2]) * PELVIS_R + Vector3(0, PELVIS_Y, 0)
		p.transform = Transform3D(b, pel - b * PELVIS_LOCAL)
		_crew[c[0]] = p


func _build_screens() -> void:
	var vp := SubViewport.new()
	vp.size = Vector2i(480, 300)
	vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	vp.disable_3d = true
	add_child(vp)
	var bg := ColorRect.new()
	bg.color = Color(0.012, 0.035, 0.04)
	bg.size = Vector2(480, 300)
	vp.add_child(bg)
	var teal := Color(0.45, 0.95, 0.85)
	var dim := Color(0.30, 0.55, 0.52)
	_lab(vp, "MERIDIAN   ASCENT", Vector2(16, 10), 22, dim)
	_lbl["clock"] = _lab(vp, "T-00:02:21", Vector2(16, 44), 60, teal)
	_lab(vp, "ALT  km", Vector2(16, 130), 18, dim)
	_lbl["alt"] = _lab(vp, "0.0", Vector2(16, 150), 44, teal)
	_lab(vp, "SPEED  m/s", Vector2(180, 130), 18, dim)
	_lbl["vel"] = _lab(vp, "0", Vector2(180, 150), 44, teal)
	_lab(vp, "ACCEL  g", Vector2(350, 130), 18, dim)
	_lbl["g"] = _lab(vp, "1.0", Vector2(350, 150), 44, teal)
	_lab(vp, "VEHICLE", Vector2(16, 214), 18, dim)
	_lbl["status"] = _lab(vp, "ON PAD", Vector2(16, 236), 34, Color(0.95, 0.80, 0.35))
	_lab(vp, "CORE 3/3  BOOSTERS 2/2", Vector2(16, 276), 16, dim)
	_screen_tex = vp.get_texture()
	var glass := StandardMaterial3D.new()
	glass.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	glass.albedo_texture = _screen_tex
	glass.albedo_color = Color(0.85, 0.85, 0.85)
	var dark := Kit.flat(Color(0.05, 0.05, 0.06), 0.5, 0.3)
	var seats := [VOSS_DEG]
	for c in CREW:
		seats.append(c[2])
	for a: float in seats:
		var d := _dir(a)
		var slope_t := (R_IN - 2.15) / (R_IN - SLOPE_R)
		var pos := d * 2.15 + Vector3(0, SLOPE_Y + (TOP_Y - SLOPE_Y) * slope_t - 0.1, 0)
		var eye := _eye_pos(a)
		var bas := Basis.looking_at(pos - eye, -d)
		var frame := Kit.box(cabin, Vector3(0.62, 0.40, 0.04), Vector3.ZERO, dark)
		frame.transform = Transform3D(bas, pos - bas.z * 0.02)
		var mi := MeshInstance3D.new()
		var q := QuadMesh.new()
		q.size = Vector2(0.56, 0.35)
		mi.mesh = q
		mi.material_override = glass
		mi.transform = Transform3D(bas, pos)
		cabin.add_child(mi)


func _lab(parent: Node, text: String, pos: Vector2, size: int, col: Color) -> Label:
	var l := Label.new()
	l.text = text
	l.position = pos
	l.add_theme_font_size_override("font_size", size)
	l.add_theme_color_override("font_color", col)
	if _font:
		l.add_theme_font_override("font", _font)
	parent.add_child(l)
	return l


func _build_air() -> void:
	var fv := FogVolume.new()
	fv.shape = RenderingServer.FOG_VOLUME_SHAPE_CYLINDER
	fv.size = Vector3(R_IN * 2.0 - 0.1, TOP_Y - FLOOR_Y - 0.1, R_IN * 2.0 - 0.1)
	fv.position = Vector3(0, (TOP_Y + FLOOR_Y) * 0.5, 0)
	var fm := FogMaterial.new()
	fm.density = 0.05
	fm.albedo = Color(1.0, 1.0, 1.0)
	fv.material = fm
	cabin.add_child(fv)


func _build_lights() -> void:
	for i in range(4):
		var o := OmniLight3D.new()
		var d := _dir(45.0 + i * 90.0)
		o.position = d * 1.6 + Vector3(0, 2.45, 0)
		o.light_color = Color(1.0, 0.93, 0.82)
		o.light_energy = 0.4
		o.omni_range = 6.0
		o.light_volumetric_fog_energy = 0.0
		cabin.add_child(o)


func _build_dust() -> void:
	var p := GPUParticles3D.new()
	p.amount = 140
	p.lifetime = 14.0
	p.preprocess = 14.0
	p.local_coords = true
	p.visibility_aabb = AABB(Vector3(-3, -0.5, -3), Vector3(6, 4, 6))
	var pm := ParticleProcessMaterial.new()
	pm.emission_shape = ParticleProcessMaterial.EMISSION_SHAPE_BOX
	pm.emission_box_extents = Vector3(1.8, 1.2, 1.8)
	pm.gravity = Vector3.ZERO
	pm.direction = Vector3(0, 1, 0)
	pm.spread = 180.0
	pm.initial_velocity_min = 0.0
	pm.initial_velocity_max = 0.03
	p.process_material = pm
	var q := QuadMesh.new()
	q.size = Vector2(0.009, 0.009)
	var gt := GradientTexture2D.new()
	gt.fill = GradientTexture2D.FILL_RADIAL
	gt.fill_from = Vector2(0.5, 0.5)
	gt.fill_to = Vector2(1.0, 0.5)
	gt.width = 32
	gt.height = 32
	var gr := Gradient.new()
	gr.colors = PackedColorArray([Color(1, 1, 1, 1), Color(1, 1, 1, 0)])
	gr.offsets = PackedFloat32Array([0.0, 1.0])
	gt.gradient = gr
	var m := StandardMaterial3D.new()
	m.albedo_texture = gt
	m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	m.billboard_mode = BaseMaterial3D.BILLBOARD_ENABLED
	m.albedo_color = Color(1.0, 0.96, 0.88, 0.5)
	q.material = m
	p.draw_pass_1 = q
	p.position = Vector3(0, 1.2, 0)
	cabin.add_child(p)


## A pen and a photograph: they sit still while you are heavy and float up when the engines stop.
func _build_loose_things() -> void:
	_pen = MeshInstance3D.new()
	var cm := CylinderMesh.new()
	cm.top_radius = 0.006
	cm.bottom_radius = 0.006
	cm.height = 0.14
	_pen.mesh = cm
	_pen.material_override = Kit.flat(Color(0.08, 0.09, 0.14), 0.4, 0.4)
	_pen.visible = false
	cabin.add_child(_pen)
	_photo = MeshInstance3D.new()
	var qm := BoxMesh.new()
	qm.size = Vector3(0.09, 0.125, 0.003)
	_photo.mesh = qm
	var pm := StandardMaterial3D.new()
	pm.albedo_color = Color(0.93, 0.92, 0.88)
	pm.emission_enabled = true
	pm.emission = Color(0.93, 0.92, 0.88)
	pm.emission_energy_multiplier = 0.2
	_photo.material_override = pm
	_photo.visible = false
	var lb := Label3D.new()
	lb.text = "E."
	lb.font_size = 40
	lb.pixel_size = 0.0014
	lb.modulate = Color(0.15, 0.15, 0.2)
	lb.position = Vector3(0.0, -0.02, 0.0018)
	lb.shaded = false
	_photo.add_child(lb)
	cabin.add_child(_photo)


func _build_space() -> void:
	_earth = Node3D.new()
	_earth.visible = false
	add_child(_earth)
	var es := Shader.new()
	es.code = EARTH_SHADER
	_earth_mat = ShaderMaterial.new()
	_earth_mat.shader = es
	var em := MeshInstance3D.new()
	var sm := SphereMesh.new()
	sm.radius = 1200.0
	sm.height = 2400.0
	sm.radial_segments = 256
	sm.rings = 128
	em.mesh = sm
	em.material_override = _earth_mat
	_earth.add_child(em)
	var hs := Shader.new()
	hs.code = HALO_SHADER
	_halo_mat = ShaderMaterial.new()
	_halo_mat.shader = hs
	var hm := MeshInstance3D.new()
	var hsph := SphereMesh.new()
	hsph.radius = 1232.0
	hsph.height = 2464.0
	hsph.radial_segments = 128
	hsph.rings = 64
	hm.mesh = hsph
	hm.material_override = _halo_mat
	hm.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_earth.add_child(hm)
	_earth.position = _earth_dir.normalized() * 1238.0


func _build_view() -> void:
	rig = Node3D.new()
	var b := _seat_basis(VOSS_DEG)
	rig.transform = Transform3D(b, _eye_pos(VOSS_DEG))
	add_child(rig)
	cam = Camera3D.new()
	cam.fov = 74.0
	cam.near = 0.03
	cam.far = 3000.0
	rig.add_child(cam)
	cam.make_current()


func _build_overlay() -> void:
	var layer := CanvasLayer.new()
	layer.layer = 4
	add_child(layer)
	_vignette = ColorRect.new()
	_vignette.set_anchors_preset(Control.PRESET_FULL_RECT)
	_vignette.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var sh := Shader.new()
	sh.code = VIGNETTE_SHADER
	_vig_mat = ShaderMaterial.new()
	_vig_mat.shader = sh
	_vignette.material = _vig_mat
	layer.add_child(_vignette)


# --- time -----------------------------------------------------------------------------------------------------------

func _tab(tab: Array, t: float, col: int = 1) -> float:
	if t <= float(tab[0][0]):
		return float(tab[0][col])
	for i in range(1, tab.size()):
		if t <= float(tab[i][0]):
			var a: Array = tab[i - 1]
			var b: Array = tab[i]
			var u := (t - float(a[0])) / maxf(0.0001, float(b[0]) - float(a[0]))
			return lerpf(float(a[col]), float(b[col]), u)
	return float(tab[tab.size() - 1][col])


func _locate() -> void:
	var cards_start: float = _starts[SCENES.size()]
	if _t >= cards_start:
		_scene = SCENES.size()
		_local = _t - cards_start
		_T = MECO + 30.0
		return
	_scene = 0
	for i in range(SCENES.size()):
		if _t >= float(_starts[i]):
			_scene = i
	_local = _t - float(_starts[_scene])
	var len_s: float = SCENES[_scene][0]
	_T = float(SCENES[_scene][1]) + minf(_local, len_s)


func _stamp(t: float) -> String:
	var s := int(absf(t))
	return "T%s%02d:%02d" % ["−" if t < 0.0 else "+", s / 60, s % 60]


func _clock(t: float) -> String:
	var s := int(absf(t))
	return "T%s%02d:%02d:%02d" % ["-" if t < 0.0 else "+", s / 3600, (s / 60) % 60, s % 60]


## Moves the clock to a scene and a time into it, as the screenshots do. Events before that point count as done.
func jump(scene: int, local: float) -> void:
	_t = float(_starts[scene]) + local
	_locate()
	for e in EVENTS:
		if e[0] < _scene or (e[0] == _scene and e[1] < _local):
			_fired[e[2]] = true
	if _scene > 4 or (_scene == 4 and _local > 41.0):
		_start_zero(maxf(0.0, _local - 41.0))


func _apply_shot() -> void:
	match shot_name:
		"launch_cabin":
			jump(0, 12.0)
			_aim("LINDQVIST")
		"launch_up":
			jump(0, 22.0)
			_shot_gaze = Vector2(0.0, 0.0)
			_use_shot_gaze = true
		"launch_look":
			jump(0, 29.0)
			_aim("OBI")
		"launch_ignite":
			jump(1, 27.0)
			_shot_gaze = Vector2(0.0, 0.25)
			_use_shot_gaze = true
		"launch_maxq":
			jump(2, 12.0)
			_shot_gaze = Vector2(0.0, 0.2)
			_use_shot_gaze = true
		"launch_sep":
			jump(3, 15.0)
			_aim("WINDOW")
		"launch_g":
			jump(4, 33.0)
			_shot_gaze = Vector2(0.0, 0.1)
			_use_shot_gaze = true
		"launch_zero":
			jump(4, 47.0)
			_shot_gaze = Vector2(0.0, 0.0)
			_use_shot_gaze = true
		"launch_earth":
			jump(4, 50.0)
			_aim("WINDOW")
		"launch_cmd":
			jump(4, 52.0)
			_aim("LINDQVIST")
		"launch_card":
			jump(5, 6.0 * 4 + 3.0)


func _aim(what: String) -> void:
	var p := _gaze_point(what)
	var v := _angles_to(p)
	_shot_gaze = v
	_use_shot_gaze = true


func _gaze_point(what: String) -> Vector3:
	var eye := _eye_pos(VOSS_DEG)
	match what:
		"UP":
			return eye + Vector3(0, 5, 0)
		"HATCH":
			return Vector3(0, TOP_Y + 0.2, 0)
		"WINDOW":
			return _dir(WINDOW_DEG) * WINDOW_R + Vector3(0, 2.5, 0)
		"FEET":
			return eye + _dir(VOSS_DEG) * 3.0
	if SEAT_OF.has(what):
		return _eye_pos(SEAT_OF[what]) + Vector3(0, 0.08, 0)
	return eye + Vector3(0, 5, 0)


const SEAT_OF := {"OBI": 120.0, "LINDQVIST": 240.0, "MENDES": 60.0, "ABARA": 300.0, "HOLLIS": 0.0}


## yaw and pitch (in the head's own frame) that look at a world point
func _angles_to(p: Vector3) -> Vector2:
	var l := rig.global_transform.basis.inverse() * (p - rig.global_position)
	return Vector2(atan2(-l.x, -l.z), atan2(l.y, Vector2(l.x, l.z).length()))


# The script for the camera in film and bot mode: [scene] -> [local time, what to look at]
const GAZE := [
	[[0.0, "UP"], [1.0, "HATCH"], [6.4, "LINDQVIST"], [10.2, "HATCH"], [15.4, "MENDES"], [20.5, "UP"], [28.4, "OBI"], [32.0, "HATCH"]],
	[[0.0, "HATCH"], [2.8, "LINDQVIST"], [11.5, "HATCH"], [16.0, "ABARA"], [20.0, "UP"], [36.0, "HATCH"]],
	[[0.0, "UP"], [8.0, "LINDQVIST"], [14.0, "UP"]],
	[[0.0, "UP"], [6.0, "WINDOW"], [20.0, "HATCH"]],
	[[0.0, "UP"], [11.5, "ABARA"], [16.0, "UP"], [36.0, "UP"], [41.5, "HATCH"], [44.5, "WINDOW"], [51.5, "LINDQVIST"], [57.5, "WINDOW"]],
]


func _scripted_gaze() -> Vector2:
	if _scene >= GAZE.size():
		return Vector2.ZERO
	var what := "UP"
	for e in GAZE[_scene]:
		if _local >= float(e[0]):
			what = e[1]
	return _angles_to(_gaze_point(what))


# --- the story, in order ---------------------------------------------------------------------------------------

const EVENTS := [
	[0, 1.5, "ctl_comm"], [0, 6.8, "lind_loud"], [0, 10.6, "hollis_traj"], [0, 15.6, "mendes_hr"], [0, 21.0, "voss_rec"],
	[0, 28.8, "obi_91"], [0, 32.0, "ctl_tanked"],
	[1, 0.5, "ctl_t30"], [1, 4.2, "lind_locked"], [1, 7.5, "ctl_go"], [1, 12.8, "lind_go"], [1, 17.0, "abara_here"],
	[1, 21.0, "cd10"], [1, 22.0, "cd9"], [1, 23.0, "cd8"], [1, 24.0, "cd7"], [1, 24.4, "ignite"], [1, 24.7, "ctl_mes"],
	[1, 27.0, "cd4"], [1, 28.0, "cd3"], [1, 29.0, "cd2"], [1, 30.0, "cd1"], [1, 31.0, "liftoff"],
	[1, 31.2, "ctl_liftoff"], [1, 37.0, "ctl_tower"], [1, 40.8, "lind_roll"],
	[2, 0.5, "ctl_maxq"], [2, 6.2, "ctl_throttle"], [2, 10.2, "lind_throttle"], [2, 14.5, "voss_shake"],
	[3, 4.0, "sep"], [3, 4.6, "ctl_sep"], [3, 10.6, "lind_sep"], [3, 15.5, "voss_sky"],
	[4, 3.0, "abara_2g"], [4, 15.0, "hollis_25"], [4, 24.0, "abara_3g"], [4, 31.5, "hollis_ten"], [4, 36.0, "mc5"], [4, 37.0, "mc4"], [4, 38.0, "mc3"], [4, 39.0, "mc2"], [4, 40.0, "mc1"],
	[4, 41.0, "meco"], [4, 43.5, "ctl_meco"], [4, 48.2, "lind_orbit"], [4, 52.0, "lind_years"], [4, 57.0, "voss_zero"],
]


func _say(who: String, text: String, secs: float) -> void:
	host._say(who, text, secs)


func _log(stamp: String, text: String, secs: float) -> void:
	host._log(stamp, text, secs)


## One number of a countdown, spoken on the second it belongs to, not when the queue gets to it.
func _count(text: String) -> void:
	host._say_now("LAUNCH CONTROL", text, 1.0)


func _fire(k: String) -> void:
	match k:
		"ctl_comm": _say("LAUNCH CONTROL", "MERIDIAN, Launch Control. Closeout is clear of the pad. Comm check.", 5.0)
		"lind_loud": _say("LINDQVIST", "Launch Control, MERIDIAN. Loud and clear.", 3.2)
		"hollis_traj": _say("HOLLIS", "Trajectory is loaded. The window is oh-nine-oh-two. We are not going to miss it.", 4.6)
		"mendes_hr": _say("MENDES", "All six heart rates are normal. Mine included, which I find insulting.", 4.8)
		"voss_rec": _log("VOSS  " + _stamp(_T), "Recorder on. Harness green. Pulse 91. Obi says that is normal. Obi says that about everything.", 7.5)
		"obi_91": _say("OBI", "Ninety-one is normal.", 2.6)
		"ctl_tanked": _say("LAUNCH CONTROL", "MERIDIAN, you are tanked and stable. Terminal count in one minute.", 5.0)
		"ctl_t30": _say("LAUNCH CONTROL", "T minus thirty. Crew, harness lock.", 3.4)
		"lind_locked": _say("LINDQVIST", "Harness locked.", 2.4)
		"ctl_go": _say("LAUNCH CONTROL", "Final poll complete. MERIDIAN, you are go for launch.", 4.6)
		"lind_go": _say("LINDQVIST", "Go for launch.", 2.4)
		"abara_here": _say("ABARA", "Here we go.", 2.0)
		"cd10": _count("Ten.")
		"cd9": _count("Nine.")
		"cd8": _count("Eight.")
		"cd7": _count("Seven.")
		"cd4": _count("Four.")
		"cd3": _count("Three.")
		"cd2": _count("Two.")
		"cd1": _count("One.")
		"mc5": _count("Five.")
		"mc4": _count("Four.")
		"mc3": _count("Three.")
		"mc2": _count("Two.")
		"mc1": _count("One.")
		"ctl_mes": _say("LAUNCH CONTROL", "Main engine start.", 2.4)
		"ctl_liftoff": _say("LAUNCH CONTROL", "Liftoff of MERIDIAN. Clear the tower.", 3.6)
		"ctl_tower": _say("LAUNCH CONTROL", "MERIDIAN, tower clear. Roll programme.", 3.4)
		"lind_roll": _say("LINDQVIST", "Roll programme. Copy.", 2.2)
		"ctl_maxq": _say("LAUNCH CONTROL", "MERIDIAN, approaching max-Q.", 3.4)
		"ctl_throttle": _say("LAUNCH CONTROL", "MERIDIAN, you are go at throttle up.", 3.4)
		"lind_throttle": _say("LINDQVIST", "Go at throttle up.", 2.4)
		"voss_shake": _log("VOSS  " + _stamp(_T), "My teeth are shaking. This is normal. Everyone keeps telling me it is normal.", 6.5)
		"ctl_sep": _say("LAUNCH CONTROL", "MERIDIAN, booster separation confirmed.", 3.6)
		"lind_sep": _say("LINDQVIST", "Copy separation. Core stage nominal.", 3.2)
		"voss_sky": _log("VOSS  " + _stamp(_T), "The window has gone from blue to nearly black. We are above most of the air.", 7.0)
		"abara_2g": _say("ABARA", "Two g.", 2.0)
		"hollis_25": _say("HOLLIS", "Two and a half.", 2.2)
		"abara_3g": _say("ABARA", "Three g. Holding.", 2.4)
		"hollis_ten": _say("HOLLIS", "Ten seconds to cutoff.", 2.6)
		"ctl_meco": _say("LAUNCH CONTROL", "MERIDIAN, main engine cutoff confirmed. The orbit is good.", 4.6)
		"lind_orbit": _say("LINDQVIST", "Copy cutoff. Orbit is good.", 3.2)
		"lind_years": _say("LINDQVIST", "Eight minutes thirty-one. Everything after this takes years.", 4.6)
		"voss_zero": _log("VOSS  " + _stamp(_T), "Zero g. Hollis has stopped talking, which is the best data I have.", 7.0)
		"ignite":
			if audio:
				audio.play("ignition", -3.0)
		"liftoff":
			_impulse = 1.0
			if audio:
				audio.play("clack", -8.0, 0.7)
		"sep":
			_impulse = 1.4
			if audio:
				audio.play("pyro_bang", -2.0)
		"meco":
			_impulse = 0.5
			_start_zero(0.0)
			if audio:
				audio.play("pyro_bang", -9.0, 0.6)


func _start_zero(already: float) -> void:
	_zero_t = already
	_pen.visible = true
	_photo.visible = true
	_earth.visible = true


# --- every frame ------------------------------------------------------------------------------------------------

func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventMouseMotion and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED and not (film or bot_on or _use_shot_gaze):
		var heavy := 1.0 / (1.0 + maxf(0.0, _g - 1.0) * 0.8)       # you cannot turn your head fast at 3 g
		_yaw = clampf(_yaw - event.relative.x * 0.0022 * heavy, -1.75, 1.75)
		_pitch = clampf(_pitch - event.relative.y * 0.0022 * heavy, -0.95, 1.4)


func _process(delta: float) -> void:
	if _done:
		return
	_t += delta
	_update(delta)


func _update(delta: float) -> void:
	_locate()
	var cards_start: float = _starts[SCENES.size()]
	var in_cards := _t >= cards_start

	# the story beats
	if not in_cards:
		for e in EVENTS:
			if e[0] == _scene and _local >= float(e[1]) and not _fired.has(e[2]):
				_fired[e[2]] = true
				_fire(e[2])

	# what the body feels
	_g = _tab(G_TAB, _T)
	_shake = _tab(SHAKE_TAB, _T)
	_impulse = maxf(0.0, _impulse - delta * 1.6)
	var alt := _tab(FLIGHT_TAB, _T, 1)
	var vel := _tab(FLIGHT_TAB, _T, 2)

	# the cut to black between scenes
	var f := 0.0
	if in_cards:
		f = 1.0
	else:
		var len_s: float = SCENES[_scene][0]
		if _local > len_s:
			f = 1.0
		else:
			f = clampf(1.0 - _local / (2.5 if _scene == 0 else FADE), 0.0, 1.0)
			if _scene < SCENES.size():
				f = maxf(f, clampf(1.0 - (len_s - _local) / FADE, 0.0, 1.0))
	if shot_name != "":
		f = 0.0
	host._fade.color.a = f

	# the view: the head turns (you, or the camera script), the cabin and the head shake
	var want := Vector2(_yaw, _pitch)
	if film or bot_on or _use_shot_gaze:
		want = _shot_gaze if _use_shot_gaze else _scripted_gaze()
		want = Vector2(clampf(want.x, -1.75, 1.75), clampf(want.y, -0.95, 1.4))
	var k := 1.0 - exp(-delta * (2.2 / (1.0 + maxf(0.0, _g - 1.0) * 0.6)))
	if _use_shot_gaze or delta <= 0.0:
		k = 1.0
	_ycur = lerpf(_ycur, want.x, k)
	_pcur = lerpf(_pcur, want.y, k)
	var t := _t
	var sv := Vector3(sin(t * 61.0) * 0.6 + sin(t * 37.0 + 1.3) * 0.4, sin(t * 53.0 + 0.7) * 0.6 + sin(t * 29.0) * 0.4,
		sin(t * 43.0 + 2.1) * 0.5 + sin(t * 19.0) * 0.5)
	var amp := _shake + _impulse * 0.9
	cabin.position = sv * 0.011 * amp
	cabin.rotation = Vector3(sv.y, sv.z, sv.x) * 0.0045 * amp
	var sink := clampf((_g - 1.0) * 0.012, 0.0, 0.03)
	cam.position = Vector3(sv.z, sv.x, 0) * 0.0035 * amp + Vector3(0, 0, 0)
	rig.position = _eye_pos(VOSS_DEG) + Vector3(0, -sink, 0)
	cam.rotation = Vector3(_pcur, _ycur, 0.0)
	cam.fov = 74.0 - clampf(_g - 1.0, 0.0, 2.0) * 1.5

	# g: the picture narrows and drains of colour
	_vig_mat.set_shader_parameter("amount", clampf((_g - 1.6) / 1.5, 0.0, 1.0))
	_vig_mat.set_shader_parameter("grey", clampf((_g - 2.4) / 0.8, 0.0, 1.0) * 0.9)

	# the sky, the sun, the Earth
	_update_sky(alt)
	_update_sun()
	if _zero_t >= 0.0:
		_zero_t += delta
		_float_things()
		_earth_dir = Vector3(-0.87, 0.49, 0.0).rotated(Vector3.BACK, -_zero_t * 0.012).normalized()
		_earth.position = _earth_dir * 1238.0
		_earth_mat.set_shader_parameter("spin", _zero_t * 0.004)
		var sd := Vector3(0.78, 0.30, 0.45).normalized()
		_earth_mat.set_shader_parameter("sun_dir", sd)
		_halo_mat.set_shader_parameter("sun_dir", sd)

	# telemetry on the screens
	_lbl_t -= delta
	if _lbl_t <= 0.0:
		_lbl_t = 0.1
		_lbl["clock"].text = _clock(_T)
		_lbl["alt"].text = "%.1f" % alt
		_lbl["vel"].text = "%d" % int(vel)
		_lbl["g"].text = "%.1f" % _g
		var st := "COUNTDOWN"
		if _T >= MECO:
			st = "MECO"
		elif _T >= 130.0:
			st = "CORE BURN"
		elif _T >= 124.0:
			st = "BOOSTER SEP"
		elif _T >= 50.0:
			st = "MAX-Q" if _T < 75.0 else "ASCENT"
		elif _T >= 0.0:
			st = "LIFTOFF" if _T < 12.0 else "ASCENT"
		elif _T >= -6.6:
			st = "ENGINE START"
		_lbl["status"].text = st

	# sound
	_update_audio(delta, in_cards)

	# the cards
	if in_cards:
		_tick_cards(_local)
	elif host._card_title.modulate.a > 0.0:
		host._card_title.modulate.a = 0.0
		host._card_body.modulate.a = 0.0


var _ycur := 0.0
var _pcur := 0.0


func _update_sky(alt: float) -> void:
	var e := 1.0 - smoothstep(8.0, 70.0, alt)
	var m := _pano_mat
	if m is PanoramaSkyMaterial:
		(m as PanoramaSkyMaterial).energy_multiplier = 0.5 * e
	elif m is ProceduralSkyMaterial:
		(m as ProceduralSkyMaterial).sky_energy_multiplier = e
	if alt >= 62.0 and _star_mat != null and _pano.sky_material != _star_mat:
		_pano.sky_material = _star_mat
		env.sky_rotation = Vector3.ZERO
	if _pano.sky_material == _star_mat:
		(_star_mat as PanoramaSkyMaterial).energy_multiplier = smoothstep(62.0, 110.0, alt) * 1.1
	else:
		# the vehicle pitches over: the horizon swings across the window
		env.sky_rotation = Vector3(0.9 * smoothstep(20.0, 120.0, _T), _sky_base.y + 0.01 * _T, 0.0)


func _update_sun() -> void:
	var a := Vector3(0.30, 0.93, 0.20)
	var b := Vector3(-0.25, 0.94, -0.20)
	var c := Vector3(-0.38, 0.92, 0.02)
	var d := a.lerp(b, smoothstep(40.0, 70.0, _T)).lerp(c, smoothstep(500.0, 540.0, _T)).normalized()
	var s := smoothstep(10.0, 110.0, _T)
	sun.light_color = Color(1.0, 0.72, 0.50).lerp(Color(1.0, 0.95, 0.90), s)
	sun.light_energy = lerpf(1.2, 2.4, s)
	var up := Vector3.UP if absf(d.y) < 0.98 else Vector3.BACK
	sun.transform = Transform3D(Basis.looking_at(-d, up), Vector3.ZERO)


func _float_things() -> void:
	var t := _zero_t
	_pen.position = Vector3(-1.28, 0.26, 0.10) + Vector3(0.012 * t, 0.055 * t, -0.01 * t)
	_pen.rotation = Vector3(0.4 * t, 0.2 * t, 0.9 * t)
	var t2 := maxf(0.0, t - 3.0)
	_photo.position = Vector3(-1.30, 0.24, -0.18) + Vector3(0.02 * t2, 0.05 * t2, -0.01 * t2)
	_photo.rotation = Vector3(0.1 * t2, 0.28 * t2, 0.2 * t2)


func _update_audio(delta: float, in_cards: bool) -> void:
	if audio == null:
		return
	# whoever is on the radio gets a squelch at both ends
	var sp: String = host._speaker
	if sp != _speaker_last:
		if sp == "LAUNCH CONTROL" or _speaker_last == "LAUNCH CONTROL":
			audio.play("radio_click", -14.0, 1.0, 0.05)
		_speaker_last = sp
	var rumble := _tab(RUMBLE_TAB, _T) if not in_cards else -80.0
	audio.loop_db("rumble", rumble)
	var hum := -26.0 if _T < MECO else -22.0
	if in_cards:
		hum = -30.0
	audio.loop_db("hum", hum - maxf(0.0, rumble + 20.0) * 0.5 if rumble > -20.0 else hum)
	var beacon := -80.0
	if in_cards:
		var ci := int(_local / CARD_SECS)
		if ci >= 4:
			beacon = -34.0 if ci == 4 else -24.0
	audio.loop_db("beacon", beacon)
	audio.master_db = 0.0
	# the odd creak of a big metal thing standing on its own weight
	if _T < MECO and not in_cards:
		_creak_t -= delta
		if _creak_t <= 0.0:
			_creak_t = randf_range(7.0, 12.0)
			audio.play("creak", -16.0 + _shake * 8.0, 1.0, 0.1)


func _tick_cards(local: float) -> void:
	var i := int(local / CARD_SECS)
	if i >= _cards.size():
		if local > _cards.size() * CARD_SECS + 0.5 and not _done:
			_done = true
			if bot_on:
				print("[bot] launch done")
			finished.emit()
		host._card_title.modulate.a = 0.0
		host._card_body.modulate.a = 0.0
		return
	var lt := local - float(i) * CARD_SECS
	var card: Array = _cards[i]
	host._card_title.text = card[0]
	host._card_body.text = card[1] + "\n\n" + card[2]
	var a := clampf(lt / 1.0, 0.0, 1.0) * clampf((CARD_SECS - lt) / 1.0, 0.0, 1.0)
	host._card_title.modulate.a = a
	host._card_body.modulate.a = a * clampf((lt - 0.6) / 1.0, 0.0, 1.0)
	if bot_on and not _fired.has("card" + str(i)):
		_fired["card" + str(i)] = true
		print("[bot] launch card ", card[0])


# --- shaders ------------------------------------------------------------------------------------------------------

const VIGNETTE_SHADER := """
shader_type canvas_item;
uniform sampler2D screen_tex : hint_screen_texture, filter_linear_mipmap;
uniform float amount = 0.0;
uniform float grey = 0.0;
void fragment() {
	vec2 uv = SCREEN_UV;
	vec2 c = uv - 0.5;
	c.x *= 1.6;
	float r = length(c);
	float blur = clamp((r - 0.25) * 2.4 * amount, 0.0, 1.0);
	vec3 sharp = textureLod(screen_tex, uv, 0.0).rgb;
	vec3 soft = textureLod(screen_tex, uv, 2.5).rgb;
	vec3 col = mix(sharp, soft, blur);
	float l = dot(col, vec3(0.299, 0.587, 0.114));
	col = mix(col, vec3(l), grey * clamp(r * 1.5, 0.0, 1.0));
	float dark = smoothstep(0.55 - 0.45 * amount, 0.95, r) * (0.2 + 0.8 * amount) * step(0.001, amount);
	col *= 1.0 - clamp(dark, 0.0, 1.0);
	COLOR = vec4(col, 1.0);
}
"""

const EARTH_SHADER := """
shader_type spatial;
render_mode unshaded, cull_back;
uniform vec3 sun_dir = vec3(0.78, 0.3, 0.45);
uniform float spin = 0.0;
varying vec3 ob;
float h31(vec3 p) {
	p = fract(p * 0.3183099 + vec3(0.71, 0.113, 0.419));
	p *= 17.0;
	return fract(p.x * p.y * p.z * (p.x + p.y + p.z));
}
float vn(vec3 p) {
	vec3 i = floor(p);
	vec3 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float a = mix(mix(h31(i), h31(i + vec3(1, 0, 0)), f.x), mix(h31(i + vec3(0, 1, 0)), h31(i + vec3(1, 1, 0)), f.x), f.y);
	float b = mix(mix(h31(i + vec3(0, 0, 1)), h31(i + vec3(1, 0, 1)), f.x), mix(h31(i + vec3(0, 1, 1)), h31(i + vec3(1, 1, 1)), f.x), f.y);
	return mix(a, b, f.z);
}
float fbm(vec3 p) {
	float a = 0.5;
	float s = 0.0;
	for (int i = 0; i < 6; i++) {
		s += a * vn(p);
		p = p * 2.03 + vec3(1.7, 9.2, 3.1);
		a *= 0.5;
	}
	return s;
}
void vertex() {
	float c = cos(spin);
	float s = sin(spin);
	vec3 n = normalize(VERTEX);
	ob = vec3(c * n.x + s * n.z, n.y, -s * n.x + c * n.z);
}
void fragment() {
	vec3 p = ob;
	vec3 wn = normalize((INV_VIEW_MATRIX * vec4(NORMAL, 0.0)).xyz);
	vec3 V = normalize((INV_VIEW_MATRIX * vec4(VIEW, 0.0)).xyz);
	float land_n = fbm(p * 4.6 + 3.0);
	float land = smoothstep(0.50, 0.54, land_n);
	float lat = abs(p.y);
	float ice = smoothstep(0.80, 0.92, lat + 0.07 * fbm(p * 8.0));
	vec3 ocean = mix(vec3(0.008, 0.04, 0.12), vec3(0.03, 0.13, 0.30), fbm(p * 11.0));
	float moist = fbm(p * 7.0 + 9.0);
	vec3 ground = mix(vec3(0.46, 0.38, 0.24), vec3(0.12, 0.24, 0.10), smoothstep(0.35, 0.65, moist) * (1.0 - smoothstep(0.55, 0.8, lat)));
	vec3 surf = mix(ocean, ground, land);
	surf = mix(surf, vec3(0.9, 0.93, 0.97), ice);
	float cl = smoothstep(0.58, 0.86, fbm(p * 8.0 + 17.0));
	surf = mix(surf, vec3(0.92), cl * 0.8);
	vec3 sd = normalize(sun_dir);
	float ndl = dot(wn, sd);
	float day = smoothstep(-0.05, 0.3, ndl);
	vec3 col = surf * day * 0.95;
	float glint = pow(max(dot(reflect(-sd, wn), V), 0.0), 70.0) * (1.0 - land) * (1.0 - cl) * day;
	col += vec3(1.0, 0.92, 0.8) * glint * 1.2;
	float rim = pow(1.0 - max(dot(wn, V), 0.0), 3.0);
	col += vec3(0.32, 0.55, 1.0) * rim * (0.08 + 0.9 * day);
	float lights = step(0.80, h31(floor(p * 170.0))) * land * (1.0 - ice) * (1.0 - cl) * smoothstep(0.1, -0.25, ndl);
	col += vec3(1.0, 0.72, 0.4) * lights * 0.9;
	col += surf * 0.004;
	ALBEDO = col;
}
"""

const HALO_SHADER := """
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_back;
uniform vec3 sun_dir = vec3(0.78, 0.3, 0.45);
void fragment() {
	vec3 N = normalize(NORMAL);
	vec3 V = normalize(VIEW);
	float d = clamp(dot(N, V), 0.0, 1.0);
	float b = sqrt(max(1.0 - d * d, 0.0));
	float bp = 1200.0 / 1232.0;
	float g = mix(smoothstep(0.75, bp, b), 1.0 - smoothstep(bp, 1.0, b), step(bp, b));
	vec3 wn = normalize((INV_VIEW_MATRIX * vec4(N, 0.0)).xyz);
	float lit = smoothstep(-0.45, 0.45, dot(wn, normalize(sun_dir)));
	ALBEDO = vec3(0.30, 0.55, 1.0) * g * (0.1 + 0.9 * lit) * 1.2;
	ALPHA = 1.0;
}
"""
