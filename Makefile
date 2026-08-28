.PHONY: install test check validate quick all

install:
	python -m pip install -e ".[dev]"

test:
	python -m pytest

check:
	python -m compileall -q src scripts tests

validate:
	python scripts/validate_inputs.py
	python scripts/validate_results.py

quick:
	python scripts/run_analysis.py --profile quick

all: check test validate
