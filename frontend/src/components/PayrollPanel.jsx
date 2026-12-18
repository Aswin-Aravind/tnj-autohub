import { useEffect, useState } from 'react'
import {
  AlertTriangle,
  Calendar,
  CheckCircle2,
  DollarSign,
  KeyRound,
  Play,
  ShieldCheck,
  XCircle,
} from 'lucide-react'
import apiClient from '../api/client'
import { cachedGet, getCachedSnapshot, invalidateCache } from '../api/cache'
import { TnjDatePicker, TnjMonthPicker, getCurrentMonthIso, getTodayIso } from './TnjCalendar'
import LoadingSpinner from './LoadingSpinner'

export default function PayrollPanel() {
  const [monthStr, setMonthStr] = useState(() => getCurrentMonthIso())
  const [workingDays, setWorkingDays] = useState(26)
  const [capPercent, setCapPercent] = useState('20.00')

  const [employees, setEmployees] = useState(() => getCachedSnapshot('/employees/') || [])
  const [payrolls, setPayrolls] = useState([])
  const [damages, setDamages] = useState([])
  const [advances, setAdvances] = useState([])
  const [attendance, setAttendance] = useState([])

  // Forms
  const [attEmp, setAttEmp] = useState('')
  const [attDate, setAttDate] = useState(() => getTodayIso())
  const [attStatus, setAttStatus] = useState('PAID_LEAVE')

  const [advEmp, setAdvEmp] = useState('')
  const [advAmt, setAdvAmt] = useState('')
  const [advReason, setAdvReason] = useState('')

  const [dmgEmp, setDmgEmp] = useState('')
  const [dmgCost, setDmgCost] = useState('')
  const [dmgDesc, setDmgDesc] = useState('')

  const [feedback, setFeedback] = useState(null)
  const [loading, setLoading] = useState(() => !getCachedSnapshot('/employees/'))
  const [busy, setBusy] = useState(false)

  // Create staff login form
  const [loginEmpId, setLoginEmpId] = useState('')
  const [loginUsername, setLoginUsername] = useState('')
  const [loginPassword, setLoginPassword] = useState('')

  const loadAll = async (force = false) => {
    if (!getCachedSnapshot('/employees/') && employees.length === 0) setLoading(true)
    try {
      const [emps, payData, dmgData, advData, attData, cfgData] = await Promise.all([
        cachedGet('/employees/', { ttlMs: 120000, force, onUpdate: setEmployees }),
        cachedGet(`/payroll/?month=${monthStr}`, { ttlMs: 15000, force, onUpdate: (d) => setPayrolls(d?.results || d || []) }),
        cachedGet('/damages/', { ttlMs: 15000, force, onUpdate: (d) => setDamages(d?.results || d || []) }),
        cachedGet('/advances/', { ttlMs: 15000, force, onUpdate: (d) => setAdvances(d?.results || d || []) }),
        cachedGet(`/attendance/?month=${monthStr}`, { ttlMs: 15000, force, onUpdate: (d) => setAttendance(d?.results || d || []) }),
        cachedGet('/settings/', { ttlMs: 300000 }),
      ])
      setEmployees(emps || [])
      if (!attEmp && emps[0]) setAttEmp(String(emps[0].id))
      if (!advEmp && emps[0]) setAdvEmp(String(emps[0].id))
      if (!dmgEmp && emps[0]) setDmgEmp(String(emps[0].id))
      if (!loginEmpId && emps[0]) setLoginEmpId(String(emps[0].id))

      setPayrolls(payData?.results || payData || [])
      setDamages(dmgData?.results || dmgData || [])
      setAdvances(advData?.results || advData || [])
      setAttendance(attData?.results || attData || [])
      if (cfgData?.damage_deduction_cap_percent) {
        setCapPercent(cfgData.damage_deduction_cap_percent)
      }
    } catch {
      setFeedback({ type: 'error', text: 'Failed to load payroll data.' })
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadAll(false)
  }, [monthStr])

  const handleGeneratePayroll = async () => {
    setBusy(true)
    setFeedback(null)
    try {
      const [y, m] = monthStr.split('-').map(Number)
      await apiClient.post('/payroll/generate/', {
        year: y,
        month: m,
        working_days_in_month: Number(workingDays || 26),
      })
      setFeedback({
        type: 'success',
        text: `Calculated monthly payroll for ${monthStr} (damage deduction capped at ${capPercent}%).`,
      })
      invalidateCache(['/payroll/'])
      await loadAll(true)
    } catch {
      setFeedback({ type: 'error', text: 'Could not generate monthly payroll.' })
    } finally {
      setBusy(false)
    }
  }

  const handleMarkPaid = async (id) => {
    setFeedback(null)
    try {
      await apiClient.post(`/payroll/${id}/mark-paid/`)
      setFeedback({
        type: 'success',
        text: 'Salary marked Paid! Damage rollover balances updated & WhatsApp payslip queued.',
      })
      invalidateCache(['/payroll/', '/damages/', '/advances/'])
      await loadAll(true)
    } catch (err) {
      setFeedback({
        type: 'error',
        text: err.response?.data?.detail || 'Failed to mark payroll paid.',
      })
    }
  }

  const handleLogAttendance = async (e) => {
    e.preventDefault()
    if (!attEmp) return
    await apiClient.post('/attendance/', {
      employee: Number(attEmp),
      date: attDate,
      status: attStatus,
    })
    setFeedback({ type: 'success', text: 'Attendance / leave logged.' })
    invalidateCache(['/attendance/', '/payroll/'])
    await loadAll(true)
  }

  const handleAddAdvance = async (e) => {
    e.preventDefault()
    if (!advEmp || !advAmt) return
    await apiClient.post('/advances/', {
      employee: Number(advEmp),
      amount: Number(advAmt).toFixed(2),
      reason: advReason,
      issued_date: getTodayIso(),
    })
    setAdvAmt('')
    setAdvReason('')
    setFeedback({ type: 'success', text: 'Salary advance recorded.' })
    invalidateCache(['/advances/', '/payroll/'])
    await loadAll(true)
  }

  const handleLogDamage = async (e) => {
    e.preventDefault()
    if (!dmgEmp || !dmgCost || !dmgDesc) return
    await apiClient.post('/damages/', {
      employee: Number(dmgEmp),
      damage_cost: Number(dmgCost).toFixed(2),
      description: dmgDesc,
      incident_date: getTodayIso(),
    })
    setDmgCost('')
    setDmgDesc('')
    setFeedback({ type: 'success', text: 'Damage incident logged (pending owner approval).' })
    invalidateCache(['/damages/', '/payroll/'])
    await loadAll(true)
  }

  const handleApproveDamage = async (id) => {
    await apiClient.post(`/damages/${id}/approve/`)
    invalidateCache(['/damages/', '/payroll/'])
    await loadAll(true)
  }

  const handleWaiveDamage = async (id) => {
    await apiClient.post(`/damages/${id}/waive/`)
    invalidateCache(['/damages/', '/payroll/'])
    await loadAll(true)
  }

  const handleCreateStaffLogin = async (e) => {
    e.preventDefault()
    if (!loginEmpId || !loginUsername.trim() || !loginPassword) return
    setFeedback(null)
    try {
      const res = await apiClient.post('/auth/create-account/', {
        employee_id: Number(loginEmpId),
        username: loginUsername.trim(),
        password: loginPassword,
      })
      setLoginUsername('')
      setLoginPassword('')
      setFeedback({ type: 'success', text: res.data.detail })
      invalidateCache(['/employees/'])
      await loadAll(true)
    } catch (err) {
      setFeedback({
        type: 'error',
        text: err.response?.data?.detail || 'Could not create employee login.',
      })
    }
  }

  if (loading && employees.length === 0) {
    return <LoadingSpinner label="Loading staff and payroll..." />
  }

  return (
    <div className="space-y-6">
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

      {/* Monthly Payroll Runner & Table */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-900">
              Monthly Employee Payroll Engine
            </h2>
            <p className="text-xs text-slate-500">
              Combines attendance, paid/unpaid leaves, job commissions, advances &amp;{' '}
              <strong>{capPercent}% capped</strong> damage rollover.
            </p>
          </div>
          <div className="flex flex-wrap items-end gap-3">
            <TnjMonthPicker
              label="Payroll Month"
              value={monthStr}
              onChange={setMonthStr}
            />
            <div>
              <label className="mb-1 block text-[11px] font-semibold text-zinc-600">
                Working Days in Month
              </label>
              <input
                type="number"
                min="1"
                max="31"
                value={workingDays}
                onChange={(e) => setWorkingDays(e.target.value)}
                className="w-28 rounded-lg border border-zinc-300 px-2.5 py-1.5 text-sm"
              />
            </div>
            <button
              type="button"
              onClick={handleGeneratePayroll}
              disabled={busy}
              className="flex items-center gap-1.5 rounded-lg bg-yellow-400 px-4 py-2 text-sm font-bold text-zinc-950 hover:bg-yellow-300 disabled:opacity-50"
            >
              <Play className="h-4 w-4" />
              {busy ? 'Calculating...' : 'Generate Payroll'}
            </button>
          </div>
        </div>

        {/* Mobile Card View */}
        <div className="space-y-3 md:hidden">
          {payrolls.length === 0 ? (
            <p className="py-6 text-center text-sm text-zinc-400">
              Tap &ldquo;Generate Payroll&rdquo; to calculate {monthStr} salaries.
            </p>
          ) : (
            payrolls.map((p) => (
              <div
                key={p.id}
                className="rounded-xl border border-zinc-200 bg-zinc-50 p-3.5 text-sm"
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="font-bold text-zinc-950">{p.employee_name}</p>
                    <p className="text-xs text-zinc-500">
                      {p.employee_role} &bull; {p.days_worked}d ({p.paid_leaves_taken} PL /{' '}
                      {p.unpaid_leaves_taken} LOP)
                    </p>
                  </div>
                  <p className="text-base font-extrabold text-zinc-950">
                    &#8377;{Number(p.net_payout).toLocaleString('en-IN')}
                  </p>
                </div>
                <div className="mt-2 grid grid-cols-2 gap-1 text-xs text-zinc-600">
                  <span>Base: &#8377;{Number(p.base_earned).toLocaleString('en-IN')}</span>
                  <span className="text-emerald-700">
                    Comm: +&#8377;{Number(p.merit_commission).toLocaleString('en-IN')}
                  </span>
                  <span className="text-amber-700">
                    Adv: -&#8377;{Number(p.advance_deduction).toLocaleString('en-IN')}
                  </span>
                  <span className="text-rose-700">
                    Dmg: -&#8377;{Number(p.damage_deduction).toLocaleString('en-IN')}
                  </span>
                </div>
                <div className="mt-3">
                  {p.is_paid ? (
                    <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2.5 py-0.5 text-xs font-semibold text-emerald-800">
                      <CheckCircle2 className="h-3.5 w-3.5" /> Paid
                    </span>
                  ) : (
                    <button
                      type="button"
                      onClick={() => handleMarkPaid(p.id)}
                      className="w-full rounded-lg bg-zinc-950 py-2 text-xs font-bold text-yellow-400"
                    >
                      Mark Paid &amp; Send Slip
                    </button>
                  )}
                </div>
              </div>
            ))
          )}
        </div>

        {/* Desktop Table View */}
        <div className="hidden overflow-x-auto md:block">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-3 py-2.5">Employee</th>
                <th className="px-3 py-2.5">Worked / Leaves</th>
                <th className="px-3 py-2.5">Base Earned</th>
                <th className="px-3 py-2.5">Merit Comm.</th>
                <th className="px-3 py-2.5">Advance Ded.</th>
                <th className="px-3 py-2.5">Damage Ded.</th>
                <th className="px-3 py-2.5">Net Payout</th>
                <th className="px-3 py-2.5">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {payrolls.length === 0 ? (
                <tr>
                  <td colSpan="8" className="px-3 py-6 text-center text-slate-400">
                    Click &ldquo;Generate Payroll&rdquo; to calculate {monthStr} salaries.
                  </td>
                </tr>
              ) : (
                payrolls.map((p) => (
                  <tr key={p.id}>
                    <td className="px-3 py-2.5">
                      <p className="font-semibold text-slate-900">{p.employee_name}</p>
                      <p className="text-xs text-slate-500">{p.employee_role}</p>
                    </td>
                    <td className="px-3 py-2.5 text-xs text-slate-700">
                      {p.days_worked}d worked &bull; {p.paid_leaves_taken} PL / {p.unpaid_leaves_taken} LOP
                    </td>
                    <td className="px-3 py-2.5">&#8377;{Number(p.base_earned).toLocaleString('en-IN')}</td>
                    <td className="px-3 py-2.5 text-emerald-700">
                      +&#8377;{Number(p.merit_commission).toLocaleString('en-IN')}
                    </td>
                    <td className="px-3 py-2.5 text-amber-700">
                      -&#8377;{Number(p.advance_deduction).toLocaleString('en-IN')}
                    </td>
                    <td className="px-3 py-2.5 text-rose-700">
                      -&#8377;{Number(p.damage_deduction).toLocaleString('en-IN')}
                    </td>
                    <td className="px-3 py-2.5 font-bold text-slate-900">
                      &#8377;{Number(p.net_payout).toLocaleString('en-IN')}
                    </td>
                    <td className="px-3 py-2.5">
                      {p.is_paid ? (
                        <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2.5 py-0.5 text-xs font-semibold text-emerald-800">
                          <CheckCircle2 className="h-3.5 w-3.5" /> Paid
                        </span>
                      ) : (
                        <button
                          type="button"
                          onClick={() => handleMarkPaid(p.id)}
                          className="rounded-lg bg-emerald-600 px-3 py-1 text-xs font-semibold text-white hover:bg-emerald-700"
                        >
                          Mark Paid &amp; Slip
                        </button>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>

      {/* Quick Entry Cards: Attendance, Advances, Damages */}
      <div className="grid gap-6 lg:grid-cols-3">
        {/* Attendance / Leave */}
        <form
          onSubmit={handleLogAttendance}
          className="space-y-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm"
        >
          <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <Calendar className="h-4 w-4 text-blue-600" />
            Log Attendance / Leave ({attendance.length} logs)
          </h3>
          <select
            value={attEmp}
            onChange={(e) => setAttEmp(e.target.value)}
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          >
            {employees.map((e) => (
              <option key={e.id} value={e.id}>
                {e.name}
              </option>
            ))}
          </select>
          <TnjDatePicker
            value={attDate}
            onChange={(d) => setAttDate(d || getTodayIso())}
          />
          <select
            value={attStatus}
            onChange={(e) => setAttStatus(e.target.value)}
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          >
            <option value="PRESENT">Present</option>
            <option value="HALF_DAY">Half Day</option>
            <option value="PAID_LEAVE">Paid Leave</option>
            <option value="UNPAID_LEAVE">Unpaid Leave (LOP)</option>
          </select>
          <button
            type="submit"
            className="w-full rounded-lg bg-slate-900 py-2 text-xs font-semibold text-white hover:bg-slate-800"
          >
            Save Attendance
          </button>
        </form>

        {/* Salary Advances */}
        <form
          onSubmit={handleAddAdvance}
          className="space-y-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm"
        >
          <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <DollarSign className="h-4 w-4 text-amber-600" />
            Salary Advance ({advances.filter((a) => !a.is_recovered).length} pending)
          </h3>
          <select
            value={advEmp}
            onChange={(e) => setAdvEmp(e.target.value)}
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          >
            {employees.map((e) => (
              <option key={e.id} value={e.id}>
                {e.name}
              </option>
            ))}
          </select>
          <input
            type="number"
            min="1"
            step="0.01"
            placeholder="Amount (Rs.)"
            value={advAmt}
            onChange={(e) => setAdvAmt(e.target.value)}
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
          <input
            type="text"
            placeholder="Reason (optional)"
            value={advReason}
            onChange={(e) => setAdvReason(e.target.value)}
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
          <button
            type="submit"
            className="w-full rounded-lg bg-amber-600 py-2 text-xs font-semibold text-white hover:bg-amber-700"
          >
            Issue Advance
          </button>
        </form>

        {/* Damage Incident */}
        <form
          onSubmit={handleLogDamage}
          className="space-y-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm"
        >
          <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <AlertTriangle className="h-4 w-4 text-rose-600" />
            Log Damage Incident
          </h3>
          <select
            value={dmgEmp}
            onChange={(e) => setDmgEmp(e.target.value)}
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          >
            {employees.map((e) => (
              <option key={e.id} value={e.id}>
                {e.name}
              </option>
            ))}
          </select>
          <input
            type="number"
            min="0"
            step="0.01"
            placeholder="Damage Cost (Rs.)"
            value={dmgCost}
            onChange={(e) => setDmgCost(e.target.value)}
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
          <input
            type="text"
            placeholder="Incident description (e.g. buffer burn)"
            value={dmgDesc}
            onChange={(e) => setDmgDesc(e.target.value)}
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
          <button
            type="submit"
            className="w-full rounded-lg bg-rose-600 py-2 text-xs font-semibold text-white hover:bg-rose-700"
          >
            Log Incident
          </button>
        </form>
      </div>

      {/* Staff Login & PIN Manager */}
      <form
        onSubmit={handleCreateStaffLogin}
        className="rounded-xl border border-zinc-800 bg-zinc-950 p-5 text-white shadow-sm"
      >
        <h3 className="mb-3 flex items-center gap-2 text-sm font-bold text-yellow-400">
          <KeyRound className="h-4 w-4" />
          Set / Reset Staff Login Credentials
        </h3>
        <div className="grid gap-3 sm:grid-cols-4">
          <select
            value={loginEmpId}
            onChange={(e) => setLoginEmpId(e.target.value)}
            className="rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-2 text-sm text-white"
          >
            {employees.length === 0 ? (
              <option value="">No staff found</option>
            ) : (
              employees.map((e) => (
                <option key={e.id} value={e.id}>
                  {e.name} {e.login_username ? `(@${e.login_username})` : '(No login)'}
                </option>
              ))
            )}
          </select>
          <input
            type="text"
            placeholder="Login Username (e.g. bibin)"
            value={loginUsername}
            onChange={(e) => setLoginUsername(e.target.value)}
            className="rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-2 text-sm text-white"
          />
          <input
            type="password"
            placeholder="Password / PIN (min 4 chars)"
            value={loginPassword}
            onChange={(e) => setLoginPassword(e.target.value)}
            className="rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-2 text-sm text-white"
          />
          <button
            type="submit"
            className="rounded-lg bg-yellow-400 px-4 py-2 text-xs font-bold text-zinc-950 hover:bg-yellow-300"
          >
            Save Staff Login
          </button>
        </div>
      </form>

      {/* Damage Rollover Ledger */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h3 className="mb-3 text-base font-semibold text-slate-900">
          Damage Incidents &amp; Rollover Balances
        </h3>
        <div className="divide-y divide-slate-100">
          {damages.length === 0 ? (
            <p className="py-4 text-center text-sm text-slate-400">No damage incidents logged.</p>
          ) : (
            damages.map((d) => (
              <div
                key={d.id}
                className="flex flex-wrap items-center justify-between gap-3 py-3 text-sm"
              >
                <div>
                  <p className="font-semibold text-slate-900">
                    {d.employee_name} &bull; {d.description}
                  </p>
                  <p className="text-xs text-slate-500">
                    {d.incident_date} &bull; Total: &#8377;{Number(d.damage_cost).toLocaleString('en-IN')}{' '}
                    &bull; Remaining Rollover:{' '}
                    <strong className="text-rose-700">
                      &#8377;{Number(d.remaining_balance).toLocaleString('en-IN')}
                    </strong>
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  {d.is_waived ? (
                    <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-600">
                      Waived
                    </span>
                  ) : d.approved_by_owner ? (
                    <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-semibold text-amber-800">
                      <ShieldCheck className="h-3.5 w-3.5" /> Owner Approved
                    </span>
                  ) : (
                    <>
                      <button
                        type="button"
                        onClick={() => handleApproveDamage(d.id)}
                        className="rounded-lg bg-slate-900 px-2.5 py-1 text-xs font-semibold text-white"
                      >
                        Approve Deduction
                      </button>
                      <button
                        type="button"
                        onClick={() => handleWaiveDamage(d.id)}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-600"
                      >
                        <XCircle className="h-3.5 w-3.5" /> Waive
                      </button>
                    </>
                  )}
                </div>
              </div>
            ))
          )}
        </div>
      </section>
    </div>
  )
}

