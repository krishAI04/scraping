import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertCircle,
  Database,
  Filter,
  PackageSearch,
  RefreshCw,
  Search,
  SlidersHorizontal,
  X,
} from "lucide-react";

import { getCategories, getProduct, getProducts, getStats } from "./api.js";

const DEFAULT_LIMIT = 25;
const SORT_OPTIONS = [
  { value: "latest", label: "Latest first" },
  { value: "price_high", label: "Price high to low" },
  { value: "price_low", label: "Price low to high" },
  { value: "oldest", label: "Oldest first" },
];

function formatDate(value) {
  if (!value) return "Not available";
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(value));
}

function formatPrice(value) {
  return Number(value).toLocaleString(undefined, {
    style: "currency",
    currency: "USD",
  });
}

export default function App() {
  const [categories, setCategories] = useState([]);
  const [stats, setStats] = useState(null);
  const [products, setProducts] = useState([]);
  const [category, setCategory] = useState("");
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState("latest");
  const [limit, setLimit] = useState(DEFAULT_LIMIT);
  const [nextCursor, setNextCursor] = useState(null);
  const [snapshotAt, setSnapshotAt] = useState(null);
  const [loadingInitial, setLoadingInitial] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState("");
  const [selectedProduct, setSelectedProduct] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);

  const activeCategory = category || "All categories";
  const visibleCount = products.length;

  const loadProducts = useCallback(
    async ({ reset }) => {
      setError("");
      reset ? setLoadingInitial(true) : setLoadingMore(true);

      try {
        const data = await getProducts({
          category,
          search,
          sort,
          limit,
          cursor: reset ? null : nextCursor,
        });

        setProducts((current) => (reset ? data.results : [...current, ...data.results]));
        setNextCursor(data.next_cursor);
        setSnapshotAt(data.snapshot_at);
      } catch (err) {
        setError(err.message);
      } finally {
        setLoadingInitial(false);
        setLoadingMore(false);
      }
    },
    [category, limit, nextCursor, search, sort],
  );

  const loadShellData = useCallback(async () => {
    try {
      const [categoryData, statsData] = await Promise.all([getCategories(), getStats()]);
      setCategories(categoryData.categories);
      setStats(statsData);
    } catch (err) {
      setError(err.message);
    }
  }, []);

  useEffect(() => {
    loadShellData();
  }, [loadShellData]);

  useEffect(() => {
    const timeout = window.setTimeout(() => {
      loadProducts({ reset: true });
    }, 250);

    return () => window.clearTimeout(timeout);
  }, [category, limit, search, sort]);

  async function openProduct(productId) {
    setDetailLoading(true);
    setSelectedProduct(null);

    try {
      const product = await getProduct(productId);
      setSelectedProduct(product);
    } catch (err) {
      setError(err.message);
    } finally {
      setDetailLoading(false);
    }
  }

  function refreshAll() {
    loadShellData();
    loadProducts({ reset: true });
  }

  const categorySummary = useMemo(() => {
    if (!stats?.category_counts?.length) return "No categories yet";
    return stats.category_counts.map((item) => `${item.category}: ${item.count}`).join(" | ");
  }, [stats]);

  return (
    <main className="app-shell">
      <header className="topbar">
        <div>
          <p className="eyebrow">CodeVector take home</p>
          <h1>Product Browser</h1>
          <p className="intro">
            Browse seeded products with category filters, name search, and stable cursor pagination.
          </p>
        </div>
        <button className="icon-button" type="button" onClick={refreshAll} aria-label="Refresh products">
          <RefreshCw size={18} />
          <span>Refresh</span>
        </button>
      </header>

      <StatsStrip
        stats={stats}
        activeCategory={activeCategory}
        visibleCount={visibleCount}
        snapshotAt={snapshotAt}
      />

      <section className="panel" aria-label="Product filters">
        <FiltersBar
          categories={categories}
          category={category}
          search={search}
          sort={sort}
          limit={limit}
          onCategoryChange={setCategory}
          onSearchChange={setSearch}
          onSortChange={setSort}
          onLimitChange={setLimit}
        />
      </section>

      {error && <ErrorState message={error} onRetry={refreshAll} />}

      <section className="panel data-panel" aria-label="Products">
        <div className="panel-header">
          <div>
            <h2>Newest products</h2>
            <p>{categorySummary}</p>
          </div>
          <span className="snapshot">Snapshot: {formatDate(snapshotAt)}</span>
        </div>

        {loadingInitial ? (
          <TableSkeleton />
        ) : products.length === 0 ? (
          <EmptyState onReset={() => {
            setCategory("");
            setSearch("");
            setSort("latest");
          }} />
        ) : (
          <>
            <ProductTable products={products} onSelect={openProduct} />
            <ProductCardList products={products} onSelect={openProduct} />
            <LoadMoreButton
              hasMore={Boolean(nextCursor)}
              loading={loadingMore}
              onClick={() => loadProducts({ reset: false })}
            />
          </>
        )}
      </section>

      <ProductDetailDrawer
        product={selectedProduct}
        loading={detailLoading}
        onClose={() => setSelectedProduct(null)}
      />
    </main>
  );
}

function StatsStrip({ stats, activeCategory, visibleCount, snapshotAt }) {
  const items = [
    { label: "Total products", value: stats?.total_products?.toLocaleString() || "0" },
    { label: "Visible rows", value: visibleCount.toLocaleString() },
    { label: "Active category", value: activeCategory },
    { label: "Newest product", value: formatDate(stats?.newest_product_at) },
    {
      label: "Price range",
      value: stats?.min_price ? `${formatPrice(stats.min_price)} - ${formatPrice(stats.max_price)}` : "Not available",
    },
    { label: "Browse snapshot", value: formatDate(snapshotAt) },
  ];

  return (
    <section className="stats-grid" aria-label="Product statistics">
      {items.map((item) => (
        <div className="stat-card" key={item.label}>
          <span>{item.label}</span>
          <strong>{item.value}</strong>
        </div>
      ))}
    </section>
  );
}

function FiltersBar({
  categories,
  category,
  search,
  sort,
  limit,
  onCategoryChange,
  onSearchChange,
  onSortChange,
  onLimitChange,
}) {
  return (
    <div className="filters">
      <label>
        <span>
          <Filter size={15} />
          Category
        </span>
        <select value={category} onChange={(event) => onCategoryChange(event.target.value)}>
          <option value="">All categories</option>
          {categories.map((item) => (
            <option value={item} key={item}>
              {item}
            </option>
          ))}
        </select>
      </label>

      <label className="search-field">
        <span>
          <Search size={15} />
          Search name
        </span>
        <input
          value={search}
          onChange={(event) => onSearchChange(event.target.value)}
          placeholder="Try Product 120"
          type="search"
        />
      </label>

      <label>
        <span>
          <SlidersHorizontal size={15} />
          Sort
        </span>
        <select value={sort} onChange={(event) => onSortChange(event.target.value)}>
          {SORT_OPTIONS.map((option) => (
            <option value={option.value} key={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      </label>

      <label>
        <span>
          <Database size={15} />
          Page size
        </span>
        <select value={limit} onChange={(event) => onLimitChange(Number(event.target.value))}>
          <option value={25}>25 rows</option>
          <option value={50}>50 rows</option>
          <option value={100}>100 rows</option>
        </select>
      </label>
    </div>
  );
}

function ProductTable({ products, onSelect }) {
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Name</th>
            <th>Category</th>
            <th>Price</th>
            <th>Created</th>
            <th>Updated</th>
          </tr>
        </thead>
        <tbody>
          {products.map((product) => (
            <tr key={product.id} onClick={() => onSelect(product.id)} tabIndex={0}>
              <td>
                <strong>{product.name}</strong>
                <span>{product.id}</span>
              </td>
              <td>{product.category}</td>
              <td className="number">{formatPrice(product.price)}</td>
              <td>{formatDate(product.created_at)}</td>
              <td>{formatDate(product.updated_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ProductCardList({ products, onSelect }) {
  return (
    <div className="card-list">
      {products.map((product) => (
        <button className="product-card" key={product.id} type="button" onClick={() => onSelect(product.id)}>
          <span>{product.category}</span>
          <strong>{product.name}</strong>
          <small>{formatPrice(product.price)}</small>
          <small>Created {formatDate(product.created_at)}</small>
        </button>
      ))}
    </div>
  );
}

function LoadMoreButton({ hasMore, loading, onClick }) {
  if (!hasMore) {
    return <p className="end-note">End of this snapshot.</p>;
  }

  return (
    <button className="load-more" type="button" onClick={onClick} disabled={loading}>
      {loading ? "Loading..." : "Load more"}
    </button>
  );
}

function TableSkeleton() {
  return (
    <div className="skeleton-stack" aria-label="Loading products">
      {Array.from({ length: 8 }).map((_, index) => (
        <div className="skeleton-row" key={index} />
      ))}
    </div>
  );
}

function EmptyState({ onReset }) {
  return (
    <div className="state-box">
      <PackageSearch size={32} />
      <h2>No products found</h2>
      <p>Clear the filters or refresh the snapshot to browse products again.</p>
      <button type="button" onClick={onReset}>Clear filters</button>
    </div>
  );
}

function ErrorState({ message, onRetry }) {
  return (
    <div className="error-box" role="alert">
      <AlertCircle size={20} />
      <span>{message}</span>
      <button type="button" onClick={onRetry}>Retry</button>
    </div>
  );
}

function ProductDetailDrawer({ product, loading, onClose }) {
  const open = Boolean(product) || loading;

  return (
    <aside className={`drawer ${open ? "open" : ""}`} aria-hidden={!open}>
      <div className="drawer-header">
        <div>
          <p className="eyebrow">Product detail</p>
          <h2>{loading ? "Loading..." : product?.name}</h2>
        </div>
        <button className="close-button" type="button" onClick={onClose} aria-label="Close product detail">
          <X size={18} />
        </button>
      </div>

      {product && (
        <dl className="detail-list">
          <div>
            <dt>ID</dt>
            <dd>{product.id}</dd>
          </div>
          <div>
            <dt>Category</dt>
            <dd>{product.category}</dd>
          </div>
          <div>
            <dt>Price</dt>
            <dd>{formatPrice(product.price)}</dd>
          </div>
          <div>
            <dt>Created</dt>
            <dd>{formatDate(product.created_at)}</dd>
          </div>
          <div>
            <dt>Updated</dt>
            <dd>{formatDate(product.updated_at)}</dd>
          </div>
        </dl>
      )}
    </aside>
  );
}
