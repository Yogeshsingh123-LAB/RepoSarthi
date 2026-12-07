# Developer shortcuts. Override the interpreter with `make PYTHON=/path/to/python`.
PYTHON ?= python
BASH ?= bash

.PHONY: test build demo

test:
	$(PYTHON) -m pytest

build:
	$(PYTHON) -m build

demo:
	"$(BASH)" demo.sh "$(PYTHON)"