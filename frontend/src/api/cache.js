// Lightweight in-memory SWR (Stale-While-Revalidate) cache & single-flight GET deduper
import apiClient, { getStoredAuth } from './client'

const store = new Map()
const inflight = new Map()

function scopeKey(url) {
  const username = getStoredAuth()?.user?.username || 'anon'
  return `${username}::${url}`
}

export function clearApiCache() {
  store.clear()
  inflight.clear()
}

if (typeof window !== 'undefined') {
  window.addEventListener('tnj:cache-clear', clearApiCache)
}

export function invalidateCache(prefixes = []) {
  const list = Array.isArray(prefixes) ? prefixes : [prefixes]
  for (const key of Array.from(store.keys())) {
    if (list.some((p) => key.includes(p))) {
      store.delete(key)
    }
  }
}

export function getCachedSnapshot(url) {
  const entry = store.get(scopeKey(url))
  return entry ? entry.data : null
}

export async function cachedGet(url, { ttlMs = 20000, force = false, onUpdate } = {}) {
  const key = scopeKey(url)
  const entry = store.get(key)
  const now = Date.now()

  if (!force && entry) {
    const isFresh = now - entry.ts < ttlMs
    if (isFresh) {
      return entry.data
    }
    // Stale-while-revalidate: return cached data immediately, refresh in background
    if (!inflight.has(key)) {
      const bg = apiClient
        .get(url)
        .then((res) => {
          store.set(key, { data: res.data, ts: Date.now() })
          if (onUpdate) onUpdate(res.data)
          return res.data
        })
        .catch(() => entry.data)
        .finally(() => inflight.delete(key))
      inflight.set(key, bg)
    }
    return entry.data
  }

  if (inflight.has(key)) {
    return inflight.get(key)
  }

  const req = apiClient
    .get(url)
    .then((res) => {
      store.set(key, { data: res.data, ts: Date.now() })
      if (onUpdate) onUpdate(res.data)
      return res.data
    })
    .finally(() => {
      inflight.delete(key)
    })

  inflight.set(key, req)
  return req
}
