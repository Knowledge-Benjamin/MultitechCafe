import unittest
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from multitech_cafe.web import QRMenuServer


class FakeCafeService:
    def __init__(self):
        self.orders = []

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

        payload = urlencode(
            {
                "item_7": "2",
                "customer_name": "Guest",
                "table_label": "Table 4",
            }
        ).encode("utf-8")
        request = Request(self.base_url + "/orders", data=payload)
        with urlopen(request, timeout=3) as response:
            result = response.read().decode("utf-8")
            self.assertEqual(response.status, 201)
        self.assertIn("#42", result)
        self.assertEqual(self.service.orders, [([(7, 2)], "qr", "Guest", "Table 4")])

    def test_empty_qr_order_returns_actionable_error(self):
        request = Request(
            self.base_url + "/orders",
            data=urlencode({"item_7": "0"}).encode("utf-8"),
        )
        with self.assertRaises(HTTPError) as raised:
            urlopen(request, timeout=3)
        self.assertEqual(raised.exception.code, 400)
        self.assertIn("Add at least one item", raised.exception.read().decode("utf-8"))


if __name__ == "__main__":
    unittest.main()
