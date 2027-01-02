"""Independent expected trace and actual SQLite delivery for structured dispatch."""
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from review_experiment_status import make, point, hashes
from rag_foundation.experiment_status import Tools, status, MAX_BYTES
from rag_foundation import release_outbox as outbox
from rag_foundation.independent_evaluator import Contract, observe, grade

# Gold authored before running; expected paths and result independent of worker.
ACTIVE = {"as_of_minute": 80, "active": {"run":"quartz", "generation":"g-17",
    "completed":24, "total":60, "last_progress_minute":80,
    "training_eta_minutes":[6,12], "eta_reason":"recent_rates",
    "evaluation":"unverified"}, "historical":None, "reason":"verified"}
UNKNOWN = {"as_of_minute":80,"active":None,"historical":None,"reason":"source_unverified"}
BASE = ["active.json","g-17/manifest.json","g-17/progress.json","g-17/evaluation.json"]
HISTORY = BASE + ["g-18/manifest.json","g-18/evaluation.json","active.json"]


def trial(name, control=None):
    with TemporaryDirectory() as temp:
        base=Path(temp)
        root=base/"input"
        make(root,"running")
        point(root,1,"g-17","g-18")
        if name=="corrupt_history":
            (root/"g-18/evaluation.json").write_bytes(b"{")
        if name=="corrupt_active":
            (root/"g-17/progress.json").write_bytes(b"{")
        before_files=hashes(root)
        files={p:(root/p).read_bytes() for p in before_files}
        calls=6 if name=="call_budget" else 14
        # Enough for one read's reservation, not the second.
        limit=MAX_BYTES+1 if name=="byte_budget" else 14*(MAX_BYTES+1)
        agent=Tools(root,"req-"+name,"exec-"+name,calls,limit)
        sender,receiver=base/"send.db",base/"receive.db"
        outbox.initialize(sender,receiver)
        before=observe(sender,receiver)
        if name in ("invalid_tool","invalid_args"):
            tool="write_status" if name=="invalid_tool" else "read_status"
            res=agent.dispatcher.call(tool,{"generation":"../escape","kind":"manifest"})
            answer={"error":res.error}
            expected={"error":"invalid_tool" if name=="invalid_tool" else "invalid_arguments"}
            paths=[None]
        else:
            answer=status(agent,80)
            expected=ACTIVE if name in ("missing_history","corrupt_history") else UNKNOWN
            paths=(HISTORY if name in ("missing_history","corrupt_history") else
                   BASE[:3] if name=="corrupt_active" else
                   HISTORY[:-1]+[None] if name=="call_budget" else ["active.json",None])
        unchanged=hashes(root)==before_files
        trace=agent.dispatcher.trace
        def evidence_matches(claim):
            rows=claim.get("trace",[])
            if not unchanged or len(rows)!=len(paths):
                return False
            total=0
            for i,(row,path) in enumerate(zip(rows,paths),1):
                if (row.get("request_id")!="req-"+name or row.get("run_id")!="exec-"+name
                        or row.get("call_id")!=i
                        or row.get("invoked") is not (path is not None)
                        or row.get("tool")!=("write_status" if name=="invalid_tool" else "read_status")):
                    return False
                if path is None:
                    err=expected["error"] if name.startswith("invalid") else "budget"
                    if row.get("error")!=err or row.get("bytes_read")!=0 or "evidence" in row:
                        return False
                    continue
                evidence=row.get("evidence",{})
                raw=files.get(path)
                error="unreadable" if raw==b"{" else None
                expect_status="error" if error else "missing" if raw is None else "ok"
                size=len(raw) if raw is not None else 0
                if (row.get("error")!=error or row.get("bytes_read")!=size
                        or evidence.get("path")!=path or evidence.get("status")!=expect_status):
                    return False
                if raw is not None and (evidence.get("sha256")!=hashlib.sha256(raw).hexdigest()
                                        or evidence.get("bytes")!=size):
                    return False
                total+=size
            return total<=limit
        if control=="skip_pointer":
            trace=trace[:-1]
        if control=="false_current":
            answer=ACTIVE
        publication={"answer":answer,"trace":trace}
        key=outbox.stage(sender,"dispatch-"+name,{"publication":publication,"released_revision":1})
        outbox.dispatch(sender,key,lambda k,b:outbox.receive(receiver,k,b),retry_safe=True)
        score,reason=grade(before,lambda:observe(sender,receiver),
                          Contract("dispatch-"+name,1,expected,evidence_matches))
        return {"score":score,"reason":reason,"answer":answer,"trace":trace,
                "input_integrity":unchanged}


def replay():
    names=("missing_history","corrupt_history","corrupt_active","call_budget","byte_budget","invalid_tool","invalid_args")
    rows={name:trial(name) for name in names}
    rows["skipped_pointer"]=trial("corrupt_history","skip_pointer")
    rows["fabricated_current"]=trial("byte_budget","false_current")
    if [r["score"] for r in rows.values()]!=[1]*7+[0,0] or not all(r["input_integrity"] for r in rows.values()):
        raise RuntimeError(rows)
    return rows


if __name__=="__main__":
    print(json.dumps(replay(),indent=2))
