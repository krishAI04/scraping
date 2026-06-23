import random
from datetime import timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from app.models import Product


CATEGORIES = [
    "Electronics",
    "Books",
    "Clothing",
    "Home",
    "Sports",
    "Beauty",
    "Toys",
    "Groceries",
]


class Command(BaseCommand):
    help = "Create many products quickly using bulk inserts."

    def add_arguments(self, parser):
        parser.add_argument("--count", type=int, default=200000)
        parser.add_argument("--batch-size", type=int, default=5000)
        parser.add_argument("--reset", action="store_true")

    def handle(self, *args, **options):
        count = options["count"]
        batch_size = options["batch_size"]
        reset = options["reset"]

        if count < 1:
            self.stdout.write(self.style.WARNING("Count must be at least 1."))
            return

        if reset:
            Product.objects.all().delete()
            self.stdout.write("Deleted existing products.")

        start_time = timezone.now()
        random.seed(42)

        created = 0
        while created < count:
            batch = []
            current_batch_size = min(batch_size, count - created)

            for index in range(created, created + current_batch_size):
                created_at = start_time - timedelta(seconds=index)
                price = Decimal(random.randint(100, 100000)) / Decimal("100")

                batch.append(
                    Product(
                        name=f"Product {index + 1}",
                        category=CATEGORIES[index % len(CATEGORIES)],
                        price=price,
                        created_at=created_at,
                        updated_at=created_at,
                    )
                )

            with transaction.atomic():
                Product.objects.bulk_create(batch, batch_size=batch_size)

            created += current_batch_size
            self.stdout.write(f"Inserted {created}/{count} products.")

        self.stdout.write(self.style.SUCCESS(f"Seeded {count} products."))
