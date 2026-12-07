shader_type spatial;
// Painted or sprayed skin for the vehicle's cylinders, so they read as built things instead of smooth tubes:
// welded panel seams (a brick pattern around and up the tank), a different tone for each panel, vertical weather
// streaks, soot and dirt near the pad, and a rough sprayed-foam grain for the orange tank. Everything is worked out
// from the mesh's own coordinates (every cylinder stands on its own y axis), so it needs no texture files.
//
// Detail fades out with distance: seams thinner than a pixel would only shimmer.

uniform vec3 paint : source_color = vec3(0.90, 0.90, 0.88);
uniform float base_roughness = 0.42;
uniform float panel_h = 3.0;          // metres between the rings of welds
uniform float panel_w = 3.0;          // metres between the vertical welds
uniform float seams = 1.0;            // 0 turns the panel seams off
uniform float grime = 0.6;            // weather streaks and dirt
uniform float foam = 0.0;             // 1 = sprayed foam (orange tank)
uniform float pad_y = 0.0;            // world height of the ground the vehicle stands on

varying vec3 lp;
varying vec3 wp;

float hash31(vec3 p) {
	p = fract(p * 0.3183099 + vec3(0.71, 0.113, 0.419));
	p *= 17.0;
	return fract(p.x * p.y * p.z * (p.x + p.y + p.z));
}

float vnoise(vec3 p) {
	vec3 i = floor(p);
	vec3 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float a = mix(mix(hash31(i), hash31(i + vec3(1, 0, 0)), f.x), mix(hash31(i + vec3(0, 1, 0)), hash31(i + vec3(1, 1, 0)), f.x), f.y);
	float b = mix(mix(hash31(i + vec3(0, 0, 1)), hash31(i + vec3(1, 0, 1)), f.x), mix(hash31(i + vec3(0, 1, 1)), hash31(i + vec3(1, 1, 1)), f.x), f.y);
	return mix(a, b, f.z);
}

void vertex() {
	lp = VERTEX;
	wp = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	float dist = length(VERTEX);
	float fade = 1.0 - smoothstep(40.0, 120.0, dist);

	// distance to the nearest weld, in metres
	float r = max(length(lp.xz), 0.5);
	float ang = atan(-lp.z, -lp.x);                      // the wrap-around seam of atan sits on the +x side, out of sight
	float n = max(3.0, floor(6.2831853 * r / panel_w + 0.5));
	float ring = floor(lp.y / panel_h);
	float stagger = 0.5 * mod(ring, 2.0);
	float u = ang / 6.2831853 * n + stagger;
	float v = lp.y / panel_h;
	float du = min(fract(u), 1.0 - fract(u)) * (6.2831853 * r / n);
	float dv = min(fract(v), 1.0 - fract(v)) * panel_h;
	float d = min(du, dv);
	float pw = max(fwidth(d), 0.0005);
	float weld = (1.0 - smoothstep(0.006, 0.006 + pw * 1.5, d)) * seams * fade;
	float groove = (1.0 - smoothstep(0.012, 0.012 + pw * 2.0, d)) * seams * fade;

	// a slightly different tone per panel
	vec3 cell = vec3(floor(u), ring, 0.0);
	float tone = hash31(cell + vec3(3.0, 7.0, 1.0));

	vec3 col = paint * (0.965 + 0.05 * tone);

	// weather: long vertical streaks, strongest on the sides that face the sun
	float streak = vnoise(vec3(lp.x * 2.3, lp.y * 0.07, lp.z * 2.3));
	float streak2 = vnoise(vec3(lp.x * 7.0, lp.y * 0.25, lp.z * 7.0));
	float wet = smoothstep(0.52, 0.85, streak * 0.7 + streak2 * 0.3);
	col *= 1.0 - grime * 0.32 * wet * fade;

	// soot and dirt near the pad, fading out up the tank
	float height = wp.y - pad_y;
	float low = 1.0 - smoothstep(0.0, 14.0, height);
	float soot = low * (0.45 + 0.55 * vnoise(vec3(lp.x * 1.3, lp.y * 0.4, lp.z * 1.3)));
	col *= 1.0 - grime * 0.45 * soot;

	float rough = base_roughness + 0.18 * wet + 0.25 * soot;
	float h = -0.0025 * groove;                          // the weld grooves, in metres

	if (foam > 0.5) {
		float g1 = vnoise(lp * 9.0);
		float g2 = vnoise(lp * 31.0);
		float grain = g1 * 0.6 + g2 * 0.4;
		col *= 0.80 + 0.40 * grain;
		rough = 0.92;
		h += 0.004 * (g2 - 0.5) * fade;
	}
	col = mix(col, col * 0.45, weld * 0.6);

	ALBEDO = col;
	ROUGHNESS = clamp(rough + weld * 0.2, 0.05, 1.0);
	METALLIC = 0.0;
	SPECULAR = 0.5;

	// bump from the height above, by screen-space derivatives
	vec3 dpdx = dFdx(VERTEX);
	vec3 dpdy = dFdy(VERTEX);
	float dhx = dFdx(h);
	float dhy = dFdy(h);
	vec3 r1 = cross(dpdy, NORMAL);
	vec3 r2 = cross(NORMAL, dpdx);
	float det = dot(dpdx, r1);
	if (abs(det) > 1e-12) {
		vec3 grad = sign(det) * (dhx * r1 + dhy * r2);
		NORMAL = normalize(abs(det) * NORMAL - grad);
	}
}
