import { useEffect, useState } from 'react'
import {
  AlertTriangle,
  Award,
  BookOpen,
  CalendarDays,
  Car,
  ClipboardList,
  CreditCard,
  FileText,
  IndianRupee,
  MessageSquare,
  Package,
  RefreshCw,
  Truck,
  UserCheck,
  Wallet,
  Wrench,
} from 'lucide-react'
import { cachedGet, getCachedSnapshot } from '../api/cache'
import LoadingSpinner from './LoadingSpinner'
import { CalendarDateBar, formatDisplayDate, getTodayIso } from './TnjCalendar'

export default function HomeDashboard({ onNavigate, isOwner }) {
  const [selectedDate, setSelectedDate] = useState(() => getTodayIso())
  const pulseUrl = `/dashboard/home/?date=${selectedDate}`
  const [pulse, setPulse] = useState(() => getCachedSnapshot(pulseUrl))
  const [loading, setLoading] = useState(!pulse)

  const loadPulse = async (force = false) => {
    const snap = getCachedSnapshot(pulseUrl)
    if (!snap) setLoading(true)
    else setPulse(snap)
    try {
      const data = await cachedGet(pulseUrl, {
        ttlMs: 15000,
        force,
        onUpdate: (fresh) => setPulse(fresh),
      })
      setPulse(data)
    } catch {
      if (!snap) setPulse(null)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadPulse(false)
  }, [selectedDate])

  const quickActions = isOwner
    ? [
        {
          label: 'Create Job Card',
          sub: 'Plate intake & 5+1 stamps',
          icon: Wrench,
          cardClass: 'bg-yellow-400 text-zinc-950 hover:bg-yellow-300 border border-yellow-500',
          iconWrapClass: 'bg-zinc-950 text-yellow-400',
          subClass: 'text-zinc-800',
          tab: 'intake',
        },
        {
          label: 'Price Estimate',
          sub: 'Quote PPF & Ceramic',
          icon: FileText,
          cardClass: 'bg-zinc-950 text-white hover:bg-zinc-900 border border-zinc-800',
          iconWrapClass: 'bg-yellow-400 text-zinc-950',
          subClass: 'text-zinc-400',
          tab: 'quotes',
        },
        {
          label: 'Income / Expense',
          sub: 'Cash drawer & UPI',
          icon: Wallet,
          cardClass: 'bg-white text-zinc-950 hover:border-yellow-400 border-2 border-zinc-900',
          iconWrapClass: 'bg-zinc-950 text-yellow-400',
          subClass: 'text-zinc-600',
          tab: 'payments',
        },
        {
          label: 'Pickup / Drop',
          sub: 'Door delivery tracker',
          icon: Truck,
          cardClass: 'bg-zinc-900 text-white hover:bg-zinc-800 border border-zinc-700',
          iconWrapClass: 'bg-white/10 text-yellow-400',
          subClass: 'text-zinc-400',
          tab: 'quotes',
        },
      ]
    : [
        {
          label: 'Create Job Card',
          sub: 'New car wash or detailing',
          icon: Wrench,
          cardClass: 'bg-yellow-400 text-zinc-950 hover:bg-yellow-300 border border-yellow-500',
          iconWrapClass: 'bg-zinc-950 text-yellow-400',
          subClass: 'text-zinc-800',
          tab: 'intake',
        },
        {
          label: 'Bay Board',
          sub: 'Move cars & Quality Check',
          icon: ClipboardList,
          cardClass: 'bg-zinc-950 text-white hover:bg-zinc-900 border border-zinc-800',
          iconWrapClass: 'bg-yellow-400 text-zinc-950',
          subClass: 'text-zinc-400',
          tab: 'kanban',
        },
        {
          label: 'Collect Payment',
          sub: 'Cash / UPI / Print Bill',
          icon: CreditCard,
          cardClass: 'bg-white text-zinc-950 hover:border-yellow-400 border-2 border-zinc-900',
          iconWrapClass: 'bg-zinc-950 text-yellow-400',
          subClass: 'text-zinc-600',
          tab: 'payments',
        },
        {
          label: 'Staff Checklist',
          sub: '1-page shop & SOP guide',
          icon: BookOpen,
          cardClass: 'bg-zinc-900 text-white hover:bg-zinc-800 border border-zinc-700',
          iconWrapClass: 'bg-white/10 text-yellow-400',
          subClass: 'text-zinc-400',
          tab: 'guide',
        },
      ]

  return (
    <div className="space-y-5 sm:space-y-6">
      {/* Studio Brand Hero Banner */}
      <div className="flex flex-col justify-between gap-3 rounded-2xl border border-zinc-800 bg-zinc-950 p-4 text-white shadow-sm sm:flex-row sm:items-center sm:p-5">
        <div className="flex items-center gap-3 sm:gap-4">
          <img
            src="/logo.png"
            alt="T&J AutoHub"
            className="h-12 w-12 shrink-0 rounded-full object-cover ring-2 ring-yellow-400 sm:h-14 sm:w-14"
          />
          <div>
            <p className="text-[10px] font-bold uppercase tracking-widest text-yellow-400 sm:text-xs">
              {isOwner ? 'Owner Command Center' : 'Workshop Floor Desk'}
            </p>
            <h2 className="text-base font-bold tracking-tight text-white sm:text-xl">
              T&amp;J AutoHub Control Desk
            </h2>
            <p className="text-[11px] text-zinc-400 sm:text-xs">
              {isOwner
                ? '5+1 loyalty, bay dispatch, payroll, stock & WhatsApp automation.'
                : 'Check in vehicles, update wash bays, and collect payments.'}
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => loadPulse(true)}
          className="inline-flex w-fit items-center gap-1.5 rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-1.5 text-xs font-semibold text-zinc-200 hover:border-yellow-400 hover:text-yellow-400 sm:px-3.5 sm:py-2"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
          Refresh
        </button>
      </div>

      {/* White + Logo-Themed Activity Calendar Bar */}
      <CalendarDateBar
        date={selectedDate}
        onDateChange={(d) => setSelectedDate(d || getTodayIso())}
        allowAll={false}
        subtitle="Viewing shop activity for selected date"
      />

      {/* 2x2 Quick Actions on mobile, 4-col on desktop */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4 lg:gap-4">
        {quickActions.map(
          ({ label, sub, icon: Icon, cardClass, iconWrapClass, subClass, tab }) => (
            <button
              key={label}
              type="button"
              onClick={() => onNavigate(tab)}
              className={`flex flex-col items-start justify-between rounded-2xl p-3.5 text-left shadow-sm transition sm:p-5 ${cardClass}`}
            >
              <div className={`rounded-xl p-2 sm:p-2.5 ${iconWrapClass}`}>
                <Icon className="h-5 w-5 sm:h-6 sm:w-6" />
              </div>
              <div className="mt-3 sm:mt-4">
                <p className="text-sm font-extrabold leading-tight sm:text-base">{label}</p>
                <p className={`mt-0.5 text-[11px] leading-snug sm:text-xs ${subClass}`}>{sub}</p>
              </div>
            </button>
          )
        )}
      </div>

      {/* Calendar Activity Breakdown for Selected Date */}
      <section className="space-y-2.5 sm:space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-zinc-600">
            <CalendarDays className="h-4 w-4 text-yellow-500" />
            Calendar Activity &bull; {formatDisplayDate(selectedDate)}
          </h3>
        </div>
        {loading && !pulse ? (
          <LoadingSpinner label="Loading shop status..." />
        ) : pulse ? (
          <>
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              <button
                type="button"
                onClick={() => onNavigate('kanban')}
                className="rounded-xl border border-zinc-200 bg-white p-3.5 text-left shadow-xs transition hover:border-yellow-400 sm:p-4"
              >
                <div className="flex items-center justify-between text-[11px] font-medium text-zinc-500 sm:text-xs">
                  <span>Check-Ins / Delivered</span>
                  <Car className="h-4 w-4 text-zinc-900" />
                </div>
                <p className="mt-1.5 text-xl font-extrabold text-zinc-950 sm:mt-2 sm:text-2xl">
                  {pulse.date_checkins ?? pulse.today_jobs} / {pulse.date_deliveries ?? 0}
                </p>
                <p className="mt-1 text-[11px] text-zinc-500 sm:text-xs">
                  {pulse.active_jobs} live in shop &bull; {pulse.in_progress_jobs} in bay
                </p>
              </button>

              {isOwner ? (
                <button
                  type="button"
                  onClick={() => onNavigate('payments')}
                  className="rounded-xl border border-zinc-200 bg-white p-3.5 text-left shadow-xs transition hover:border-yellow-400 sm:p-4"
                >
                  <div className="flex items-center justify-between text-[11px] font-medium text-zinc-500 sm:text-xs">
                    <span>Income / Expense</span>
                    <IndianRupee className="h-4 w-4 text-emerald-600" />
                  </div>
                  <p className="mt-1.5 text-lg font-extrabold text-zinc-950 sm:mt-2 sm:text-xl">
                    &#8377;{Number(pulse.date_income || 0).toLocaleString('en-IN')} /{' '}
                    <span className="text-rose-600">
                      &#8377;{Number(pulse.date_expense || 0).toLocaleString('en-IN')}
                    </span>
                  </p>
                  <p className="mt-1 text-[11px] text-zinc-500 sm:text-xs">
                    {pulse.pending_bills} unpaid bills overall
                  </p>
                </button>
              ) : (
                <button
                  type="button"
                  onClick={() => onNavigate('payments')}
                  className="rounded-xl border border-zinc-200 bg-white p-3.5 text-left shadow-xs transition hover:border-yellow-400 sm:p-4"
                >
                  <div className="flex items-center justify-between text-[11px] font-medium text-zinc-500 sm:text-xs">
                    <span>Pending Bills</span>
                    <Wallet className="h-4 w-4 text-yellow-600" />
                  </div>
                  <p className="mt-1.5 text-xl font-extrabold text-zinc-950 sm:mt-2 sm:text-2xl">
                    {pulse.pending_bills}
                  </p>
                  <p className="mt-1 text-[11px] text-zinc-500 sm:text-xs">
                    {pulse.delivered_jobs} delivered overall
                  </p>
                </button>
              )}

              <button
                type="button"
                onClick={() => onNavigate('inventory')}
                className="rounded-xl border border-zinc-200 bg-white p-3.5 text-left shadow-xs transition hover:border-yellow-400 sm:p-4"
              >
                <div className="flex items-center justify-between text-[11px] font-medium text-zinc-500 sm:text-xs">
                  <span>Stock Moves</span>
                  <Package className="h-4 w-4 text-yellow-600" />
                </div>
                <p className="mt-1.5 text-xl font-extrabold text-zinc-950 sm:mt-2 sm:text-2xl">
                  {pulse.date_stock_movements ?? 0}
                </p>
                <p className="mt-1 text-[11px] text-zinc-500 sm:text-xs">
                  {pulse.low_stock_items} low-stock alerts
                </p>
              </button>

              {isOwner ? (
                <button
                  type="button"
                  onClick={() => onNavigate('enquiries')}
                  className="rounded-xl border border-zinc-200 bg-white p-3.5 text-left shadow-xs transition hover:border-yellow-400 sm:p-4"
                >
                  <div className="flex items-center justify-between text-[11px] font-medium text-zinc-500 sm:text-xs">
                    <span>Leads &amp; Pickups</span>
                    <MessageSquare className="h-4 w-4 text-zinc-900" />
                  </div>
                  <p className="mt-1.5 text-xl font-extrabold text-zinc-950 sm:mt-2 sm:text-2xl">
                    {pulse.date_enquiries ?? 0} / {pulse.date_pickups ?? 0}
                  </p>
                  <p className="mt-1 text-[11px] text-zinc-500 sm:text-xs">
                    {pulse.open_enquiries} open leads &bull; {pulse.date_attendance_present ?? 0} staff present
                  </p>
                </button>
              ) : (
                <div className="rounded-xl border border-zinc-200 bg-white p-3.5 shadow-xs sm:p-4">
                  <div className="flex items-center justify-between text-[11px] font-medium text-zinc-500 sm:text-xs">
                    <span>Staff Present</span>
                    <UserCheck className="h-4 w-4 text-yellow-600" />
                  </div>
                  <p className="mt-1.5 text-xl font-extrabold text-zinc-950 sm:mt-2 sm:text-2xl">
                    {pulse.date_attendance_present ?? 0}
                  </p>
                  <p className="mt-1 text-[11px] text-zinc-500 sm:text-xs">
                    {pulse.total_vehicles} saved vehicles
                  </p>
                </div>
              )}
            </div>
          </>
        ) : null}
      </section>

      {/* Low-Stock Alert Banner */}
      {isOwner && pulse?.low_stock_items > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-rose-300 bg-rose-50 px-4 py-3 text-xs font-bold text-rose-900">
          <span className="flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 text-rose-600" />
            Low-Stock Alert: {pulse.low_stock_items} chemical or tool item(s) at or below reorder threshold.
          </span>
          <button
            type="button"
            onClick={() => onNavigate('inventory')}
            className="rounded-lg bg-rose-700 px-3 py-1 text-xs font-bold text-white"
          >
            Open Stock
          </button>
        </div>
      )}

      {/* Staff Guide Banner */}
      <div className="flex flex-col justify-between gap-3 rounded-xl border border-zinc-800 bg-zinc-950 p-4 text-white sm:flex-row sm:items-center">
        <div className="flex items-center gap-3">
          <div className="shrink-0 rounded-lg bg-yellow-400 p-2 text-zinc-950">
            <BookOpen className="h-5 w-5" />
          </div>
          <div>
            <p className="text-sm font-bold text-white">
              New Staff? Open the 1-Page Shop Checklist
            </p>
            <p className="text-xs text-zinc-400">
              Covers 5+1 loyalty rules, scratch walkaround, wash/detailing steps, and Quality Check.
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => onNavigate('guide')}
          className="w-full rounded-lg bg-yellow-400 px-4 py-2 text-center text-xs font-bold text-zinc-950 hover:bg-yellow-300 sm:w-auto"
        >
          Open Staff Guide
        </button>
      </div>
    </div>
  )
}
