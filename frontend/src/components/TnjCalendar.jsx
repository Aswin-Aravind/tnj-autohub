import { useEffect, useMemo, useRef, useState } from 'react'
import { Calendar, ChevronLeft, ChevronRight, Clock, X } from 'lucide-react'

const MONTH_NAMES = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
]
const SHORT_MONTHS = [
  'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
  'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec',
]
const WEEKDAYS = ['Su', 'Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa']

function pad2(n) {
  return String(n).padStart(2, '0')
}

export function getLocalIsoDate(d = new Date()) {
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`
}

export function getTodayIso() {
  return getLocalIsoDate(new Date())
}

export function getYesterdayIso() {
  const d = new Date()
  d.setDate(d.getDate() - 1)
  return getLocalIsoDate(d)
}

export function getCurrentMonthIso() {
  const d = new Date()
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}`
}

export function shiftIsoDate(iso, deltaDays) {
  const base = iso ? new Date(`${iso}T12:00:00`) : new Date()
  if (Number.isNaN(base.getTime())) return getTodayIso()
  base.setDate(base.getDate() + deltaDays)
  return getLocalIsoDate(base)
}

export function formatDisplayDate(iso) {
  if (!iso) return ''
  const [y, m, d] = iso.split('-').map(Number)
  if (!y || !m || !d) return iso
  const label = `${pad2(d)} ${SHORT_MONTHS[m - 1]} ${y}`
  const today = getTodayIso()
  const yesterday = getYesterdayIso()
  if (iso === today) return `${label} (Today)`
  if (iso === yesterday) return `${label} (Yesterday)`
  return label
}

export function formatDisplayMonth(ym) {
  if (!ym) return ''
  const [y, m] = ym.split('-').map(Number)
  if (!y || !m) return ym
  return `${MONTH_NAMES[m - 1]} ${y}`
}

export function TnjDatePicker({
  value = '',
  onChange,
  label,
  placeholder = 'Select date',
  clearable = false,
  className = '',
  compact = false,
}) {
  const [open, setOpen] = useState(false)
  const today = getTodayIso()
  const initialDate = value || today
  const [viewYear, setViewYear] = useState(() => Number(initialDate.slice(0, 4)) || new Date().getFullYear())
  const [viewMonth, setViewMonth] = useState(() => (Number(initialDate.slice(5, 7)) || 1) - 1)
  const containerRef = useRef(null)

  useEffect(() => {
    if (value && /^\d{4}-\d{2}-\d{2}$/.test(value)) {
      setViewYear(Number(value.slice(0, 4)))
      setViewMonth(Number(value.slice(5, 7)) - 1)
    }
  }, [value])

  useEffect(() => {
    if (!open) return
    const onDocClick = (e) => {
      if (containerRef.current && !containerRef.current.contains(e.target)) {
        setOpen(false)
      }
    }
    document.addEventListener('mousedown', onDocClick)
    return () => document.removeEventListener('mousedown', onDocClick)
  }, [open])

  const cells = useMemo(() => {
    const firstDay = new Date(viewYear, viewMonth, 1).getDay()
    const daysInMonth = new Date(viewYear, viewMonth + 1, 0).getDate()
    const list = []
    for (let i = 0; i < firstDay; i++) list.push(null)
    for (let day = 1; day <= daysInMonth; day++) {
      list.push(`${viewYear}-${pad2(viewMonth + 1)}-${pad2(day)}`)
    }
    return list
  }, [viewYear, viewMonth])

  const prevMonth = () => {
    if (viewMonth === 0) {
      setViewMonth(11)
      setViewYear((y) => y - 1)
    } else {
      setViewMonth((m) => m - 1)
    }
  }

  const nextMonth = () => {
    if (viewMonth === 11) {
      setViewMonth(0)
      setViewYear((y) => y + 1)
    } else {
      setViewMonth((m) => m + 1)
    }
  }

  const pickDate = (iso) => {
    onChange(iso)
    setOpen(false)
  }

  return (
    <div ref={containerRef} className={`relative ${className}`}>
      {label && (
        <label className="mb-1 block text-xs font-semibold text-zinc-700">{label}</label>
      )}
      <div
        className={`flex items-center justify-between gap-2 rounded-xl border bg-white text-zinc-950 shadow-2xs transition ${
          open
            ? 'border-yellow-400 ring-2 ring-yellow-400/30'
            : 'border-zinc-300 hover:border-zinc-950'
        } ${compact ? 'px-2.5 py-1.5 text-xs' : 'px-3 py-2 text-sm'}`}
      >
        <button
          type="button"
          onClick={() => setOpen((o) => !o)}
          className="flex min-w-0 flex-1 items-center gap-2 text-left"
        >
          <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-lg bg-yellow-400 text-zinc-950">
            <Calendar className="h-3.5 w-3.5" />
          </span>
          <span className={`truncate font-semibold ${value ? 'text-zinc-950' : 'text-zinc-400'}`}>
            {value ? formatDisplayDate(value) : placeholder}
          </span>
        </button>
        {clearable && value && (
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation()
              onChange('')
            }}
            title="Clear date"
            className="rounded-md p-1 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-900"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        )}
      </div>

      {open && (
        <>
          <div
            className="fixed inset-0 z-40 bg-zinc-950/40 sm:hidden"
            onClick={() => setOpen(false)}
          />
          <div className="fixed inset-x-4 top-1/2 z-50 -translate-y-1/2 rounded-2xl border-2 border-zinc-950 bg-white p-3.5 text-zinc-950 shadow-2xl sm:absolute sm:inset-auto sm:left-0 sm:top-full sm:mt-1.5 sm:w-72 sm:translate-y-0">
            {/* White + Black & Yellow Header */}
            <div className="mb-3 flex items-center justify-between rounded-xl bg-zinc-950 px-2.5 py-2 text-white">
              <button
                type="button"
                onClick={prevMonth}
                className="rounded-lg p-1 text-zinc-300 hover:bg-zinc-800 hover:text-yellow-400"
              >
                <ChevronLeft className="h-4 w-4" />
              </button>
              <span className="text-xs font-extrabold tracking-wide text-white">
                {MONTH_NAMES[viewMonth]} <span className="text-yellow-400">{viewYear}</span>
              </span>
              <button
                type="button"
                onClick={nextMonth}
                className="rounded-lg p-1 text-zinc-300 hover:bg-zinc-800 hover:text-yellow-400"
              >
                <ChevronRight className="h-4 w-4" />
              </button>
            </div>

            {/* Quick Jump Row */}
            <div className="mb-2.5 flex items-center gap-1.5">
              <button
                type="button"
                onClick={() => pickDate(getTodayIso())}
                className={`flex-1 rounded-lg py-1 text-[11px] font-bold transition ${
                  value === getTodayIso()
                    ? 'bg-yellow-400 text-zinc-950'
                    : 'border border-zinc-200 bg-zinc-50 text-zinc-800 hover:border-yellow-400'
                }`}
              >
                Today
              </button>
              <button
                type="button"
                onClick={() => pickDate(getYesterdayIso())}
                className={`flex-1 rounded-lg py-1 text-[11px] font-bold transition ${
                  value === getYesterdayIso()
                    ? 'bg-yellow-400 text-zinc-950'
                    : 'border border-zinc-200 bg-zinc-50 text-zinc-800 hover:border-yellow-400'
                }`}
              >
                Yesterday
              </button>
              {clearable && (
                <button
                  type="button"
                  onClick={() => pickDate('')}
                  className="rounded-lg border border-zinc-200 bg-white px-2.5 py-1 text-[11px] font-bold text-zinc-600 hover:bg-zinc-100"
                >
                  All
                </button>
              )}
            </div>

            {/* Weekdays */}
            <div className="mb-1 grid grid-cols-7 text-center text-[10px] font-extrabold uppercase text-zinc-400">
              {WEEKDAYS.map((w) => (
                <div key={w} className="py-1">
                  {w}
                </div>
              ))}
            </div>

            {/* Calendar Days on Pure White */}
            <div className="grid grid-cols-7 gap-1 bg-white">
              {cells.map((iso, idx) => {
                if (!iso) return <div key={`empty-${idx}`} />
                const dayNum = Number(iso.slice(8, 10))
                const isSelected = iso === value
                const isToday = iso === today
                return (
                  <button
                    key={iso}
                    type="button"
                    onClick={() => pickDate(iso)}
                    className={`flex h-8 w-full items-center justify-center rounded-lg text-xs font-bold transition ${
                      isSelected
                        ? 'bg-yellow-400 text-zinc-950 shadow-xs ring-2 ring-zinc-950/20'
                        : isToday
                          ? 'border-2 border-zinc-950 bg-white text-zinc-950 hover:bg-yellow-100'
                          : 'bg-white text-zinc-800 hover:bg-yellow-100 hover:text-zinc-950'
                    }`}
                  >
                    {dayNum}
                  </button>
                )
              })}
            </div>
          </div>
        </>
      )}
    </div>
  )
}

export function TnjMonthPicker({ value, onChange, label, className = '' }) {
  const [open, setOpen] = useState(false)
  const [viewYear, setViewYear] = useState(() => Number(value?.slice(0, 4)) || new Date().getFullYear())
  const containerRef = useRef(null)

  useEffect(() => {
    if (value && /^\d{4}-\d{2}$/.test(value)) {
      setViewYear(Number(value.slice(0, 4)))
    }
  }, [value])

  useEffect(() => {
    if (!open) return
    const onDocClick = (e) => {
      if (containerRef.current && !containerRef.current.contains(e.target)) setOpen(false)
    }
    document.addEventListener('mousedown', onDocClick)
    return () => document.removeEventListener('mousedown', onDocClick)
  }, [open])

  return (
    <div ref={containerRef} className={`relative ${className}`}>
      {label && (
        <label className="mb-1 block text-[11px] font-semibold text-zinc-600">{label}</label>
      )}
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className={`flex w-full items-center gap-2 rounded-xl border bg-white px-3 py-1.5 text-sm font-semibold text-zinc-950 transition ${
          open ? 'border-yellow-400 ring-2 ring-yellow-400/30' : 'border-zinc-300 hover:border-zinc-950'
        }`}
      >
        <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-lg bg-yellow-400 text-zinc-950">
          <Calendar className="h-3.5 w-3.5" />
        </span>
        <span>{formatDisplayMonth(value)}</span>
      </button>

      {open && (
        <div className="absolute left-0 top-full z-50 mt-1.5 w-64 rounded-2xl border-2 border-zinc-950 bg-white p-3 text-zinc-950 shadow-2xl">
          <div className="mb-3 flex items-center justify-between rounded-xl bg-zinc-950 px-2.5 py-2 text-white">
            <button
              type="button"
              onClick={() => setViewYear((y) => y - 1)}
              className="rounded-lg p-1 text-zinc-300 hover:bg-zinc-800 hover:text-yellow-400"
            >
              <ChevronLeft className="h-4 w-4" />
            </button>
            <span className="text-xs font-extrabold text-yellow-400">{viewYear}</span>
            <button
              type="button"
              onClick={() => setViewYear((y) => y + 1)}
              className="rounded-lg p-1 text-zinc-300 hover:bg-zinc-800 hover:text-yellow-400"
            >
              <ChevronRight className="h-4 w-4" />
            </button>
          </div>
          <div className="grid grid-cols-3 gap-1.5 bg-white">
            {SHORT_MONTHS.map((mName, idx) => {
              const ym = `${viewYear}-${pad2(idx + 1)}`
              const active = ym === value
              return (
                <button
                  key={ym}
                  type="button"
                  onClick={() => {
                    onChange(ym)
                    setOpen(false)
                  }}
                  className={`rounded-lg py-2 text-xs font-bold transition ${
                    active
                      ? 'bg-yellow-400 text-zinc-950 ring-2 ring-zinc-950/15'
                      : 'border border-zinc-200 bg-white text-zinc-800 hover:bg-yellow-100'
                  }`}
                >
                  {mName}
                </button>
              )
            })}
          </div>
        </div>
      )}
    </div>
  )
}

export function TnjDateTimePicker({ value, onChange, label, className = '' }) {
  const datePart = value ? value.slice(0, 10) : getTodayIso()
  const timePart = value && value.length >= 16 ? value.slice(11, 16) : '10:00'

  const updatePart = (nextDate, nextTime) => {
    onChange(`${nextDate}T${nextTime}`)
  }

  return (
    <div className={`space-y-1.5 ${className}`}>
      {label && <label className="block text-xs font-semibold text-zinc-700">{label}</label>}
      <div className="grid grid-cols-5 gap-2">
        <TnjDatePicker
          className="col-span-3"
          value={datePart}
          onChange={(d) => updatePart(d || getTodayIso(), timePart)}
        />
        <div className="col-span-2 flex items-center gap-1.5 rounded-xl border border-zinc-300 bg-white px-2.5 py-2 text-sm text-zinc-950 focus-within:border-yellow-400 focus-within:ring-2 focus-within:ring-yellow-400/30">
          <Clock className="h-3.5 w-3.5 shrink-0 text-yellow-500" />
          <input
            type="time"
            value={timePart}
            onChange={(e) => updatePart(datePart, e.target.value || '10:00')}
            className="w-full bg-white text-xs font-bold text-zinc-950 focus:outline-none"
          />
        </div>
      </div>
    </div>
  )
}

export function CalendarDateBar({
  date,
  onDateChange,
  allowAll = true,
  allLabel = 'All Dates',
  subtitle,
  rightSlot = null,
}) {
  const today = getTodayIso()
  const yesterday = getYesterdayIso()
  const isAll = !date

  return (
    <div className="flex flex-wrap items-center justify-between gap-2.5 rounded-2xl border border-zinc-200 bg-white px-3.5 py-2.5 shadow-xs">
      <div className="flex flex-wrap items-center gap-2">
        <div className="flex items-center gap-1">
          <button
            type="button"
            title="Previous Day"
            onClick={() => onDateChange(shiftIsoDate(date || today, -1))}
            className="rounded-lg border border-zinc-200 bg-white p-1.5 text-zinc-800 hover:border-zinc-950 hover:bg-yellow-50"
          >
            <ChevronLeft className="h-4 w-4" />
          </button>
          <TnjDatePicker
            compact
            clearable={allowAll}
            value={date}
            placeholder={allLabel}
            onChange={onDateChange}
            className="min-w-[185px]"
          />
          <button
            type="button"
            title="Next Day"
            onClick={() => onDateChange(shiftIsoDate(date || today, 1))}
            className="rounded-lg border border-zinc-200 bg-white p-1.5 text-zinc-800 hover:border-zinc-950 hover:bg-yellow-50"
          >
            <ChevronRight className="h-4 w-4" />
          </button>
        </div>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => onDateChange(today)}
            className={`rounded-full px-3 py-1 text-xs font-bold transition ${
              date === today
                ? 'bg-yellow-400 text-zinc-950 ring-1 ring-zinc-950/20'
                : 'border border-zinc-200 bg-zinc-50 text-zinc-700 hover:border-zinc-950'
            }`}
          >
            Today
          </button>
          <button
            type="button"
            onClick={() => onDateChange(yesterday)}
            className={`rounded-full px-3 py-1 text-xs font-bold transition ${
              date === yesterday
                ? 'bg-yellow-400 text-zinc-950 ring-1 ring-zinc-950/20'
                : 'border border-zinc-200 bg-zinc-50 text-zinc-700 hover:border-zinc-950'
            }`}
          >
            Yesterday
          </button>
          {allowAll && (
            <button
              type="button"
              onClick={() => onDateChange('')}
              className={`rounded-full px-3 py-1 text-xs font-bold transition ${
                isAll
                  ? 'bg-zinc-950 text-yellow-400'
                  : 'border border-zinc-200 bg-zinc-50 text-zinc-700 hover:border-zinc-950'
              }`}
            >
              {allLabel}
            </button>
          )}
        </div>
      </div>

      <div className="flex items-center gap-2">
        {subtitle && <span className="text-xs font-medium text-zinc-500">{subtitle}</span>}
        {rightSlot}
      </div>
    </div>
  )
}
