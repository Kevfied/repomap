# RepoMap

**Understand any codebase in 30 seconds.** One command → one interactive HTML file: every file, every dependency, every dead end — visualized.

```
python repomap.py <repo> -o map.html
```

**[Live demo → RepoMap analyzing pallets/flask](https://kevfied.github.io/repomap/demo.html)** — 216 files, 186 resolved deps, and it flags a real 20-file circular component inside Flask's core.

**[Get the full version — $19 on Gumroad](https://gumroad.com/l/xwbzvt)** · [Launching on Product Hunt Dec 26](https://www.producthunt.com/posts/repomap-2)

![RepoMap — Flask codebase mapped: treemap + cycle detection](assets/screenshot.png)


No dependencies beyond Python 3.8+. No account. Fully offline — your proprietary code never leaves your machine.

## What you get

- **Navigable treemap** — files sized by lines of code, colored by language (GitHub linguist palette), click dirs to zoom
- **Real dependency graph** — imports resolved per-language to actual files:
  Python · JS/TS/JSX/Vue/Svelte · Rust (`mod`/`crate`) · Go packages · C/C++ includes · Java · CSS
- **Dead code detection** — files nothing depends on and that depend on nothing
- **Dependency cycles** — Tarjan SCC, the circular imports that make refactors terrifying
- **Hub files** — most-imported modules; break them and everything breaks
- **Hotspots** — churn × size from git history; where the bugs breed
- **Token budget** — tally ~token cost of any file selection for LLM context
- **Per-file metrics** — fan-in, fan-out, instability, commits, last change

## Usage

```bash
python repomap.py /path/to/repo          # writes repomap.html
python repomap.py . -o map.html
```

Open the output in any browser. Share it freely — it's one self-contained file.

- Git repos get churn + age data from `git log` (one pass); non-git folders fall back to mtimes
- `template.html` must sit next to `repomap.py`
- Heuristic parsing: standard import patterns resolve; exotic dynamic imports may not — treat flags as leads, not gospel

## Example output

Tested on a Tauri v2 app (Rust + TypeScript + Python): 107 files, 58 resolved dependencies, hub detection (`api.ts` fan-in 4), git churn hotspots — all in a 60KB HTML file.

## License

MIT
