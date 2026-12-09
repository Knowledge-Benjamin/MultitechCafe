import unittest

from multitech_cafe.ui import (
    _count_label,
    _filter_menu_items,
    _filter_orders,
    _tree_sort_key,
)


class UIFilterTests(unittest.TestCase):
    def test_menu_search_and_filters_can_be_combined(self):
        items = [
            {
                "id": 1,
                "name": "Chicken Pizza",
                "category": "Pizza",
                "description": "Grilled chicken",
                "is_active": True,
            },
            {
                "id": 2,
                "name": "Veggie Pizza",
                "category": "Pizza",
                "description": "Garden vegetables",
                "is_active": False,
            },
            {
                "id": 3,
                "name": "Chicken Burger",
                "category": "Burgers",
                "description": "Grilled chicken",
                "is_active": True,
            },
        ]

        result = _filter_menu_items(items, "CHICKEN", "Pizza", "Active")

        self.assertEqual([item["id"] for item in result], [1])

    def test_order_filters_match_customer_items_status_and_source(self):
        orders = [
            {
                "id": 10,
                "source": "qr",
                "customer_name": "Amina",
                "table_label": "Table 2",
                "items_summary": "2 x Mango Smoothie",
                "status": "ready",
                "payment_status": "unpaid",
            },
            {
                "id": 11,
                "source": "pos",
                "customer_name": "Sam",
                "table_label": "",
                "items_summary": "1 x Coffee",
                "status": "pending",
                "payment_status": "unpaid",
            },
        ]

        result = _filter_orders(orders, "smoothie", "Ready", "QR")

        self.assertEqual([order["id"] for order in result], [10])

    def test_sort_key_orders_numbers_numerically_and_text_case_insensitively(self):
        values = ["10", "2", "100"]
        self.assertEqual(sorted(values, key=_tree_sort_key), ["2", "10", "100"])
        labels = ["brunch", "Breakfast", "Dinner"]
        self.assertEqual(
            sorted(labels, key=_tree_sort_key),
            ["Breakfast", "brunch", "Dinner"],
        )

    def test_result_counts_use_correct_singular_form(self):
        self.assertEqual(_count_label(1, "item"), "1 item")
        self.assertEqual(_count_label(3, "order"), "3 orders")


if __name__ == "__main__":
    unittest.main()
