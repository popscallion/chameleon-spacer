// A thinner middle spacer for the Chameleon Ultra.
//
// The Chameleon Ultra is two boards stacked: the main board (USB-C socket, two buttons, the battery on its
// inner face) and the antenna board, with a printed spacer between them holding the battery. The boards
// rest on the spacer, so its thickness sets the stack's height. This spacer is 3.1 mm thick, 0.5 mm less
// than the original's 3.6 mm.
//
// Coordinates are the boards' own (see board/keepouts.json): x across the board, 0 on its centre line;
// y along it, 0 at the USB-C edge, negative towards the far end; z up from the main board's inner face,
// so z = 0 is the face that sits on the main board and z = GAP the face the antenna board rests on.
//
// Every number says where it comes from:
//   GERBER    measured from the published Gerbers (tools/keepouts.py writes board/keepouts.json)
//   CALIPER   measured on a unit with calipers
//   DATASHEET from a part's datasheet
//   ESTIMATE  a judgement, to be confirmed by a test print
//
// Build: openscad -o out/spacer.stl spacer.scad   (or `make`)
// Check: uv run ... python tools/check.py          (or `make check`; see README)

// Facets: 1 degree, or 0.1 mm, whichever is finer. The 12.15 mm end arc gets 360 facets, each 0.0005 mm off the
// true arc; at the 64 segments used before, each was 1.2 mm wide and showed in renders.
$fa = 1;
$fs = 0.1;

/* [Stack] */
GAP = 3.1;            // the spacer's thickness = the gap between the boards. Original 3.6 (CALIPER).
USB_H = 3.0;          // USB-C socket's height above the main board (CALIPER; a matching socket is 3.16, DATASHEET)
POST_H = 2.0;         // brass posts' height above the main board (CALIPER); they stop short of the antenna board
BOARD_T = 1.0;        // each board's thickness (CALIPER on the antenna board; the main board assumed the same)
BATTERY = [20.0, 20.0, 2.7];   // 302020 LiPo cell as fitted, 90 mAh (CALIPER)
SCREW_L = 5.0;        // M1.4 screw length under the head (the original is 5.5)

/* [Board] */
BOARD_W = 24.30;      // GERBER
BOARD_L = 40.45;      // GERBER
BOARD_R = 5.80;       // corner radius, GERBER

/* [Posts and buttons] */
POSTS = [[-7.5, -4.5], [7.5, -4.5], [-7.5, -35.95], [7.5, -35.95]];  // GERBER (plated 2.54 mm holes)
POST_D = 2.5;         // post diameter, ESTIMATE: it sits in a 2.54 mm hole (GERBER)
POST_HOLE_D = 3.0;    // ESTIMATE: 0.25 mm a side around the post; also clears the M1.4 screw
BUTTONS = [[-7.8, -10.2], [7.8, -10.2]];  // switch centres, GERBER (centre of each 4-pad footprint)
STEM_HOLE_D = 3.0;    // through-hole for the switch's stem, ESTIMATE (the antenna board's hole is 2.2, GERBER)
SWITCH_POCKET = [5.2, 8.1];   // relief over each switch and its pads: the pads span 4.6 x 7.5 (GERBER) + 0.3 a side
SWITCH_POCKET_DEPTH = 2.0;    // ESTIMATE: the switch body's height is not measured; leaves a 1.1 mm roof

/* [USB-C] */
USB_X = 0.05;         // socket centre line, GERBER (its shell slots sit at x -4.27 and 4.37)
USB_W = 8.94;         // body width, DATASHEET (HRO TYPE-C-31-M-12 matches the footprint)
USB_NOTCH_DEPTH = 8.0;   // notch reaches y = -8.0: the body is 7.35 deep (DATASHEET) and its pads start at y -7.05 (GERBER)
USB_CLEAR = 0.3;      // a side, ESTIMATE
BRIDGE_RELIEF_TO = -12.8;   // relief behind the socket, over its pads and two parts at y -11.35..-12.35 (GERBER)
BRIDGE_RELIEF_DEPTH = 1.5;  // ESTIMATE: solder and small passives; leaves a 1.6 mm bridge between the ears
BRIDGE_OVERLAP = 1.0;       // how far that relief runs on into the USB-C notch: cuts that only meet leave a mesh whose
                            // edges are shared by four faces (0.01 here did, from the first build until 2026-12-10)
FRONT_PADS_POCKET = [[4.5, -1.7], [6.7, -3.4]];   // one pad each side at x 5.34..6.34, y -2.04..-3.04 (GERBER), + clearance
FRONT_PADS_DEPTH = 1.2;     // ESTIMATE (a 1 x 1 mm pad: a small part, under 1 mm tall)

/* [Battery window] */
WINDOW_X = 10.95;     // half-width: 21.9 wide, for a 20 mm cell and its leads (a 1.2 mm wall each side)
WINDOW_Y0 = -14.0;    // starts just past the switches (their pads end at y -13.95, GERBER)
WINDOW_Y1 = -35.2;    // ends 0.75 mm short of the far posts' centres, so their holes open into it
WINDOW_R = 0.6;       // inner corner radius: printable, and a 1.2 mm end mill can cut it

/* [Far end] */
FAR_RELIEF = [[-1.8, -34.4], [5.2, -37.8]];  // over the parts at x -1.35..4.74, y -34.87..-37.26 (GERBER), + ~0.45
FAR_RELIEF_DEPTH = 1.5;   // ESTIMATE: the tallest looks like an SC-70-6 (1.0 mm, DATASHEET)

/* [Walls] */
// Drawn on their own, the cuts above leave walls between them too thin to print (under 0.8 mm, two 0.4 mm lines), and
// no wall there can be thickened without the part landing on a pad. So where they come that close, the two cuts are
// made one (relief_plan, below):
//   each near post's hole opens into its switch's relief, over the relief's depth (0.15 mm of wall between them)
//   each switch's relief opens into the USB-C notch and the relief behind it (0.4 to 0.7 mm between them)
//   the pad relief beside each ear opens into the post's hole (they crossed, leaving two knife-edged corners)
// The posts are then held by their holes' upper part and the full ring above the reliefs; the boards sit as before.
OPEN_THIN_WALLS = true;

/* [Lanyard end] */
// STYLE picks the far end's outline; HOLE picks the hole in it. The sketches in docs/lanyard/ show each.
//   STYLE "chamfer"  the original's: a chamfered tab (TAB_LEN, TAB_CHAMFER)
//   STYLE "plinth"   the board's outline carried on past its far end by TAB_LEN, its corners the board's 5.8 mm
//   STYLE "tongue"   a centred tongue TONGUE_W wide, its corners 5.8 mm (fully round when TONGUE_W is 11.6),
//                    joined to the board's end by FILLET_R
//   STYLE "lug"      one far corner drawn out into an eyelet, centred LUG_AT, radius LUG_R (set TAB_LEN to its reach)
//   STYLE "hull"     the board's two far corner arcs and an end arc END_R on the centre line, joined by their
//                    common tangents: the outline runs on from the board's corners with no step or kink
//   HOLE "slot"      a stadium SLOT[0] long, SLOT[1] wide, its centre SLOT_Y past the board's edge
//   HOLE "follow"    the outline offset in by WALL, stopped HOLE_GAP short of the board's edge: an even wall
//   HOLE "round"     a round hole HOLE_D across, centred on the end's own arc (the tongue's or the lug's)
//   HOLE "corners"   two round holes HOLE_D across, each centred on one of the plinth's corner arcs
//   HOLE "centre"    a round hole HOLE_D across on the centre line, HOLE_GAP clear of the board's edge
// The chosen end: a full-width round end flowing out of the board's corners, a centred 2.5 mm hole, and the part
// past the board's outline thickened to sit flush with both boards' outer faces (LIP_*, below).
TAB = true;
STYLE = "hull";
HOLE = "centre";
TAB_LEN = 7.0;        // past the board's far edge: the hole's 2.45 mm plus a 3.3 mm ligament, rounded up
TAB_CHAMFER = 4.0;
TONGUE_W = 11.6;
FILLET_R = 2.0;       // concave rounds where the end meets the board
LUG_AT = [9.0, -43.0];
LUG_R = 3.6;
END_R = 12.15;        // STYLE "hull": the end arc's radius (its centre is TAB_LEN - END_R past the board's edge)
SLOT = [10.0, 2.6];   // slot for a split ring or cord
SLOT_Y = 3.2;         // slot centre past the board edge
WALL = 2.5;           // ESTIMATE: a PETG wall that takes a split ring's pull
HOLE_GAP = 1.2;       // between the board's edge and the hole, so the boards never overhang it
HOLE_R = 1.0;         // rounds the hole's corners where it is stopped short of the board
HOLE_D = 2.5;

/* [Flush end] */
// Past the board's outline the part is as thick as the whole stack, so its faces run flush with the boards' outer
// faces (the main board's domed overlay stands proud of it). It stays LIP_CLEAR off the board's edge, and
// where the round end meets the board's sides the raised part stops before it gets thin (lip_region, below).
LIP = true;
LIP_ABOVE = 1.0;      // = the antenna board's thickness (CALIPER)
LIP_BELOW = 1.0;      // = the main board's thickness (taken as the antenna board's: not measurable through its overlay)
LIP_CLEAR = 0.2;      // a side, ESTIMATE for a print
LIP_MIN = 0.8;        // a printable wall (two 0.4 mm lines)
EDGE_R = 2.55;        // rounds the end's outer edge, top and bottom: half the stack's 5.1 mm, a full round
BLEND = "fade";       // how the end's round meets the boards' square sides, for STYLE "hull" (the end arc a circle):
                      //   "none"    the round is EDGE_R all along, and the raised part stops square at its tips
                      //   "fade"    toward each side the raised part's height eases to nothing and the round with it,
                      //             so the end runs down into the spacer's band between the boards
                      //   "square"  the end stays flush with both boards, and its round shrinks to square where it
                      //             meets their square sides
BLEND_DEG = 60;       // the blend runs over this much of the end arc from each side (of 180 degrees)
HOLE_CHAMFER = 0.5;   // 45-degree chamfer on both mouths of the lanyard hole
CHAMFER_INSET = 0.1;  // each chamfer cone starts this far inside the hole's wall: a cone meeting the hole in one
                      // exact circle left edges shared by four and six faces (found 2026-12-10)

/* [Output] */
PRINT_ORIENTATION = false;   // true: flip so the flat antenna-side face lies on the bed (no supports)

module rounded_rect(x0, y0, x1, y1, r) {
    hull() for (x = [x0 + r, x1 - r], y = [y0 + r, y1 - r]) translate([x, y]) circle(r = r);
}

module board_outline() {
    rounded_rect(-BOARD_W / 2, -BOARD_L, BOARD_W / 2, 0, BOARD_R);
}

module end_shape() {   // the far end's outline, beyond and overlapping the board's end
    y = -BOARD_L;
    if (STYLE == "chamfer") hull() {
        translate([-BOARD_W / 2, y + BOARD_R]) square([BOARD_W, 0.01]);
        translate([-BOARD_W / 2 + TAB_CHAMFER, y - TAB_LEN]) square([BOARD_W - 2 * TAB_CHAMFER, 0.01]);
        for (s = [-1, 1]) translate([s * (BOARD_W / 2 - 0.01), y - TAB_LEN + TAB_CHAMFER]) square([0.01, 0.01], center = true);
    }
    if (STYLE == "hull") hull() {
        for (sx = [-1, 1]) translate([sx * (BOARD_W / 2 - BOARD_R), y + BOARD_R]) circle(r = BOARD_R);
        translate([0, y - TAB_LEN + END_R]) circle(r = END_R);
    }
    if (STYLE == "plinth") rounded_rect(-BOARD_W / 2, y - TAB_LEN, BOARD_W / 2, y + BOARD_R + 1, BOARD_R);
    if (STYLE == "tongue") rounded_rect(-TONGUE_W / 2, y - TAB_LEN, TONGUE_W / 2, y + BOARD_R, min(BOARD_R, TONGUE_W / 2));
    if (STYLE == "lug") hull() {   // the board's own corner arc, drawn out to the eyelet
        translate(LUG_AT) circle(r = LUG_R);
        translate([sign(LUG_AT[0]) * (BOARD_W / 2 - BOARD_R), y + BOARD_R]) circle(r = BOARD_R);
    }
}

module end_arc_centre() {   // where HOLE "round" goes: the centre of the end's own arc
    y = -BOARD_L;
    if (STYLE == "lug") translate(LUG_AT) children();
    else translate([0, y - TAB_LEN + (STYLE == "hull" ? END_R : min(BOARD_R, TONGUE_W / 2))]) children();
}

module lanyard_hole() {
    y = -BOARD_L;
    if (HOLE == "slot") translate([0, y - SLOT_Y]) hull() for (s = [-1, 1]) translate([s * (SLOT[0] - SLOT[1]) / 2, 0]) circle(d = SLOT[1]);
    if (HOLE == "follow") offset(r = HOLE_R) offset(delta = -HOLE_R) intersection() {
        offset(delta = -WALL) end_shape();
        translate([-BOARD_W, y - TAB_LEN - 1]) square([2 * BOARD_W, TAB_LEN + 1 - HOLE_GAP]);
    }
    if (HOLE == "round") end_arc_centre() circle(d = HOLE_D);
    if (HOLE == "centre") translate([0, y - HOLE_GAP - HOLE_D / 2]) circle(d = HOLE_D);
    if (HOLE == "corners") for (s = [-1, 1]) translate([s * (BOARD_W / 2 - BOARD_R), y - TAB_LEN + BOARD_R]) circle(d = HOLE_D);
}

// With a BLEND the sweep shapes the end's outer surface, so the end's outline is drawn 0.5 mm wider for it to trim:
// drawn exactly, the outline's wall and the sweep's coincided facet for facet.
module footprint_for_end() {
    if (TAB && LIP && BLEND != "none") union() {
        footprint();
        difference() { offset(r = 0.5) footprint(); offset(r = 0.01) board_outline(); }
    } else footprint();
}

module footprint() {   // FILLET_R rounds the concave corners where the end meets the board
    offset(r = -FILLET_R) offset(delta = FILLET_R) union() {
        board_outline();
        if (TAB) end_shape();
    }
}

// Through-cuts: window, USB-C notch, post holes, stem holes, lanyard slot.
module through_cuts() {
    rounded_rect(-WINDOW_X, WINDOW_Y1, WINDOW_X, WINDOW_Y0, WINDOW_R);
    translate([USB_X - USB_W / 2 - USB_CLEAR, -USB_NOTCH_DEPTH]) square([USB_W + 2 * USB_CLEAR, USB_NOTCH_DEPTH + 1]);
    for (p = POSTS) translate(p) circle(d = POST_HOLE_D);
    for (b = BUTTONS) translate(b) circle(d = STEM_HOLE_D);
    if (TAB) lanyard_hole();
}

// Reliefs cut up from the main-board face (z = 0), each over components on the main board's inner face: in plan, those
// deeper than z.
module relief_plan(z) {
    if (SWITCH_POCKET_DEPTH > z) for (b = BUTTONS) translate([b[0] - SWITCH_POCKET[0] / 2, b[1] - SWITCH_POCKET[1] / 2])
        square(SWITCH_POCKET);
    // 0.2 mm a side narrower than the notch (drawn so when the cuts were solids, whose sides must not share a plane)
    if (BRIDGE_RELIEF_DEPTH > z) translate([USB_X - USB_W / 2 - USB_CLEAR + 0.2, BRIDGE_RELIEF_TO])
        square([USB_W + 2 * USB_CLEAR - 0.4, -USB_NOTCH_DEPTH - BRIDGE_RELIEF_TO + BRIDGE_OVERLAP]);
    if (FRONT_PADS_DEPTH > z) for (s = [-1, 1]) {
        a = FRONT_PADS_POCKET[0]; b = FRONT_PADS_POCKET[1];
        translate([s > 0 ? a[0] : -b[0], b[1]]) square([b[0] - a[0], a[1] - b[1]]);
    }
    a = FAR_RELIEF[0]; b = FAR_RELIEF[1];
    if (FAR_RELIEF_DEPTH > z) translate([a[0], b[1]]) square([b[0] - a[0], a[1] - b[1]]);
    if (OPEN_THIN_WALLS) for (i = [0, 1]) {   // POSTS[i] and BUTTONS[i]: the post and the switch on one side, USB-C end
        p = POSTS[i]; bt = BUTTONS[i]; s = sign(p[0]); r = POST_HOLE_D / 2;
        // The hulls are made of the post hole's own circle, so their sides leave it at its own vertices.
        if (SWITCH_POCKET_DEPTH > z) hull() { translate(p) circle(d = POST_HOLE_D); translate([p[0], bt[1]]) circle(d = POST_HOLE_D); }
        // From the bridge relief's edge (0.5 mm into it) to the switch's centre; to the notch's depth over the switch's
        // depth, where the notch is a through-cut, and over the bridge relief's depth past it.
        x_in = USB_X + s * (USB_W / 2 + USB_CLEAR - 0.2 - 0.5);
        top = bt[1] + SWITCH_POCKET[1] / 2;
        if (SWITCH_POCKET_DEPTH > z) translate([min(x_in, bt[0]), -USB_NOTCH_DEPTH]) square([abs(bt[0] - x_in), top + USB_NOTCH_DEPTH]);
        if (min(SWITCH_POCKET_DEPTH, BRIDGE_RELIEF_DEPTH) > z) translate([min(x_in, bt[0]), BRIDGE_RELIEF_TO])
            square([abs(bt[0] - x_in), -USB_NOTCH_DEPTH - BRIDGE_RELIEF_TO]);
        // The pad relief's part over the hole, and the hole: their hull runs tangent into the hole, with no corners.
        f0 = FRONT_PADS_POCKET[0]; f1 = FRONT_PADS_POCKET[1];
        if (FRONT_PADS_DEPTH > z) hull() {
            translate(p) circle(d = POST_HOLE_D);
            x0 = max(f0[0], abs(p[0]) - r);
            translate([s > 0 ? x0 : -f1[0], f1[1]]) square([f1[0] - x0, f0[1] - f1[1]]);
        }
    }
}

// The heights at which the band's plan changes: its faces and each relief's depth, in order.
function sorted(v) = len(v) < 2 ? v : let(p = v[0], rest = [for (i = [1 : len(v) - 1]) v[i]])
    concat(sorted([for (x = rest) if (x < p) x]), [p], sorted([for (x = rest) if (x > p) x]));
LEVELS = sorted(concat([0, GAP], [for (d = [SWITCH_POCKET_DEPTH, BRIDGE_RELIEF_DEPTH, FRONT_PADS_DEPTH, FAR_RELIEF_DEPTH])
                                  if (d > 0 && d < GAP) d]));

// The part between the boards, built up in layers, one for each stretch of height over which the reliefs do not change.
// Each layer is cut in plan, where cuts that share an edge or a circle's vertices join exactly; as solids, cuts whose
// faces met left a mesh with faces shared by four.
module band() {
    for (i = [0 : len(LEVELS) - 2]) translate([0, 0, LEVELS[i]]) linear_extrude(LEVELS[i + 1] - LEVELS[i])
        difference() { footprint_for_end(); through_cuts(); relief_plan(LEVELS[i]); }
}

// The part's outline beyond the board's, clear of it. Where the round end meets the board's sides the raised part
// narrows to nothing; it stops where it is LIP_MIN + EDGE_R wide, so the outer edge's round (EDGE_R) still leaves
// LIP_MIN of flat on top and no feathered edge.
// The hole is punched after the thin parts are cleaned away: cleaned with the hole already in it, the 1.0 mm strip
// between the hole and the board's edge was taken for a sliver, leaving a keyhole slot from the hole to the seam.
module lip_region() {   // with a BLEND the sweep shapes the tips, so only true slivers (under LIP_MIN) go
    w = LIP_MIN + (EDGE_R > 0 && BLEND == "none" ? EDGE_R : 0);
    difference() {
        offset(r = w / 2) offset(r = -w / 2) difference() {
            footprint_for_end();
            offset(r = LIP_CLEAR) board_outline();
        }
        through_cuts();
    }
}

// The whole stack's outline as a slab with its outer edges rounded EDGE_R, top and bottom. The footprint is convex
// (the board's rounded rectangle and a hull that contains its far corners), so this Minkowski sum is exact and quick.
// It stands 0.01 mm proud of the part top and bottom: a faceted sphere's first ring sits just under its pole, and
// flush it left a 1 um ledge of zero-area faces on the end's flat faces.
module rounded_slab() {
    z0 = -LIP_BELOW - 0.01; h = LIP_BELOW + GAP + LIP_ABOVE + 0.02;
    minkowski() {
        translate([0, 0, z0 + EDGE_R]) linear_extrude(max(0.01, h - 2 * EDGE_R)) offset(delta = -EDGE_R) footprint();
        sphere(r = EDGE_R);
    }
}

// The end swept around its own arc's centre, its cross-section changing with the angle. a is measured from the
// end's right-hand side (0) round to its left (180); the sweep runs on 60 degrees past each side, into the board,
// where nothing is cut. Its inner wall is 4 mm from the centre, inside the board, so no face meets the axis.
function smoother(t) = let(u = max(0, min(1, t))) u * u * u * (u * (u * 6 - 15) + 10);
function blend_s(a) = smoother(min(a, 180 - a) / BLEND_DEG);
function end_profile(a) =   // [rho, z] points of the cross-section at angle a, counter-clockwise
    let(sv = blend_s(a),
        // 0.01 proud of every face it could otherwise lie on (the end's flush faces, the band's faces): faces that
        // coincide leave zero-area triangles in the mesh
        zt = (BLEND == "fade" ? GAP + LIP_ABOVE * sv : GAP + LIP_ABOVE) + 0.01,
        zb = (BLEND == "fade" ? -LIP_BELOW * sv : -LIP_BELOW) - 0.01,
        // 0.25 at the least, and 0.02 short of a full round: closer points than 10 um collapse when a slicer merges them
        r = max(0.25, min(EDGE_R * sv, (zt - zb) / 2 - 0.02)),
        R = END_R, k = 16)
    concat([[4, zb]],
           [for (i = [0:k]) let(t = -90 + 90 * i / k) [R - r + r * cos(t), zb + r + r * sin(t)]],
           [for (i = [0:k]) let(t = 90 * i / k) [R - r + r * cos(t), zt - r + r * sin(t)]],
           [[4, zt]]);

module end_sweep() {
    cy = -BOARD_L - TAB_LEN + END_R;
    angles = [for (a = [-60 : 1 : 240]) a];
    n = len(angles); m = len(end_profile(0));
    pts = [for (a = angles) for (q = end_profile(a)) [q[0] * cos(-a), cy + q[0] * sin(-a), q[1]]];
    faces = concat(
        [for (i = [0 : n - 2]) for (j = [0 : m - 1]) let(a = i * m + j, b = i * m + (j + 1) % m, c = (i + 1) * m + (j + 1) % m, d = (i + 1) * m + j) [a, d, c, b]],
        [[for (j = [0 : m - 1]) j]],
        [[for (j = [m - 1 : -1 : 0]) (n - 1) * m + j]]);   // faces clockwise seen from outside, as OpenSCAD wants
    polyhedron(points = pts, faces = faces, convexity = 4);
}

module hole_chamfers() {
    if (HOLE == "centre" && HOLE_CHAMFER > 0) {
        c = HOLE_CHAMFER; y = -BOARD_L - HOLE_GAP - HOLE_D / 2;
        top = GAP + (LIP ? LIP_ABOVE : 0); bottom = LIP ? -LIP_BELOW : 0;
        e = CHAMFER_INSET;
        // turned off the hole's facets, so the two meet across faces, not at the hole's own vertices
        translate([0, y, top - c - e]) rotate(0.37) cylinder(h = c + e + 0.01, d1 = HOLE_D - 2 * e, d2 = HOLE_D + 2 * c + 0.02);
        translate([0, y, bottom - 0.01]) rotate(0.37) cylinder(h = c + e + 0.01, d1 = HOLE_D + 2 * c + 0.02, d2 = HOLE_D - 2 * e);
    }
}

module spacer() {
    difference() {
        union() {
            band();
            if (TAB && LIP) translate([0, 0, -LIP_BELOW]) linear_extrude(LIP_BELOW + GAP + LIP_ABOVE) lip_region();
        }
        hole_chamfers();
        // rounds only beyond the boards: between them the spacer's edge stays square under the boards' edges
        if (TAB && LIP && BLEND != "none") difference() {
            translate([0, 0, -LIP_BELOW - 1]) linear_extrude(LIP_BELOW + GAP + LIP_ABOVE + 2)
                difference() { offset(delta = 1.5) footprint(); board_outline(); }
            end_sweep();
        }
        if (TAB && LIP && EDGE_R > 0 && BLEND == "none") difference() {
            translate([0, 0, -LIP_BELOW - 1]) linear_extrude(LIP_BELOW + GAP + LIP_ABOVE + 2)
                difference() { offset(delta = 1) footprint(); offset(r = LIP_CLEAR) board_outline(); }
            rounded_slab();
        }
    }
}

// Numbers the check reads (tools/check.py); keep them in step with the parameters above.
echo(str("CHECK GAP=", GAP, " USB_H=", USB_H, " POST_H=", POST_H, " BOARD_T=", BOARD_T, " SCREW_L=", SCREW_L,
         " POST_D=", POST_D, " BATTERY_X=", BATTERY[0], " BATTERY_Y=", BATTERY[1], " BATTERY_Z=", BATTERY[2],
         " SWITCH_POCKET_DEPTH=", SWITCH_POCKET_DEPTH, " BRIDGE_RELIEF_DEPTH=", BRIDGE_RELIEF_DEPTH,
         " FRONT_PADS_DEPTH=", FRONT_PADS_DEPTH, " FAR_RELIEF_DEPTH=", FAR_RELIEF_DEPTH, " USB_X=", USB_X, " USB_W=", USB_W, " WINDOW_Y0=", WINDOW_Y0,
         " WINDOW_Y1=", WINDOW_Y1, " BOARD_W=", BOARD_W, " BOARD_L=", BOARD_L, " BOARD_R=", BOARD_R, " TAB_LEN=", (TAB ? TAB_LEN : 0),
         " LIP=", (TAB && LIP ? 1 : 0), " LIP_ABOVE=", LIP_ABOVE, " LIP_BELOW=", LIP_BELOW, " LIP_CLEAR=", LIP_CLEAR,
         " LIP_MIN=", LIP_MIN, " EDGE_R=", EDGE_R, " BLEND_FADE=", (BLEND == "fade" ? 1 : 0), " HOLE_CHAMFER=", HOLE_CHAMFER));

// SLICE selects a 2D section for the check: 0 = the solid; 1 = the main-board face; 2 = mid-height; 3 = the antenna
// face; 4 = halfway up the end's raised part, beside the antenna board; 5 = halfway down it, beside the main board.
// 6 and 7 = 0.3 mm above and below the boards' inner faces, beside them (where the end's raised part starts).
SLICE = 0;
if (SLICE == 0) {
    // print orientation: the end's top face on the bed; the antenna-side face then needs supports LIP_ABOVE high
    if (PRINT_ORIENTATION) translate([0, 0, GAP + (TAB && LIP ? LIP_ABOVE : 0)]) mirror([0, 0, 1]) spacer(); else spacer();
} else if (SLICE > 0) {   // a negative SLICE draws nothing (for files that include this one)
    z = SLICE == 1 ? 0.05 : SLICE == 2 ? GAP / 2 : SLICE == 3 ? GAP - 0.05 : SLICE == 4 ? GAP + LIP_ABOVE / 2 : SLICE == 5 ? -LIP_BELOW / 2 : SLICE == 6 ? GAP + 0.3 : -0.3;
    projection(cut = true) translate([0, 0, -z]) spacer();
}
