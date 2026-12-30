.PHONY: install test lint smoke run-background stop
PY ?= python3

install:
	@$(PY) -c 'import pytest' 2>/dev/null || $(PY) -m pip install --quiet -r requirements-dev.txt

test:
	@mkdir -p build
	$(PY) -m pytest -q --junitxml=build/junit.xml

lint:
	$(PY) -m compileall -q service tests
	$(PY) scripts/lint.py service tests

smoke:
	curl -fsS --max-time 5 http://127.0.0.1:8080/ | grep -q hello

run-background: stop
	@mkdir -p build
	nohup $(PY) -m service > build/service.log 2>&1 & echo $$! > build/service.pid

# the number of the program that run-background started; an old number is harmless
stop:
	@if [ -s build/service.pid ]; then kill `cat build/service.pid` 2>/dev/null; echo > build/service.pid; fi; true
