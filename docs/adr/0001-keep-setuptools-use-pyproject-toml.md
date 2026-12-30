# 1. Keep setuptools, use pyproject.toml

- Status: Accepted
- Date: 2026-12-30
- Discussion: [#231](https://github.com/gruns/icecream/issues/231), [#232](https://github.com/gruns/icecream/issues/232)

## Context

Package metadata is in `setup.py`, which runs code to read it from `icecream/__version__.py`.
The project does not declare a build backend, so pip uses the legacy setuptools backend.
`pyproject.toml` is the standard place for metadata and the build backend, but it contains only the mypy config.

We considered Poetry, Hatch and uv.
IceCream is a small pure Python package, so a new build tool adds a dependency without solving a problem we have.

## Decision

- Keep setuptools and declare it as the build backend in `pyproject.toml`.
- Move the package metadata from `setup.py` to `[project]` in `pyproject.toml`.
- For now, keep `setup.py` only for the custom `test` and `publish` commands.
- Eventually, replace these commands and remove `setup.py`.

## Consequences

- Contributors do not need to learn a new tool.
- Builds need setuptools 61 or later, the first version that reads `[project]`.
