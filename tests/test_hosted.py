"""Deployment and Groq analysis checks; cloud mocked, disposable DB."""
import unittest
from unittest.mock import patch, Mock
from fastapi.testclient import TestClient
from tests.test_app import m
from app import main
from app.agent import review

class HostedTests(unittest.TestCase):
    def setUp(self):
        self.host="neveragain-demo.onrender.com"
        self.pw="test-only-password-123456789"
        self.client=TestClient(main.app,base_url="https://"+self.host)
        self.config=patch.multiple(main,HOSTED=True,HOSTNAME=self.host,DEMO_PASSWORD=self.pw)
        self.config.start()
        self.addCleanup(self.config.stop)

    def test_password_and_origin(self):
        self.assertEqual(self.client.get("/healthz").status_code,200)
        self.assertEqual(self.client.get("/").status_code,401)
        self.assertEqual(self.client.get("/api/state").status_code,401)
        self.assertEqual(self.client.get("/static/app.js").status_code,401)
        self.assertEqual(self.client.get("/api/state",auth=("demo","wrong")).status_code,401)
        auth=("demo",self.pw)
        self.assertEqual(self.client.get("/api/state",auth=auth).status_code,200)
        self.assertEqual(self.client.post("/api/analysis",auth=auth,json={"run_id":"missing"}).status_code,403)
        self.assertEqual(self.client.post("/api/analysis",auth=auth,json={"run_id":"missing"},headers={"Origin":"https://evil.example"}).status_code,403)
        self.assertEqual(self.client.post("/api/analysis",auth=auth,json={"run_id":"missing"},headers={"Origin":"https://"+self.host}).status_code,400)

    def test_fail_closed_and_bad_host(self):
        with patch.object(main,"DEMO_PASSWORD",""):
            self.assertEqual(self.client.get("/").status_code,503)
        self.assertEqual(self.client.get("/",headers={"Host":"other.example"},auth=("demo",self.pw)).status_code,403)

    def test_analysis_evidence_cached(self):
        r=review("coupon-return","full")
        self.assertEqual(r["status"],"regression")
        fake=Mock()
        fake.json.return_value={"choices":[{"message":{"content":'{"explanation":"The duplicate guard is missing.","recommendation":"Restore the guard and run the full suite.","limitation":"Synthetic fixture."}'}}]}
        with patch.object(m,"LIVE",True),patch.object(m,"GK","test-only-key"),patch.object(m,"CALLS",0),patch.object(m,"CAP",3),patch.object(m.httpx,"post",return_value=fake) as request:
            for _ in range(2):
                result=self.client.post("/api/analysis",auth=("demo",self.pw),headers={"Origin":"https://"+self.host},json={"run_id":r["id"]})
                self.assertEqual(result.status_code,200)
                self.assertEqual(result.json()["source"],"Groq")
            request.assert_called_once()
            self.assertEqual(m.CALLS,1)
            self.assertIn("test_duplicate_coupon",str(request.call_args.kwargs["json"]))
            self.assertEqual(m.get("runs",r["id"])["status"],"regression")

    def test_model_failure_does_not_change_verdict(self):
        r=review("coupon-return","full")
        with patch.object(m,"LIVE",True),patch.object(m,"GK","test-only-key"),patch.object(m,"CALLS",0),patch.object(m,"CAP",3),patch.object(m.httpx,"post",side_effect=RuntimeError("secret detail")):
            result=self.client.post("/api/analysis",auth=("demo",self.pw),headers={"Origin":"https://"+self.host},json={"run_id":r["id"]})
            self.assertEqual(result.status_code,409)
            self.assertNotIn("secret detail",result.text)
            self.assertIsNone(m.get("analyses",r["id"]))
            self.assertEqual(m.get("runs",r["id"])["status"],"regression")
