import axios from 'axios'

const AUTH_STORAGE_KEY = 'tnj_autohub_auth'

const defaultBaseUrl =
  typeof window !== 'undefined' && window.location.port === '5173'
    ? 'http://127.0.0.1:8000/api'
    : '/api'

const BASE_URL = import.meta.env.VITE_API_BASE_URL || defaultBaseUrl

export function getStoredAuth() {
  try {
    const raw = localStorage.getItem(AUTH_STORAGE_KEY)
    return raw ? JSON.parse(raw) : null
  } catch {
    return null
  }
}

export function setStoredAuth(payload) {
  localStorage.setItem(AUTH_STORAGE_KEY, JSON.stringify(payload))
}

export function clearStoredAuth() {
  localStorage.removeItem(AUTH_STORAGE_KEY)
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new CustomEvent('tnj:cache-clear'))
  }
}

const apiClient = axios.create({
  baseURL: BASE_URL,
  timeout: 15000,
  headers: {
    'Content-Type': 'application/json',
  },
})

apiClient.interceptors.request.use((config) => {
  const auth = getStoredAuth()
  if (auth?.access && !config.headers.Authorization) {
    config.headers.Authorization = `Bearer ${auth.access}`
  }
  return config
})

let refreshPromise = null

apiClient.interceptors.response.use(
  (response) => response,
  async (error) => {
    const original = error.config
    const status = error.response?.status
    const url = original?.url || ''

    if (
      status === 401 &&
      !original?._retry &&
      !url.includes('/auth/login/') &&
      !url.includes('/auth/refresh/')
    ) {
      const auth = getStoredAuth()
      if (auth?.refresh) {
        original._retry = true
        try {
          if (!refreshPromise) {
            refreshPromise = axios
              .post(`${BASE_URL}/auth/refresh/`, { refresh: auth.refresh })
              .finally(() => {
                refreshPromise = null
              })
          }
          const res = await refreshPromise
          const updated = {
            ...auth,
            access: res.data.access,
            refresh: res.data.refresh || auth.refresh,
          }
          setStoredAuth(updated)
          original.headers.Authorization = `Bearer ${updated.access}`
          return apiClient(original)
        } catch {
          clearStoredAuth()
          window.dispatchEvent(new CustomEvent('tnj:auth-expired'))
        }
      } else {
        clearStoredAuth()
        window.dispatchEvent(new CustomEvent('tnj:auth-expired'))
      }
    }
    return Promise.reject(error)
  }
)

export default apiClient
