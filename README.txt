REPOMAP — the codebase atlas
============================

One command turns any repository into a single interactive HTML file:
structure, dependencies, dead code, cycles, churn hotspots, token costs.

USAGE
  python repomap.py <path-to-repo> -o map.html
  Open map.html in any browser. That's it.

  Requires: Python 3.8+. Nothing else. No pip install, no account,
  no upload — your code never leaves your machine.

WHAT YOU GET
  • Treemap of the whole repo — files sized by lines, colored by
    language (GitHub linguist palette). Click dirs to zoom.
  • Real dependency graph: imports resolved per language —
    Python, JS/TS/JSX/Vue/Svelte, Rust (mod/crate), Go packages,
    C/C++ includes, Java, CSS @import.
  • Dead code: files nothing imports and that import nothing.
  • Cycles: circular dependencies via Tarjan SCC — flagged in the
    map and listed in the Cycles tab.
  • Hubs: most-imported files (your load-bearing modules).
  • Hotspots: churn x size from git history — where bugs live.
  • Token budget: click files to tally ~token cost for LLM context.
  • Per-file metrics: fan-in, fan-out, instability, commits, age.
  • Search/filter, shareable single-file output — send the HTML
    to anyone, no setup needed on their end.

NOTES
  • Runs against git history when the folder is a repo (churn/age);
    falls back to file mtimes otherwise.
  • Heuristic import parsing — resolves standard patterns; exotic
    dynamic imports may not resolve. Treat flags as leads, not gospel.
  • template.html must sit next to repomap.py.
