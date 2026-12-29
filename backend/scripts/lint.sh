#!/usr/bin/env bash

set -e
set -x

# Checks the code and reports problems. It changes no files.
#
# mypy checks types, for example passing an `int | None` where an `int` is expected.
#
# ruff check reads the code and reports things that are probably wrong or messy:
#   - unused imports or variables
#   - names that are used but never defined
#   - print() left in app code
#   - unsorted imports
#   - a bare except: that would hide errors
#
# ruff format --check fails if any file is not formatted. Run format.sh to fix that.

mypy app
ruff check app
ruff format app --check
