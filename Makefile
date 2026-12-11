PY ?= python3
RELATE ?= relate
PORT ?= 8788

.PHONY: data store run launch test shot clean

data:
	$(PY) scripts/prepare_data.py

store:
	rm -rf trophic/data/florida-bay.rl
	$(RELATE) import --database trophic/data/florida-bay.rl \
	  --nodes Species=trophic/data/import_species.csv \
	  --relationships EATS=trophic/data/import_edges.csv

run:
	PYTHONPATH=. $(PY) -m trophic.api --port $(PORT)

launch:
	$(PY) scripts/launch.py

test:
	$(PY) scripts/test_parity.py
	$(PY) scripts/run_api_test.py

shot:
	$(PY) scripts/shot.py

clean:
	rm -rf trophic/__pycache__ scripts/__pycache__
