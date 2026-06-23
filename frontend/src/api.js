const localApiBaseUrl =
  typeof window === "undefined"
    ? "http://127.0.0.1:8000"
    : `${window.location.protocol}//${window.location.hostname}:8000`;

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || localApiBaseUrl;

async function request(path) {
  const response = await fetch(`${API_BASE_URL}${path}`);

  if (!response.ok) {
    let message = `Request failed with status ${response.status}`;
    try {
      const data = await response.json();
      message = data.error || data.detail || message;
    } catch {
      // Keep the generic message when the backend does not return JSON.
    }
    throw new Error(message);
  }

  return response.json();
}

export function getCategories() {
  return request("/api/categories/");
}

export function getStats() {
  return request("/api/stats/");
}

export function getProduct(productId) {
  return request(`/api/products/${productId}/`);
}

export function getProducts({ category, search, sort, limit, cursor }) {
  const params = new URLSearchParams();
  params.set("limit", limit);

  if (category) params.set("category", category);
  if (search) params.set("search", search);
  if (sort) params.set("sort", sort);
  if (cursor) params.set("cursor", cursor);

  return request(`/api/products/?${params.toString()}`);
}
