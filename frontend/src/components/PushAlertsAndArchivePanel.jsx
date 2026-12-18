import { useEffect, useState } from 'react'
import {
  Archive,
  Bell,
  BellOff,
  Building2,
  FolderSearch,
  RotateCcw,
  Send,
  Shield,
  Smartphone,
  UserPlus,
} from 'lucide-react'
import apiClient from '../api/client'
import { TnjDatePicker } from './TnjCalendar'
import LoadingSpinner from './LoadingSpinner'
import {
  disablePhoneAlerts,
  enablePhoneAlerts,
  getBrowserPushSubscription,
  isPushSupported,
} from '../utils/pushClient'

const CATEGORIES = [
  { id: 'ALL', label: 'All Types' },
  { id: 'VEHICLE_PHOTOS', label: 'Vehicle Photos' },
  { id: 'CUSTOMER_BILLS', label: 'Customer Bills' },
  { id: 'PAYROLL_BILLS', label: 'Payroll Bills' },
  { id: 'CASHBOOK', label: 'Cashbook Entries' },
  { id: 'STOCK_MOVEMENTS', label: 'Stock Movements' },
]

export default function PushAlertsAndArchivePanel({
  isSuperAdmin = false,
  branchName = 'My Branch',
}) {
  const [subTab, setSubTab] = useState('records')
  const [feedback, setFeedback] = useState(null)

  // Web Push Alerts (All devices for Super Admins & Branch Franchise Owners)
  const [subs, setSubs] = useState([])
  const [browserSubActive, setBrowserSubActive] = useState(false)
  const [notifMode, setNotifMode] = useState('ALL_STAGES')
  const [branchScope, setBranchScope] = useState('HQ_ONLY')
  const [pushBusy, setPushBusy] = useState(false)

  // Dated Archive & Deleted Vault
  const [category, setCategory] = useState('ALL')
  const [search, setSearch] = useState('')
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')
  const [onlyDeleted, setOnlyDeleted] = useState(false)
  const [records, setRecords] = useState([])
  const [loadingRecords, setLoadingRecords] = useState(true)

  // Branches & Franchise Account setup (Super Admin only)
  const [branches, setBranches] = useState([])
  const [brName, setBrName] = useState('')
  const [brCode, setBrCode] = useState('')
  const [brAddress, setBrAddress] = useState('')
  const [accName, setAccName] = useState('')
  const [accUser, setAccUser] = useState('')
  const [accPass, setAccPass] = useState('')
  const [accRole, setAccRole] = useState('FRANCHISE_OWNER')
  const [accBranchId, setAccBranchId] = useState('')

  const loadRecords = async () => {
    setLoadingRecords(true)
    try {
      const p = new URLSearchParams()
      p.set('category', category)
      if (search.trim()) p.set('search', search.trim())
      if (dateFrom) p.set('date_from', dateFrom)
      if (dateTo) p.set('date_to', dateTo)
      if (isSuperAdmin && onlyDeleted) p.set('only_deleted', 'true')
      const res = await apiClient.get(`/records/archive/?${p.toString()}`)
      setRecords(res.data?.results || [])
    } catch {
      setRecords([])
    } finally {
      setLoadingRecords(false)
    }
  }

  const loadAlertAndBranchConfig = async () => {
    try {
      const requests = [apiClient.get('/push/subscriptions/'), getBrowserPushSubscription()]
      if (isSuperAdmin) requests.push(apiClient.get('/branches/'))
      const [subRes, browserSub, brRes] = await Promise.all(requests)
      const subList = subRes.data || []
      setSubs(subList)
      setBrowserSubActive(Boolean(browserSub))
      const current = subList.find((s) => s.endpoint === browserSub?.endpoint)
      if (current) {
        setNotifMode(current.notification_mode)
        if (isSuperAdmin) setBranchScope(current.branch_scope)
      }
      if (isSuperAdmin && brRes) {
        const brList = brRes.data || []
        setBranches(brList)
        if (!accBranchId && brList[0]) setAccBranchId(String(brList[0].id))
      }
    } catch {
      // Ignore if endpoint inaccessible
    }
  }

  useEffect(() => {
    loadRecords()
  }, [category, onlyDeleted, isSuperAdmin])

  useEffect(() => {
    loadAlertAndBranchConfig()
  }, [isSuperAdmin])

  const handleToggleAlerts = async () => {
    setPushBusy(true)
    setFeedback(null)
    try {
      if (browserSubActive) {
        const currentSub = await getBrowserPushSubscription()
        const matching = subs.find((s) => s.endpoint === currentSub?.endpoint)
        await disablePhoneAlerts(matching?.id || null)
        setBrowserSubActive(false)
        setFeedback({ type: 'success', text: 'Alerts disabled for this device.' })
      } else {
        await enablePhoneAlerts({
          notificationMode: notifMode,
          branchScope: isSuperAdmin ? branchScope : 'ASSIGNED_BRANCH',
        })
        setBrowserSubActive(true)
        setFeedback({
          type: 'success',
          text: 'Alerts enabled on this device! Tap Test Notification to verify.',
        })
      }
      await loadAlertAndBranchConfig()
    } catch (err) {
      setFeedback({ type: 'error', text: err.message || 'Could not update alerts.' })
    } finally {
      setPushBusy(false)
    }
  }

  const handleUpdateSubscriptionPrefs = async (subId, patchData) => {
    setPushBusy(true)
    setFeedback(null)
    try {
      await apiClient.patch(`/push/subscriptions/${subId}/`, patchData)
      setFeedback({ type: 'success', text: 'Device alert preferences updated.' })
      await loadAlertAndBranchConfig()
    } catch {
      setFeedback({ type: 'error', text: 'Could not update device preferences.' })
    } finally {
      setPushBusy(false)
    }
  }

  const handleTestPush = async () => {
    setPushBusy(true)
    setFeedback(null)
    try {
      const res = await apiClient.post('/push/test/')
      const d = res.data || {}
      setFeedback({
        type: d.sent > 0 ? 'success' : 'error',
        text:
          d.sent > 0
            ? `Sent test notification to ${d.sent} device(s)!`
            : d.skipped_reason || `No active devices delivered (failed: ${d.failed || 0}).`,
      })
      await loadSuperAdminConfig()
    } catch {
      setFeedback({ type: 'error', text: 'Failed to trigger test notification.' })
    } finally {
      setPushBusy(false)
    }
  }

  const handleRestore = async (rec) => {
    setFeedback(null)
    try {
      await apiClient.post('/records/restore/', { category: rec.category, id: rec.id })
      setFeedback({ type: 'success', text: `Restored "${rec.title}" back into active records.` })
      await loadRecords()
    } catch (err) {
      setFeedback({ type: 'error', text: err.response?.data?.detail || 'Restore failed.' })
    }
  }

  const handleCreateBranch = async (e) => {
    e.preventDefault()
    if (!brName.trim() || !brCode.trim()) return
    try {
      await apiClient.post('/branches/', {
        name: brName.trim(),
        code: brCode.trim().toUpperCase(),
        address: brAddress.trim(),
      })
      setBrName('')
      setBrCode('')
      setBrAddress('')
      setFeedback({ type: 'success', text: 'Branch added!' })
      await loadSuperAdminConfig()
    } catch (err) {
      setFeedback({ type: 'error', text: err.response?.data?.code?.[0] || 'Could not create branch.' })
    }
  }

  const handleCreateAccount = async (e) => {
    e.preventDefault()
    if (!accName.trim() || !accUser.trim() || !accPass) return
    try {
      await apiClient.post('/auth/create-branch-account/', {
        full_name: accName.trim(),
        username: accUser.trim(),
        password: accPass,
        hierarchy_role: accRole,
        branch_id: accRole === 'FRANCHISE_OWNER' && accBranchId ? Number(accBranchId) : null,
      })
      setAccName('')
      setAccUser('')
      setAccPass('')
      setFeedback({ type: 'success', text: 'Account created!' })
    } catch (err) {
      setFeedback({ type: 'error', text: err.response?.data?.detail || 'Could not create account.' })
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => setSubTab('records')}
          className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-bold ${
            subTab === 'records'
              ? 'bg-zinc-950 text-yellow-400'
              : 'border border-zinc-300 bg-white text-zinc-700'
          }`}
        >
          <FolderSearch className="h-4 w-4" />
          Dated Records {isSuperAdmin ? '& Deleted Vault' : ''}
        </button>
        <button
          type="button"
          onClick={() => setSubTab('alerts')}
          className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-bold ${
            subTab === 'alerts'
              ? 'bg-zinc-950 text-yellow-400'
              : 'border border-zinc-300 bg-white text-zinc-700'
          }`}
        >
          <Bell className="h-4 w-4" />
          Alerts (Any Device)
        </button>
        {isSuperAdmin && (
          <button
            type="button"
            onClick={() => setSubTab('branches')}
            className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-bold ${
              subTab === 'branches'
                ? 'bg-zinc-950 text-yellow-400'
                : 'border border-zinc-300 bg-white text-zinc-700'
            }`}
          >
            <Building2 className="h-4 w-4" />
            Branches &amp; Partner Logins
          </button>
        )}
      </div>

      {feedback && (
        <div
          className={`rounded-lg border px-4 py-3 text-sm font-medium ${
            feedback.type === 'success'
              ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
              : 'border-rose-200 bg-rose-50 text-rose-800'
          }`}
        >
          {feedback.text}
        </div>
      )}

      {subTab === 'records' && (
        <section className="space-y-4 rounded-xl border border-zinc-200 bg-white p-5 shadow-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-lg font-bold text-zinc-950">
                Dated Records Explorer {isSuperAdmin ? '& Soft-Deleted Recovery' : ''}
              </h2>
              <p className="text-xs text-zinc-500">
                Every Vehicle Photo, Customer Bill, Payroll Bill, and Cashbook entry sorted by date &amp; type.
              </p>
            </div>
            {isSuperAdmin && (
              <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-amber-300 bg-amber-50 px-3 py-1.5 text-xs font-bold text-amber-900">
                <input
                  type="checkbox"
                  checked={onlyDeleted}
                  onChange={(e) => setOnlyDeleted(e.target.checked)}
                />
                <Archive className="h-3.5 w-3.5" />
                View Soft-Deleted Vault Only
              </label>
            )}
          </div>

          <div className="grid gap-2.5 sm:grid-cols-4">
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="rounded-lg border border-zinc-300 bg-white px-3 py-2 text-sm font-medium"
            >
              {CATEGORIES.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.label}
                </option>
              ))}
              {isSuperAdmin && <option value="ATTENDANCE_SELFIES">Partner Selfies</option>}
              {isSuperAdmin && onlyDeleted && <option value="STOCK_ITEMS">Deleted Stock Items</option>}
              {isSuperAdmin && onlyDeleted && <option value="QUOTES">Deleted Quotes</option>}
              {isSuperAdmin && onlyDeleted && <option value="LEADS">Deleted Leads</option>}
            </select>
            <TnjDatePicker
              clearable
              placeholder="From Date"
              value={dateFrom}
              onChange={setDateFrom}
            />
            <TnjDatePicker
              clearable
              placeholder="To Date"
              value={dateTo}
              onChange={setDateTo}
            />
            <div className="flex gap-1.5">
              <input
                type="text"
                placeholder="Search plate / bill / name..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className="w-full rounded-lg border border-zinc-300 px-3 py-2 text-sm"
              />
              <button
                type="button"
                onClick={loadRecords}
                className="shrink-0 rounded-lg bg-zinc-950 px-3 text-xs font-bold text-yellow-400"
              >
                Find
              </button>
            </div>
          </div>

          {loadingRecords ? (
            <LoadingSpinner label="Fetching records..." />
          ) : records.length === 0 ? (
            <p className="py-8 text-center text-sm text-zinc-400">
              {onlyDeleted ? 'No soft-deleted records in this category.' : 'No matching records found.'}
            </p>
          ) : (
            <div className="divide-y divide-zinc-100">
              {records.map((rec) => (
                <div
                  key={`${rec.category}-${rec.id}`}
                  className="flex flex-wrap items-center justify-between gap-3 py-3"
                >
                  <div className="flex items-center gap-3">
                    {rec.file_url && (
                      <img
                        src={rec.file_url.startsWith('/') ? rec.file_url : `/${rec.file_url}`}
                        alt={rec.title}
                        className="h-12 w-12 rounded-lg border border-zinc-200 object-cover"
                      />
                    )}
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="rounded bg-zinc-950 px-2 py-0.5 text-[10px] font-bold text-yellow-400">
                          {rec.category_label}
                        </span>
                        <p className="text-sm font-bold text-zinc-950">{rec.title}</p>
                        {rec.is_deleted && (
                          <span className="rounded bg-rose-100 px-2 py-0.5 text-[10px] font-bold text-rose-800">
                            Soft-Deleted {rec.deleted_by ? `by ${rec.deleted_by}` : ''}
                          </span>
                        )}
                      </div>
                      <p className="mt-0.5 text-xs text-zinc-500">
                        {new Date(rec.date).toLocaleString('en-IN')} &bull; {rec.branch_name} &bull;{' '}
                        {rec.subtitle}
                      </p>
                    </div>
                  </div>

                  {isSuperAdmin && rec.is_deleted && (
                    <button
                      type="button"
                      onClick={() => handleRestore(rec)}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-bold text-white hover:bg-emerald-700"
                    >
                      <RotateCcw className="h-3.5 w-3.5" />
                      Restore
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {subTab === 'alerts' && (
        <div className="grid gap-6 lg:grid-cols-2">
          <section className="space-y-4 rounded-xl border border-zinc-200 bg-white p-5 shadow-xs">
            <h2 className="flex items-center gap-2 text-lg font-bold text-zinc-950">
              <Smartphone className="h-5 w-5 text-yellow-500" />
              {isSuperAdmin ? 'Super Admin Alerts (Any Device)' : `Branch Alerts (${branchName})`}
            </h2>
            <p className="text-xs text-zinc-600">
              {isSuperAdmin
                ? 'Enable on every phone, tablet, or laptop you use. Defaults to HQ activities; switch to All Branches anytime as you expand.'
                : `Receive live alerts on any of your devices strictly for ${branchName} shop activities.`}
            </p>
            <div className="rounded-lg border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-xs font-medium text-amber-900">
              On iPhone Safari: tap <strong>Share &rarr; Add to Home Screen</strong> first, then open the saved app to enable alerts.
            </div>

            {isSuperAdmin ? (
              <div>
                <label className="mb-1 block text-xs font-bold text-zinc-700">
                  Branch Scope
                </label>
                <select
                  value={branchScope}
                  onChange={(e) => setBranchScope(e.target.value)}
                  className="w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-sm"
                >
                  <option value="HQ_ONLY">HQ Activities Only (Default)</option>
                  <option value="ALL_BRANCHES">All Branches (HQ + All Franchises)</option>
                </select>
              </div>
            ) : (
              <div className="rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2 text-xs font-semibold text-zinc-800">
                Branch Lock: Notifications enabled only for <strong>{branchName}</strong>.
              </div>
            )}

            <div>
              <label className="mb-1 block text-xs font-bold text-zinc-700">
                Alert Detail Level
              </label>
              <select
                value={notifMode}
                onChange={(e) => setNotifMode(e.target.value)}
                className="w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-sm"
              >
                <option value="ALL_STAGES">All Stages (Check-In, Bay Moves, Ready, Bills &amp; Exceptions)</option>
                <option value="CHECKIN_BILLING_ALERTS_ONLY">
                  Check-In, Billing &amp; Exceptions Only (No Intermediate Bay Moves)
                </option>
              </select>
            </div>

            <div className="flex flex-wrap gap-2.5">
              <button
                type="button"
                disabled={pushBusy || !isPushSupported()}
                onClick={handleToggleAlerts}
                className={`inline-flex flex-1 items-center justify-center gap-2 rounded-lg py-2.5 text-sm font-bold ${
                  browserSubActive
                    ? 'border border-rose-300 bg-rose-50 text-rose-800'
                    : 'bg-zinc-950 text-yellow-400 hover:bg-zinc-800'
                }`}
              >
                {browserSubActive ? (
                  <>
                    <BellOff className="h-4 w-4" /> Disable on This Device
                  </>
                ) : (
                  <>
                    <Bell className="h-4 w-4" /> Enable on This Device
                  </>
                )}
              </button>

              <button
                type="button"
                disabled={pushBusy}
                onClick={handleTestPush}
                className="inline-flex items-center justify-center gap-2 rounded-lg bg-yellow-400 px-4 py-2.5 text-sm font-bold text-zinc-950 hover:bg-yellow-300"
              >
                <Send className="h-4 w-4" /> Test Notification
              </button>
            </div>
          </section>

          <section className="rounded-xl border border-zinc-200 bg-white p-5 shadow-xs">
            <h3 className="mb-3 text-base font-bold text-zinc-950">
              Your Registered Devices ({subs.length})
            </h3>
            {subs.length === 0 ? (
              <p className="py-6 text-center text-sm text-zinc-400">
                No phone, tablet, or computer registered yet. Click &ldquo;Enable on This Device&rdquo; above.
              </p>
            ) : (
              <div className="space-y-2.5">
                {subs.map((s) => (
                  <div
                    key={s.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2 text-xs"
                  >
                    <div>
                      <p className="font-bold text-zinc-950">{s.device_label || 'Browser Device'}</p>
                      <p className="text-[11px] text-zinc-500">
                        {s.notification_mode === 'ALL_STAGES'
                          ? 'All Stages & Alerts'
                          : 'Check-In, Billing & Exceptions'}{' '}
                        &bull; {s.branch_scope_label}
                      </p>
                    </div>
                    <div className="flex items-center gap-1.5">
                      {isSuperAdmin && (
                        <button
                          type="button"
                          onClick={() =>
                            handleUpdateSubscriptionPrefs(s.id, {
                              branch_scope:
                                s.branch_scope === 'ALL_BRANCHES' ? 'HQ_ONLY' : 'ALL_BRANCHES',
                            })
                          }
                          className="rounded border border-zinc-300 bg-white px-2 py-1 text-[10px] font-bold text-zinc-800 hover:bg-zinc-100"
                        >
                          {s.branch_scope === 'ALL_BRANCHES' ? 'Switch to HQ Only' : 'Include All Branches'}
                        </button>
                      )}
                      <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 font-bold text-emerald-800">
                        Active
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      )}

      {isSuperAdmin && subTab === 'branches' && (
        <div className="grid gap-6 lg:grid-cols-2">
          <form
            onSubmit={handleCreateBranch}
            className="space-y-3 rounded-xl border border-zinc-200 bg-white p-5 shadow-xs"
          >
            <h3 className="flex items-center gap-2 text-base font-bold text-zinc-950">
              <Building2 className="h-4 w-4 text-yellow-500" />
              Add Franchise / Studio Branch
            </h3>
            <div className="grid gap-2.5 sm:grid-cols-2">
              <input
                required
                type="text"
                placeholder="Branch Name (e.g. Kochi Studio)"
                value={brName}
                onChange={(e) => setBrName(e.target.value)}
                className="rounded-lg border border-zinc-300 px-3 py-2 text-sm"
              />
              <input
                required
                type="text"
                placeholder="Branch Code (e.g. KOC-01)"
                value={brCode}
                onChange={(e) => setBrCode(e.target.value)}
                className="rounded-lg border border-zinc-300 px-3 py-2 text-sm uppercase"
              />
            </div>
            <input
              type="text"
              placeholder="Branch Address"
              value={brAddress}
              onChange={(e) => setBrAddress(e.target.value)}
              className="w-full rounded-lg border border-zinc-300 px-3 py-2 text-sm"
            />
            <button
              type="submit"
              className="w-full rounded-lg bg-zinc-950 py-2 text-sm font-bold text-yellow-400"
            >
              Add Branch
            </button>

            <div className="space-y-1.5 pt-2">
              {branches.map((b) => (
                <div
                  key={b.id}
                  className="flex items-center justify-between rounded-lg bg-zinc-50 px-3 py-2 text-xs"
                >
                  <span className="font-bold text-zinc-900">
                    {b.name} ({b.code})
                  </span>
                  <span className="rounded bg-zinc-200 px-2 py-0.5 text-[10px] font-bold">
                    {b.is_headquarters ? 'HQ' : 'Franchise'}
                  </span>
                </div>
              ))}
            </div>
          </form>

          <form
            onSubmit={handleCreateAccount}
            className="space-y-3 rounded-xl border border-zinc-800 bg-zinc-950 p-5 text-white shadow-xs"
          >
            <h3 className="flex items-center gap-2 text-base font-bold text-yellow-400">
              <UserPlus className="h-4 w-4" />
              Create Franchise Owner or Partner Login
            </h3>
            <p className="text-xs text-zinc-400">
              Franchise Owners only operate inside their assigned branch and cannot view other branches or deleted records.
            </p>
            <input
              required
              type="text"
              placeholder="Full Name *"
              value={accName}
              onChange={(e) => setAccName(e.target.value)}
              className="w-full rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-2 text-sm text-white"
            />
            <div className="grid gap-2.5 sm:grid-cols-2">
              <input
                required
                type="text"
                placeholder="Username *"
                value={accUser}
                onChange={(e) => setAccUser(e.target.value)}
                className="rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-2 text-sm text-white"
              />
              <input
                required
                type="password"
                placeholder="Password (min 4 chars) *"
                value={accPass}
                onChange={(e) => setAccPass(e.target.value)}
                className="rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-2 text-sm text-white"
              />
            </div>
            <div className="grid gap-2.5 sm:grid-cols-2">
              <select
                value={accRole}
                onChange={(e) => setAccRole(e.target.value)}
                className="rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-2 text-sm text-white"
              >
                <option value="FRANCHISE_OWNER">Franchise Owner (Branch Only)</option>
                <option value="SUPER_ADMIN">Super Admin (Partner - Full Access)</option>
              </select>
              {accRole === 'FRANCHISE_OWNER' && (
                <select
                  value={accBranchId}
                  onChange={(e) => setAccBranchId(e.target.value)}
                  className="rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-2 text-sm text-white"
                >
                  {branches.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.name}
                    </option>
                  ))}
                </select>
              )}
            </div>
            <button
              type="submit"
              className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-yellow-400 py-2 text-sm font-bold text-zinc-950 hover:bg-yellow-300"
            >
              <Shield className="h-4 w-4" />
              Save Account
            </button>
          </form>
        </div>
      )}
    </div>
  )
}
