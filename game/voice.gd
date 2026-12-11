extends RefCounted
## The spoken side of the game's dialogue.
##
## tools/make_voices.py speaks every line of dialogue and writes res://audio/voice/<key>.ogg plus
## res://voice_index.gd (each line's length and mouth movement). The key is made from the speaker and the
## words (see voice_lines.py), so a line whose words were edited has no audio until the tool is run again:
## the game then shows the subtitle alone and carries on.

const Index := preload("res://voice_index.gd")
const DIR := "res://audio/voice/"
const RATE := 25.0                 # mouth envelope samples per second, as in the index


static func key(speaker: String, text: String) -> String:
	return speaker.to_lower().replace(" ", "_") + "_" + text.md5_text().substr(0, 8)


static func has(speaker: String, text: String) -> bool:
	return Index.LINES.has(key(speaker, text))


## The audio of a line: {"stream": AudioStream, "len": seconds, "env": mouth envelope}. Empty if it has none.
static func line(speaker: String, text: String) -> Dictionary:
	var k := key(speaker, text)
	if not Index.LINES.has(k):
		return {}
	var s := load(DIR + k + ".ogg") as AudioStream
	if s == null:
		return {}
	var e: Array = Index.LINES[k]
	return {"stream": s, "len": float(e[0]), "env": String(e[1])}


## How wide the mouth is open (0 to 1), t seconds into a line's envelope.
static func mouth(env: String, t: float) -> float:
	var i := int(t * RATE)
	if i < 0 or i >= env.length():
		return 0.0
	return "0123456789abcdef".find(env[i]) / 15.0
