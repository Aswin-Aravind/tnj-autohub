import { useEffect, useState } from 'react'
import { ArrowRight, MessageSquarePlus } from 'lucide-react'
import apiClient from '../api/client'
import { cachedGet, getCachedSnapshot, invalidateCache } from '../api/cache'
import { CalendarDateBar, TnjDatePicker } from './TnjCalendar'
import LoadingSpinner from './LoadingSpinner'

const STATUS_FILTERS = ['ALL', 'NEW', 'CONTACTED', 'CONVERTED', 'LOST']

export default function EnquiriesPanel({ onConvertLead }) {
  const [enquiries, setEnquiries] = useState([])
  const [filter, setFilter] = useState('ALL')
  const [dateFilter, setDateFilter] = useState('')
  const [loading, setLoading] = useState(true)

  const [customerName, setCustomerName] = useState('')
  const [phone, setPhone] = useState('')
  const [plate, setPlate] = useState('')
  const [service, setService] = useState('Body Coating (Ceramic)')
  const [followUp, setFollowUp] = useState('')
  const [notes, setNotes] = useState('')
  const [feedback, setFeedback] = useState(null)

  const loadEnquiries = async (force = false) => {
    const p = new URLSearchParams()
    if (filter !== 'ALL') p.set('status', filter)
    if (dateFilter) p.set('date', dateFilter)
    const qs = p.toString() ? `?${p.toString()}` : ''
    const url = `/enquiries/${qs}`
    const snap = getCachedSnapshot(url)
    if (!snap && enquiries.length === 0) setLoading(true)
    try {
      const data = await cachedGet(url, {
        ttlMs: 15000,
        force,
        onUpdate: (d) => setEnquiries(d?.results || d || []),
      })
      setEnquiries(data?.results || data || [])
    } catch {
      if (!snap) setFeedback({ type: 'error', text: 'Could not load enquiries.' })
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadEnquiries(false)
  }, [filter, dateFilter])

  const handleCreate = async (e) => {
    e.preventDefault()
    if (!customerName.trim() || !phone.trim() || !service.trim()) return
    const res = await apiClient.post('/enquiries/', {
      customer_name: customerName.trim(),
      phone: phone.trim(),
      vehicle_plate: plate.trim().toUpperCase(),
      interested_service: service.trim(),
      follow_up_date: followUp || null,
      notes: notes.trim(),
    })
    setCustomerName('')
    setPhone('')
    setPlate('')
    setNotes('')
    setFeedback({ type: 'success', text: 'Lead saved for follow-up.' })
    setEnquiries((prev) => [res.data, ...prev])
    invalidateCache(['/enquiries/', '/dashboard/home/'])
  }

  const updateStatus = async (id, nextStatus) => {
    setEnquiries((prev) => prev.map((e) => (e.id === id ? { ...e, status: nextStatus } : e)))
    await apiClient.patch(`/enquiries/${id}/`, { status: nextStatus })
    invalidateCache(['/enquiries/', '/dashboard/home/'])
  }

  return (
    <div className="grid gap-6 lg:grid-cols-3">
      <form
        onSubmit={handleCreate}
        className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
      >
        <h2 className="flex items-center gap-2 text-base font-bold text-zinc-950">
          <MessageSquarePlus className="h-5 w-5 text-yellow-500" />
          New Customer Enquiry
        </h2>
        {feedback && (
          <p className="rounded bg-emerald-50 px-3 py-2 text-xs font-medium text-emerald-800">
            {feedback.text}
          </p>
        )}
        <input
          type="text"
          placeholder="Customer Name *"
          value={customerName}
          onChange={(e) => setCustomerName(e.target.value)}
          className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
        />
        <input
          type="text"
          placeholder="Phone / WhatsApp *"
          value={phone}
          onChange={(e) => setPhone(e.target.value)}
          className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
        />
        <input
          type="text"
          placeholder="Vehicle Number (optional)"
          value={plate}
          onChange={(e) => setPlate(e.target.value.toUpperCase())}
          className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm uppercase"
        />
        <input
          type="text"
          placeholder="Interested Service *"
          value={service}
          onChange={(e) => setService(e.target.value)}
          className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
        />
        <TnjDatePicker
          label="Follow-Up Date"
          clearable
          placeholder="Select follow-up date"
          value={followUp}
          onChange={setFollowUp}
        />
        <textarea
          rows={2}
          placeholder="Notes..."
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
          className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
        />
        <button
          type="submit"
          className="w-full rounded-lg bg-yellow-400 py-2 text-sm font-bold text-zinc-950 hover:bg-yellow-300"
        >
          Save Lead
        </button>
      </form>

      <div className="space-y-4 lg:col-span-2">
        <CalendarDateBar
          date={dateFilter}
          onDateChange={setDateFilter}
          allowAll
          allLabel="All Leads"
          subtitle={dateFilter ? `Leads created or due on ${dateFilter}` : 'All customer leads'}
        />
        <div className="flex flex-wrap gap-2">
          {STATUS_FILTERS.map((st) => (
            <button
              key={st}
              type="button"
              onClick={() => setFilter(st)}
              className={`rounded-full px-3.5 py-1 text-xs font-bold ${
                filter === st
                  ? 'bg-zinc-950 text-yellow-400'
                  : 'border border-zinc-300 bg-white text-zinc-700'
              }`}
            >
              {st}
            </button>
          ))}
        </div>

        <div className="space-y-3">
          {loading ? (
            <LoadingSpinner label="Loading enquiries..." />
          ) : enquiries.length === 0 ? (
            <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-400">
              No enquiries in this stage.
            </div>
          ) : (
            enquiries.map((lead) => (
              <div
                key={lead.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-xs"
              >
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-bold text-slate-900">
                      {lead.customer_name}
                    </span>
                    <span className="rounded bg-amber-100 px-2 py-0.5 text-[10px] font-bold text-amber-800">
                      {lead.status}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-slate-600">
                    {lead.phone} {lead.vehicle_plate ? `• ${lead.vehicle_plate}` : ''} &bull;{' '}
                    <strong>{lead.interested_service}</strong>
                  </p>
                  {lead.notes && <p className="mt-1 text-xs text-slate-500">{lead.notes}</p>}
                </div>

                <div className="flex flex-wrap items-center gap-1.5">
                  {lead.status === 'NEW' && (
                    <button
                      type="button"
                      onClick={() => updateStatus(lead.id, 'CONTACTED')}
                      className="rounded-lg border border-slate-300 px-2.5 py-1 text-xs font-semibold text-slate-700"
                    >
                      Mark Contacted
                    </button>
                  )}
                  {lead.status !== 'CONVERTED' && (
                    <>
                      <button
                        type="button"
                        onClick={async () => {
                          await updateStatus(lead.id, 'CONVERTED')
                          if (onConvertLead) onConvertLead(lead)
                        }}
                        className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-2.5 py-1 text-xs font-semibold text-white"
                      >
                        Check In <ArrowRight className="h-3 w-3" />
                      </button>
                      <button
                        type="button"
                        onClick={() => updateStatus(lead.id, 'LOST')}
                        className="rounded-lg border border-rose-200 px-2 py-1 text-xs text-rose-700"
                      >
                        Lost
                      </button>
                    </>
                  )}
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  )
}

