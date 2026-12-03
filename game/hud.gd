extends CanvasLayer
## Visor HUD: oxygen, heading, waypoint tags, log lines, interaction prompt, end screen.
## All built in code so there are no extra scene files.

const AMBER := Color(1.0, 0.74, 0.34)
const COLD := Color(0.66, 0.88, 1.0)
const RED := Color(1.0, 0.30, 0.22)

const VIGNETTE_CODE := """
shader_type canvas_item;
uniform float strength = 0.35;
uniform vec4 tint : source_color = vec4(0.0, 0.0, 0.0, 1.0);
void fragment() {
	vec2 uv = UV - 0.5;
	uv.x *= 1.35;
	float v = smoothstep(0.30, 0.85, length(uv));
	COLOR = vec4(tint.rgb, v * strength);
}
"""


## Draws the waypoint diamonds and their labels.
class Markers extends Control:
	var items: Array = []
	var font: Font

	func _draw() -> void:
		for it in items:
			var p: Vector2 = it["pos"]
			var col: Color = it["color"]
			var s := 7.0
			var pts := PackedVector2Array([p + Vector2(0, -s), p + Vector2(s, 0), p + Vector2(0, s), p + Vector2(-s, 0), p + Vector2(0, -s)])
			draw_polyline(pts, col, 1.6, true)
			draw_string(font, p + Vector2(-60, 24), it["label"], HORIZONTAL_ALIGNMENT_CENTER, 120, 14, col)


var font: Font
var root: Control
var markers: Markers
var vignette: ColorRect
var vignette_mat: ShaderMaterial
var o2_bar: ProgressBar
var o2_fill: StyleBoxFlat
var o2_label: Label
var heading_label: Label
var log_label: Label
var prompt_label: Label
var warn_label: Label
var end_dim: ColorRect
var end_title: Label
var end_body: Label
var _log_tween: Tween
var _t := 0.0
var _low := false


func _ready() -> void:
	layer = 10
	var f := SystemFont.new()
	f.font_names = PackedStringArray(["Bahnschrift", "Segoe UI", "DejaVu Sans", "Arial"])
	font = f

	root = Control.new()
	root.set_anchors_preset(Control.PRESET_FULL_RECT)
	root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(root)

	vignette = ColorRect.new()
	vignette.set_anchors_preset(Control.PRESET_FULL_RECT)
	vignette.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var sh := Shader.new()
	sh.code = VIGNETTE_CODE
	vignette_mat = ShaderMaterial.new()
	vignette_mat.shader = sh
	vignette.material = vignette_mat
	root.add_child(vignette)

	markers = Markers.new()
	markers.font = font
	markers.set_anchors_preset(Control.PRESET_FULL_RECT)
	markers.mouse_filter = Control.MOUSE_FILTER_IGNORE
	root.add_child(markers)

	# oxygen block, bottom left
	var box := VBoxContainer.new()
	box.anchor_top = 1.0
	box.anchor_bottom = 1.0
	box.offset_left = 36.0
	box.offset_top = -92.0
	box.offset_bottom = -34.0
	box.add_theme_constant_override("separation", 6)
	root.add_child(box)
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 14)
	box.add_child(row)
	var tag := _label("O2", 15, AMBER)
	row.add_child(tag)
	o2_label = _label("0:50", 15, AMBER)
	row.add_child(o2_label)
	o2_bar = ProgressBar.new()
	o2_bar.custom_minimum_size = Vector2(280, 6)
	o2_bar.show_percentage = false
	o2_bar.max_value = 1.0
	o2_bar.value = 1.0
	var bg := StyleBoxFlat.new()
	bg.bg_color = Color(1, 1, 1, 0.10)
	o2_fill = StyleBoxFlat.new()
	o2_fill.bg_color = AMBER
	o2_bar.add_theme_stylebox_override("background", bg)
	o2_bar.add_theme_stylebox_override("fill", o2_fill)
	box.add_child(o2_bar)

	# heading, top centre
	heading_label = _label("N 000", 15, COLD)
	heading_label.set_anchors_preset(Control.PRESET_CENTER_TOP)
	heading_label.anchor_left = 0.5
	heading_label.anchor_right = 0.5
	heading_label.offset_left = -80.0
	heading_label.offset_right = 80.0
	heading_label.offset_top = 26.0
	heading_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	root.add_child(heading_label)

	# low-air warning
	warn_label = _label("LOW OXYGEN", 22, RED)
	warn_label.anchor_left = 0.5
	warn_label.anchor_right = 0.5
	warn_label.offset_left = -200.0
	warn_label.offset_right = 200.0
	warn_label.offset_top = 70.0
	warn_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	warn_label.visible = false
	root.add_child(warn_label)

	# interaction prompt
	prompt_label = _label("", 18, COLD)
	prompt_label.anchor_left = 0.5
	prompt_label.anchor_right = 0.5
	prompt_label.anchor_top = 0.62
	prompt_label.anchor_bottom = 0.62
	prompt_label.offset_left = -240.0
	prompt_label.offset_right = 240.0
	prompt_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	root.add_child(prompt_label)

	# log line, bottom centre
	log_label = _label("", 17, Color(0.93, 0.93, 0.90))
	log_label.anchor_left = 0.5
	log_label.anchor_right = 0.5
	log_label.anchor_top = 1.0
	log_label.anchor_bottom = 1.0
	log_label.offset_left = -380.0
	log_label.offset_right = 380.0
	log_label.offset_top = -138.0
	log_label.offset_bottom = -58.0
	log_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	log_label.vertical_alignment = VERTICAL_ALIGNMENT_BOTTOM
	log_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	log_label.modulate.a = 0.0
	root.add_child(log_label)

	# end / death screen
	end_dim = ColorRect.new()
	end_dim.set_anchors_preset(Control.PRESET_FULL_RECT)
	end_dim.color = Color(0, 0, 0, 0.0)
	end_dim.mouse_filter = Control.MOUSE_FILTER_IGNORE
	root.add_child(end_dim)
	end_title = _label("", 34, COLD)
	end_title.set_anchors_preset(Control.PRESET_FULL_RECT)
	end_title.anchor_top = 0.38
	end_title.anchor_bottom = 0.38
	end_title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	end_title.modulate.a = 0.0
	root.add_child(end_title)
	end_body = _label("", 18, Color(0.9, 0.9, 0.88))
	end_body.anchor_left = 0.0
	end_body.anchor_right = 1.0
	end_body.anchor_top = 0.47
	end_body.anchor_bottom = 0.47
	end_body.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	end_body.modulate.a = 0.0
	root.add_child(end_body)


func _label(text: String, size: int, col: Color) -> Label:
	var l := Label.new()
	l.text = text
	l.add_theme_font_override("font", font)
	l.add_theme_font_size_override("font_size", size)
	l.add_theme_color_override("font_color", col)
	l.add_theme_color_override("font_shadow_color", Color(0, 0, 0, 0.55))
	l.add_theme_constant_override("shadow_offset_x", 1)
	l.add_theme_constant_override("shadow_offset_y", 1)
	l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	return l


func _process(delta: float) -> void:
	_t += delta
	var pulse := 0.5 + 0.5 * sin(_t * 6.0)
	if _low:
		warn_label.modulate.a = 0.35 + 0.65 * pulse
		vignette_mat.set_shader_parameter("strength", 0.55 + 0.25 * pulse)
	markers.queue_redraw()


func set_oxygen(frac: float, seconds_left: float) -> void:
	o2_bar.value = frac
	var s := maxi(0, int(ceil(seconds_left)))
	o2_label.text = "%d:%02d" % [s / 60, s % 60]
	var low := frac < 0.25
	if low != _low:
		_low = low
		warn_label.visible = low
		var col := RED if low else AMBER
		o2_fill.bg_color = col
		o2_label.add_theme_color_override("font_color", col)
		vignette_mat.set_shader_parameter("tint", Color(0.35, 0.0, 0.0, 1.0) if low else Color(0, 0, 0, 1))
		if not low:
			vignette_mat.set_shader_parameter("strength", 0.35)


func set_heading(yaw_rad: float) -> void:
	var deg := fposmod(-rad_to_deg(yaw_rad), 360.0)
	var names := ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
	heading_label.text = "%s  %03d" % [names[int(round(deg / 45.0)) % 8], int(deg)]


func set_markers(list: Array) -> void:
	markers.items = list


func set_prompt(text: String) -> void:
	prompt_label.text = text


func show_log(text: String, seconds: float = 8.0) -> void:
	log_label.text = text
	if _log_tween:
		_log_tween.kill()
	_log_tween = create_tween()
	_log_tween.tween_property(log_label, "modulate:a", 1.0, 0.8)
	_log_tween.tween_interval(seconds)
	_log_tween.tween_property(log_label, "modulate:a", 0.0, 1.5)


func show_end(title: String, body: String, col: Color) -> void:
	_low = false
	warn_label.visible = false
	markers.items = []
	markers.queue_redraw()
	set_process(false)
	end_title.text = title
	end_title.add_theme_color_override("font_color", col)
	end_body.text = body
	var tw := create_tween().set_parallel(true)
	tw.tween_property(end_dim, "color:a", 0.62, 1.6)
	tw.tween_property(end_title, "modulate:a", 1.0, 1.6)
	tw.tween_property(end_body, "modulate:a", 1.0, 2.4)
