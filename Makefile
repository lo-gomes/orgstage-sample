.PHONY: install test lint smoke run-background stop
PY ?= python3
export PYTHONPATH := $(CURDIR)/build/packages:$(PYTHONPATH)

install:
	@$(PY) -c 'import pytest' 2>/dev/null || $(PY) -m pip install --quiet --target build/packages -r requirements-dev.txt

test:
	@mkdir -p build
	$(PY) -m pytest -q --junitxml=build/junit.xml

lint:
	$(PY) -m compileall -q service tests scripts
	$(PY) scripts/lint.py service tests scripts

# starts the service and returns once it answers
run-background:
	$(PY) scripts/service.py start

smoke:
	$(PY) scripts/service.py smoke

stop:
	$(PY) scripts/service.py stop
