"""Real TLS loopback tests. Uses temporary data, never runs desktop commands."""
import base64
import http.client
import json
from pathlib import Path
import ssl
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "desktop"))
import pair


class PairTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        context, self.identity = pair.credential("127.0.0.1", folder.name)
        self.db = Path(folder.name) / "test.sqlite"
        self.allow = True
        self.decisions = []
        def approve(peer, description):
            self.decisions.append(description)
            return self.allow
        self.server = pair.Companion(("127.0.0.1", 0), context, self.identity["token"], self.db, approve)
        thread = threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.sample = dict(op="sync", chats=[dict(id="c1", messages=[
            dict(id="m1", text="Test question", role="user", time=1000),
            dict(id="m2", text="Test answer", role="assistant", time=1500)
        ])], memories=[dict(id="n1", text="I like tea")])

    def post(self, data, token=None, cert=None):
        context = ssl.create_default_context(cadata=base64.b64decode(cert or self.identity["cert"]))
        conn = http.client.HTTPSConnection("127.0.0.1", self.server.server_port, context=context, timeout=4)
        headers = {"Authorization": "Bearer " + (token or self.identity["token"])}
        try:
            conn.request("POST", "/v1", json.dumps(data), headers)
            result = conn.getresponse()
            return result.status, json.loads(result.read())
        finally:
            conn.close()

    def test_credentials(self):
        self.assertEqual(self.post({"op":"ping"}), (200, {"ok":True}))
        self.assertEqual(self.post(self.sample, "wrong")[0], 403)
        self.server.expires = 0
        self.assertEqual(self.post(self.sample)[0], 403)
        self.assertFalse(self.decisions)
        self.assertFalse(self.db.exists())

    def test_untrusted_certificate(self):
        _, other = pair.credential("127.0.0.1", self.db.parent)
        with self.assertRaises(ssl.SSLCertVerificationError):
            self.post(self.sample, cert=other["cert"])
        self.assertFalse(self.db.exists())
        self.assertEqual(self.post({"op":"ping"})[0], 200)

    def test_snapshot(self):
        for data in (self.sample, self.sample, {"op":"sync","chats":[],"memories":[]}):
            status, result = self.post(data)
            self.assertEqual(status, 200)
            self.assertEqual(result["chats"], self.sample["chats"])
            self.assertEqual(result["memories"], self.sample["memories"])
        self.assertEqual(len(self.decisions), 3)

    def test_opt_in_desktop_memory_and_history(self):
        import engine
        from engine import memory
        self.server.desktop = True
        store = memory.MemoryStore(db_path=self.db.parent / "memory.db", enabled=True)
        mongo = Mock(_MONGO_AVAILABLE=True)
        mongo.get_recent_conversations.return_value = [{"conversation_id":"desktop"}]
        mongo.get_conversation.return_value = [
            dict(user_text="What time is it?", assistant_text="Noon", timestamp="2026-12-10T12:00:00+00:00")]
        with patch.object(memory, "memory_store", store), patch.object(engine, "mongo_store", mongo, create=True):
            memory.remember("My preferred language is English", key="language")
            status, data = self.post(self.sample)
            self.assertEqual(status, 200)
            self.assertIn("I like tea", [m["content"] for m in memory.list_memories()])
            self.assertIn("My preferred language is English", [m["text"] for m in data["memories"]])
            self.assertIn("Noon", [m["text"] for c in data["chats"] for m in c["messages"]])
            args, kwargs = mongo._collection.update_one.call_args
            self.assertTrue(kwargs["upsert"])
            self.assertEqual(args[0], {"_id":"mobile_m2"})
            self.assertEqual(args[1]["$setOnInsert"]["user_text"], "Test question")

    def test_bad_role_rolls_back(self):
        self.sample["chats"][0]["messages"][1]["role"] = "system"
        self.assertEqual(self.post(self.sample)[0], 400)
        _, result = self.post({"op":"sync","chats":[],"memories":[]})
        self.assertEqual(result, {"ok":True,"chats":[],"memories":[]})

    @patch.object(pair, "launch", return_value=True)
    def test_confirmation(self, launch):
        self.allow = False
        self.assertEqual(self.post(self.sample)[0], 403)
        self.assertFalse(self.db.exists())
        request = {"op":"launch","action":"calculator"}
        self.assertEqual(self.post(request)[0], 403)
        self.allow = True
        self.assertEqual(self.post({"op":"launch","action":"unknown"})[0], 400)
        launch.assert_not_called()
        self.assertEqual(self.post(request), (200, {"ok":True}))
        launch.assert_called_once_with("calculator")


if __name__ == "__main__":
    unittest.main()
