extends Node
## All of the game's sound. Every sound is a "slot" (a name such as "gunshot" or "step").
##
## A slot is read from res://private/audio/ first, and from res://audio/ otherwise. The public build only
## has the synthesised sounds in res://audio/. The private build (built inside the private repo) adds real
## recordings under res://private/audio/, which take over the same slots. Several variations of one slot are
## named slot_1, slot_2 ... and one is picked at random each time.

const DIRS := ["res://private/audio/", "res://audio/"]

var player: Node3D
var _cache := {}               # slot -> Array of AudioStream
var _loops := {}               # name -> AudioStreamPlayer
var _rng := RandomNumberGenerator.new()
var _t := 0.0
var _breath_t := 2.0
var _breath_out_at := -1.0
var _heart_t := 1.0
var _alarm_t := 0.0
var _gust := 0.0
var master_db := 0.0
var enabled := true
var duck_db := 0.0             # the world gets quieter while somebody speaks
var _voices: Array = []        # players of lines being spoken now
var _voice_left := 0.0         # game seconds until the last of them ends

const VOICE_BUS := "Voice"


func _ready() -> void:
	_rng.randomize()
	process_mode = Node.PROCESS_MODE_ALWAYS
	if AudioServer.get_bus_index(VOICE_BUS) < 0:
		AudioServer.add_bus()
		var i := AudioServer.bus_count - 1
		AudioServer.set_bus_name(i, VOICE_BUS)
		AudioServer.set_bus_send(i, "Master")


func _process(delta: float) -> void:
	_voice_left = maxf(0.0, _voice_left - delta)
	duck_db = move_toward(duck_db, -7.0 if _voice_left > 0.0 else 0.0, delta * (40.0 if _voice_left > 0.0 else 14.0))


## True if the slot has at least one sound in either folder.
func has_slot(slot: String) -> bool:
	return not _variants(slot).is_empty()


func _variants(slot: String) -> Array:
	if _cache.has(slot):
		return _cache[slot]
	var found: Array = []
	for dir in DIRS:
		var one: String = dir + slot + ".ogg"
		if ResourceLoader.exists(one):
			found.append(load(one))
		for i in range(1, 12):
			var p: String = dir + "%s_%d.ogg" % [slot, i]
			if not ResourceLoader.exists(p):
				break
			found.append(load(p))
		if not found.is_empty():
			break   # the first folder that has the slot wins
	_cache[slot] = found
	return found


func _pick(slot: String) -> AudioStream:
	var v := _variants(slot)
	if v.is_empty():
		return null
	return v[_rng.randi() % v.size()]


## A flat (not positioned) one-shot: gunshots, breathing, the suit's own noises. Returns the player so callers can stop it.
func play(slot: String, vol_db := 0.0, pitch := 1.0, pitch_var := 0.0) -> AudioStreamPlayer:
	if not enabled:
		return null
	var s := _pick(slot)
	if s == null:
		return null
	var p := AudioStreamPlayer.new()
	p.stream = s
	p.volume_db = vol_db + master_db
	p.pitch_scale = pitch * (1.0 + _rng.randf_range(-pitch_var, pitch_var))
	add_child(p)
	p.finished.connect(p.queue_free)
	p.play()
	return p


## A one-shot at a place in the world: a Left groaning, a bullet hitting rock.
func play_at(slot: String, pos: Vector3, vol_db := 0.0, pitch := 1.0, pitch_var := 0.0, unit_size := 7.0, max_dist := 140.0) -> AudioStreamPlayer3D:
	if not enabled:
		return null
	var s := _pick(slot)
	if s == null:
		return null
	var p := AudioStreamPlayer3D.new()
	p.stream = s
	p.volume_db = vol_db + master_db
	p.pitch_scale = pitch * (1.0 + _rng.randf_range(-pitch_var, pitch_var))
	p.unit_size = unit_size
	p.max_distance = max_dist
	p.attenuation_model = AudioStreamPlayer3D.ATTENUATION_INVERSE_DISTANCE
	add_child(p)
	p.global_position = pos
	p.finished.connect(p.queue_free)
	p.play()
	return p


func start_loop(loop_name: String, slot: String, vol_db := -20.0) -> void:
	if _loops.has(loop_name) or not enabled:
		return
	var s := _pick(slot)
	if s == null:
		return
	s = s.duplicate()
	if s is AudioStreamOggVorbis:
		s.loop = true
	elif s is AudioStreamWAV:
		s.loop_mode = AudioStreamWAV.LOOP_FORWARD
		s.loop_end = s.data.size() / (2 if s.format == AudioStreamWAV.FORMAT_16_BITS else 1)
	var p := AudioStreamPlayer.new()
	p.stream = s
	p.volume_db = vol_db
	add_child(p)
	p.play()
	p.seek(_rng.randf() * maxf(0.0, s.get_length() - 0.1))
	_loops[loop_name] = p


func loop_db(loop_name: String, vol_db: float) -> void:
	if _loops.has(loop_name):
		var p: AudioStreamPlayer = _loops[loop_name]
		p.volume_db = vol_db + master_db + duck_db


func stop_all() -> void:
	for k in _loops:
		(_loops[k] as AudioStreamPlayer).stop()
	for c in get_children():
		if c is AudioStreamPlayer or c is AudioStreamPlayer3D:
			c.stop()


## Speaks a line (a stream from voice.gd). `at` is whoever is talking: the voice then comes from their head
## (a crew node offers one through voice_anchor()). Over the radio, or in the player's own recorder, `at` is null
## and the voice is flat. Returns the player so that the caller can cut it short.
func say(stream: AudioStream, at: Node3D = null, vol_db := 0.0) -> Node:
	if not enabled or stream == null:
		return null
	var p: Node
	if at != null and at.is_inside_tree():
		var q := AudioStreamPlayer3D.new()
		q.stream = stream
		q.volume_db = vol_db + master_db
		q.unit_size = 10.0
		q.max_distance = 90.0
		q.attenuation_model = AudioStreamPlayer3D.ATTENUATION_INVERSE_DISTANCE
		q.bus = VOICE_BUS
		var host: Node3D = at.call("voice_anchor") if at.has_method("voice_anchor") else at
		host.add_child(q)
		p = q
		q.play()
	else:
		var q := AudioStreamPlayer.new()
		q.stream = stream
		q.volume_db = vol_db + master_db
		q.bus = VOICE_BUS
		add_child(q)
		p = q
		q.play()
	p.finished.connect(func() -> void:
		_voices.erase(p)
		p.queue_free())
	_voices.append(p)
	_voice_left = maxf(_voice_left, stream.get_length() + 0.2)
	return p


## Cuts every line being spoken, with a short fade so that it does not click.
func stop_voices(fade := 0.25) -> void:
	for p in _voices:
		if is_instance_valid(p):
			var tw := create_tween()
			tw.tween_property(p, "volume_db", -60.0, fade)
			tw.tween_callback(p.queue_free)
	_voices.clear()
	_voice_left = 0.0


## The small hard room of a cabin: a little reverb on everything spoken.
func set_voice_room(on: bool) -> void:
	var bus := AudioServer.get_bus_index(VOICE_BUS)
	if bus < 0:
		return
	while AudioServer.get_bus_effect_count(bus) > 0:
		AudioServer.remove_bus_effect(bus, 0)
	if on:
		var r := AudioEffectReverb.new()
		r.room_size = 0.12
		r.damping = 0.7
		r.wet = 0.07
		r.dry = 1.0
		AudioServer.add_bus_effect(bus, r)


func begin_ambience() -> void:
	start_loop("wind", "wind_loop", -16.0)
	start_loop("drone", "drone_loop", -26.0)
	start_loop("leak", "leak_loop", -80.0)
	start_loop("refill", "refill_loop", -80.0)


# --- per-frame mix ------------------------------------------------------------------------------------------

## info: moving, sprinting, o2 (0..1), suit (0..1), fear (0..1), refilling (bool), alive (bool)
func tick(delta: float, info: Dictionary) -> void:
	if not enabled:
		return
	_t += delta
	var alive: bool = info.get("alive", true)
	var sprinting: bool = info.get("sprinting", false)
	var moving: bool = info.get("moving", false)
	var o2: float = info.get("o2", 1.0)
	var suit: float = info.get("suit", 1.0)
	var fear: float = info.get("fear", 0.0)

	# wind: always there, gusting
	_gust = lerpf(_gust, 0.5 + 0.5 * sin(_t * 0.31) * sin(_t * 0.173 + 1.0), 1.0 - exp(-delta * 0.6))
	loop_db("wind", -17.0 + 5.0 * _gust)
	loop_db("drone", -27.0 + 4.0 * fear)

	# a torn suit hisses; a refill roars softly
	loop_db("leak", -80.0 if suit > 0.97 else lerpf(-34.0, -14.0, 1.0 - suit))
	loop_db("refill", -12.0 if info.get("refilling", false) else -80.0)

	if not alive:
		loop_db("wind", -30.0)
		return

	# stress: how hard you are working, how afraid you are, how little air you have
	var stress := clampf(maxf(maxf(1.0 - o2 * 1.6, fear), 0.9 if sprinting else (0.35 if moving else 0.0)), 0.0, 1.0)

	# breathing inside the helmet
	_breath_t -= delta
	if _breath_t <= 0.0:
		var period := lerpf(4.6, 1.15, stress)
		_breath_t = period
		var pitch := lerpf(0.97, 1.22, stress)
		var p := play("breath_in", lerpf(-14.0, -3.0, stress), pitch, 0.04)
		if p == null:
			_breath_out_at = -1.0
		else:
			# the out-breath starts when the in-breath ends (real recordings are longer than the synthesised ones)
			_breath_out_at = _t + p.stream.get_length() / p.pitch_scale * 0.92
	if _breath_out_at > 0.0 and _t >= _breath_out_at:
		_breath_out_at = -1.0
		play("breath_out", lerpf(-15.0, -4.0, stress), lerpf(0.97, 1.2, stress), 0.04)

	# heartbeat: only when you are frightened, spent, or nearly out of air
	var heart := clampf(maxf(1.0 - o2 * 2.4, fear * 0.9), 0.0, 1.0)
	if sprinting:
		heart = maxf(heart, 0.3)
	if heart > 0.12:
		_heart_t -= delta
		if _heart_t <= 0.0:
			# one recorded beat is a lub-dub; speed it up as the pulse rises so beats never pile up
			var clip := 0.95
			var v := _variants("heartbeat")
			if not v.is_empty():
				clip = (v[0] as AudioStream).get_length()
			var gap := lerpf(1.0, 0.55, heart)
			_heart_t = gap
			play("heartbeat", lerpf(-22.0, -5.0, heart), clampf(clip / gap, 0.9, 1.7))
	else:
		_heart_t = 0.3

	# suit alarm when air is low
	if o2 < 0.25:
		_alarm_t -= delta
		if _alarm_t <= 0.0:
			_alarm_t = lerpf(1.2, 3.2, clampf(o2 / 0.25, 0.0, 1.0))
			play("alarm", -10.0)
	else:
		_alarm_t = 0.0


# --- named events -------------------------------------------------------------------------------------------

func footstep(sprint: bool) -> void:
	play("step", -9.0 if sprint else -15.0, 1.0, 0.1)
	if sprint:
		play("gear", -20.0, 1.0, 0.15)


func landing(speed: float) -> void:
	play("drop_thud", clampf(-18.0 + speed * 2.0, -18.0, -4.0), 1.0, 0.1)


func hurt(severity: float) -> void:
	play("suit_tear", -4.0)
	play("flesh_hit", -10.0, 0.8, 0.1)
	play("tinnitus", -22.0 + 8.0 * severity)
