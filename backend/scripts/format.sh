#!/bin/sh -e
set -x

# Fixes the code in place. Run it before committing.
#
# ruff check --fix applies the lint fixes that can be made automatically
# (see lint.sh for what ruff check looks for).
#
# ruff format rewrites the layout of the code:
#   - indentation and spacing
#   - line length, wrapping long lines
#   - single or double quotes
#   - trailing commas and blank lines
# The code behaves the same afterwards; only how it looks changes.

ruff check app scripts --fix
ruff format app scripts
