from pathlib import Path
import json
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"examples"))
from review_experiment_status import replay, make, write
from rag_foundation.experiment_status import Tools, status, SourceError, MAX_BYTES, MAX_READS


class ExperimentStatusTests(unittest.TestCase):
    def test_frozen_replay(self):
        result = replay()
        self.assertEqual(result["gold_sha256"], "cd206b65ad9a4bdac04022eb1400b3e53dc91b2b5c3f8a1de831285666f89c2c")
        self.assertEqual([r["score"] for r in result["results"].values()], [1]*11+[0,0,0,None])

    def test_scope_and_limit(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            make(root, "running")
            tools = Tools(root)
            with self.assertRaises(SourceError):
                tools.read("../outside", "manifest")
            (root/"g-17/progress.json").write_bytes(b"x"*(MAX_BYTES+1))
            self.assertEqual(status(tools,80)["reason"],"source_unverified")
            while tools.dispatcher.calls < MAX_READS:
                tools.read(None,"active")
            with self.assertRaises(SourceError):
                tools.read(None,"active")

    def test_report_before_training_completion(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            make(root, "passed")
            report = json.loads((root/"g-17/evaluation.json").read_text())
            report["minute"] = 79
            write(root,"g-17/evaluation.json",report)
            self.assertEqual(status(Tools(root),80)["active"]["evaluation"],"unverified")
