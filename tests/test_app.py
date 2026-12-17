"""Functional checks against trusted synthetic fixtures; live services mocked separately."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

# No accidental writes to user database or paid services.
_TEMP=tempfile.TemporaryDirectory()
os.environ["NEVERAGAIN_DB"]=str(Path(_TEMP.name)/"checks.db")
os.environ["NEVERAGAIN_LIVE"]="0"

from app import memory as m
from app.agent import review, feedback, benchmark, changed_functions
from app.catalog import run_tests, TESTS, CASES, diff_for
from app.main import app
from fastapi.testclient import TestClient

class EndToEnd(unittest.TestCase):
    def setUp(self):
        with m.connect() as db:
            for table in ("incidents","runs","events","benchmarks","synced"):
                db.execute(f"DELETE FROM {table}")
        self.client=TestClient(app)
        r=self.client.post("/api/seed",json={"reviewer":"test"})
        self.assertEqual(r.status_code,200)
        self.assertEqual(len(r.json()),3)

    def test_real_fail_fix_and_feedback(self):
        r=self.client.post("/api/review",json={"case_id":"coupon-return"}).json()
        self.assertEqual(r["status"],"regression")
        self.assertEqual(r["incidents"],["BUG-001"])
        self.assertEqual(r["tests"][0]["test"],"test_duplicate_coupon")
        self.assertIn("ValueError not raised",r["tests"][0]["output"])
        f=self.client.post("/api/rerun",json={"run_id":r["id"]}).json()
        self.assertEqual(f["status"],"covered_pass")
        for _ in range(2):
            result=self.client.post("/api/feedback",json={"run_id":f["id"],"reviewer":"test"})
            self.assertEqual(result.status_code,200)
        self.assertEqual(len(m.items("events")),1)

    def test_learning_and_unverified(self):
        before=review("loyalty-heldout")
        self.assertEqual(before["status"],"unverified")
        m.verify_incident("BUG-004","test")
        after=review("loyalty-heldout")
        self.assertEqual(after["status"],"regression")
        self.assertIn("BUG-004",after["incidents"])

    def test_safe_and_novel(self):
        self.assertEqual(review("coupon-safe")["status"],"covered_pass")
        self.assertEqual(review("email-novel")["status"],"unverified")
        self.assertEqual(review("email-novel","full")["status"],"regression")

    def test_unsafe_inputs(self):
        self.assertEqual(self.client.post("/api/review",json={"case_id":"../../other"}).status_code,404)
        self.assertEqual(self.client.post("/api/seed",json={"reviewer":"x"},headers={"Origin":"https://example.org"}).status_code,403)
        self.assertEqual(self.client.post("/api/review",json={"case_id":"coupon-return","strategy":"shell"}).status_code,422)
        with self.assertRaises(ValueError): run_tests("coupon-return",["../../evil"])

    def test_hindsight_mapping_path_with_mock(self):
        incident=m.get("incidents","BUG-001")
        with patch.object(m,"LIVE",True),patch.object(m,"GK","mock-key"),patch.object(m,"recall",return_value=([incident],["BUG-001 duplicate coupon"],"hindsight")),patch.object(m,"groq_pick") as rank:
            r=review("coupon-return")
            self.assertEqual(r["source"],"hindsight")
            self.assertFalse(r["degraded"])
            self.assertEqual(r["status"],"regression")
            self.assertEqual(r["selection_path"],"hindsight_exact_scope")
            rank.assert_not_called()

    def test_broad_recall_is_filtered_across_all_cases(self):
        records=m.active_records()
        with patch.object(m,"LIVE",True),patch.object(m,"GK","mock-key"),patch.object(m,"recall",return_value=(records,["BUG-001 BUG-002 BUG-003"],"hindsight")),patch.object(m,"groq_pick") as rank:
            results={cid:review(cid,records=records,persist=False) for cid in CASES}
            rank.assert_not_called()
            self.assertEqual(sum(len(x["tests"]) for x in results.values()),7)
            self.assertEqual(sum(x["status"]=="regression" for x in results.values()),4)
            self.assertTrue(all(not r["degraded"] for r in results.values()))
            self.assertEqual(results["email-novel"]["status"],"unverified")
            self.assertEqual(results["loyalty-heldout"]["status"],"unverified")
            self.assertEqual(changed_functions(diff_for("shipping-safe")),{"shipping"})

    def test_scoped_recall_miss_is_explicit(self):
        with patch.object(m,"LIVE",True),patch.object(m,"recall",return_value=([m.get("incidents","BUG-003")],["BUG-003"],"hindsight")):
            r=review("coupon-return")
            self.assertTrue(r["degraded"])
            self.assertEqual(r["selection_path"],"recall_scope_miss")
            self.assertEqual(r["source"],"local fallback")
            self.assertEqual(r["status"],"regression")

    def test_ambiguous_scope_groq_failure_is_diagnostic(self):
        incident=m.get("incidents","BUG-001")
        with patch.object(m,"LIVE",True),patch.object(m,"GK","mock-key"),patch.object(m,"recall",return_value=([incident],["BUG-001"],"hindsight")),patch("app.agent.changed_functions",return_value=set()),patch.object(m,"groq_pick",side_effect=ValueError("private error text")):
            r=review("coupon-return")
            self.assertTrue(r["degraded"])
            self.assertEqual(r["selection_error"],"ValueError")
            self.assertEqual(r["selection_path"],"ranking_fallback")
            self.assertNotIn("private error text",str(r))

    def test_cloud_failure_is_degraded(self):
        with patch.object(m,"LIVE",True),patch.object(m,"recall",return_value=([],[],"error:TimeoutError")):
            r=review("coupon-return")
            self.assertTrue(r["degraded"])
            self.assertEqual(r["source"],"local fallback")

    def test_benchmark_ground_truth(self):
        result=benchmark()
        self.assertEqual(len(result["rows"]),12)
        self.assertEqual(result["summary"]["full"]["all_detected"],8)
        self.assertEqual(result["summary"]["memory"]["known_detected"],4)
        self.assertEqual(result["summary"]["memory"]["false_alerts"],0)
        self.assertLess(result["summary"]["memory"]["tests"],result["summary"]["full"]["tests"])

if __name__=="__main__": unittest.main()
