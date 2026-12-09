import unittest

from multitech_cafe.seed_menu import STARTER_MENU


class StarterMenuTests(unittest.TestCase):
    def test_catalog_has_at_least_one_hundred_distinct_valid_items(self):
        names = [name.casefold() for _category, name, _description, _price in STARTER_MENU]
        self.assertGreaterEqual(len(STARTER_MENU), 100)
        self.assertEqual(len(names), len(set(names)))
        self.assertTrue(
            all(
                category and name and isinstance(price, int) and price > 0
                for category, name, _description, price in STARTER_MENU
            )
        )

    def test_catalog_covers_meal_periods_and_menu_categories(self):
        categories = {category for category, _name, _description, _price in STARTER_MENU}
        self.assertTrue(any(category.startswith("Breakfast") for category in categories))
        self.assertIn("Brunch", categories)
        self.assertTrue(any(category.startswith("Lunch") for category in categories))
        self.assertTrue(any(category.startswith("Dinner") for category in categories))
        self.assertIn("Pizza", categories)
        self.assertIn("Smoothies", categories)
        self.assertIn("Desserts", categories)


if __name__ == "__main__":
    unittest.main()
