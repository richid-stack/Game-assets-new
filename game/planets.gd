extends RefCounted
## One entry per planet. Every planet has either aliens or zombies ("hostile").
## Numbers are tuned small on purpose for this first slice; real planets will be far bigger.

const TESSERA_4 := {
	"name": "Tessera-4",
	"gravity": 8.0,            # m/s^2 (a bit under Earth's)
	"air_seconds": 50.0,       # one full tank at walking pace
	"hostile": "zombies",      # "aliens" or "zombies"
	"hostile_name": "the Left",
	"cache_pos": Vector2(-25.0, -120.0),
	"beacon_pos": Vector2(35.0, -205.0),
	# The Left standing or lying on the route. state: "idle" (shuffling about) or "lying" (wakes when you come close,
	# when shots are fired nearby, or, with trigger "cache", when you start refilling at the supply cache).
	"enemies": [
		{"pos": Vector2(-3.0, -56.0), "state": "idle"},
		{"pos": Vector2(-14.0, -92.0), "state": "lying"},
		{"pos": Vector2(-31.0, -127.0), "state": "lying", "trigger": "cache"},
		{"pos": Vector2(-17.0, -113.0), "state": "lying", "trigger": "cache"},
		{"pos": Vector2(9.0, -158.0), "state": "idle"},
		{"pos": Vector2(2.0, -169.0), "state": "idle"},
		{"pos": Vector2(24.0, -191.0), "state": "idle"},
		{"pos": Vector2(45.0, -199.0), "state": "idle"},
	],
	"log_start": "LOG 01  Tessera-4, surface. One tank will not reach the beacon. Find the supply cache first.",
	"log_cache": "Supply cache 7. Tank full. The door was forced from outside, and the tally scratched inside stops at 41.",
	"log_beacon": "The beacon is repeating our ship's call sign. Its timestamp is eleven years old. We only just arrived.",
	"death_suit_title": "SUIT BREACHED",
	"death_suit_body": "The Left got to your air.\nPress R to try again",
	"end_title": "TESSERA-4  SIGNAL FOUND",
	"end_body": "Something out here has been listening.\nThe ones you left behind on the way will follow the sound of that signal.",
}
