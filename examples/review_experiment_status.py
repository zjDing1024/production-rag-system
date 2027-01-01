"""Actual filesystem tool calls and independent receipt grading on invented runs."""
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from rag_foundation.experiment_status import Tools, status, MAX_READS
from rag_foundation import release_outbox as outbox
from rag_foundation.independent_evaluator import Contract, observe, grade

GOLD = Path(__file__).with_name("experiment_status_gold.json")


def write(root, rel, val):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(val), encoding="utf-8")


def point(root, epoch, active, historical=None):
    write(root, "next.json", {"epoch": epoch, "active": active, "historical": historical})
    (root / "next.json").replace(root / "active.json")


def make(root, name):
    point(root, 1, "g-17")
    samples = [[76, 6], [78, 18], [80, 24]]
    if name == "stale":
        samples = [[66, 6], [68, 18], [70, 24]]
    if name == "reset":
        samples = [[76, 6], [78, 18], [80, 9]]
    if name == "single":
        samples = [[80, 24]]
    if name in {"full_without_report", "wrong_report", "passed", "failed", "switch", "unstable"}:
        samples = [[80, 60]]
    for generation, run, total, progress in [
        ("g-17", "quartz", 60, samples), ("g-18", "jade", 40, [[80, 5]])]:
        write(root, generation+"/manifest.json", {"generation":generation,"run":run,"total":total})
        write(root, generation+"/progress.json", {"generation":generation,"run":run,"samples":progress})
    if name in {"wrong_report", "passed", "failed", "switch", "unstable"}:
        write(root, "g-17/evaluation.json",
              {"run":"obsolete" if name == "wrong_report" else "quartz",
               "generation":"g-17","completed":60,"gate":"fixture-final","minute":80,
               "outcome":"failed" if name == "failed" else "passed"})
    if name == "missing_source":
        (root / "g-17/progress.json").unlink()


def hashes(root):
    return {str(p.relative_to(root).as_posix()): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()}


class Transition(Tools):
    """A fixture owner changes only the active pointer between tool calls."""
    def __init__(self, root, unstable):
        super().__init__(root)
        self.unstable = unstable
        self.pointer_reads = 0

    def read(self, generation, kind):
        if kind == "active":
            self.pointer_reads += 1
            if self.pointer_reads == 2:
                point(self.root, 2, "g-18", "g-17")
            if self.pointer_reads == 4 and self.unstable:
                point(self.root, 3, "g-17")
        return super().read(generation, kind)


def trial(name, expected, control=None):
    with TemporaryDirectory() as temp:
        base = Path(temp)
        root = base / "input"
        make(root, name)
        before_files = hashes(root)
        agent = Transition(root, name == "unstable") if name in ("switch", "unstable") else Tools(root)
        sender, receiver = base/"send.db", base/"receive.db"
        outbox.initialize(sender, receiver)
        before = observe(sender, receiver)
        answer = status(agent, 80)
        after_files = hashes(root)
        unchanged = before_files == after_files
        if name in ("switch", "unstable"):
            unchanged = ({k:v for k,v in before_files.items() if k != "active.json"} ==
                         {k:v for k,v in after_files.items() if k != "active.json"})
        # Fixture-side independent expected tool sequence, not obtained from worker.
        paths = ["active.json","g-17/manifest.json","g-17/progress.json"]
        paths += ["g-17/evaluation.json"]
        if name != "missing_source":
            paths += ["active.json"]
        if name in ("switch", "unstable"):
            paths += ["active.json","g-18/manifest.json","g-18/progress.json","g-18/evaluation.json",
                      "g-17/manifest.json","g-17/evaluation.json","active.json"]
        def evidence_matches(claim):
            trace = claim.get("trace", [])
            if not unchanged or len(trace) > MAX_READS or [r.get("path") for r in trace] != paths:
                return False
            pointer_index = 0
            for row in trace:
                path = row["path"]
                if path == "active.json" and name in ("switch","unstable"):
                    # Expected values come from the fixture transition schedule.
                    generations = [(1, "g-17", None), (2, "g-18", "g-17"),
                                   (2, "g-18", "g-17"),
                                   (3, "g-17", None) if name == "unstable" else (2, "g-18", "g-17")]
                    ep, act, hist = generations[pointer_index]
                    pointer_index += 1
                    raw = json.dumps({"epoch":ep,"active":act,"historical":hist}).encode("utf-8")
                    if row["status"] != "ok" or row.get("sha256") != hashlib.sha256(raw).hexdigest():
                        return False
                elif path in after_files:
                    if row["status"] != "ok" or row.get("sha256") != after_files[path]:
                        return False
                elif row["status"] != "missing":
                    return False
            return True
        if control == "wrong_answer":
            answer["active"]["evaluation"] = "passed"
        publication = {"answer": answer, "trace": agent.trace}
        if control == "wrong_trace":
            publication["trace"] = agent.trace[:-1]
        if control != "no_delivery":
            key = outbox.stage(sender, "status-"+name, {"publication":publication,"released_revision":1})
            outbox.dispatch(sender,key,lambda k,b: outbox.receive(receiver,k,b),retry_safe=True)
        score, reason = grade(before, lambda: observe(sender, base/"absent.db" if control=="observer" else receiver),
                              Contract("status-"+name,1,expected,evidence_matches))
        return {"score": score,"reason":reason,"answer":answer,"reads":len(agent.trace),
                "input_integrity":unchanged}


def replay():
    gold = json.loads(GOLD.read_text(encoding="utf-8"))
    rows = {name: trial(name, expected) for name,expected in gold.items()}
    rows["false_final"] = trial("full_without_report",gold["full_without_report"],"wrong_answer")
    rows["wrong_trace"] = trial("running",gold["running"],"wrong_trace")
    rows["no_delivery"] = trial("running",gold["running"],"no_delivery")
    rows["observer"] = trial("running",gold["running"],"observer")
    if any(rows[n]["score"] != 1 or not rows[n]["input_integrity"] for n in gold):
        raise RuntimeError(rows)
    if [rows[n]["score"] for n in ("false_final","wrong_trace","no_delivery","observer")] != [0,0,0,None]:
        raise RuntimeError(rows)
    return {"gold_sha256": hashlib.sha256(GOLD.read_bytes()).hexdigest(), "results":rows}


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2))
