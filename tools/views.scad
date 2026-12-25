// The built spacer (out/spacer.stl), with both boards in place unless BOARDS is false, for tools/pictures.py.
// It shows the file, not a preview of the model: a preview draws the cuts' own faces through one another.
include <../spacer.scad>
SLICE = -1;      // draws nothing of its own
BOARDS = true;

module board_plate(z0) {
    color([0.07, 0.07, 0.07]) translate([0, 0, z0]) linear_extrude(BOARD_T) difference() {
        board_outline();
        for (p = POSTS) translate(p) circle(d = 1.8);
    }
}
color([0.42, 0.45, 0.5]) import("../out/spacer.stl");
if (BOARDS) {
    board_plate(-BOARD_T);   // the main board (its domed overlay not drawn)
    board_plate(GAP);        // the antenna board
    for (p = POSTS) color([0.85, 0.7, 0.3]) translate([p[0], p[1], GAP + BOARD_T]) cylinder(d = 2.4, h = 0.5);
}
