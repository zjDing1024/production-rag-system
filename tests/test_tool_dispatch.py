from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"examples"))
from review_tool_dispatch import replay
from rag_foundation.tool_dispatch import Dispatcher, Tool, Outcome


class DispatcherTests(unittest.TestCase):
    def test_end_to_end(self):
        self.assertEqual([r["score"] for r in replay().values()],[1]*7+[0,0])

    def test_no_retry_and_bounded_attempts(self):
        invoked=[]
        def handler(arg):
            invoked.append(arg)
            return Outcome(value=arg,bytes_read=1)
        d=Dispatcher("r","x",{"echo":Tool(int,handler,2)},2,10)
        self.assertEqual(d.call("unknown",{}).error,"invalid_tool")
        self.assertEqual(d.call("echo","4").value,4)
        self.assertEqual(d.call("echo","5").error,"budget")
        self.assertEqual(d.call("echo","6").error,"budget")
        self.assertEqual(invoked,[4])
        self.assertEqual(len(d.trace),3)

    def test_handler_failure_stops_without_retry(self):
        invoked=[]
        def handler(arg):
            invoked.append(arg)
            raise OSError("fixture")
        d=Dispatcher("r","x",{"read":Tool(int,handler,2)},3,10)
        self.assertEqual(d.call("read",1).error,"handler_failure")
        self.assertEqual(d.call("read",1).error,"handler_failure")
        self.assertEqual(invoked,[1])
