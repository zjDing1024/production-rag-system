"""Run three offline acceptance cases and print their actual release traces."""
from pathlib import Path
import runpy

EXPERIMENTS = Path(__file__).resolve().parents[1] / "experiments"
CASES = (
    ("agent", "migrating_conflict", ((1, 0, False), (2, 0, False)),
     None, "reviewed_value_conflict"),
    ("transfer", "late_recovery", ((1, 1, False), (2, 1, True)),
     2, "reviewed_claim_cited"),
    ("transfer", "late_removal", ((1, 1, False), (2, 0, False)),
     None, "no_matching_scope"),
)


def main():
    runners = {name: runpy.run_path(str(EXPERIMENTS / f"sqlite-paper-{name}-v1" /
                                        "replay.py"))["run_case"]
               for name in ("agent", "transfer")}
    print("case | revision:render:release (each attempt) | returned revision | reason")
    for runner, name, expected, revision, reason in CASES:
        result = runners[runner](name)["result"]
        trace = tuple((a["revision"], a["renderer_calls"], a["released"])
                      for a in result["attempts"])
        actual = (trace, result["released_revision"], result["reason"],
                  result["publication"] is not None, result["model_calls"])
        if actual != (expected, revision, reason, revision is not None, 0):
            raise RuntimeError(f"{name}: unexpected release trace: {actual!r}")
        attempts = ", ".join(f"{r}:{n}:{int(ok)}" for r, n, ok in trace)
        released = "-" if revision is None else revision
        print(f"{name} | {attempts} | {released} | {reason}")


if __name__ == "__main__":
    main()
