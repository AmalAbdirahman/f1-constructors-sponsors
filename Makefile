PYTHON ?= python

.PHONY: all data returns site test

all: data returns site

# Stage 3: download and cache prices and FX into data/raw/
data:
	@echo "make data: not implemented yet (Stage 3)"

# Stage 4: returns engine -> data/derived/
returns:
	@echo "make returns: not implemented yet (Stage 4)"

# Stage 5: generate the GitHub Pages site in docs/
site:
	@echo "make site: not implemented yet (Stage 5)"

test:
	$(PYTHON) -m pytest -q
