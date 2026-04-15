import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient


ROOT = Path(__file__).resolve().parents[1]
BACKEND_PATH = ROOT / "backend"
if str(BACKEND_PATH) not in sys.path:
    sys.path.insert(0, str(BACKEND_PATH))

from app.api import app
from app.config import get_settings
from app.models import OrderItem, ParsedOrder
from app.services.email_parser import parse_raw_email
from app.services.order_intake import parse_items_text


REALISTIC_EMAIL = (ROOT / "tests" / "fixtures" / "realistic_order.eml").read_text(encoding="utf-8")


def _fallback_clarification(parsed_order, validation):
    return validation.model_copy(
        update={
            "clarification_questions": ["Уточните, пожалуйста, данные заказа."],
            "customer_reply_text": "Уточните, пожалуйста, данные заказа.",
        }
    )


class OrderIntakeHttpTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        temp_path = Path(self.temp_dir.name)

        os.environ["APP_HOST"] = "127.0.0.1"
        os.environ["APP_PORT"] = "8001"
        os.environ["DATABASE_PATH"] = str(temp_path / "orders.db")
        os.environ["OPENAI_API_KEY"] = "test-key"
        os.environ["OPENAI_BASE_URL"] = "https://api.proxyapi.ru/openai/v1"
        os.environ["OPENAI_CHAT_MODEL"] = "gpt-4.1-mini"
        os.environ["WORKER_POLL_INTERVAL"] = "0.05"
        os.environ["CRM_PROVIDER"] = "none"
        os.environ["LOG_LEVEL"] = "INFO"
        os.environ["LOG_FORMAT"] = "json"
        os.environ["LOG_FILE_PATH"] = str(temp_path / "backend.log")
        os.environ["AUDIT_LOG_FILE_PATH"] = str(temp_path / "audit.log")

        get_settings.cache_clear()
        self.client_cm = TestClient(app)
        self.client = self.client_cm.__enter__()

    def tearDown(self) -> None:
        self.client_cm.__exit__(None, None, None)
        time.sleep(0.1)
        get_settings.cache_clear()
        self.temp_dir.cleanup()

    def _wait_for_status(self, order_id: str, expected_status: str, timeout_sec: float = 2.0) -> dict[str, object]:
        deadline = time.time() + timeout_sec
        last_order = {}
        while time.time() < deadline:
            response = self.client.get("/api/v1/orders", params={"search": order_id, "page_size": 10})
            self.assertEqual(response.status_code, 200)
            items = response.json().get("items", [])
            if items:
                last_order = items[0]
                if last_order.get("status") == expected_status:
                    return last_order
            time.sleep(0.05)
        self.fail(f"Order {order_id} did not reach status {expected_status}. Last order state: {last_order}")

    def test_health_endpoint(self) -> None:
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")

    def test_realistic_web_order_updates_queue_and_stats(self) -> None:
        response = self.client.post(
            "/api/v1/intake/web-form",
            json={
                "customer_name": "OOO Romashka",
                "customer_email": "buyer@romashka.example",
                "customer_phone": "+7 999 123 45 67",
                "shipping_address": "Moscow, Tverskaya 1",
                "notes": "Need delivery before Friday",
                "items": "Office chairs, 4\nDesks, 2",
            },
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        order_id = payload["order"]["id"]

        order = self._wait_for_status(order_id, "processed")
        self.assertEqual(order["source_channel"], "web_form")

        search_response = self.client.get("/api/v1/orders", params={"search": "Romashka", "page_size": 10})
        self.assertEqual(search_response.status_code, 200)
        self.assertEqual(search_response.json()["total"], 1)
        self.assertEqual(search_response.json()["items"][0]["id"], order_id)

        status_response = self.client.get("/api/v1/orders", params={"status": "processed", "page_size": 10})
        self.assertEqual(status_response.status_code, 200)
        self.assertEqual(status_response.json()["total"], 1)

        stats_response = self.client.get("/api/v1/orders/stats")
        self.assertEqual(stats_response.status_code, 200)
        stats = stats_response.json()
        self.assertEqual(stats["total_orders"], 1)
        self.assertEqual(stats["processed_orders"], 1)
        self.assertEqual(stats["by_channel"]["web_form"], 1)

        queue_response = self.client.get("/api/v1/queue")
        self.assertEqual(queue_response.status_code, 200)
        self.assertEqual(queue_response.json()["items"][0]["order_id"], order_id)
        self.assertEqual(queue_response.json()["items"][0]["status"], "processed")

    def test_seed_demo_orders_creates_multiple_orders(self) -> None:
        response = self.client.post("/api/v1/demo-orders/seed")
        self.assertEqual(response.status_code, 200)

        payload = response.json()
        self.assertEqual(payload["created"], 3)
        self.assertEqual(len(payload["orders"]), 3)

        for created_order in payload["orders"]:
            order_id = created_order["order"]["id"]
            order = self._wait_for_status(order_id, "processed")
            self.assertEqual(order["source_channel"], "web_form")

        stats_response = self.client.get("/api/v1/orders/stats")
        self.assertEqual(stats_response.status_code, 200)
        stats = stats_response.json()
        self.assertEqual(stats["total_orders"], 3)
        self.assertEqual(stats["processed_orders"], 3)
        self.assertEqual(stats["by_channel"]["web_form"], 3)

    def test_realistic_email_order_is_saved_with_message_history(self) -> None:
        parsed_order = ParsedOrder(
            customer_name="Ivan Petrov",
            customer_email="ivan.petrov@example.com",
            customer_phone="+7 999 888 77 66",
            shipping_address="Saint Petersburg, Nevsky 10",
            notes="Call before delivery",
            items=[OrderItem(name="Laptop stand", quantity=3)],
        )
        with patch("app.services.order_intake.parse_order_from_email", return_value=parsed_order):
            response = self.client.post("/api/v1/intake/email", json={"raw_email": REALISTIC_EMAIL})

        self.assertEqual(response.status_code, 200)
        order_id = response.json()["order"]["id"]
        order = self._wait_for_status(order_id, "processed")
        self.assertEqual(order["source_channel"], "email")

        messages_response = self.client.get(f"/api/v1/orders/{order_id}/messages")
        self.assertEqual(messages_response.status_code, 200)
        messages = messages_response.json()["items"]
        self.assertTrue(any(message["message_type"] == "customer_email" for message in messages))

    def test_invalid_eml_extension_returns_400(self) -> None:
        response = self.client.post(
            "/api/v1/intake/email-file",
            files={"file": ("not-an-email.txt", b"hello", "text/plain")},
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("Only .eml files are supported", response.text)

    def test_invalid_item_lines_become_needs_clarification_instead_of_500(self) -> None:
        with patch("app.services.order_intake.generate_clarification", side_effect=_fallback_clarification):
            response = self.client.post(
                "/api/v1/intake/web-form",
                json={
                    "customer_name": "Edge Case Client",
                    "customer_email": "edge@example.com",
                    "customer_phone": "+7 999 111 22 33",
                    "shipping_address": "Kazan, Test 5",
                    "notes": "Invalid line item",
                    "items": ", 2\nValid product, 1\nBroken qty, -1",
                },
            )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["order"]["status"], "needs_clarification")
        self.assertIn("items_format", payload["validation"]["invalid_fields"])

    def test_parse_items_text_handles_blank_names_and_negative_quantity(self) -> None:
        items, invalid_fields = parse_items_text(", 2\nChair, -1\nDesk, 3")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].name, "Desk")
        self.assertEqual(items[0].quantity, 3)
        self.assertIn("items_format", invalid_fields)

    def test_parse_raw_email_with_unknown_charset_falls_back_safely(self) -> None:
        raw_email = (
            "From: fallback@example.com\n"
            "Subject: Charset edge case\n"
            "Content-Type: text/plain; charset=\"x-unknown-charset\"\n"
            "Content-Transfer-Encoding: base64\n\n"
            "0J/RgNC40LLQtdGC"
        )
        parsed = parse_raw_email(raw_email)
        self.assertEqual(parsed.sender, "fallback@example.com")
        self.assertEqual(parsed.subject, "Charset edge case")
        self.assertIsInstance(parsed.body, str)


if __name__ == "__main__":
    unittest.main()
