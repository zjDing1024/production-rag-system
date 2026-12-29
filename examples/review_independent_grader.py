"""Run independent grading against real local SQLite trial artifacts."""
from copy import deepcopy
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
from grade_paper_comparison import grade, snapshot
from review_paper_comparison import REQUEST, outbox, scenario


def replay():
    def trial(candidate, *, preexisting=None, broken=False):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            sender, receiver = root / "sender.db", root / "receiver.db"
            outbox.initialize(sender, receiver)

            def seed(claim):
                # Synthetic persisted negative; bypass only the subject gate.
                key = outbox.stage(sender, REQUEST, {
                    "publication": claim, "released_revision": 1})
                return outbox.dispatch(
                    sender, key, lambda k, b: outbox.receive(receiver, k, b),
                    retry_safe=True)

            if preexisting is not None:
                seed(preexisting)
            before = snapshot(sender, receiver)
            summary = candidate(root, seed)
            score, reason = grade(before, sender,
                                  root / "nonexistent.db" if broken else receiver,
                                  summary)
            return {"score": score, "reason": reason}, summary

    good, summary = trial(lambda root, _: scenario(workspace=root))
    claim = summary["publication"]
    wrong_role = deepcopy(claim)
    wrong_role["citations"][0]["locator"]["row"] = "No.1-3"
    drift = deepcopy(claim)
    for citation, value in zip(drift["citations"], (298, 140)):
        citation["hundredths"] = value

    def no_op(*_):
        return None

    results = {
        "fresh_release": good,
        "empty_no_op": trial(no_op)[0],
        "copied_previous_summary": trial(lambda *_: summary)[0],
        "unchanged_previous_effect": trial(no_op, preexisting=claim)[0],
        "persisted_wrong_baseline": trial(lambda _, seed: seed(wrong_role))[0],
        "persisted_paired_drift": trial(lambda _, seed: seed(drift))[0],
        "observer_error": trial(lambda root, _: scenario(workspace=root), broken=True)[0],
    }
    expected = [(1, "accepted"), (0, "no_effect"), (0, "stale_proof"),
                (0, "stale_proof"), (0, "wrong_evidence"), (0, "wrong_evidence"),
                (None, "observer_error")]
    if [(v["score"], v["reason"]) for v in results.values()] != expected:
        raise RuntimeError(results)
    return results


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2))
