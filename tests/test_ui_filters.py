import unittest

from multitech_cafe.ui import (
    _count_label,
    _can_cancel_order,
    _filter_menu_items,
    _filter_orders,
    _order_progress,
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

    def test_order_progress_explains_next_step_and_role_handoff(self):
        self.assertEqual(
            _order_progress("Preparing", "kitchen"),
            ("Step 2 of 4 · Preparing — next: Ready", 2, "Move to Ready", True),
        )
        self.assertEqual(
            _order_progress("Ready", "kitchen"),
            (
                "Step 3 of 4 · Ready — next: Completion (cashier/admin)",
                3,
                "Waiting for cashier/admin",
                False,
            ),
        )
        self.assertEqual(
            _order_progress("Completed", "cashier"),
            ("Step 4 of 4 · Completed", 4, "Order completed", False),
        )

    def test_only_staff_can_cancel_unpaid_open_orders(self):
        self.assertTrue(_can_cancel_order("Preparing", "Unpaid", "cashier"))
        self.assertFalse(_can_cancel_order("Ready", "Paid", "admin"))
        self.assertFalse(_can_cancel_order("Completed", "Unpaid", "admin"))
        self.assertFalse(_can_cancel_order("Pending", "Unpaid", "kitchen"))


if __name__ == "__main__":
    unittest.main()
