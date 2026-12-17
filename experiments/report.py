"""Regenerate every table and figure from the raw results, then list what is still pending.

    python -m experiments.report

Equivalent to experiments.analyze; kept as the single entry point named in RESULTS.md. Tracks
that have not finished for every configuration (the LLM-generated phase-2 track is slow on a
CPU) are left out of the tables and listed under "Pending tracks" in results/tables.md; rerun
this command after they finish to fold them in.
"""

from __future__ import annotations

from experiments.analyze import main

if __name__ == "__main__":
    raise SystemExit(main())
