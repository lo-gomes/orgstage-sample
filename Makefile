.PHONY: install test lint smoke run-background stop
PY ?= python3
# no compiled code is kept or read: after two quick changes of the same size it would be the wrong one
export PYTHONDONTWRITEBYTECODE := 1
export PYTHONPYCACHEPREFIX := $(CURDIR)/build/no-bytecode
export PYTHONPATH := $(CURDIR)/build/packages:$(PYTHONPATH)

install:
	@$(PY) -c 'import pytest' 2>/dev/null || $(PY) -m pip install --quiet --target build/packages -r requirements-dev.txt

test:
	@mkdir -p build
	$(PY) -m pytest -q --junitxml=build/junit.xml

lint:
	$(PY) scripts/lint.py service tests scripts

# starts the service and returns once it answers
run-background:
	$(PY) scripts/service.py start

smoke:
	$(PY) scripts/service.py smoke

stop:
	$(PY) scripts/service.py stop
