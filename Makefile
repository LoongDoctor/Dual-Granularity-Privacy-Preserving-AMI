PYTHON ?= python3
DATASET ?= data/electricityloaddiagrams20112014.zip
OUTPUT ?= outputs/full_run

export PYTHONPATH := $(CURDIR)/src$(if $(PYTHONPATH),:$(PYTHONPATH))
export MPLCONFIGDIR ?= $(CURDIR)/.cache/matplotlib

.PHONY: install test verify-reference paper-figures paper-figures-with-data quick full

install:
	$(PYTHON) -m pip install -r requirements.txt

test:
	$(PYTHON) -m pytest -q tests

verify-reference:
	$(PYTHON) scripts/verify_reference_results.py

paper-figures:
	$(PYTHON) scripts/reproduce_paper_artifacts.py --output outputs/paper_artifacts

paper-figures-with-data:
	test -f "$(DATASET)" || (echo "Dataset not found: $(DATASET)" >&2; exit 2)
	$(PYTHON) scripts/reproduce_paper_artifacts.py --dataset "$(DATASET)" --output outputs/paper_artifacts

quick:
	bash scripts/run_quick_demo.sh

full:
	test -f "$(DATASET)" || (echo "Dataset not found: $(DATASET)" >&2; exit 2)
	bash scripts/run_full_experiments.sh "$(DATASET)" "$(OUTPUT)"
