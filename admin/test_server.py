import os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import server

class StudioTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.patch=patch.object(server,"STATE",Path(self.tmp.name));self.patch.start()
        server.PASS="test-password-12345";server.GH="mock";server.SESSIONS.clear()
        self.c=TestClient(server.app,base_url=server.ORIGIN)
        self.headers={"Origin":server.ORIGIN,"X-Portfolio-Request":"1"}
        self.data={"profile":{"name":"학생","headline":"포트폴리오","skills":[]},"entries":[{"id":"test","type":"post","title":"글","body":"내용","tags":[]}]}
    def tearDown(self):
        self.patch.stop();self.tmp.cleanup()
    def login(self):
        self.assertEqual(self.c.post("/api/login",json={"password":server.PASS},headers=self.headers).status_code,200)
    def test_auth_and_csrf(self):
        self.assertEqual(self.c.get("/api/draft").status_code,401)
        self.login()
        self.assertEqual(self.c.post("/api/logout",json={}).status_code,403)
        self.assertEqual(self.c.post("/api/logout",json={},headers=self.headers).status_code,200)
        self.assertEqual(self.c.get("/api/status").status_code,401)
    def test_draft_revision(self):
        self.login()
        p={"data":self.data,"base":"a"*40,"revision":""}
        r=self.c.post("/api/draft",json=p,headers=self.headers);self.assertEqual(r.status_code,200)
        self.assertEqual(self.c.get("/api/draft").json()["data"],self.data)
        self.assertEqual(self.c.post("/api/draft",json=p,headers=self.headers).status_code,409)
        p["revision"]=r.json()["revision"]
        self.assertEqual(self.c.post("/api/draft",json=p,headers=self.headers).status_code,200)
    def test_publish_conflict_and_confirmation(self):
        self.login();p={"data":self.data,"base":"a"*40,"revision":"","confirm":False}
        self.assertEqual(self.c.post("/api/publish",json=p,headers=self.headers).status_code,400)
        p["confirm"]=True
        with patch.object(server,"published",return_value={"sha":"b"*40,"data":self.data}):
            self.assertEqual(self.c.post("/api/publish",json=p,headers=self.headers).status_code,409)
    def test_publish_success(self):
        self.login();p={"data":self.data,"base":"a"*40,"revision":"","confirm":True}
        old={"profile":self.data["profile"],"entries":[]}
        with patch.object(server,"published",return_value={"sha":"a"*40,"data":old}),patch.object(server,"gh",return_value={"content":{"sha":"b"*40},"commit":{"sha":"c"*40}}) as gh:
            r=self.c.post("/api/publish",json=p,headers=self.headers)
            self.assertEqual(r.status_code,200);self.assertEqual(r.json()["commit"],"c"*40)
            self.assertEqual(gh.call_args.kwargs["json"]["sha"],"a"*40)
    def test_json_parser(self):
        self.assertEqual(server.parse_source(server.encode(self.data)),self.data)
        self.assertRaises(Exception,server.parse_source,"alert('bad');")
    def test_ai_not_connected(self):
        self.login();server.TOKENS.clear()
        self.assertEqual(self.c.get("/api/ai/models").status_code,401)
    def test_chat_response(self):
        import json
        plain=server.parse_chat_response(json.dumps({"reply":"YOLO는 객체 탐지 방식입니다.","proposal":None}))
        self.assertIsNone(plain["proposal"]);self.assertIn("YOLO",plain["reply"])
        edited=server.parse_chat_response(json.dumps({"reply":"초안을 제안합니다.","proposal":{"title":"새 제목","body":"글","admin":True}}))
        self.assertEqual(edited["proposal"],{"title":"새 제목","body":"글"})
        self.assertIsNone(server.parse_chat_response('{"body":"unsolicited edit"}')["proposal"])
    def test_chat_history_private(self):
        self.assertEqual(self.c.get("/api/chat/test").status_code,401)
        self.login()
        p={"turns":[{"role":"user","content":"질문"},{"role":"assistant","content":"답변"}]}
        self.assertEqual(self.c.post("/api/chat/test",json=p).status_code,403)
        self.assertEqual(self.c.post("/api/chat/test",json=p,headers=self.headers).status_code,200)
        self.assertEqual(len(self.c.get("/api/chat/test").json()),2)
        self.assertEqual(self.c.get("/api/chat/another").json(),[])
        self.assertEqual(self.c.post("/api/chat/test",json={"turns":[]},headers=self.headers).status_code,200)
        self.assertEqual(self.c.get("/api/chat/test").json(),[])
if __name__=="__main__":unittest.main()
