import { useEffect, useState } from 'react'
import {
  Activity,
  Award,
  BarChart3,
  Clock,
  IndianRupee,
  Package,
  RefreshCw,
  ShieldCheck,
  Users,
} from 'lucide-react'
import { cachedGet, getCachedSnapshot } from '../api/cache'
import LoadingSpinner from './LoadingSpinner'

export default function AnalyticsPanel() {
  const [data, setData] = useState(() => getCachedSnapshot('/analytics/executive/'))
  const [warranties, setWarranties] = useState(() => {
    const snap = getCachedSnapshot('/warranties/')
    return snap?.results || snap || []
  })
  const [loading, setLoading] = useState(() => !getCachedSnapshot('/analytics/executive/'))

  const loadAnalytics = async (force = false) => {
    if (!getCachedSnapshot('/analytics/executive/')) setLoading(true)
    try {
      const [execData, warData] = await Promise.all([
        cachedGet('/analytics/executive/', { ttlMs: 20000, force, onUpdate: setData }),
        cachedGet('/warranties/', {
          ttlMs: 30000,
          force,
          onUpdate: (d) => setWarranties(d?.results || d || []),
        }),
      ])
      setData(execData)
      setWarranties(warData?.results || warData || [])
    } catch {
      if (!data) setData(null)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadAnalytics(false)
  }, [])

  if (loading && !data) {
    return (
      <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-xs">
        <LoadingSpinner label="Loading executive analytics..." />
      </div>
    )
  }

  if (!data) {
    return (
      <div className="rounded-xl border border-rose-200 bg-rose-50 p-6 text-sm text-rose-800">
        Could not load executive analytics from API.
      </div>
    )
  }

  const totalRev = Number(data.revenue.total_revenue || 0)
  const washRev = Number(data.revenue.express_wash_revenue || 0)
  const detailRev = Number(data.revenue.staged_detailing_revenue || 0)
  const addonRev = Number(data.revenue.addon_revenue || 0)

  const washPct = totalRev > 0 ? Math.round((washRev / totalRev) * 100) : 0
  const detailPct = totalRev > 0 ? Math.round((detailRev / totalRev) * 100) : 0

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="flex items-center gap-2 text-lg font-semibold text-slate-900">
            <BarChart3 className="h-5 w-5 text-blue-600" />
            Owner Executive Control Dashboard
          </h2>
          <p className="text-xs text-slate-500">
            Wash vs. detailing mix, bay utilization, loyalty liability, consumable ratio, and 30-day churn.
          </p>
        </div>
        <button
          type="button"
          onClick={() => loadAnalytics(true)}
          className="flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
          Refresh
        </button>
      </div>

      {/* KPI Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>Net Realized Revenue</span>
            <IndianRupee className="h-4 w-4 text-emerald-600" />
          </div>
          <p className="mt-2 text-2xl font-bold text-slate-900">
            &#8377;{totalRev.toLocaleString('en-IN')}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            {data.operations.delivered_jobs} delivered &bull; {data.operations.active_jobs_in_shop} active
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>Live Bay Utilization</span>
            <Activity className="h-4 w-4 text-blue-600" />
          </div>
          <p className="mt-2 text-2xl font-bold text-slate-900">
            {data.operations.bay_utilization_percent}%
          </p>
          <p className="mt-1 flex items-center gap-1 text-xs text-slate-500">
            <Clock className="h-3 w-3" />
            {data.operations.busy_bays}/{data.operations.total_bays} bays busy &bull; Avg{' '}
            {data.operations.avg_turnaround_minutes}m
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>5+1 Loyalty Liability</span>
            <Award className="h-4 w-4 text-amber-600" />
          </div>
          <p className="mt-2 text-2xl font-bold text-slate-900">
            {data.loyalty.vehicles_ready_for_free_wash} Free Ready
          </p>
          <p className="mt-1 text-xs text-slate-500">
            {data.loyalty.vehicles_at_4_stamps} at 4 stamps &bull;{' '}
            {data.loyalty.free_washes_redeemed} redeemed
          </p>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500">
            <span>Consumable Cost %</span>
            <Package className="h-4 w-4 text-rose-600" />
          </div>
          <p className="mt-2 text-2xl font-bold text-slate-900">
            {data.consumables.consumable_cost_percent}%
          </p>
          <p className="mt-1 text-xs text-slate-500">
            &#8377;{Number(data.consumables.total_consumable_cost).toLocaleString('en-IN')} used &bull;{' '}
            {data.consumables.low_stock_items} low-stock alerts
          </p>
        </div>
      </div>

      {/* Revenue Split & Tender Mix */}
      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-xl border border-zinc-200 bg-white p-5 shadow-sm">
          <h3 className="mb-3 text-sm font-bold text-zinc-950">
            Express Wash vs. Staged Detailing Split
          </h3>
          <div className="mb-3 flex h-4 w-full overflow-hidden rounded-full bg-zinc-100">
            <div style={{ width: `${washPct}%` }} className="bg-zinc-950" />
            <div style={{ width: `${detailPct}%` }} className="bg-yellow-400" />
            <div
              style={{ width: `${Math.max(0, 100 - washPct - detailPct)}%` }}
              className="bg-zinc-400"
            />
          </div>
          <div className="grid grid-cols-3 gap-2 text-xs">
            <div className="rounded-lg bg-zinc-950 p-2.5 text-white">
              <p className="font-medium text-zinc-300">Express Wash</p>
              <p className="mt-0.5 text-sm font-bold text-white">
                &#8377;{washRev.toLocaleString('en-IN')}
              </p>
            </div>
            <div className="rounded-lg bg-yellow-400 p-2.5 text-zinc-950">
              <p className="font-bold text-zinc-800">Detailing / PPF</p>
              <p className="mt-0.5 text-sm font-extrabold text-zinc-950">
                &#8377;{detailRev.toLocaleString('en-IN')}
              </p>
            </div>
            <div className="rounded-lg border border-zinc-200 bg-zinc-50 p-2.5 text-zinc-900">
              <p className="font-medium text-zinc-600">Add-Ons</p>
              <p className="mt-0.5 text-sm font-bold text-zinc-950">
                &#8377;{addonRev.toLocaleString('en-IN')}
              </p>
            </div>
          </div>
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h3 className="mb-3 text-sm font-semibold text-slate-900">
            Split-Tender Collection Summary
          </h3>
          <div className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
            <div className="rounded-lg border border-slate-200 p-3">
              <p className="text-xs text-slate-500">UPI / GPay</p>
              <p className="mt-1 font-bold text-slate-900">
                &#8377;{Number(data.revenue.upi_total).toLocaleString('en-IN')}
              </p>
            </div>
            <div className="rounded-lg border border-slate-200 p-3">
              <p className="text-xs text-slate-500">Cash</p>
              <p className="mt-1 font-bold text-slate-900">
                &#8377;{Number(data.revenue.cash_total).toLocaleString('en-IN')}
              </p>
            </div>
            <div className="rounded-lg border border-slate-200 p-3">
              <p className="text-xs text-slate-500">Card</p>
              <p className="mt-1 font-bold text-slate-900">
                &#8377;{Number(data.revenue.card_total).toLocaleString('en-IN')}
              </p>
            </div>
            <div className="rounded-lg border border-slate-200 p-3">
              <p className="text-xs text-slate-500">Advance</p>
              <p className="mt-1 font-bold text-slate-900">
                &#8377;{Number(data.revenue.advance_total).toLocaleString('en-IN')}
              </p>
            </div>
          </div>
        </section>
      </div>

      {/* Technician Productivity & 30-Day Churn */}
      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-900">
            <Users className="h-4 w-4 text-blue-600" />
            Technician Productivity &amp; Commissions
          </h3>
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 text-xs uppercase text-slate-500">
              <tr>
                <th className="py-2">Staff</th>
                <th className="py-2">Jobs</th>
                <th className="py-2">Merit Comm.</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.technician_productivity.map((t) => (
                <tr key={t.employee_id}>
                  <td className="py-2">
                    <p className="font-semibold text-slate-900">{t.name}</p>
                    <p className="text-xs text-slate-500">{t.role}</p>
                  </td>
                  <td className="py-2 font-medium text-slate-800">{t.jobs_completed}</td>
                  <td className="py-2 font-bold text-emerald-700">
                    &#8377;{Number(t.commission_earned).toLocaleString('en-IN')}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h3 className="mb-3 text-sm font-semibold text-slate-900">
            30+ Day Inactive Vehicles (Churn Risk)
          </h3>
          {data.churn_vehicles.length === 0 ? (
            <p className="py-6 text-center text-sm text-slate-400">
              No vehicles inactive over 30 days.
            </p>
          ) : (
            <div className="divide-y divide-slate-100 text-sm">
              {data.churn_vehicles.map((v) => (
                <div key={v.id} className="flex items-center justify-between py-2.5">
                  <div>
                    <p className="font-bold text-slate-900">{v.registration_number}</p>
                    <p className="text-xs text-slate-500">
                      {v.owner_name} &bull; {v.whatsapp_number}
                    </p>
                  </div>
                  <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-semibold text-amber-800">
                    {v.wash_stamps} stamps
                  </span>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>

      {/* Ceramic & PPF Warranty Expiry Tracker */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-900">
          <ShieldCheck className="h-4 w-4 text-purple-600" />
          Ceramic &amp; PPF Warranty Expiry Tracker
        </h3>
        {warranties.length === 0 ? (
          <p className="py-4 text-center text-sm text-slate-400">
            No warranties issued yet. Deliver a Ceramic, PPF, or Underbody Coating job to generate a certificate.
          </p>
        ) : (
          <>
            <div className="space-y-2.5 md:hidden">
              {warranties.map((w) => (
                <div
                  key={w.id}
                  className="flex items-center justify-between gap-3 rounded-xl border border-zinc-200 bg-zinc-50 p-3 text-xs"
                >
                  <div>
                    <p className="font-bold text-zinc-950">
                      {w.registration_number} &bull; {w.service_name}
                    </p>
                    <p className="text-zinc-500">
                      {w.owner_name} &bull; Valid until {w.valid_until}
                    </p>
                    <p className="mt-0.5 font-mono text-[11px] text-zinc-600">
                      {w.certificate_code}
                    </p>
                  </div>
                  <span
                    className={`shrink-0 rounded-full px-2.5 py-0.5 font-bold ${
                      w.is_active
                        ? 'bg-emerald-100 text-emerald-800'
                        : 'bg-rose-100 text-rose-800'
                    }`}
                  >
                    {w.is_active ? `${w.days_remaining}d` : 'Expired'}
                  </span>
                </div>
              ))}
            </div>
            <div className="hidden overflow-x-auto md:block">
              <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 text-xs uppercase text-slate-500">
                <tr>
                  <th className="py-2">Certificate</th>
                  <th className="py-2">Vehicle / Owner</th>
                  <th className="py-2">Service</th>
                  <th className="py-2">Valid Until</th>
                  <th className="py-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {warranties.map((w) => (
                  <tr key={w.id}>
                    <td className="py-2 font-mono text-xs font-semibold text-slate-900">
                      {w.certificate_code}
                    </td>
                    <td className="py-2">
                      <p className="font-semibold text-slate-900">{w.registration_number}</p>
                      <p className="text-xs text-slate-500">{w.owner_name}</p>
                    </td>
                    <td className="py-2 text-slate-700">{w.service_name}</td>
                    <td className="py-2 text-slate-700">{w.valid_until}</td>
                    <td className="py-2">
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                          w.is_active
                            ? 'bg-emerald-100 text-emerald-800'
                            : 'bg-rose-100 text-rose-800'
                        }`}
                      >
                        {w.is_active ? `${w.days_remaining}d left` : 'Expired'}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          </>
        )}
      </section>
    </div>
  )
}

