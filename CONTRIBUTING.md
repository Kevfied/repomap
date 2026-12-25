# Contributing to RepoMap

RepoMap is a zero-dependency Python tool — stdlib only, one file (`repomap.py`) + one template (`template.html`). Keeping it dependency-free is a hard requirement: it should run on any machine with Python 3.8+.

## Running it

```
python repomap.py /path/to/repo -o map.html
```

## Where to help

Check the [good first issue](https://github.com/Kevfied/repomap/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22) label — language resolvers, treemap layout, and live-watch mode are all open.

## Language resolvers

Each language maps import statements to real files in `RESOLVERS`. The rules that matter:

- Resolve relative imports against the importing file's directory
- Handle multi-line import statements
- Return resolved repo-relative paths or `None` for external deps
- Config/entrypoint files (`vite.config.ts`, `setup.py`, etc.) should never flag as orphans — add to `ENTRY_NAMES` / `ENTRY_DIRS`

## Testing your change

Point it at a real repo in that language and check: resolved dep count goes up, no false orphans, cycles are real.

```
python repomap.py C:/path/to/some-java-project -o test.html
```

PRs welcome — keep the single-file, zero-dep constraint.
