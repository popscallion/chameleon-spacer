UV := uv run -q --python 3.12
SHAPELY := --with shapely==2.1.2

all: out/spacer.stl out/spacer-print.stl out/spacer.3mf docs/clearance-map.png

out/spacer.stl: spacer.scad
	openscad -o $@ --export-format binstl $<

out/spacer-print.stl: spacer.scad
	openscad -o $@ --export-format binstl -D PRINT_ORIENTATION=true $<

out/spacer.3mf: spacer.scad
	openscad -o $@ $<

step: out/spacer.stl
	rm -f out/spacer.step out/spacer.step.zip
	$(UV) --with cadquery-ocp==7.9.3.1.1 python -I tools/to_step.py
	cd out && zip -q -9 spacer.step.zip spacer.step

docs/clearance-map.png: spacer.scad board/keepouts.json tools/map.py tools/check.py
	$(UV) $(SHAPELY) python -I tools/map.py

check:
	$(UV) $(SHAPELY) python -I tools/check.py

selftest:
	$(UV) $(SHAPELY) python -I tools/check.py --selftest

keepouts:
	$(UV) --with gerbonara==1.6.3 python -W ignore -I tools/keepouts.py

.PHONY: all check selftest keepouts step
