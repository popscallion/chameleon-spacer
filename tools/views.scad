// The spacer with both boards in place, for pictures: openscad -o view.png tools/views.scad (preview, so colours show).
include <../spacer.scad>

module board_plate(z0) {
    color([0.07, 0.07, 0.07]) translate([0, 0, z0]) linear_extrude(BOARD_T) difference() {
        board_outline();
        for (p = POSTS) translate(p) circle(d = 1.8);
    }
}
color([0.32, 0.34, 0.38]) spacer();
board_plate(-BOARD_T);   // the main board (its domed overlay not drawn)
board_plate(GAP);        // the antenna board
for (p = POSTS) color([0.85, 0.7, 0.3]) translate([p[0], p[1], GAP + BOARD_T]) cylinder(d = 2.4, h = 0.5);
