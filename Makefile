# Build the .face, run the tests, build the showcase site.
# Bump FACE_ID for every release: the band keys installed faces by it.
FACE_ID ?= 167210080
PY      := uv run --frozen python
OUT     := build
PACKER  := tools/miband9-face-packer

.PHONY: all face test site icons clean

all: face

face: dist/watch.face

dist/watch.face: face/*.py assets/fonts/* assets/icons/*.png $(OUT)/face-id | $(PACKER)/pack_face.py
	$(PY) face/make_face.py $(OUT) --id $(FACE_ID)
	@mkdir -p dist
	$(PY) $(PACKER)/pack_face.py $(OUT)/project $@ --id $(FACE_ID)
	$(PY) $(PACKER)/validate_gb.py $@
	cp $(OUT)/project/images/preview.png dist/preview.png

# Rewritten only when FACE_ID changes, so a new id rebuilds the face and the same id does not.
$(OUT)/face-id: FORCE
	@mkdir -p $(OUT)
	@echo $(FACE_ID) | cmp -s - $@ || echo $(FACE_ID) > $@

FORCE:

$(PACKER)/pack_face.py:
	git submodule update --init

test: | $(PACKER)/pack_face.py
	uv run --frozen pytest

# The showcase gets the same layout drawn 3 times bigger, so it stays sharp when scaled up.
site:
	$(PY) face/make_face.py $(OUT)/site --scale 3
	$(PY) tools/export_site.py $(OUT)/site/project site/face

icons:
	$(PY) tools/render_icons.py

clean:
	rm -rf $(OUT) dist site/face
