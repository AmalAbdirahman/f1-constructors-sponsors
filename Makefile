PYTHON ?= python

.PHONY: all data returns site test

all: data returns site

# Stage 3: download and cache prices and FX into data/raw/
data:
	PYTHONPATH=src $(PYTHON) -m f1fin.data

# Stage 4/7: returns engine -> data/derived/ (provisional table in *_provisional.csv, final in the plain names). Refuses to run before the finish day
# settles (next day 02:00 UTC); add ARGS=--allow-unsettled for a labelled preview.
returns:
	PYTHONPATH=src $(PYTHON) -m f1fin.returns --finish provisional $(ARGS)
	PYTHONPATH=src $(PYTHON) -m f1fin.returns --finish final $(ARGS)

# Stage 5: generate the GitHub Pages site in docs/
site:
	PYTHONPATH=src $(PYTHON) -m f1fin.report

test:
	$(PYTHON) -m pytest -q
