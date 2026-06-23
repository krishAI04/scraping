# Product Browser

A small Django + React project for browsing about 200,000 products newest first, filtering by category, searching by name, and paginating quickly without duplicate or missing rows while data changes.

## Tech choices

- **Django** for a familiar backend structure and easy deployment.
- **PostgreSQL** for the real database, using Neon or another hosted Postgres provider.
- **Keyset pagination** instead of offset pagination, because deep offset pages get slower as the table grows.
- **Simple Django views** instead of Django REST Framework, so the code stays small and easy to explain.
- **React + Vite** for the optional browser UI.

## Setup

```bash
pip install -r requirements.txt
copy .env.example .env
python manage.py migrate
python manage.py seed_products --count 200000 --reset
python manage.py runserver
```

This project reads database settings from `.env`. For the actual task, use PostgreSQL by setting `DATABASE_URL`.

Local PostgreSQL example:

```bash
createdb product_browser
copy .env.example .env
```

Then edit `.env` if your Postgres username/password are different:

```env
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/product_browser
SECRET_KEY=change-me
DEBUG=True
ALLOWED_HOSTS=localhost,127.0.0.1
CORS_ALLOWED_ORIGINS=http://localhost:5173,http://127.0.0.1:5173,http://localhost:5174,http://127.0.0.1:5174
```

If `DATABASE_URL` is not set, Django falls back to local SQLite only as a convenience fallback.

## Frontend setup

The React app lives in `frontend/`.

```bash
cd frontend
npm install
npm run dev
```

Create a local frontend env file if the backend is not running on the default URL:

```bash
copy .env.example .env
```

```env
VITE_API_BASE_URL=http://127.0.0.1:8000
```

## API

Health check:

```http
GET /health/
```

Categories:

```http
GET /api/categories/
```

Products:

```http
GET /api/products/?limit=50
GET /api/products/?category=Books&limit=50
GET /api/products/?search=Product%20120&limit=50
GET /api/products/?cursor=CURSOR_FROM_PREVIOUS_RESPONSE
```

Product detail:

```http
GET /api/products/<product_id>/
```

Stats:

```http
GET /api/stats/
```

Metadata:

```http
GET /api/meta/
```

Response shape:

```json
{
  "results": [
    {
      "id": "6c8a3e8f-3ef1-4e5b-bbe9-055ee3c775fa",
      "name": "Product 1",
      "category": "Books",
      "price": "124.99",
      "created_at": "2026-06-22T00:00:00+00:00",
      "updated_at": "2026-06-22T00:00:00+00:00"
    }
  ],
  "next_cursor": "eyJzbmFwc2hvdF9hdCI6...",
  "has_more": true,
  "count_on_page": 50,
  "limit": 50,
  "category": "Books",
  "search": "",
  "snapshot_at": "2026-06-22T00:00:00+00:00"
}
```

The backend root gives a small JSON index:

```http
GET /
```

## Pagination design

Products are ordered by:

```text
created_at DESC, id DESC
```

The first page captures a `snapshot_at` timestamp. Every later page from the same cursor only includes rows where:

```text
created_at <= snapshot_at
```

The cursor stores:

- `snapshot_at`
- last product `created_at`
- last product `id`
- selected `category`
- selected `search`

The next page uses a keyset condition:

```text
created_at < last_created_at
OR (created_at = last_created_at AND id < last_id)
```

This means new products inserted after page 1 do not suddenly shift the remaining pages. Updates to `name`, `price`, and `updated_at` are still visible when a product is fetched. To keep pagination correct, `id`, `created_at`, and `category` should not change after a product is created. Cursor payloads are signed with Django's signing tools so clients cannot safely edit cursor contents.

## Database indexes

The model adds:

- `created_at DESC, id DESC`
- `category, created_at DESC, id DESC`

These match the main browse query and the category-filtered browse query.

## Seeding

The seed command uses `bulk_create` in batches:

```bash
python manage.py seed_products --count 200000 --reset
```

It generates repeated categories, simple product names, random prices, UUIDs, and staggered timestamps.

## Tests

```bash
python manage.py test
```

The tests cover newest-first ordering, category filtering, search filtering, combined filters, cursor paging without duplicates, cursor filter preservation, walking all pages without missing rows, stats, product detail, invalid cursors, limit clamping, and data changes while browsing.

## Deployment

Recommended free setup:

- Backend: Render web service
- Database: Neon Postgres

Set these environment variables on Render:

- `DATABASE_URL`
- `SECRET_KEY`
- `DEBUG=False`
- `ALLOWED_HOSTS=.onrender.com`
- `CORS_ALLOWED_ORIGINS=https://your-frontend-url`

After deployment, seed the database once:

```bash
python manage.py seed_products --count 200000 --reset
```

## What I would improve with more time

- Add a small load test script.
- Add Postgres `EXPLAIN ANALYZE` notes from the production database.
- Add create/update endpoints if product writes were part of the task.
- Add frontend end-to-end tests once Node is available in the environment.

## AI usage note

AI helped plan the pagination approach, write the first version of the code, and create tests. I kept the implementation intentionally small so I can explain it live: Django model, bulk seed command, function views, and manual keyset pagination.
