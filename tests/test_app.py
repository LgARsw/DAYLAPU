"""Контроль кода возврата без доступа к рабочим данным и реальному поставщику ИИ."""
from contextlib import contextmanager
import json
import os
import unittest
from unittest.mock import patch, MagicMock

import httpx
from fastapi.testclient import TestClient
from app import main, llm


class FlowTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(main.app)
        self.addCleanup(self.client.close)
        self.conn = MagicMock()
        self.goal = 150
        self.raised = 100
        self.inserts = []
        def query(statement, params=None):
            cursor = MagicMock()
            if "FOR UPDATE" in statement:
                record = {"goal": self.goal} if params[0] == 3 else None
            elif "AS raised" in statement:
                record = {"raised": self.raised}
            elif "INSERT INTO donations" in statement:
                self.inserts.append(params)
                record = {"id":8}
            else:
                raise AssertionError(statement)
            cursor.fetchone.return_value = record
            return cursor
        self.conn.execute.side_effect = query

        @contextmanager
        def open_conn():
            yield self.conn
        db_patch = patch.object(main, "connect", open_conn)
        db_patch.start()
        self.addCleanup(db_patch.stop)
        report_patch = patch.object(main, "report_payload", return_value={"collected":470,"spent":400,"balance":70})
        report_patch.start()
        self.addCleanup(report_patch.stop)

    def pay(self, amount, pet_id=3):
        return self.client.post("/api/donations",json={"pet_id":pet_id,"comment":"Корм","amount":amount})

    def test_limit(self):
        self.assertEqual(self.pay(51).status_code,409)
        self.assertEqual(len(self.inserts),0)
        self.assertEqual(self.pay(50).status_code,201)
        self.assertEqual(len(self.inserts),1)

    def test_closed(self):
        self.raised=150
        self.assertEqual(self.pay(1).status_code,409)
        self.raised=170
        self.assertEqual(self.pay(1).status_code,409)
        self.assertFalse(self.inserts)

    def test_unlimited_goal_and_common(self):
        self.goal=0
        self.assertEqual(self.pay(100000).status_code,201)
        self.assertEqual(self.pay(55,None).status_code,201)
        self.assertIsNone(self.inserts[-1][3])

    def test_invalid(self):
        for amount in (0,-1,100001,False,5.4,"NaN"):
            self.assertEqual(self.pay(amount).status_code,422)
        self.assertEqual(self.pay(1,9999).status_code,422)
        self.assertFalse(self.inserts)

    @patch.dict(os.environ,{"DAYLAPU_DOCKER":"1","LLM_BASE_URL":"http://ollama:11434/v1","LLM_MODEL":"test"})
    def test_ollama(self):
        req = httpx.Request("GET","http://ollama:11434/v1/models")
        with patch.object(llm.httpx, "get",return_value=httpx.Response(200,request=req,json={"data":[{"id":"test"}]})):
            self.assertTrue(llm.model_status()["ready"])
        answer = {"matches":[{"pet_id":3,"reason":"Ручная кошка"},{"pet_id":777,"reason":"Ошибка модели"}]}
        with patch.object(llm.httpx, "post",return_value=httpx.Response(200,request=req,json={
            "choices":[{"message":{"content":json.dumps(answer)}}]})) as call:
            matches = llm.recommend("Люблю кошек", [{"id":3}])
            self.assertEqual([item["pet_id"] for item in matches],[3])
            self.assertIn("response_format",call.call_args.kwargs["json"])

    @patch.dict(os.environ,{"LLM_MODEL":""})
    def test_ai_off(self):
        self.assertFalse(llm.model_status()["ready"])
        self.assertEqual(self.client.post("/api/ai/pet-draft",json={"notes":"Кот Барсик, рыжий, два года."}).status_code,503)
        self.assertEqual(self.client.get("/").status_code,200)
