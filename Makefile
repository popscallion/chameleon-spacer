UV := uv run -q --python 3.12
LIBS := --with numpy==2.5.5 --with scipy==1.18.1

FILES := out/spacer.stl out/spacer-print.stl out/spacer.3mf

all: $(FILES)

pictures: docs/clearance-map.png docs/lanyard/chosen-end.png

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
	$(UV) $(LIBS) --with shapely==2.1.2 python -I tools/map.py

docs/lanyard/chosen-end.png: out/spacer.stl tools/pictures.py tools/views.scad
	$(UV) --with pillow==12.0.0 python -I tools/pictures.py

check: $(FILES)
	$(UV) $(LIBS) python -I tools/check.py

selftest: $(FILES)
	$(UV) $(LIBS) python -I tools/check.py --selftest

keepouts:
	$(UV) --with gerbonara==1.6.3 python -W ignore -I tools/keepouts.py

.PHONY: all pictures check selftest keepouts step
