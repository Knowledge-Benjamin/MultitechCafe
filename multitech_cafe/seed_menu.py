"""Editable sample menu and prices for a new Multitech Cafe installation."""


def _group(category, items):
    return tuple((category, name, "", price) for name, price in items)


STARTER_MENU = (
    _group(
        "Breakfast - Local",
        (
            ("Katogo with Matooke", 12000),
            ("Katogo with Cassava", 11000),
            ("Katogo with Sweet Potato", 11000),
            ("Katogo with Irish Potato", 12000),
            ("Katogo with Beef", 15000),
            ("Katogo with Groundnut Sauce", 14000),
            ("Rolex - Egg and Chapati", 7000),
            ("Rolex - Double Egg", 9000),
            ("Rolex - Vegetable", 8000),
            ("Boiled Cassava and Tea", 7000),
        ),
    )
    + _group(
        "Breakfast - Continental",
        (
            ("Two Eggs and Toast", 12000),
            ("Three Eggs and Toast", 15000),
            ("Pancakes with Honey", 14000),
            ("Pancakes with Fruit", 17000),
            ("French Toast", 14000),
            ("Omelette and Toast", 16000),
            ("Sausage and Eggs", 18000),
            ("Breakfast Fruit Bowl", 15000),
        ),
    )
    + _group(
        "Brunch",
        (
            ("Avocado and Egg Toast", 18000),
            ("Chicken and Avocado Toast", 22000),
            ("Brunch Omelette", 18000),
            ("Brunch Pancake Stack", 19000),
            ("Brunch Chapati Wrap", 16000),
            ("Beans and Fried Plantain", 15000),
            ("Breakfast Combo Plate", 25000),
            ("Fruit and Yogurt Bowl", 18000),
        ),
    )
    + _group(
        "Starters",
        (
            ("Vegetable Samosas - 3 pieces", 8000),
            ("Beef Samosas - 3 pieces", 10000),
            ("Chicken Spring Rolls - 3 pieces", 12000),
            ("Vegetable Spring Rolls - 3 pieces", 10000),
            ("Chicken Wings - 6 pieces", 22000),
            ("Beef Skewers - 2 pieces", 18000),
            ("Garden Salad Starter", 12000),
            ("Soup of the Day", 10000),
        ),
    )
    + _group(
        "Lunch - Ugandan",
        (
            ("Matooke and Beef Stew", 22000),
            ("Matooke and Chicken Stew", 23000),
            ("Matooke and Groundnut Sauce", 18000),
            ("Matooke and Beans", 16000),
            ("Posho and Beef Stew", 18000),
            ("Posho and Beans", 14000),
            ("Sweet Potato and Beef Stew", 20000),
            ("Cassava and Groundnut Sauce", 18000),
            ("Luwombo-Style Chicken and Matooke", 28000),
            ("Mukene Sauce and Matooke", 18000),
            ("Peas and Matooke", 18000),
            ("Beef Pilau", 22000),
        ),
    )
    + _group(
        "Lunch - Rice and Bowls",
        (
            ("Chicken Rice Bowl", 22000),
            ("Beef Rice Bowl", 23000),
            ("Vegetable Rice Bowl", 18000),
            ("Chicken Pilau", 23000),
            ("Vegetable Pilau", 18000),
            ("Chicken Fried Rice", 22000),
            ("Beef Fried Rice", 23000),
            ("Egg Fried Rice", 18000),
        ),
    )
    + _group(
        "Dinner - Grills",
        (
            ("Grilled Chicken Quarter", 25000),
            ("Grilled Chicken Half", 42000),
            ("Grilled Beef Steak", 32000),
            ("Beef Brochettes", 26000),
            ("Grilled Tilapia", 38000),
            ("Whole Grilled Tilapia", 55000),
            ("Grilled Goat Chops", 35000),
            ("Grilled Pork Ribs", 38000),
        ),
    )
    + _group(
        "Pizza",
        (
            ("Margherita Pizza - Small", 25000),
            ("Margherita Pizza - Large", 38000),
            ("Chicken Pizza - Small", 30000),
            ("Chicken Pizza - Large", 45000),
            ("Beef Pizza - Small", 30000),
            ("Beef Pizza - Large", 45000),
            ("Vegetable Pizza - Small", 27000),
            ("Vegetable Pizza - Large", 40000),
        ),
    )
    + _group(
        "Burgers and Sandwiches",
        (
            ("Classic Beef Burger", 25000),
            ("Cheese Beef Burger", 28000),
            ("Chicken Burger", 26000),
            ("Vegetable Burger", 22000),
            ("Club Sandwich", 24000),
            ("Grilled Chicken Sandwich", 22000),
            ("Tuna Sandwich", 22000),
            ("Egg and Cheese Sandwich", 16000),
        ),
    )
    + _group(
        "Pasta",
        (
            ("Spaghetti Bolognese", 26000),
            ("Creamy Chicken Pasta", 28000),
            ("Vegetable Pasta", 22000),
            ("Beef Lasagna", 30000),
            ("Chicken Alfredo", 29000),
            ("Macaroni and Cheese", 22000),
            ("Tomato Basil Pasta", 22000),
        ),
    )
    + _group(
        "Sides",
        (
            ("Chips", 10000),
            ("Chips and Sausage", 15000),
            ("Sweet Potato Chips", 10000),
            ("Fried Matooke", 10000),
            ("Steamed Rice", 7000),
            ("Chips Masala", 14000),
            ("Side Salad", 8000),
            ("Ugali", 5000),
        ),
    )
    + _group(
        "Coffee and Tea",
        (
            ("Black Coffee", 7000),
            ("White Coffee", 9000),
            ("Espresso", 8000),
            ("Cappuccino", 12000),
            ("Cafe Latte", 12000),
            ("Mocha", 14000),
            ("Black Tea", 5000),
            ("African Tea", 7000),
            ("Ginger Tea", 7000),
            ("Hot Chocolate", 10000),
        ),
    )
    + _group(
        "Cold Drinks",
        (
            ("Fresh Lemonade", 8000),
            ("Iced Tea", 9000),
            ("Fresh Orange Juice", 12000),
            ("Fresh Passion Juice", 11000),
            ("Fresh Pineapple Juice", 10000),
            ("Bottled Water", 3000),
            ("Soda", 4000),
            ("Mango Juice", 10000),
        ),
    )
    + _group(
        "Smoothies",
        (
            ("Mango Smoothie", 14000),
            ("Pineapple Smoothie", 13000),
            ("Banana Smoothie", 12000),
            ("Avocado Smoothie", 14000),
            ("Passion Fruit Smoothie", 14000),
            ("Mixed Fruit Smoothie", 16000),
            ("Strawberry Smoothie", 16000),
            ("Mango Banana Smoothie", 15000),
        ),
    )
    + _group(
        "Desserts",
        (
            ("Chocolate Cake", 12000),
            ("Carrot Cake", 12000),
            ("Vanilla Cake", 11000),
            ("Cheesecake", 16000),
            ("Fruit Salad", 10000),
            ("Vanilla Ice Cream", 8000),
            ("Chocolate Ice Cream", 8000),
            ("Brownie", 10000),
            ("Banana Fritters", 9000),
            ("Pancake Dessert with Ice Cream", 16000),
        ),
    )
    + _group(
        "Kids",
        (
            ("Kids Chicken and Chips", 16000),
            ("Kids Beef Burger", 16000),
            ("Kids Mini Pizza", 18000),
            ("Kids Pasta", 15000),
            ("Kids Pancakes", 12000),
            ("Kids Fruit Bowl", 10000),
            ("Kids Egg and Chips", 14000),
        ),
    )
)
