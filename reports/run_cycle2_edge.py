"""Cycle 2 size-independent check: the cycle-2 variants at a $20,000 start (min lot rarely binds), stop_out,
7 start dates. Compare on avg R / total R (and dollars). Real Dukascopy XAUUSD only. No orders, no broker."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_cycle2_grid as c2  # noqa: E402
import run_refinement_edge_check as er  # noqa: E402

er.CONVENTIONS = ("stop_out",)
er.BASE_KW = {"release_times": ()}
er.OUT = Path("/workspace/ashtar/extracted/reports/cycle2_edge_check.json")
er.VARIANTS = {name: kw for name, _grp, kw in c2.SINGLES + c2.STAGE2[1:] + c2.STRONG[1:]}
_ORIGINAL_RUN_ONE = er.run_one


def run_one(spec: dict) -> dict:
    kw = dict(spec["kw"])
    if "_releases" in kw:
        which, before, after = kw.pop("_releases")
        kinds = c2.HIGH_IMPACT if which == c2.HIGH else None
        kw.update(release_times=c2.load_release_times(kinds) if kinds else c2.load_release_times(),
                  release_before_minutes=before, release_after_minutes=after)
    return _ORIGINAL_RUN_ONE(dict(spec, kw=kw))


if __name__ == "__main__":
    er.run_one = run_one  # er.main resolves run_one at call time
    er.main()
