from decimal import Decimal
from uuid import UUID

from django.core import signing
from django.db.models import Count, Max, Min, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from app.models import Product


MAX_LIMIT = 500
DEFAULT_LIMIT = 50
CURSOR_SALT = "products-cursor-v1"
DEFAULT_SORT = "latest"
SORT_OPTIONS = {
    "latest": {
        "label": "Latest first",
        "order_by": ["-created_at", "-id"],
        "cursor_field": "created_at",
        "direction": "desc",
    },
    "oldest": {
        "label": "Oldest first",
        "order_by": ["created_at", "id"],
        "cursor_field": "created_at",
        "direction": "asc",
    },
    "price_high": {
        "label": "Price high to low",
        "order_by": ["-price", "-id"],
        "cursor_field": "price",
        "direction": "desc",
    },
    "price_low": {
        "label": "Price low to high",
        "order_by": ["price", "id"],
        "cursor_field": "price",
        "direction": "asc",
    },
}


def home(request):
    return JsonResponse(
        {
            "name": "Product Browser API",
            "health": "/health/",
            "products": "/api/products/",
            "categories": "/api/categories/",
            "stats": "/api/stats/",
            "meta": "/api/meta/",
        }
    )


def health(request):
    return JsonResponse({"status": "ok"})


def categories(request):
    values = Product.objects.order_by("category").values_list("category", flat=True).distinct()
    return JsonResponse({"categories": list(values)})


def products(request):
    try:
        limit = int(request.GET.get("limit", DEFAULT_LIMIT))
    except ValueError:
        return JsonResponse({"error": "limit must be a number"}, status=400)

    limit = max(1, min(limit, MAX_LIMIT))
    category = request.GET.get("category") or None
    search = (request.GET.get("search") or "").strip()
    sort = request.GET.get("sort") or DEFAULT_SORT
    cursor = request.GET.get("cursor")

    if sort not in SORT_OPTIONS:
        return JsonResponse({"error": "invalid sort"}, status=400)

    try:
        cursor_data = decode_cursor(cursor) if cursor else None
    except ValueError as error:
        return JsonResponse({"error": str(error)}, status=400)

    if cursor_data:
        snapshot_at = cursor_data["snapshot_at"]
        last_created_at = cursor_data["last_created_at"]
        last_price = cursor_data["last_price"]
        last_id = cursor_data["last_id"]
        category = cursor_data["category"]
        search = cursor_data["search"]
        sort = cursor_data["sort"]
    else:
        snapshot_at = timezone.now()
        last_created_at = None
        last_price = None
        last_id = None

    queryset = Product.objects.filter(created_at__lte=snapshot_at)

    if category:
        queryset = queryset.filter(category=category)

    if search:
        queryset = queryset.filter(name__icontains=search)

    sort_config = SORT_OPTIONS[sort]
    queryset = apply_cursor_filter(queryset, sort_config, last_created_at, last_price, last_id)

    rows = list(queryset.order_by(*sort_config["order_by"])[: limit + 1])
    page_rows = rows[:limit]
    has_more = len(rows) > limit

    next_cursor = None
    if has_more and page_rows:
        last_product = page_rows[-1]
        next_cursor = encode_cursor(
            {
                "snapshot_at": snapshot_at.isoformat(),
                "last_created_at": last_product.created_at.isoformat(),
                "last_price": str(last_product.price),
                "last_id": str(last_product.id),
                "category": category,
                "search": search,
                "sort": sort,
            }
        )

    return JsonResponse(
        {
            "results": [serialize_product(product) for product in page_rows],
            "next_cursor": next_cursor,
            "has_more": has_more,
            "count_on_page": len(page_rows),
            "limit": limit,
            "category": category,
            "search": search,
            "sort": sort,
            "sort_label": sort_config["label"],
            "snapshot_at": snapshot_at.isoformat(),
        }
    )


def product_detail(request, product_id):
    product = get_object_or_404(Product, id=product_id)
    return JsonResponse(serialize_product(product))


def stats(request):
    summary = Product.objects.aggregate(
        total_products=Count("id"),
        min_price=Min("price"),
        max_price=Max("price"),
        newest_product_at=Max("created_at"),
    )
    category_counts = Product.objects.values("category").annotate(count=Count("id")).order_by("category")

    return JsonResponse(
        {
            "total_products": summary["total_products"],
            "min_price": str(summary["min_price"]) if summary["min_price"] is not None else None,
            "max_price": str(summary["max_price"]) if summary["max_price"] is not None else None,
            "newest_product_at": (
                summary["newest_product_at"].isoformat()
                if summary["newest_product_at"] is not None
                else None
            ),
            "category_counts": list(category_counts),
        }
    )


def meta(request):
    return JsonResponse(
        {
            "default_limit": DEFAULT_LIMIT,
            "max_limit": MAX_LIMIT,
            "default_sort": DEFAULT_SORT,
            "sort_options": [
                {"value": value, "label": config["label"]}
                for value, config in SORT_OPTIONS.items()
            ],
            "filters": ["category", "search", "sort"],
            "cursor": {
                "type": "signed keyset cursor",
                "fields": [
                    "snapshot_at",
                    "last_created_at",
                    "last_price",
                    "last_id",
                    "category",
                    "search",
                    "sort",
                ],
            },
        }
    )


def serialize_product(product):
    return {
        "id": str(product.id),
        "name": product.name,
        "category": product.category,
        "price": str(product.price),
        "created_at": product.created_at.isoformat(),
        "updated_at": product.updated_at.isoformat(),
    }


def encode_cursor(data):
    return signing.dumps(data, salt=CURSOR_SALT, compress=True)


def apply_cursor_filter(queryset, sort_config, last_created_at, last_price, last_id):
    if not last_id:
        return queryset

    cursor_field = sort_config["cursor_field"]
    direction = sort_config["direction"]

    if cursor_field == "created_at" and last_created_at:
        if direction == "desc":
            return queryset.filter(
                Q(created_at__lt=last_created_at)
                | Q(created_at=last_created_at, id__lt=last_id)
            )

        return queryset.filter(
            Q(created_at__gt=last_created_at)
            | Q(created_at=last_created_at, id__gt=last_id)
        )

    if cursor_field == "price" and last_price is not None:
        if direction == "desc":
            return queryset.filter(Q(price__lt=last_price) | Q(price=last_price, id__lt=last_id))

        return queryset.filter(Q(price__gt=last_price) | Q(price=last_price, id__gt=last_id))

    return queryset


def decode_cursor(cursor):
    try:
        data = signing.loads(cursor, salt=CURSOR_SALT)

        snapshot_at = parse_datetime(data["snapshot_at"])
        last_created_at = parse_datetime(data["last_created_at"])
        last_price = Decimal(data["last_price"]) if data.get("last_price") is not None else None
        last_id = UUID(data["last_id"])
        sort = data.get("sort") or DEFAULT_SORT

        if snapshot_at is None or last_created_at is None or sort not in SORT_OPTIONS:
            raise ValueError
    except (KeyError, TypeError, ValueError, signing.BadSignature):
        raise ValueError("invalid cursor")

    return {
        "snapshot_at": snapshot_at,
        "last_created_at": last_created_at,
        "last_price": last_price,
        "last_id": last_id,
        "category": data.get("category"),
        "search": data.get("search") or "",
        "sort": sort,
    }
