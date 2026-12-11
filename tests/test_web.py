import unittest
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import re

from multitech_cafe.web import QRMenuServer


class FakeCafeService:
    def __init__(self):
        self.orders = []
        self.tracking_orders = {}

    def list_menu_items(self):
        return [
            {
                "id": 7,
                "name": "Coffee & Tea",
                "category": "Drinks",
                "description": "<hot>",
                "unit_price": 5000,
            }
        ]

    def create_order(self, lines, source, customer_name="", table_label=""):
        self.orders.append((lines, source, customer_name, table_label))
        return 42

    def create_customer_order(
        self, lines, customer_name="", table_label="", request_key=""
    ):
        existing = self.tracking_orders.get(request_key)
        if existing is not None:
            return existing
        self.orders.append((lines, "qr", customer_name, table_label))
        order = (42, request_key)
        self.tracking_orders[request_key] = order
        return order

    def get_customer_order(self, order_id, tracking_token):
        if self.tracking_orders.get(tracking_token) != (order_id, tracking_token):
            return None
        return {
            "id": order_id,
            "status": "preparing",
            "payment_status": "unpaid",
            "customer_name": "Guest",
            "table_label": "Table 4",
            "items_summary": "2 x Coffee & Tea",
            "total": 10000,
        }


class QRMenuServerTests(unittest.TestCase):
    def setUp(self):
        self.service = FakeCafeService()
        self.server = QRMenuServer(self.service, "127.0.0.1", 0)
        self.server.start()
        self.port = self.server._server.server_address[1]
        self.base_url = "http://127.0.0.1:{}".format(self.port)

    def tearDown(self):
        self.server.stop()

    def test_menu_escapes_content_and_submits_validated_order(self):
        with urlopen(self.base_url + "/", timeout=3) as response:
            page = response.read().decode("utf-8")
        self.assertIn("Coffee &amp; Tea", page)
        self.assertIn("&lt;hot&gt;", page)
        self.assertIn('name="viewport"', page)
        self.assertIn("@media (max-width: 620px)", page)
        self.assertIn("id='menu-search'", page)
        self.assertIn("id='category-filter'", page)
        self.assertIn("<svg viewBox='0 0 640 300'", page)
        self.assertIn("data-step='1'", page)
        self.assertIn("id='cart-summary'", page)
        request_key = re.search(
            r"name='request_key' value='([A-Za-z0-9_-]+)'", page
        ).group(1)

        payload = urlencode(
            {
                "item_7": "2",
                "customer_name": "Guest",
                "table_label": "Table 4",
                "request_key": request_key,
            }
        ).encode("utf-8")
        request = Request(self.base_url + "/orders", data=payload)
        with urlopen(request, timeout=3) as response:
            result = response.read().decode("utf-8")
            self.assertEqual(response.status, 201)
        self.assertIn("#42", result)
        self.assertIn("/track?id=42&amp;token={}".format(request_key), result)
        self.assertEqual(self.service.orders, [([(7, 2)], "qr", "Guest", "Table 4")])

        with urlopen(
            self.base_url + "/track?id=42&token={}".format(request_key), timeout=3
        ) as response:
            tracking_page = response.read().decode("utf-8")
        self.assertIn("Step 2 of 4", tracking_page)
        self.assertIn("Preparing", tracking_page)
        self.assertIn("Payment has not been recorded", tracking_page)

        with urlopen(Request(self.base_url + "/orders", data=payload), timeout=3):
            pass
        self.assertEqual(len(self.service.orders), 1)

    def test_empty_qr_order_returns_actionable_error(self):
        request = Request(
            self.base_url + "/orders",
            data=urlencode({"item_7": "0", "request_key": "A" * 32}).encode("utf-8"),
        )
        with self.assertRaises(HTTPError) as raised:
            urlopen(request, timeout=3)
        self.assertEqual(raised.exception.code, 400)
        self.assertIn("Add at least one item", raised.exception.read().decode("utf-8"))

    def test_tracking_link_does_not_disclose_order_without_private_token(self):
        with self.assertRaises(HTTPError) as raised:
            urlopen(self.base_url + "/track?id=42&token=" + "A" * 32, timeout=3)
        self.assertEqual(raised.exception.code, 404)

    def test_duplicate_item_fields_are_rejected(self):
        request = Request(
            self.base_url + "/orders",
            data=urlencode(
                [
                    ("item_7", "1"),
                    ("item_7", "2"),
                    ("request_key", "A" * 32),
                ]
            ).encode("utf-8"),
        )
        with self.assertRaises(HTTPError) as raised:
            urlopen(request, timeout=3)
        self.assertEqual(raised.exception.code, 400)
        self.assertIn(
            "submitted more than once",
            raised.exception.read().decode("utf-8"),
        )


if __name__ == "__main__":
    unittest.main()
