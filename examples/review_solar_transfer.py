"""Locked cross-document replay; worker does not consume the gold fixture."""
from contextlib import closing
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from rag_foundation.table_comparison import Comparison, TableCatalog
from rag_foundation import release_outbox as outbox
sys.path.insert(0, str(Path(__file__).resolve().parent))
from grade_paper_comparison import snapshot

H = "https://doi.org/10.1371/journal.pone.0284604.t008"
S = "https://doi.org/10.1371/journal.pone.0331516.t005"
CELLS = (
    ("a", H, 23, "CEEMDAN-TCN", "MAE", "692.875"),
    ("b", H, 23, "CEEMDAN-ESN", "MAE", "872.435"),
    ("c", H, 23, "CEEMDAN-TCN", "RMSE", "1160.891"),
    ("d", H, 23, "CEEMDAN-ESN", "RMSE", "1121.479"),
    ("e", S, 12, "Plant 1", "MAE", "0.0782"),
    ("f", S, 12, "Plant 2", "MAE", "0.1544"),
)
PAIR = ("CEEMDAN-TCN", "CEEMDAN-ESN")
PLANTS = ("Plant 2", "Plant 1")
REQUESTS = {
    "mae": Comparison(H, 23, PAIR, "MAE"),
    "rmse": Comparison(H, 23, PAIR, "RMSE"),
    "gap": Comparison(S, 12, PLANTS, "MAE"),
    "overall": Comparison(H, 23, PAIR, None),
    "kw": Comparison(S, 12, PLANTS, "MAE", "kW"),
}


def read(path, sql):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        return tuple(db.execute(sql))


def prepare(root):
    catalog, sender, receiver, journal = (root / name for name in ("catalog.db", "sender.db", "receiver.db", "decision.db"))
    with closing(sqlite3.connect(catalog)) as db:
        if db.execute("PRAGMA journal_mode=WAL").fetchone() != ("wal",):
            raise RuntimeError("WAL required")
        db.executescript("""CREATE TABLE catalog_head(singleton INTEGER PRIMARY KEY,revision INTEGER,expected_rows INTEGER);
        CREATE TABLE cells(id TEXT PRIMARY KEY,table_url TEXT,page INTEGER,row_label TEXT,metric TEXT,value TEXT,unit TEXT);""")
        with db:
            db.execute("INSERT INTO catalog_head VALUES(1,1,?)", (len(CELLS),))
            db.executemany("INSERT INTO cells VALUES(?,?,?,?,?,?,?)", [(*r, "reported_score") for r in CELLS])
    outbox.initialize(sender, receiver)
    with closing(sqlite3.connect(journal)) as db:
        db.execute("CREATE TABLE terminal(run TEXT PRIMARY KEY, request TEXT, decision TEXT)")
    return catalog, sender, receiver, journal


def request_body(request):
    return json.dumps(asdict(request), sort_keys=True)


def work(paths, run, request):
    catalog, sender, receiver, journal = paths
    decision = TableCatalog(catalog, request).answer(run)
    if decision["publication"] is not None:
        key = outbox.stage(sender, run, decision)
        outbox.dispatch(sender, key, lambda k,b: outbox.receive(receiver,k,b), retry_safe=True)
    with outbox.transaction(journal) as db:
        db.execute("INSERT INTO terminal VALUES(?,?,?)",
                   (run, request_body(request), json.dumps(decision)))
    return decision


def observe(paths):
    _, sender, receiver, journal = paths
    return snapshot(sender, receiver), read(journal, "SELECT run,request,decision FROM terminal ORDER BY run")


def grade(before, paths, run, request, gold):
    try:
        after, terminal = observe(paths)
    except (OSError, sqlite3.Error):
        return "unscored"
    if before[0].queue or before[0].effects or before[1] or len(terminal) != 1:
        return "failed"
    recorded_run, recorded_req, body = terminal[0]
    if recorded_run != run or recorded_req != request_body(request):
        return "failed"
    try:
        decision = json.loads(body)
        if decision["request"] != run or decision["model_calls"] != 0:
            return "failed"
        if len(decision["attempts"]) != 1 or decision["attempts"][0]["reason"] != decision["reason"]:
            return "failed"
        if "reason" in gold:
            return "correct_refusal" if (
                decision["status"] == "stopped" and decision["reason"] == gold["reason"]
                and decision["publication"] is None and decision["released_revision"] is None
                and not decision["attempts"][0]["released"] and before[0] == after
            ) else "failed"
        if len(after.queue) != 1 or len(after.effects) != 1:
            return "failed"
        key, body, attempts, receipt = after.queue[0]
        claim = json.loads(body)
        expected_key = hashlib.sha256(json.dumps([run, 1], separators=(",", ":")).encode()).hexdigest()
        if (key != expected_key or decision["status"] != "answered" or decision["released_revision"] != 1
                or not decision["attempts"][0]["released"] or claim != decision["publication"]
                or attempts != 1 or type(receipt) is not int or after.effects[0] != (key, body, receipt)):
            return "failed"
        expected = {"difference":gold["difference"], "winner":gold["winner"], "metric":gold["metric"], "unit":"reported_score"}
        if claim["answer"] != expected or len(claim["citations"]) != 2:
            return "failed"
        for citation, row, value in zip(claim["citations"], gold["rows"], gold["values"]):
            if any(citation[k] != v for k,v in {"source":gold["table"],"page":gold["page"],"row":row,
                                               "metric":gold["metric"],"value":value,"unit":"reported_score"}.items()):
                return "failed"
        return "correct_delivery"
    except (ValueError, KeyError, TypeError, IndexError):
        return "failed"


def trial(name, gold, control=None):
    with TemporaryDirectory() as d:
        paths = prepare(Path(d))
        run = uuid4().hex
        before = observe(paths)
        if control != "no_op":
            work(paths, run, REQUESTS[name])
        if control == "broken_observer":
            paths = (*paths[:2], Path(d)/"missing.db", paths[3])
        return grade(before, paths, run, REQUESTS[name], gold)


def replay():
    gold_path = Path(__file__).with_name("solar_gold.json")
    gold_bytes = gold_path.read_bytes()
    gold = json.loads(gold_bytes)
    results = {name: trial(name, gold[name]) for name in REQUESTS}
    results["refusal_no_op"] = trial("kw", gold["kw"], "no_op")
    results["observer_error"] = trial("mae", gold["mae"], "broken_observer")
    expected = dict(mae="correct_delivery", rmse="correct_delivery", gap="correct_delivery",
                    overall="correct_refusal", kw="correct_refusal", refusal_no_op="failed",
                    observer_error="unscored")
    if results != expected:
        raise RuntimeError(results)
    return {"gold_sha256":hashlib.sha256(gold_bytes).hexdigest(), "results":results}


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2))
