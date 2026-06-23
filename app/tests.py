from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from app.models import Product


class ProductApiTests(TestCase):
    def setUp(self):
        self.now = timezone.now()
        self.products = []

        for index in range(12):
            product = Product.objects.create(
                name=f"Product {index + 1}",
                category="Books" if index % 2 == 0 else "Electronics",
                price=Decimal("10.00") + index,
                created_at=self.now - timedelta(minutes=index),
                updated_at=self.now - timedelta(minutes=index),
            )
            self.products.append(product)

    def test_health(self):
        response = self.client.get(reverse("health"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_home_lists_api_links(self):
        response = self.client.get(reverse("home"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["products"], "/api/products/")

    def test_meta(self):
        response = self.client.get(reverse("meta"))

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["default_limit"], 50)
        self.assertEqual(data["max_limit"], 500)
        self.assertEqual(data["filters"], ["category", "search", "sort"])
        self.assertEqual(data["default_sort"], "latest")
        self.assertEqual(
            [option["value"] for option in data["sort_options"]],
            ["latest", "oldest", "price_high", "price_low"],
        )

    def test_products_are_newest_first(self):
        response = self.client.get(reverse("products"), {"limit": 5})

        self.assertEqual(response.status_code, 200)
        data = response.json()
        names = [row["name"] for row in data["results"]]
        self.assertEqual(names, ["Product 1", "Product 2", "Product 3", "Product 4", "Product 5"])
        self.assertEqual(data["count_on_page"], 5)
        self.assertEqual(data["limit"], 5)
        self.assertIsNone(data["category"])
        self.assertEqual(data["search"], "")
        self.assertEqual(data["sort"], "latest")
        self.assertIn("snapshot_at", data)

    def test_products_can_sort_oldest_first(self):
        response = self.client.get(reverse("products"), {"sort": "oldest", "limit": 3})

        self.assertEqual(response.status_code, 200)
        names = [row["name"] for row in response.json()["results"]]
        self.assertEqual(names, ["Product 12", "Product 11", "Product 10"])

    def test_products_can_sort_price_high_to_low(self):
        response = self.client.get(reverse("products"), {"sort": "price_high", "limit": 3})

        self.assertEqual(response.status_code, 200)
        prices = [row["price"] for row in response.json()["results"]]
        self.assertEqual(prices, ["21.00", "20.00", "19.00"])

    def test_products_can_sort_price_low_to_high(self):
        response = self.client.get(reverse("products"), {"sort": "price_low", "limit": 3})

        self.assertEqual(response.status_code, 200)
        prices = [row["price"] for row in response.json()["results"]]
        self.assertEqual(prices, ["10.00", "11.00", "12.00"])

    def test_invalid_sort_returns_400(self):
        response = self.client.get(reverse("products"), {"sort": "popular"})

        self.assertEqual(response.status_code, 400)

    def test_category_filter(self):
        response = self.client.get(reverse("products"), {"category": "Books", "limit": 10})

        self.assertEqual(response.status_code, 200)
        categories = {row["category"] for row in response.json()["results"]}
        self.assertEqual(categories, {"Books"})

    def test_search_filter(self):
        response = self.client.get(reverse("products"), {"search": "Product 1", "limit": 20})

        self.assertEqual(response.status_code, 200)
        names = [row["name"] for row in response.json()["results"]]
        self.assertEqual(names, ["Product 1", "Product 10", "Product 11", "Product 12"])

    def test_category_and_search_filter(self):
        response = self.client.get(
            reverse("products"),
            {"category": "Books", "search": "Product 1", "limit": 20},
        )

        self.assertEqual(response.status_code, 200)
        names = [row["name"] for row in response.json()["results"]]
        self.assertEqual(names, ["Product 1", "Product 11"])

    def test_second_page_does_not_duplicate_first_page(self):
        first = self.client.get(reverse("products"), {"limit": 5}).json()
        second = self.client.get(reverse("products"), {"limit": 5, "cursor": first["next_cursor"]}).json()

        first_ids = {row["id"] for row in first["results"]}
        second_ids = {row["id"] for row in second["results"]}

        self.assertTrue(first["has_more"])
        self.assertFalse(first_ids & second_ids)

    def test_cursor_preserves_category_and_search(self):
        first = self.client.get(
            reverse("products"),
            {"category": "Books", "search": "Product", "sort": "price_low", "limit": 2},
        ).json()
        second = self.client.get(
            reverse("products"),
            {
                "category": "Electronics",
                "search": "ignored",
                "sort": "latest",
                "limit": 2,
                "cursor": first["next_cursor"],
            },
        ).json()

        self.assertEqual(second["category"], "Books")
        self.assertEqual(second["search"], "Product")
        self.assertEqual(second["sort"], "price_low")
        self.assertEqual({row["category"] for row in second["results"]}, {"Books"})

    def test_cursor_walk_returns_every_product_once(self):
        seen_ids = []
        cursor = None

        while True:
            params = {"limit": 3}
            if cursor:
                params["cursor"] = cursor

            data = self.client.get(reverse("products"), params).json()
            seen_ids.extend(row["id"] for row in data["results"])

            if not data["has_more"]:
                break

            cursor = data["next_cursor"]

        self.assertEqual(len(seen_ids), Product.objects.count())
        self.assertEqual(len(seen_ids), len(set(seen_ids)))

    def test_new_product_after_first_page_is_not_inserted_into_current_session(self):
        first = self.client.get(reverse("products"), {"limit": 5}).json()

        Product.objects.create(
            name="Brand New Product",
            category="Books",
            price=Decimal("99.99"),
            created_at=timezone.now() + timedelta(minutes=1),
            updated_at=timezone.now() + timedelta(minutes=1),
        )

        second = self.client.get(reverse("products"), {"limit": 20, "cursor": first["next_cursor"]}).json()
        names = [row["name"] for row in second["results"]]

        self.assertNotIn("Brand New Product", names)

    def test_updated_product_does_not_duplicate_or_disappear(self):
        first = self.client.get(reverse("products"), {"limit": 5}).json()

        product = Product.objects.get(id=first["results"][0]["id"])
        product.name = "Updated Product Name"
        product.updated_at = timezone.now()
        product.save(update_fields=["name", "updated_at"])

        seen_ids = [row["id"] for row in first["results"]]
        cursor = first["next_cursor"]

        while cursor:
            data = self.client.get(reverse("products"), {"limit": 5, "cursor": cursor}).json()
            seen_ids.extend(row["id"] for row in data["results"])
            cursor = data["next_cursor"]

        self.assertEqual(len(seen_ids), 12)
        self.assertEqual(len(seen_ids), len(set(seen_ids)))

    def test_invalid_cursor_returns_400(self):
        response = self.client.get(reverse("products"), {"cursor": "not-a-real-cursor"})

        self.assertEqual(response.status_code, 400)

    def test_limit_is_clamped(self):
        response = self.client.get(reverse("products"), {"limit": 500})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["results"]), 12)

    def test_product_detail(self):
        product = self.products[0]

        response = self.client.get(reverse("product_detail", args=[product.id]))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["id"], str(product.id))

    def test_product_detail_404(self):
        response = self.client.get(reverse("product_detail", args=["00000000-0000-0000-0000-000000000000"]))

        self.assertEqual(response.status_code, 404)

    def test_stats(self):
        response = self.client.get(reverse("stats"))

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["total_products"], 12)
        self.assertEqual(data["min_price"], "10")
        self.assertEqual(data["max_price"], "21")
        self.assertEqual(
            data["category_counts"],
            [{"category": "Books", "count": 6}, {"category": "Electronics", "count": 6}],
        )
        self.assertEqual(data["newest_product_at"], self.products[0].created_at.isoformat())
