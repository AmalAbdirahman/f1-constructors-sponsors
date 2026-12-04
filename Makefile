PYTHON ?= python

.PHONY: all data returns site test

all: data returns site

# Stage 3: download and cache prices and FX into data/raw/
data:
	PYTHONPATH=src $(PYTHON) -m f1fin.data

# Stage 4: returns engine -> data/derived/
returns:
	PYTHONPATH=src $(PYTHON) -m f1fin.returns

# Stage 5: generate the GitHub Pages site in docs/
site:
	PYTHONPATH=src $(PYTHON) -m f1fin.report

test:
	$(PYTHON) -m pytest -q
