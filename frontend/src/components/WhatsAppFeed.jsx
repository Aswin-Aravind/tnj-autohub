import { useEffect, useState } from 'react'
import {
  Ban,
  Megaphone,
  MessageSquare,
  Play,
  RefreshCw,
  Send,
  Users,
} from 'lucide-react'
import apiClient from '../api/client'
import { cachedGet, getCachedSnapshot, invalidateCache } from '../api/cache'
import LoadingSpinner from './LoadingSpinner'

const AUDIENCES = [
  { value: 'ALL', label: 'All Active Customers' },
  { value: 'LOYALTY_4_PLUS', label: 'Vehicles at 4+ Stamps (Almost Free!)' },
  { value: 'CHURN_30_DAYS', label: 'Inactive 30+ Days (Win-Back)' },
  { value: 'DETAILING_CLIENTS', label: 'Prior Ceramic / PPF Clients' },
]

export default function WhatsAppFeed() {
  const [logs, setLogs] = useState(() => {
    const s = getCachedSnapshot('/whatsapp-logs/')
    return s?.results || s || []
  })
  const [campaigns, setCampaigns] = useState(() => {
    const s = getCachedSnapshot('/campaigns/')
    return s?.results || s || []
  })
  const [loading, setLoading] = useState(() => !getCachedSnapshot('/whatsapp-logs/'))

  // Broadcast builder
  const [title, setTitle] = useState('')
  const [audience, setAudience] = useState('ALL')
  const [messageText, setMessageText] = useState(
    'Hi {owner_name}, special offer for {plate} at T&J AutoHub, Ayamkudy! Reply STOP to opt out.'
  )
  const [preview, setPreview] = useState(null)

  // Opt-out tester
  const [optPhone, setOptPhone] = useState('')
  const [optKeyword, setOptKeyword] = useState('STOP')
  const [feedback, setFeedback] = useState(null)

  const loadAll = async (force = false) => {
    if (!getCachedSnapshot('/whatsapp-logs/') && logs.length === 0) setLoading(true)
    try {
      const [logData, campData] = await Promise.all([
        cachedGet('/whatsapp-logs/', { ttlMs: 15000, force, onUpdate: (d) => setLogs(d?.results || d || []) }),
        cachedGet('/campaigns/', { ttlMs: 15000, force, onUpdate: (d) => setCampaigns(d?.results || d || []) }),
      ])
      setLogs(logData?.results || logData || [])
      setCampaigns(campData?.results || campData || [])
    } catch {
      if (logs.length === 0) setLogs([])
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadAll(false)
  }, [])

  useEffect(() => {
    apiClient
      .get(`/campaigns/preview-audience/?audience=${audience}`)
      .then((res) => setPreview(res.data))
      .catch(() => setPreview(null))
  }, [audience])

  const handleLaunchCampaign = async (e) => {
    e.preventDefault()
    if (!title.trim() || !messageText.trim()) return
    setFeedback(null)
    try {
      const created = await apiClient.post('/campaigns/', {
        title: title.trim(),
        message_text: messageText.trim(),
        target_audience: audience,
      })
      const dispatched = await apiClient.post(`/campaigns/${created.data.id}/dispatch/`)
      setTitle('')
      setFeedback({
        type: 'success',
        text: `Campaign "${dispatched.data.title}" dispatched: ${dispatched.data.sent_count} sent, ${dispatched.data.skipped_opt_out_count} opted-out skipped, ${dispatched.data.queued_count} queued.`,
      })
      invalidateCache(['/whatsapp-logs/', '/campaigns/'])
      await loadAll(true)
    } catch {
      setFeedback({ type: 'error', text: 'Failed to launch offer campaign.' })
    }
  }

  const handleProcessQueued = async (campId) => {
    await apiClient.post(`/campaigns/${campId}/process-queued/`)
    invalidateCache(['/whatsapp-logs/', '/campaigns/'])
    await loadAll(true)
  }

  const handleOptOut = async (e) => {
    e.preventDefault()
    if (!optPhone.trim()) return
    const res = await apiClient.post('/whatsapp/opt-out/', {
      whatsapp_number: optPhone.trim(),
      keyword: optKeyword,
    })
    setFeedback({
      type: 'success',
      text: `${res.data.whatsapp_number} marked ${
        res.data.opted_out ? 'OPTED OUT (STOP)' : 'OPTED IN (START)'
      } (${res.data.vehicles_updated} vehicle(s) updated).`,
    })
    const prev = await apiClient.get(`/campaigns/preview-audience/?audience=${audience}`)
    setPreview(prev.data)
    setOptPhone('')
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

      {/* Bulk Offer Broadcast Studio */}
      <div className="grid gap-6 lg:grid-cols-3">
        <form
          onSubmit={handleLaunchCampaign}
          className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-2"
        >
          <div className="flex items-center justify-between">
            <h2 className="flex items-center gap-2 text-lg font-bold text-zinc-950">
              <Megaphone className="h-5 w-5 text-yellow-500" />
              WhatsApp Bulk Offer Broadcast Queue
            </h2>
            <span className="rounded-full bg-zinc-950 px-2.5 py-0.5 text-xs font-semibold text-yellow-400">
              Smart Paced Delivery
            </span>
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">
                Offer Campaign Title
              </label>
              <input
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g. Monsoon Underbody 20% Off"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">
                Target Customer Segment
              </label>
              <select
                value={audience}
                onChange={(e) => setAudience(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              >
                {AUDIENCES.map((a) => (
                  <option key={a.value} value={a.value}>
                    {a.label}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-slate-600">
              Template Text (supports {'{owner_name}'} and {'{plate}'})
            </label>
            <textarea
              rows={3}
              value={messageText}
              onChange={(e) => setMessageText(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>

          {preview && (
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-zinc-800 bg-zinc-950 px-4 py-2.5 text-xs text-white">
              <span className="flex items-center gap-1.5 font-medium">
                <Users className="h-4 w-4 text-yellow-400" />
                Matched: <strong>{preview.total_matched}</strong> &bull; Eligible:{' '}
                <strong>{preview.eligible_recipients}</strong> &bull; Excluded (Opt-out):{' '}
                <strong>{preview.opted_out_excluded}</strong>
              </span>
              <span className="text-yellow-400">
                Est. Meta Cost: <strong>&#8377;{preview.estimated_cost_inr}</strong>
              </span>
            </div>
          )}

          <button
            type="submit"
            className="inline-flex items-center gap-2 rounded-lg bg-yellow-400 px-4 py-2 text-sm font-bold text-zinc-950 hover:bg-yellow-300"
          >
            <Send className="h-4 w-4" />
            Launch Paced Broadcast
          </button>
        </form>

        {/* Opt-Out Compliance + Recent Campaigns */}
        <div className="space-y-4">
          <form
            onSubmit={handleOptOut}
            className="space-y-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm"
          >
            <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
              <Ban className="h-4 w-4 text-rose-600" />
              Customer Opt-Out (STOP / START)
            </h3>
            <input
              type="text"
              placeholder="WhatsApp number (e.g. 9895003344)"
              value={optPhone}
              onChange={(e) => setOptPhone(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <select
              value={optKeyword}
              onChange={(e) => setOptKeyword(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            >
              <option value="STOP">STOP (Unsubscribe)</option>
              <option value="START">START (Re-subscribe)</option>
            </select>
            <button
              type="submit"
              className="w-full rounded-lg bg-slate-900 py-2 text-xs font-semibold text-white hover:bg-slate-800"
            >
              Apply Preference
            </button>
          </form>

          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <h3 className="mb-2 text-xs font-bold uppercase tracking-wide text-slate-500">
              Recent Offer Campaigns
            </h3>
            <div className="space-y-2 text-xs">
              {campaigns.length === 0 ? (
                <p className="text-slate-400">No offer campaigns launched yet.</p>
              ) : (
                campaigns.slice(0, 5).map((c) => (
                  <div key={c.id} className="rounded-lg border border-slate-100 bg-slate-50 p-2.5">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-slate-900">{c.title}</span>
                      <span className="rounded bg-blue-100 px-1.5 py-0.5 text-[10px] font-bold text-blue-800">
                        {c.status}
                      </span>
                    </div>
                    <p className="mt-1 text-slate-600">
                      Sent: {c.sent_count}/{c.total_recipients} &bull; Skipped:{' '}
                      {c.skipped_opt_out_count} &bull; Queued: {c.queued_count}
                    </p>
                    {c.queued_count > 0 && (
                      <button
                        type="button"
                        onClick={() => handleProcessQueued(c.id)}
                        className="mt-1.5 inline-flex items-center gap-1 rounded bg-emerald-600 px-2 py-1 text-[10px] font-semibold text-white"
                      >
                        <Play className="h-3 w-3" /> Process Queued
                      </button>
                    )}
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      </div>

      {/* Automated Outbox Feed */}
      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="flex items-center gap-2 text-base font-semibold text-slate-900">
              <MessageSquare className="h-5 w-5 text-emerald-600" />
              WhatsApp Outbox Audit Log (Simulated Mode)
            </h3>
            <p className="text-xs text-slate-500">
              Invoices, 5+1 stamp passes, Ready alerts, monthly payslips, and offer blasts.
            </p>
          </div>
          <button
            type="button"
            onClick={loadAll}
            className="flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            Refresh
          </button>
        </div>

        <div className="divide-y divide-slate-200 rounded-xl border border-slate-200 bg-white shadow-xs">
          {loading && logs.length === 0 ? (
            <LoadingSpinner label="Loading WhatsApp messages..." />
          ) : logs.length === 0 ? (
            <p className="p-6 text-center text-sm text-slate-500">
              No WhatsApp messages logged yet.
            </p>
          ) : (
            logs.map((log) => (
              <div key={log.id} className="p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="rounded bg-blue-100 px-2 py-0.5 text-xs font-bold text-blue-800">
                      {log.message_type}
                    </span>
                    <span className="text-sm font-semibold text-slate-900">
                      {log.recipient_name || 'Recipient'} ({log.recipient_phone})
                    </span>
                  </div>
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                      log.status === 'SKIPPED_OPT_OUT'
                        ? 'bg-rose-100 text-rose-800'
                        : log.status === 'QUEUED'
                          ? 'bg-amber-100 text-amber-800'
                          : 'bg-emerald-100 text-emerald-800'
                    }`}
                  >
                    {log.status}
                  </span>
                </div>
                <p className="mt-2 rounded-lg bg-slate-50 p-3 text-sm text-slate-700">
                  {log.payload_text}
                </p>
              </div>
            ))
          )}
        </div>
      </section>
    </div>
  )
}
