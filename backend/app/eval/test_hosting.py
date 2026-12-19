from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from app.routers.chat import _requests


class HostingTests(TestCase):
    def test_origin_and_shared_limit(self):
        _requests.clear()
        self.addCleanup(_requests.clear)
        settings = get_settings()
        with patch.object(settings, "chat_requests_per_hour", 1), \
             patch.object(settings, "llm_provider", "local"), \
             patch.object(settings, "langsmith_metrics_enabled", False), \
             TestClient(app) as client:
            with self.assertRaises(Exception):
                with client.websocket_connect("/ws/chat", headers={"origin": "https://untrusted.example"}):
                    pass
            _requests.append(__import__("time").monotonic())
            with client.websocket_connect("/ws/chat") as socket:
                socket.send_json({"query": "PTO", "user_id": "u-new-hire"})
                event = socket.receive_json()
                self.assertEqual(event["event_type"], "error")
                self.assertIn("limit", event["message"].lower())
