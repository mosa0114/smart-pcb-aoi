export const BASE_PATH = process.env.NEXT_PUBLIC_BASE_PATH || "";

/** Resolve a static asset from /public safely under both root (/) and GitHub Pages (/repo/). */
export function asset(path: string): string {
  if (!path) return path;
  if (path.startsWith("http://") || path.startsWith("https://") || path.startsWith("data:") || path.startsWith("blob:")) {
    return path;
  }
  const clean = path.startsWith("/") ? path : `/${path}`;
  return `${BASE_PATH}${clean}`;
}

const STORAGE_KEY = "smart_pcb_aoi_api_base";

export function getApiBase(): string {
  if (typeof window === "undefined") {
    return (process.env.NEXT_PUBLIC_API_URL || "").replace(/\/+$/, "");
  }
  const params = new URLSearchParams(window.location.search);
  const fromQuery = params.get("api");
  if (fromQuery !== null) {
    const cleaned = fromQuery.trim().replace(/\/+$/, "");
    try {
      window.localStorage.setItem(STORAGE_KEY, cleaned);
    } catch {
      /* ignore */
    }
    return cleaned;
  }
  try {
    const stored = window.localStorage.getItem(STORAGE_KEY);
    if (stored !== null) return stored.trim().replace(/\/+$/, "");
  } catch {
    /* ignore */
  }
  return (process.env.NEXT_PUBLIC_API_URL || "").replace(/\/+$/, "");
}

export function setApiBase(url: string): string {
  const cleaned = url.trim().replace(/\/+$/, "");
  if (typeof window !== "undefined") {
    try {
      window.localStorage.setItem(STORAGE_KEY, cleaned);
    } catch {
      /* ignore */
    }
  }
  return cleaned;
}

export function apiUrl(path: string, baseOverride?: string): string {
  const base = (baseOverride !== undefined ? baseOverride : getApiBase()).replace(/\/+$/, "");
  const clean = path.startsWith("/") ? path : `/${path}`;
  return `${base}${clean}`;
}
