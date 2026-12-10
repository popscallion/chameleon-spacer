UV := uv run -q --python 3.12
SHAPELY := --with shapely==2.1.2

all: out/spacer.stl out/spacer-print.stl docs/clearance-map.png

out/spacer.stl: spacer.scad
	openscad -o $@ $<

out/spacer-print.stl: spacer.scad
	openscad -o $@ -D PRINT_ORIENTATION=true $<

docs/clearance-map.png: spacer.scad board/keepouts.json tools/map.py tools/check.py
	$(UV) $(SHAPELY) python -I tools/map.py

check:
	$(UV) $(SHAPELY) python -I tools/check.py

selftest:
	$(UV) $(SHAPELY) python -I tools/check.py --selftest

keepouts:
	$(UV) --with gerbonara==1.6.3 python -W ignore -I tools/keepouts.py

.PHONY: all check selftest keepouts
