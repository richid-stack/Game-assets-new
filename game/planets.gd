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
	"log_start": "LOG 01  Tessera-4, surface. One tank will not reach the beacon. Find the supply cache first.",
	"log_cache": "Supply cache 7. Tank full. The door was forced from outside, and the tally scratched inside stops at 41.",
	"log_beacon": "The beacon is repeating our ship's call sign. Its timestamp is eleven years old. We only just arrived.",
	"end_title": "TESSERA-4  SIGNAL FOUND",
	"end_body": "Something out here has been listening.\nThe Left have not come yet.",
}
