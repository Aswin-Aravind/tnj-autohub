import { useState } from 'react'
import { KeyRound, Loader2, Shield, UserCheck } from 'lucide-react'
import apiClient, { setStoredAuth } from '../api/client'
import { cachedGet, clearApiCache } from '../api/cache'

export default function LoginScreen({ onLoggedIn }) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)

  const performLogin = async (u, p) => {
    setError(null)
    setLoading(true)
    try {
      const res = await apiClient.post('/auth/login/', {
        username: u.trim(),
        password: p,
      })
      clearApiCache()
      setStoredAuth(res.data)
      onLoggedIn(res.data)
      // Warm frequently used endpoints silently in background
      cachedGet('/dashboard/home/', { ttlMs: 15000 }).catch(() => {})
      cachedGet('/services/', { ttlMs: 300000 }).catch(() => {})
      cachedGet('/employees/', { ttlMs: 120000 }).catch(() => {})
      cachedGet('/bays/', { ttlMs: 120000 }).catch(() => {})
    } catch (err) {
      setError(
        err.response?.data?.detail || 'Login failed. Check your username/phone and password.'
      )
    } finally {
      setLoading(false)
    }
  }

  const handleSubmit = (e) => {
    e.preventDefault()
    if (!username.trim() || !password) {
      setError('Enter your username (or phone) and password.')
      return
    }
    performLogin(username, password)
  }

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-zinc-950 px-4 py-8 text-white">
      <div className="w-full max-w-md rounded-2xl border border-zinc-800 bg-zinc-900 p-6 shadow-2xl sm:p-8">
        <div className="mb-6 flex flex-col items-center text-center">
          <img
            src="/logo.png"
            alt="T&J AutoHub Logo"
            className="h-16 w-16 rounded-full object-cover ring-2 ring-yellow-400"
          />
          <h1 className="mt-3 text-2xl font-extrabold italic tracking-wide">
            <span className="text-white">T&amp;J</span>{' '}
            <span className="text-yellow-400">AUTOHUB</span>
          </h1>
          <p className="mt-1 text-xs text-zinc-400">
            Kappela Junction, Ayamkudy &bull; Staff &amp; Owner Sign In
          </p>
        </div>

        {error && (
          <div className="mb-4 rounded-lg border border-rose-500/40 bg-rose-950/60 px-3.5 py-2.5 text-xs font-medium text-rose-200">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="mb-1 block text-xs font-semibold text-zinc-300">
              Username or Phone Number
            </label>
            <input
              type="text"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="e.g. staff or 9847000001"
              autoComplete="username"
              className="w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3.5 py-2.5 text-sm text-white placeholder-zinc-500 focus:border-yellow-400 focus:outline-none"
            />
          </div>

          <div>
            <label className="mb-1 block text-xs font-semibold text-zinc-300">
              Password / PIN
            </label>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter your password"
              autoComplete="current-password"
              className="w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3.5 py-2.5 text-sm text-white placeholder-zinc-500 focus:border-yellow-400 focus:outline-none"
            />
          </div>

          <button
            type="submit"
            disabled={loading}
            className="flex w-full items-center justify-center gap-2 rounded-lg bg-yellow-400 py-2.5 text-sm font-extrabold text-zinc-950 transition hover:bg-yellow-300 disabled:opacity-50"
          >
            {loading ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" /> Signing In...
              </>
            ) : (
              <>
                <KeyRound className="h-4 w-4" /> Sign In
              </>
            )}
          </button>
        </form>

        {/* Quick Demo Access */}
        <div className="mt-6 border-t border-zinc-800 pt-4">
          <p className="mb-2.5 text-center text-[11px] font-semibold uppercase tracking-wider text-zinc-400">
            Quick Demo Accounts
          </p>
          <div className="grid grid-cols-3 gap-2">
            <button
              type="button"
              disabled={loading}
              onClick={() => performLogin('staff', 'staff123')}
              className="flex flex-col items-center gap-1 rounded-xl border border-zinc-700 bg-zinc-950 p-2.5 text-center transition hover:border-yellow-400"
            >
              <UserCheck className="h-4 w-4 text-zinc-300" />
              <span className="text-[11px] font-bold text-white">Staff</span>
              <span className="text-[9px] text-zinc-400">staff / staff123</span>
            </button>
            <button
              type="button"
              disabled={loading}
              onClick={() => performLogin('franchise', 'branch123')}
              className="flex flex-col items-center gap-1 rounded-xl border border-zinc-700 bg-zinc-950 p-2.5 text-center transition hover:border-yellow-400"
            >
              <Shield className="h-4 w-4 text-emerald-400" />
              <span className="text-[11px] font-bold text-emerald-400">Franchise</span>
              <span className="text-[9px] text-zinc-400">franchise / branch123</span>
            </button>
            <button
              type="button"
              disabled={loading}
              onClick={() => performLogin('owner', 'owner123')}
              className="flex flex-col items-center gap-1 rounded-xl border border-yellow-400/50 bg-zinc-950 p-2.5 text-center transition hover:border-yellow-400"
            >
              <Shield className="h-4 w-4 text-yellow-400" />
              <span className="text-[11px] font-bold text-yellow-400">Super Admin</span>
              <span className="text-[9px] text-zinc-400">owner / owner123</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
