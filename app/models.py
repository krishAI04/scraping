import uuid

from django.db import models


class Product(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=200)
    category = models.CharField(max_length=80)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    created_at = models.DateTimeField(db_index=True)
    updated_at = models.DateTimeField()

    class Meta:
        indexes = [
            models.Index(fields=["-created_at", "-id"], name="product_newest_idx"),
            models.Index(fields=["category", "-created_at", "-id"], name="product_category_newest_idx"),
        ]
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return self.name
