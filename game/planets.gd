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
		# the one with a name tape on the chest: the story's Left (a Halcyon crew member the player knows)
		{"pos": Vector2(27.0, -196.0), "state": "idle", "patch": "VOSS E.", "named": true},
		{"pos": Vector2(45.0, -199.0), "state": "idle"},
	],
	# --- story: you are J. VOSS, engineer on MERIDIAN, the relief ship sent after HALCYON (see the story bible in the project) ---
	"player_tag": "VOSS",
	"intro": [
		"MERIDIAN   RELIEF EXPEDITION",
		"TESSERA-4   SURFACE PARTY OF ONE",
		"",
		"Ship clock     2 y 041 d since departure",
		"Home clock     7 y 118 d since departure",
		"",
		"HALCYON, the first expedition: 12 crew.",
		"Last transmission: eleven years ago.",
		"Her geologist was E. VOSS.",
		"",
		"You are J. VOSS, engineer.",
		"You asked for this seat.",
	],
	# Logs are spoken into the suit recorder. main.gd puts "VOSS  T+mm:ss" in front of each one.
	"log_start": "Surface, Tessera-4. One tank will not reach the beacon. Halcyon's supply cache is on the way: find it first.",
	"log_contact": "Contact. Halcyon crew, in uniform. No helmet, no suit, and it is walking. Keep it off my seals.",
	"log_cache": "Supply cache 7. The door was forced from outside. A tally on the wall stops at 41. Under it, twelve names: eleven struck through. The one that is not: VOSS, E.",
	"log_patch": "Visor zoom on the chest tape: VOSS, E. Geology. The same name as on my own sleeve.",
	"log_named_dead": "It is done. I did not hesitate. I will think about that later. The beacon is ahead.",
	"log_approach": "The beacon is calling a ship by name. Not Halcyon. MERIDIAN.",
	"log_beacon": "Call sign MERIDIAN. The timestamp is eleven years old. We chose that name on the pad, seven years ago.",
	"death_suit_title": "SUIT BREACHED",
	"death_suit_body": "The Left got to your air.\nPress R to try again",
	"end_title": "TESSERA-4  SIGNAL FOUND",
	"end_body": "The beacon has been calling MERIDIAN since before MERIDIAN had a name.\nHome is seven years older, and the way back costs seven more.\nE. VOSS, geology, is not coming home.\nSomething out here has been listening.",
}
