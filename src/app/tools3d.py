"""
Nyvorra's 3D maker: the AI writes an OpenSCAD design, OpenSCAD turns it into an STL you can 3D print.
OpenSCAD (about 22 MB) downloads itself the first time 3D is used.
"""
from __future__ import annotations

import io
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

import httpx

IS_WIN = os.name == "nt"
IS_MAC = sys.platform == "darwin"
NO_WINDOW = 0x08000000 if IS_WIN else 0
OPENSCAD_ZIP = "https://github.com/openscad/openscad/releases/download/openscad-2021.01/OpenSCAD-2021.01-x86-64.zip"
# Mac: the newer "snapshot" builds run natively on Apple chips. Their names change, so read the current one first.
MAC_SNAPSHOT_LIST = "https://files.openscad.org/snapshots/.snapshot_macos.js"
MAC_SNAPSHOT_URL = "https://files.openscad.org/snapshots/OpenSCAD-{v}.dmg"
MAC_SNAPSHOT_KNOWN = "2026.09.29"
MAC_RELEASE_DMG = "https://github.com/openscad/openscad/releases/download/openscad-2021.01/OpenSCAD-2021.01.dmg"

LANGUAGE_RULES = """How the OpenSCAD language works (it is NOT like Python or JavaScript, and models often get this wrong):
- Shapes are not values. NEVER store a shape in a variable: `body = cube(10);`, `x = translate(...) ...;`
  and `d = difference() { a; b; };` are all errors. Variables only hold numbers, vectors, strings and
  true/false. To name or reuse a shape, write a module and call it with parentheses:
      module body() { difference() { cube([40, 20, 10]); translate([2, 2, 2]) cube([36, 16, 10]); } }
      body();
- A variable gets ONE value. No `x = x + 1`, no `+=`, no `++`.
- Functions are one expression: `function half(v) = v / 2;` No { } and no `return` in functions.
- Write && || ! (never and / or / not). End every statement with ;
- Only plain ASCII characters in the code. No degree signs, multiplication signs, or curly quotes.
- Loops: `for (i = [0 : 3])` or `for (p = [[0, 0], [5, 5]])`. if / else can choose between shapes.
- Draw the final model at the end of the file by calling your modules."""

# Ready-made, tested parts. Nyvorra adds this file to every design before building it, so the AI only has to
# pick a part and its settings instead of inventing the shape (that's where designs used to go wrong).
LIBRARY = r'''// ---------------------------------------------------------------- Nyvorra parts (built in)
// Everything here sits on z = 0 and is centred on x = 0, y = 0. Vehicles face +X.

// A box with all edges rounded (r = edge radius).
module orbit_rounded_box(size, r = 2) {
    rr = max(0.05, min(r, min(size) / 2 - 0.05));
    hull() for (x = [-1, 1], y = [-1, 1], z = [0, 1])
        translate([x * (size[0] / 2 - rr), y * (size[1] / 2 - rr), z == 0 ? rr : size[2] - rr]) sphere(r = rr);
}

// A box with rounded corners seen from above, flat top and bottom (prints well).
module orbit_rounded_slab(size, r = 2) {
    rr = max(0.05, min(r, min(size[0], size[1]) / 2 - 0.05));
    linear_extrude(height = size[2]) offset(r = rr) square([size[0] - 2 * rr, size[1] - 2 * rr], center = true);
}

// A wheel: tyre, rim with spokes, and a hub. The axle runs along Y. Centred on the origin.
module orbit_wheel(d = 24, w = 10, spokes = 5) {
    rim = d * 0.62;
    dip = min(1.2, w * 0.15);
    rotate([90, 0, 0]) {
        difference() {
            hull() {
                cylinder(d = d - w * 0.35, h = w, center = true);
                cylinder(d = d, h = w * 0.6, center = true);
            }
            for (s = [-1, 1]) translate([0, 0, s * w / 2]) cylinder(d = rim, h = dip * 2, center = true);
        }
        for (s = [-1, 1]) for (i = [0 : spokes - 1])
            rotate([0, 0, i * 360 / spokes]) translate([rim * 0.22, 0, s * (w / 2 - dip / 2)])
                cube([rim * 0.44, max(1.4, d * 0.07), dip], center = true);
        cylinder(d = d * 0.24, h = w + 0.6, center = true);
    }
}

// Side shapes of the car bodies: [x, z] as fractions of the body length and height.
function _orbit_car_profile(style) =
    style == "sports" ? [[-0.5, 0], [0.5, 0], [0.5, 0.3], [0.45, 0.4], [0.14, 0.46], [-0.04, 0.93], [-0.24, 0.95], [-0.4, 0.62], [-0.5, 0.56]] :
    style == "race"   ? [[-0.5, 0], [0.5, 0], [0.5, 0.22], [0.36, 0.36], [0.06, 0.44], [-0.08, 0.86], [-0.22, 0.88], [-0.36, 0.56], [-0.5, 0.52]] :
    style == "rally"  ? [[-0.5, 0], [0.5, 0], [0.5, 0.4], [0.42, 0.5], [0.2, 0.54], [0.04, 0.95], [-0.36, 0.97], [-0.47, 0.72], [-0.5, 0.48]] :
    style == "jeep"   ? [[-0.5, 0], [0.5, 0], [0.5, 0.5], [0.26, 0.53], [0.19, 0.97], [-0.44, 0.97], [-0.5, 0.94]] :
    style == "truck"  ? [[-0.5, 0], [0.5, 0], [0.5, 0.46], [0.32, 0.52], [0.21, 0.95], [-0.06, 0.97], [-0.08, 0.55], [-0.5, 0.55]] :
    style == "van"    ? [[-0.5, 0], [0.5, 0], [0.5, 0.42], [0.42, 0.55], [0.32, 0.96], [-0.5, 0.97]] :
                        [[-0.5, 0], [0.5, 0], [0.5, 0.4], [0.42, 0.5], [0.2, 0.53], [0.05, 0.94], [-0.3, 0.97], [-0.45, 0.68], [-0.5, 0.52]];

// Where the side windows go: [x from, x to, z from, z to] as fractions.
function _orbit_car_window(style) =
    style == "sports" ? [-0.32, 0.06, 0.6, 0.86] :
    style == "race"   ? [-0.3, 0.0, 0.56, 0.8] :
    style == "rally"  ? [-0.38, 0.12, 0.62, 0.88] :
    style == "jeep"   ? [-0.4, 0.15, 0.62, 0.9] :
    style == "truck"  ? [-0.04, 0.24, 0.62, 0.88] :
    style == "van"    ? [-0.42, 0.3, 0.62, 0.9] :
                        [-0.36, 0.14, 0.6, 0.87];

// A toy car in one piece, wheels joined to the body by axles. Faces +X, wheels touch z = 0.
//   style: "sports", "race", "rally", "family", "jeep", "truck" (pickup) or "van"
//   length in mm; width, height and wheel size follow from it unless you set them.
//   spoiler / roof_rack / bull_bar / spare_wheel: true or false (each style has its own default)
module orbit_car(length = 120, style = "sports", width = 0, height = 0, wheel_d = 0,
           spoiler = undef, roof_rack = undef, bull_bar = undef, spare_wheel = undef) {
    L = length;
    tall = style == "jeep" || style == "truck" || style == "van";
    W = width > 0 ? width : L * (tall ? 0.46 : 0.44);
    wd = wheel_d > 0 ? wheel_d : L * (style == "jeep" ? 0.32 : style == "rally" || style == "truck" ? 0.28 : 0.24);
    ww = W * (style == "race" || style == "jeep" ? 0.24 : 0.2);
    clear = wd * (style == "rally" || style == "jeep" || style == "truck" ? 0.4 : 0.26);
    H = height > 0 ? height : L * (style == "race" ? 0.27 : style == "sports" ? 0.3 : tall ? 0.46 : 0.38);
    Hb = H - clear;
    wb = L * (style == "van" ? 0.66 : 0.6);
    belt = style == "jeep" || style == "van" ? 0.6 : 0.55;
    r = min(W, Hb) * 0.12;
    pts = _orbit_car_profile(style);
    win = _orbit_car_window(style);
    do_spoiler = spoiler == undef ? (style == "sports" || style == "race" || style == "rally") : spoiler;
    do_rack = roof_rack == undef ? (style == "rally" || style == "jeep") : roof_rack;
    do_bar = bull_bar == undef ? (style == "jeep" || style == "rally") : bull_bar;
    do_spare = spare_wheel == undef ? style == "jeep" : spare_wheel;
    sidew = W / 2;

    module side_shape(fr = 0) offset(r = r) offset(delta = -r - fr) polygon([for (p = pts) [p[0] * L, p[1] * Hb]]);
    module shell(w) translate([0, 0, clear]) rotate([90, 0, 0]) linear_extrude(height = w, center = true) side_shape();
    module plan(w, h) translate([0, 0, -1]) linear_extrude(height = h + 2)
        offset(r = w * 0.2) offset(delta = -w * 0.2) square([L, w], center = true);

    difference() {
        union() {
            // lower body: full width, up to the belt line
            intersection() {
                shell(W);
                plan(W, H);
                translate([-L, -W, 0]) cube([2 * L, 2 * W, clear + Hb * belt]);
            }
            // cabin: a bit narrower, above the belt line, with rounded roof edges
            intersection() {
                shell(W * 0.86);
                plan(W * 0.86, H);
                translate([-L, -W, clear + Hb * belt - 0.01]) cube([2 * L, 2 * W, H]);
                rotate([90, 0, 90]) linear_extrude(height = 2 * L, center = true)
                    offset(r = W * 0.13) offset(delta = -W * 0.13) translate([-W * 0.43, -H]) square([W * 0.86, 2 * H]);
            }
            // headlights and tail lights
            for (s = [-1, 1]) {
                translate([L / 2 - 1, s * W * 0.3, clear + Hb * 0.22]) rotate([0, 90, 0]) orbit_rounded_slab([Hb * 0.13, W * 0.18, 1.6], 1);
                translate([-L / 2 - 0.6, s * W * 0.32, clear + Hb * 0.34]) rotate([0, 90, 0]) orbit_rounded_slab([Hb * 0.1, W * 0.16, 1.6], 0.8);
            }
            if (do_spoiler) {
                sx = -L * 0.44;
                top = clear + Hb * ((style == "race" ? 0.52 : 0.56) + 0.24);
                for (s = [-1, 1]) translate([sx, s * W * 0.3, clear + Hb * 0.4]) cylinder(d = 3, h = top - (clear + Hb * 0.4));
                translate([sx, 0, top]) orbit_rounded_slab([L * 0.1, W * 0.94, 2.4], 1);
            }
            if (do_rack) {
                rz = clear + Hb * 0.97;
                for (s = [-1, 1]) translate([-L * 0.09 - (style == "jeep" ? L * 0.04 : 0), s * W * 0.32, rz - 0.5])
                    rotate([0, 90, 0]) cylinder(d = 2.4, h = L * 0.36, center = true);
                for (x = [-0.24, -0.09, 0.06]) translate([L * x - (style == "jeep" ? L * 0.04 : 0), 0, rz + 0.3])
                    rotate([90, 0, 0]) cylinder(d = 2.2, h = W * 0.66, center = true);
            }
            if (do_bar) {
                bx = L / 2 + 2.5;
                for (s = [-1, 1]) translate([bx, s * W * 0.28, clear * 0.6]) cylinder(d = 3, h = Hb * 0.5 + clear * 0.4);
                translate([bx, 0, clear + Hb * 0.48]) rotate([90, 0, 0]) cylinder(d = 3, h = W * 0.62, center = true);
                translate([bx, 0, clear + Hb * 0.05]) rotate([90, 0, 0]) cylinder(d = 3, h = W * 0.62, center = true);
                for (zz = [0.05, 0.5]) translate([(L / 2 + bx) / 2 - 1, 0, clear + Hb * zz]) cube([bx - L / 2 + 4, W * 0.5, 3], center = true);
            }
            if (do_spare) translate([-L / 2 - wd * 0.14 + 2.5, 0, clear + Hb * 0.55]) rotate([0, 0, 90]) orbit_wheel(wd * 0.9, wd * 0.28);
        }
        // wheel arches, only at the sides so the middle of the body stays solid
        for (x = [-wb / 2, wb / 2], s = [-1, 1])
            translate([x, s * (sidew - ww / 2), wd / 2]) rotate([90, 0, 0]) cylinder(d = wd * 1.16, h = ww * 1.6, center = true);
        // windows, cut right through so you can see inside (a pillar in the middle on longer cabins)
        intersection() {
            translate([0, 0, clear]) rotate([90, 0, 0]) linear_extrude(height = 2 * W, center = true) side_shape(fr = 1.8);
            union() {
                pillar = (style == "sports" || style == "race" || style == "truck") ? 0 : max(2.4, L * 0.025);
                mid = (win[0] + win[1]) / 2 * L;
                translate([L * win[0], -W, clear + Hb * win[2]]) cube([mid - pillar / 2 - L * win[0], 2 * W, Hb * (win[3] - win[2])]);
                translate([mid + pillar / 2, -W, clear + Hb * win[2]]) cube([L * win[1] - mid - pillar / 2, 2 * W, Hb * (win[3] - win[2])]);
            }
        }
        // door lines
        for (s = [-1, 1], x = [win[0] + 0.02, (win[0] + win[1]) / 2 + 0.01])
            if (style != "race") translate([L * x, s * W / 2 - 0.8, clear + Hb * 0.08]) cube([0.9, 1.6, Hb * (belt - 0.1)]);
        // grille
        if (tall || style == "family" || style == "rally")
            for (z = [0.12, 0.2, 0.28]) translate([L / 2, 0, clear + Hb * z]) cube([2, W * 0.36, Hb * 0.035], center = true);
        // pickup bed
        if (style == "truck") translate([-L * 0.29, 0, clear + Hb * 0.28]) orbit_rounded_slab([L * 0.38, W * 0.78, Hb], 2);
    }
    for (x = [-wb / 2, wb / 2], s = [-1, 1])
        translate([x, s * (sidew - ww / 2 + 0.4), wd / 2]) orbit_wheel(wd, ww);
    // axles hold the wheels on
    for (x = [-wb / 2, wb / 2]) translate([x, 0, wd / 2]) rotate([90, 0, 0]) cylinder(d = wd * 0.3, h = W - ww * 0.6, center = true);
}

// A toy plane resting on its wheels. Faces +X. wing_span defaults to the length.
module orbit_plane(length = 120, wing_span = 0, style = "jet") {
    L = length; S = wing_span > 0 ? wing_span : L * (style == "jet" ? 0.85 : 1.1);
    d = L * 0.14;                      // body thickness
    zc = d * 0.95;                     // body centre height
    // body: a stretched round tube with a pointed nose and a tapered tail
    hull() {
        translate([L * 0.22, 0, zc]) scale([L * 0.28 / d, 1, 1]) sphere(d = d);
        translate([-L * 0.1, 0, zc]) rotate([0, 90, 0]) cylinder(d = d, h = L * 0.05, center = true);
    }
    hull() {
        translate([-L * 0.1, 0, zc]) rotate([0, 90, 0]) cylinder(d = d, h = L * 0.05, center = true);
        translate([-L * 0.48, 0, zc + d * 0.25]) rotate([0, 90, 0]) cylinder(d = d * 0.35, h = 1, center = true);
    }
    // cockpit
    translate([L * 0.2, 0, zc + d * 0.25]) scale([2.2, 1, 0.8]) sphere(d = d * 0.7);
    // wings, swept back on jets
    sweep = style == "jet" ? L * 0.18 : 0;
    translate([0, 0, zc - d * 0.15]) linear_extrude(height = max(2.4, d * 0.18))
        polygon([[L * 0.12, 0], [L * 0.12 - sweep - L * 0.05, S / 2], [-sweep - L * 0.12, S / 2], [-L * 0.14, 0],
                 [-sweep - L * 0.12, -S / 2], [L * 0.12 - sweep - L * 0.05, -S / 2]]);
    // tail fin and tail wings
    translate([-L * 0.44, 0, zc]) rotate([90, 0, 0]) linear_extrude(height = max(2, d * 0.14), center = true)
        polygon([[0, 0], [L * 0.14, 0], [L * 0.02, d * 1.5], [-L * 0.05, d * 1.5]]);
    translate([-L * 0.46, 0, zc + d * 0.15]) linear_extrude(height = 2.2)
        polygon([[0, -S * 0.2], [L * 0.1, -S * 0.04], [L * 0.1, S * 0.04], [0, S * 0.2]]);
    // landing gear
    for (p = [[L * 0.3, 0], [-L * 0.05, d * 0.9], [-L * 0.05, -d * 0.9]]) {
        translate([p[0], p[1], d * 0.25]) cylinder(d = max(2.4, d * 0.18), h = zc - d * 0.25);
        translate([p[0], p[1], d * 0.25]) rotate([90, 0, 0]) cylinder(d = d * 0.5, h = max(2.4, d * 0.22), center = true);
    }
}

// A rocket standing on its fins. height in mm.
module orbit_rocket(height = 120, fins = 4) {
    H = height; d = H * 0.2;
    translate([0, 0, H * 0.08]) cylinder(d = d, h = H * 0.62);
    translate([0, 0, H * 0.7]) cylinder(d1 = d, d2 = 0, h = H * 0.3);
    translate([0, 0, H * 0.02]) cylinder(d1 = d * 0.6, d2 = d, h = H * 0.06);
    for (i = [0 : fins - 1]) rotate([0, 0, i * 360 / fins])
        translate([0, -1.2, 0]) rotate([90, 0, 0]) linear_extrude(height = 2.4, center = true)
            polygon([[d * 0.3, H * 0.08], [d * 0.95, 0], [d * 0.95, H * 0.06], [d * 0.45, H * 0.32], [d * 0.3, H * 0.32]]);
    for (z = [0.45, 0.58]) translate([0, 0, H * z]) rotate([90, 0, 0]) cylinder(d = d * 0.32, h = d * 1.04, center = true);  // windows
}

// A keychain tag with raised text and a ring hole. Lies flat.
module orbit_keychain(text = "NYVORRA", length = 60, height = 20, thickness = 3) {
    difference() {
        union() {
            orbit_rounded_slab([length, height, thickness], height * 0.3);
            translate([-length / 2, 0, 0]) cylinder(d = height * 0.7, h = thickness);
        }
        translate([-length / 2, 0, -1]) cylinder(d = height * 0.32, h = thickness + 2);
    }
    translate([height * 0.12, 0, thickness - 0.01]) linear_extrude(height = 1.6)
        text(text, size = height * 0.45, halign = "center", valign = "center", font = "Liberation Sans:style=Bold");
}

// A phone stand that holds a phone at `angle` degrees from flat (60 is comfortable).
module orbit_phone_stand(angle = 60, width = 80, phone_thickness = 12) {
    t = 4; x0 = 18; lean = tan(90 - angle);
    translate([-4, 0, 0]) orbit_rounded_slab([92, width, t], 6);                                   // base
    translate([x0, 0, 0]) rotate([0, -(90 - angle), 0]) translate([0, -width / 2, 0]) cube([t, width, 100]);   // back rest
    translate([x0 + phone_thickness + t, -width / 2, 0]) cube([t, width, 14]);               // lip holds the phone
    hull() {                                                                                   // brace behind
        translate([x0 - 45 * lean - 26, -width * 0.15, 0]) cube([4, width * 0.3, t]);
        translate([x0 - 45 * lean - 1, -width * 0.15, 45]) cube([3, width * 0.3, 3]);
    }
}
// ---------------------------------------------------------------- end of Nyvorra parts
'''

PARTS_DOC = """Nyvorra has ready-made parts that always look right and print in one piece. ALWAYS use them for these
things instead of building them yourself (they are already in the file, don't define them again):
  orbit_car(length = 120, style = "sports", width = 0, height = 0, wheel_d = 0,
            spoiler = undef, roof_rack = undef, bull_bar = undef, spare_wheel = undef)
      style: "sports", "race", "rally", "family", "jeep", "truck" (a pickup) or "van".
      0 or undef means "pick a good value". spoiler/roof_rack/bull_bar/spare_wheel: true or false.
  orbit_plane(length = 120, wing_span = 0, style = "jet")        style: "jet" or "prop"
  orbit_rocket(height = 120, fins = 4)
  orbit_keychain(text = "NYVORRA", length = 60, height = 20, thickness = 3)
  orbit_phone_stand(angle = 60, width = 80, phone_thickness = 12)
  orbit_wheel(d = 24, w = 10, spokes = 5)            a wheel with its axle along Y, centred on the origin
  orbit_rounded_box([x, y, z], r)   orbit_rounded_slab([x, y, z], r)   centred on x and y, from z = 0 up
Vehicles face +X, sit on z = 0 and are centred on x = 0, y = 0. To add something (a number on the roof,
a driver, a flag), union() it with the part and make it overlap the part by at least 1 mm. To change the
look, change the settings (style, sizes, true/false options) rather than rebuilding the vehicle.
Examples:
  orbit_car(130, "rally");
  union() { orbit_car(120, "sports", spoiler = false);
            translate([-10, 0, 33]) linear_extrude(1.5) text("7", size = 14, halign = "center", valign = "center"); }
  orbit_car(140, "jeep", wheel_d = 50);          // monster wheels"""

SCAD_SYSTEM = """You design 3D-printable models in OpenSCAD 2021.01, for a normal home FDM 3D printer.

What to make:
- The request may have typos or be short (for example "a cta" means a cat). Work out the most likely
  thing they meant and make that. Never swap in a different object like a plain box.
- Animals, people and characters: make a cute, chunky toy figure out of spheres, scaled spheres,
  cylinders and hull() (body, head, legs, ears, tail, eyes as small bumps), standing on its legs or on a
  small flat base so it prints without falling over.
- Add a little real detail so it looks like the thing (grooves, rims, windows, panel lines, ears)
  without making it fragile.

Printing rules:
- Units are millimetres. Put the main sizes in named variables at the top so they're easy to change.
  If no size is given, make it about 60 to 100 mm across.
- The model sits flat on the build plate: its lowest point is at z = 0, centred on x = 0, y = 0.
- Everything in one piece is joined together (no floating bits). Walls at least 1.6 mm, small pins at
  least 3 mm.
- Avoid overhangs steeper than 45 degrees where you can (chamfer instead of flat overhangs).
- If the object has separate parts (wheels on axles, a lid), lay them next to each other on the plate,
  10 mm apart, each flat on z = 0, with 0.3 mm clearance where parts fit together.
- Curves: set $fn = 64 at the top. Never use minkowski() (too slow). Keep it quick to render.
- Only built-in OpenSCAD: cube, sphere, cylinder, polyhedron, polygon, circle, square, text,
  linear_extrude, rotate_extrude, hull, union, difference, intersection, translate, rotate, scale,
  mirror, offset, for loops and modules. No include or use statements, no libraries.

""" + LANGUAGE_RULES + """

""" + PARTS_DOC + """

Reply with one short sentence about the model, then the WHOLE file in one ```openscad code block.
When asked for a change, send the complete updated file again."""

FIX_SYSTEM = """You fix OpenSCAD files so they build in OpenSCAD 2021.01. Nyvorra's ready-made parts
(orbit_car, orbit_plane, orbit_rocket, orbit_keychain, orbit_phone_stand, orbit_wheel, orbit_rounded_box,
orbit_rounded_slab) are already available; keep using them, don't define them again.
Reply with ONLY the complete fixed file in one ```openscad code block.
Keep the same object, sizes and look, but change the code as much as you need to make it valid. For
example, turn shapes stored in variables into modules. Only built-in OpenSCAD, no libraries.

""" + LANGUAGE_RULES

FENCE = re.compile(r"```[ \t]*([\w+-]*)[ \t]*\n(.*?)(?:```|\Z)", re.S)


def extract_scad(text: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    blocks = [(lang.lower(), body) for lang, body in FENCE.findall(text)]
    scad = [b for lang, b in blocks if lang in ("openscad", "scad")]
    if not scad:
        scad = [b for lang, b in blocks if lang in ("", "c", "cpp", "text")]
    code = max(scad, key=len) if scad else (max((b for _, b in blocks), key=len) if blocks else text)
    return code.strip("\n") + "\n"


def last_design(messages: list[dict]) -> str | None:
    for m in reversed(messages):
        if m.get("role") != "assistant":
            continue
        for lang, body in FENCE.findall(m.get("content") or ""):
            if lang.lower() in ("openscad", "scad"):
                return body.strip("\n") + "\n"
    return None


def design_messages(ask: str, previous: str | None) -> list[dict]:
    if previous:
        user = (f"Here is the current design:\n```openscad\n{previous}```\n\n"
                f"Change it like this: {ask}\nSend the complete updated file.")
    else:
        user = f"Design this as a 3D-printable model: {ask}"
    return [{"role": "system", "content": SCAD_SYSTEM}, {"role": "user", "content": user}]


SHAPES = ("cube|sphere|cylinder|polyhedron|polygon|circle|square|text|translate|rotate|scale|mirror|resize|"
          "color|offset|hull|union|difference|intersection|minkowski|linear_extrude|rotate_extrude|multmatrix|"
          "projection|import|surface|children")


def _code_only(code: str) -> list[str]:
    """The code with comments and strings blanked out (line numbers kept), so checks don't trip on them."""
    out, i, n = [], 0, len(code)
    while i < n:
        c = code[i]
        if code.startswith("//", i):
            j = code.find("\n", i)
            i = n if j < 0 else j
        elif code.startswith("/*", i):
            j = code.find("*/", i + 2)
            j = n if j < 0 else j + 2
            out.append("\n" * code.count("\n", i, j))
            i = j
        elif c == '"':
            j = i + 1
            while j < n and code[j] != '"' and code[j] != "\n":
                j += 2 if code[j] == "\\" else 1
            out.append('""')
            i = j + 1
        else:
            out.append(c)
            i += 1
    return "".join(out).split("\n")


def lint(code: str) -> list[tuple[int, str]]:
    """Common mistakes AI models make in OpenSCAD, as (line number, plain explanation)."""
    found: list[tuple[int, str]] = []
    seen: set[str] = set()
    shape_vars: set[str] = set()

    def add(n, kind, text):
        if kind not in seen:
            seen.add(kind)
            found.append((n, text))

    lines = _code_only(code)
    for n, ln in enumerate(lines, 1):
        m = re.match(rf"\s*([A-Za-z_]\w*)\s*=\s*({SHAPES})\b\s*\(", ln)
        if m:
            shape_vars.add(m.group(1))
            add(n, "shapevar", f"`{m.group(1)} = {m.group(2)}(...)` stores a shape in a variable, which OpenSCAD can't "
                               f"do. Make it a module (module {m.group(1)}() {{ ... }}) and draw it with "
                               f"{m.group(1)}(); everywhere it's used.")
        m = re.match(r"\s*([A-Za-z_]\w*)\s*;\s*$", ln)
        if m and m.group(1) not in ("else",):
            add(n, "bare", f"`{m.group(1)};` on its own isn't a shape. If it's meant to be a shape, it has to be a "
                           f"module called as {m.group(1)}();")
        if re.search(r"(\+\+|\+=|-=|\*=|/=)", ln):
            add(n, "incr", "`+=`, `-=` and `++` don't exist in OpenSCAD. Each variable gets one value; "
                           "use a new name or a for loop.")
        if re.search(r"\breturn\b", ln):
            add(n, "return", "OpenSCAD functions have no `return`. Write them as one expression: "
                             "function name(x) = x * 2;")
        if re.match(r"\s*function\s+\w+\s*\([^)]*\)\s*\{", ln):
            add(n, "funcbrace", "Functions can't have { } bodies. Write function name(x) = expression;")
        if re.match(r"\s*module\s+\w+\s*\([^)]*\)\s*=", ln):
            add(n, "moduleeq", "Modules don't use =. Write module name() { ... }")
        if re.search(r"\b(and|or|not)\b", ln):
            add(n, "andor", "Use && || ! instead of and / or / not.")
        if re.match(r"\s*(let|var|const|int|float)\s+[A-Za-z_]\w*\s*=", ln):
            add(n, "decl", "Don't declare variables with let / var / const. Just write name = value;")
        if re.match(r"\s*(include|use)\s*<", ln):
            add(n, "include", "No include or use statements. Only built-in OpenSCAD is available.")
        if re.search(r"[^\x00-\x7f]", ln):
            add(n, "ascii", "This line has a special character (like a degree or multiplication sign or a curly "
                            "quote) that OpenSCAD can't read. Use plain ASCII.")
        if re.search(r"\bpi\b", ln):
            add(n, "pi", "Use PI in capitals, not pi.")
    return found


def explain(code: str, problems: str) -> str:
    """Turns OpenSCAD's short error into something a model can act on: the exact lines, and the likely cause."""
    lines = code.split("\n")
    out = [f"OpenSCAD reported:\n{problems.strip()}"]
    nums = []
    for m in re.finditer(r"line (\d+)", problems):
        k = int(m.group(1))
        if 1 <= k <= len(lines) and k not in nums:
            nums.append(k)
    for k in nums[:2]:
        lo, hi = max(1, k - 4), min(len(lines), k + 2)
        snippet = "\n".join(f"{'>>' if j == k else '  '} {j:3d} | {lines[j - 1]}" for j in range(lo, hi + 1))
        out.append(f"Lines {lo} to {hi} (OpenSCAD stopped at line {k}, marked >>; the mistake is often on that "
                   f"line or just before it):\n{snippet}")
    hints = lint(code)
    if hints:
        out.append("Problems found in the file:\n" + "\n".join(f"- line {n}: {t}" for n, t in hints))
    return "\n\n".join(out)


def fix_messages(code: str, problem: str) -> list[dict]:
    return [{"role": "system", "content": FIX_SYSTEM},
            {"role": "user", "content": f"{explain(code, problem)}\n\nFix every problem, not only the first one. "
                                        f"Here is the whole file:\n```openscad\n{code}```"}]


def rewrite_messages(ask: str, previous: str | None, failed: str, problem: str) -> list[dict]:
    """A fresh start after fixes didn't work: same request, told what went wrong last time."""
    why = explain(failed, problem)
    if previous:
        user = (f"Here is the current design. It builds fine:\n```openscad\n{previous}```\n\n"
                f"Change it like this: {ask}\n\n"
                f"An earlier try at this change failed to build:\n{why}\n\n"
                "Start again from the working design above, make the change in a simple way, and send the "
                "complete updated file.")
    else:
        user = (f"Design this as a 3D-printable model: {ask}\n\n"
                f"An earlier try failed to build:\n{why}\n\n"
                "Start over with a fresh, simpler design that follows the OpenSCAD language rules exactly: every "
                "named part is a module, and the end of the file calls the modules.")
    return [{"role": "system", "content": SCAD_SYSTEM}, {"role": "user", "content": user}]


def same_code(a: str, b: str) -> bool:
    """True when two files only differ in comments or spacing."""
    def bare(c):
        c = re.sub(r"/\*.*?\*/", "", c or "", flags=re.S)
        return re.sub(r"\s+", "", re.sub(r"//[^\n]*", "", c))
    return bare(a) == bare(b)


def short_problem(problems: str) -> str:
    """One readable line for people (not models)."""
    first = (problems or "").strip().split("\n")[0]
    m = re.search(r"syntax error", first, re.I) and re.search(r"line (\d+)", first)
    if m:
        return f"the design had a typing mistake OpenSCAD couldn't read (line {m.group(1)})"
    first = re.sub(r"^(ERROR|WARNING):\s*", "", first)
    first = re.sub(r"\s*in file \S+,\s*", " ", first)
    return first[:160] or "unknown problem"


# ---------------------------------------------------------------------------- the OpenSCAD program
def find_openscad(root: Path) -> str | None:
    env = os.environ.get("ORBIT_OPENSCAD")
    base = root / "runtime" / "openscad"
    for c in (env, base / "openscad-2021.01" / "openscad.com", base / "openscad-2021.01" / "openscad.exe",
              base / "OpenSCAD.app" / "Contents" / "MacOS" / "OpenSCAD",
              "/Applications/OpenSCAD.app/Contents/MacOS/OpenSCAD" if IS_MAC else None):
        if c and Path(c).is_file():
            return str(c)
    return None


def _fetch(url: str, on_progress=None) -> bytes:
    buf = io.BytesIO()
    with httpx.stream("GET", url, follow_redirects=True, timeout=httpx.Timeout(60, read=120)) as r:
        r.raise_for_status()
        total = int(r.headers.get("content-length") or 0)
        for chunk in r.iter_bytes(1 << 16):
            buf.write(chunk)
            if on_progress:
                on_progress(buf.tell(), total)
    return buf.getvalue()


def _mac_install_dmg(data: bytes, dest: Path) -> None:
    """Copies OpenSCAD.app out of a downloaded disk image."""
    tmp = Path(tempfile.mkdtemp(prefix="orbit-scad-"))
    dmg, mnt = tmp / "openscad.dmg", tmp / "mnt"
    dmg.write_bytes(data)
    mnt.mkdir()
    subprocess.run(["hdiutil", "attach", "-nobrowse", "-readonly", "-noautoopen", "-mountpoint", str(mnt), str(dmg)],
                   check=True, capture_output=True, timeout=180)
    try:
        app = next(mnt.glob("*.app"))
        shutil.rmtree(dest / "OpenSCAD.app", ignore_errors=True)
        subprocess.run(["ditto", str(app), str(dest / "OpenSCAD.app")], check=True, capture_output=True, timeout=300)
    finally:
        subprocess.run(["hdiutil", "detach", "-force", str(mnt)], capture_output=True, timeout=60)
        shutil.rmtree(tmp, ignore_errors=True)


def _mac_snapshot_version() -> str:
    try:
        text = httpx.get(MAC_SNAPSHOT_LIST, follow_redirects=True, timeout=20).text
        m = re.search(r"OpenSCAD-?v?([\d.]+)\.dmg", text)
        if m:
            return m.group(1).rstrip(".")
    except Exception:
        pass
    return MAC_SNAPSHOT_KNOWN


def _works(exe: str) -> bool:
    try:
        return subprocess.run([exe, "--version"], capture_output=True, timeout=60).returncode == 0
    except Exception:
        return False


def download_openscad(root: Path, on_progress=None) -> str:
    dest = root / "runtime" / "openscad"
    dest.mkdir(parents=True, exist_ok=True)
    if IS_MAC:
        problems = []
        for url in (MAC_SNAPSHOT_URL.format(v=_mac_snapshot_version()),
                    MAC_SNAPSHOT_URL.format(v=MAC_SNAPSHOT_KNOWN), MAC_RELEASE_DMG):
            try:
                _mac_install_dmg(_fetch(url, on_progress), dest)
                exe = find_openscad(root)
                if exe and _works(exe):
                    return exe
                problems.append(f"{url.rsplit('/', 1)[-1]} didn't start")
            except Exception as e:
                problems.append(f"{url.rsplit('/', 1)[-1]}: {e}")
        raise RuntimeError("; ".join(problems)[:300])
    with zipfile.ZipFile(io.BytesIO(_fetch(OPENSCAD_ZIP, on_progress))) as z:
        z.extractall(dest)
    exe = find_openscad(root)
    if not exe:
        raise RuntimeError("OpenSCAD downloaded but its program wasn't found in the zip.")
    return exe


_manifold: dict[str, bool] = {}


def _fast_backend(exe: str) -> list[str]:
    """Newer OpenSCAD builds have the much faster Manifold engine. Use it when it's there."""
    if exe not in _manifold:
        try:
            out = subprocess.run([exe, "--help"], capture_output=True, text=True, timeout=60,
                                 creationflags=NO_WINDOW)
            _manifold[exe] = "manifold" in ((out.stdout or "") + (out.stderr or "")).lower()
        except Exception:
            _manifold[exe] = False
    return ["--backend=manifold"] if _manifold[exe] else []


def render(exe: str, code: str, out_stl: Path, timeout: int = 900, on_proc=None) -> tuple[bool, str]:
    """Runs OpenSCAD. Returns (an STL was made, problems to fix). Both can be set at once
    (an STL came out, but something in the design was ignored)."""
    tmp = Path(tempfile.mkdtemp(prefix="orbit3d-"))
    scad = tmp / "design.scad"
    (tmp / "orbit_parts.scad").write_text(LIBRARY, encoding="utf-8")
    # at the end, so the line numbers in OpenSCAD's messages still match the AI's file
    scad.write_text(code.rstrip("\n") + "\n\ninclude <orbit_parts.scad>\n", encoding="utf-8")
    try:
        if out_stl.exists():
            out_stl.unlink()
        p = subprocess.Popen([exe, *_fast_backend(exe), "-o", str(out_stl), "design.scad"], cwd=str(tmp),
                             stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, creationflags=NO_WINDOW)
        if on_proc:
            on_proc(p)
        try:
            log, _ = p.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            p.kill()
            return False, "The design took too long to build (over 15 minutes). Make it simpler."
        lines = [ln.strip() for ln in (log or "").splitlines()]
        bad = [ln for ln in lines if ln.startswith("ERROR") or "Parser error" in ln]
        warn = [ln for ln in lines if ln.startswith("WARNING") and re.search(
            r"unknown (module|function|variable)|undefined operation|wrong number of arguments|"
            r"argument .* undefined|isn't valid|not convex|may not be a valid|Too many unnamed", ln, re.I)]
        if "Current top level object is empty" in (log or ""):
            bad.append("The model came out empty (nothing to print). Make sure the parts are actually drawn "
                       "and not all subtracted away.")
        made = out_stl.exists() and out_stl.stat().st_size > 100
        problems = bad + warn
        if not made and not problems:
            problems = lines[-6:] or ["OpenSCAD didn't make an STL."]
        return made, "\n".join(problems[:6])
    finally:
        try:
            shutil.rmtree(tmp, ignore_errors=True)
        except OSError:
            pass


# ---------------------------------------------------------------------------- reading the STL
def read_stl(path: Path) -> list[tuple]:
    data = path.read_bytes()
    tris = []
    if data[:5].lower() == b"solid" and b"facet" in data[:400]:
        verts = re.findall(rb"vertex\s+(\S+)\s+(\S+)\s+(\S+)", data)
        v = [(float(a), float(b), float(c)) for a, b, c in verts]
        for i in range(0, len(v) - 2, 3):
            tris.append((v[i], v[i + 1], v[i + 2]))
    else:
        n = struct.unpack_from("<I", data, 80)[0]
        for i in range(n):
            off = 84 + i * 50
            vals = struct.unpack_from("<12f", data, off)
            tris.append((vals[3:6], vals[6:9], vals[9:12]))
    return tris


def write_binary_stl(tris: list[tuple], path: Path, name: str = "Orbit") -> None:
    out = bytearray(name.encode("ascii", "replace")[:80].ljust(80, b" "))
    out += struct.pack("<I", len(tris))
    for a, b, c in tris:
        ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
        vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
        nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
        ln = (nx * nx + ny * ny + nz * nz) ** 0.5 or 1.0
        out += struct.pack("<12fH", nx / ln, ny / ln, nz / ln, *a, *b, *c, 0)
    path.write_bytes(bytes(out))


def pieces(tris: list[tuple]) -> list[dict]:
    """Splits the model into its separate solid pieces (hollow spaces inside count negative)."""
    parent: dict = {}

    def find(a):
        while parent.setdefault(a, a) != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def key(p):
        return (round(p[0], 3), round(p[1], 3), round(p[2], 3))
    for t in tris:
        a, b, c = find(key(t[0])), find(key(t[1])), find(key(t[2]))
        parent[b] = a
        parent[find(c)] = a
    groups: dict = {}
    for a, b, c in tris:
        g = groups.setdefault(find(key(a)), {"vol": 0.0, "lo": [1e9] * 3, "hi": [-1e9] * 3, "tris": 0})
        g["vol"] += (a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0]) +
                     a[2] * (b[0] * c[1] - b[1] * c[0])) / 6.0
        g["tris"] += 1
        for p in (a, b, c):
            for i in range(3):
                g["lo"][i] = min(g["lo"][i], p[i])
                g["hi"][i] = max(g["hi"][i], p[i])
    return sorted(groups.values(), key=lambda g: -g["vol"])


def shape_problems(tris: list[tuple]) -> str:
    """Pieces that would print badly: floating in the air, or tiny bits not joined to anything."""
    solid = [g for g in pieces(tris) if g["vol"] > 0.5]            # negative = a hollow inside, that's fine
    if not solid:
        return ""
    total = sum(g["vol"] for g in solid)
    out = []
    for g in solid:
        cx, cy = (g["lo"][0] + g["hi"][0]) / 2, (g["lo"][1] + g["hi"][1]) / 2
        where = f"around x = {cx:.0f}, y = {cy:.0f}, from z = {g['lo'][2]:.0f} to {g['hi'][2]:.0f}"
        if g["lo"][2] > 0.3:
            out.append(f"A piece floats {g['lo'][2]:.1f} mm above the build plate ({where}). It isn't joined to the "
                       "rest, so it would print as a loose, messy bit. Move it so it overlaps the main body by at "
                       "least 1 mm, or remove it.")
        elif g is not solid[0] and g["vol"] < 0.02 * total:
            out.append(f"A tiny loose bit ({where}) isn't joined to the model. Make it overlap the main body by at "
                       "least 1 mm, or remove it.")
    return "\n".join(out[:4])


def analyze(tris: list[tuple]) -> dict:
    if not tris:
        return {"triangles": 0}
    xs = [p[0] for t in tris for p in t]
    ys = [p[1] for t in tris for p in t]
    zs = [p[2] for t in tris for p in t]
    vol = 0.0
    edges: dict[tuple, int] = {}

    def key(p):
        return (round(p[0], 4), round(p[1], 4), round(p[2], 4))
    for a, b, c in tris:
        vol += (a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0]) +
                a[2] * (b[0] * c[1] - b[1] * c[0])) / 6.0
        ka, kb, kc = key(a), key(b), key(c)
        for e in ((ka, kb), (kb, kc), (kc, ka)):
            k = (e[0], e[1]) if e[0] < e[1] else (e[1], e[0])
            edges[k] = edges.get(k, 0) + 1
    open_edges = sum(1 for n in edges.values() if n != 2)
    return {
        "triangles": len(tris),
        "size": [round(max(xs) - min(xs), 1), round(max(ys) - min(ys), 1), round(max(zs) - min(zs), 1)],
        "min_z": round(min(zs), 2),
        "volume_cm3": round(abs(vol) / 1000.0, 1),
        "closed": open_edges == 0,
    }
