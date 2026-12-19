"""Run the four README questions through the actual chat WebSocket without external APIs."""
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.agents import retrieval_agent
from app.config import get_settings
from app.eval.eval_dataset import EVAL_CASES
from app.main import app
from app.mcp.servers import MCPClient


class ReadmeDemoTests(TestCase):
    def test_local_walkthrough(self):
        settings = get_settings()
        self.enterContext(patch.object(settings, "llm_provider", "local"))
        self.enterContext(patch.object(settings, "langsmith_metrics_enabled", False))
        self.enterContext(patch.object(retrieval_agent, "mcp_client", MCPClient()))
        chat = self.enterContext(patch("app.agents.llm._get_llm"))
        embeddings = self.enterContext(patch("app.rag.vector_store.get_openai_provider"))
        client = self.enterContext(TestClient(app))
        self.assertEqual(client.get("/api/health").json()["llm_provider"], "local")
        examples = {
            "eval-001": ({"notion-001::0"}, "20 days"),
            "remote-expenses": ({"notion-005::0", "pdf-001::0"}, "90 days"),
            "eval-002": (set(), "enough information"),
            "eval-003": ({"notion-004::0"}, "4 years"),
        }
        cases = {c.id: c for c in EVAL_CASES}
        for key, (citations, phrase) in examples.items():
            case = cases[key]
            with self.subTest(case=key), client.websocket_connect("/ws/chat") as socket:
                socket.send_json({"query": case.query, "user_id": case.user_id})
                decisions = {}
                while True:
                    event = socket.receive_json()
                    payload = event["payload"]
                    self.assertNotEqual(event["event_type"], "error")
                    if event["event_type"] == "access_decision":
                        decisions[payload["chunk_id"]] = payload["allowed"]
                    if event["event_type"] == "run_completed":
                        break
                self.assertEqual(event["model"], "local")
                self.assertEqual(set(payload["citation_chunk_ids"]), citations)
                self.assertIn(phrase, payload["answer"])
                if key == "eval-002":
                    self.assertFalse(decisions["notion-004::0"])
                    self.assertNotIn("vest over", payload["answer"])
                self.assertTrue(all(decisions[cid] for cid in citations))
        chat.assert_not_called()
        embeddings.assert_not_called()
