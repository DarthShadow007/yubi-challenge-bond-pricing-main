PY ?= python3
VENV = .venv
BIN = $(VENV)/bin

.PHONY: setup test run bench docker-build docker-run clean

setup:
	$(PY) -m venv $(VENV)
	$(BIN)/pip install --no-cache-dir -r requirements.txt

test: setup
	$(BIN)/pytest

# ONE-COMMAND RUN: builds env, runs sample end-to-end
run: setup
	PYTHONPATH=src $(BIN)/python -m bondengine

bench: setup
	PYTHONPATH=src $(BIN)/python -m bondengine.bench

docker-build:
	docker build -t bondengine .

docker-run: docker-build
	docker run --rm bondengine

clean:
	rm -rf $(VENV) .pytest_cache .hypothesis