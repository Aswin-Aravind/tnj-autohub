import { useEffect, useState } from 'react'
import {
  ArrowRight,
  Award,
  Camera,
  CheckCircle2,
  CreditCard,
  RefreshCw,
  ShieldAlert,
} from 'lucide-react'
import apiClient from '../api/client'
import LoadingSpinner from './LoadingSpinner'

const STAGE_LABELS = {
  WASH_DECON: 'Wash & Iron Decon',
  CLAY_PREP: 'Clay Bar & Masking',
  PAINT_CORRECTION: 'Multi-Stage Polishing',
  COATING_APPLICATION: 'Ceramic / PPF Application',
  IR_CURING: 'IR Curing Booth',
  FINAL_QC: 'Final Quality Check',
}

const COLUMNS = [
  { id: 'CHECKED_IN', title: 'Checked In', next: 'IN_BAY', nextLabel: 'Start in Bay' },
  { id: 'IN_BAY', title: 'In Wash / Detail Bay', next: 'FINAL_QC', nextLabel: 'Send to QC' },
  { id: 'FINAL_QC', title: 'Final QC Gate', next: 'READY', nextLabel: 'Pass QC & Ready' },
  { id: 'READY', title: 'Ready for Pickup', next: 'DELIVERED', nextLabel: 'Mark Delivered' },
  { id: 'DELIVERED', title: 'Delivered', next: null, nextLabel: null },
]

export default function KanbanBoard({ refreshTrigger }) {
  const [jobs, setJobs] = useState([])
  const [employees, setEmployees] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [mobileStage, setMobileStage] = useState('ALL')

  // Modal state for QC Gate and Split-Tender Billing
  const [qcJob, setQcJob] = useState(null)
  const [qcInspectorId, setQcInspectorId] = useState('')

  const [payJob, setPayJob] = useState(null)
  const [cashPaid, setCashPaid] = useState('0')
  const [upiPaid, setUpiPaid] = useState('0')
  const [cardPaid, setCardPaid] = useState('0')
  const [extraDiscount, setExtraDiscount] = useState('0')

  const loadBoard = async () => {
    setLoading(true)
    setError(null)
    try {
      const [jobsRes, empRes] = await Promise.all([
        apiClient.get('/jobs/'),
        apiClient.get('/employees/'),
      ])
      setJobs(jobsRes.data?.results || jobsRes.data || [])
      setEmployees(empRes.data || [])
    } catch {
      setError('Could not load Job Cards. Make sure Django API is running on :8000.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadBoard()
  }, [refreshTrigger])

  const handleTransition = async (job, targetStatus, extraPayload = {}) => {
    setError(null)
    try {
      await apiClient.post(`/jobs/${job.id}/transition/`, {
        target_status: targetStatus,
        ...extraPayload,
      })
      await loadBoard()
    } catch (err) {
      const detail = err.response?.data?.detail
      setError(Array.isArray(detail) ? detail.join(', ') : detail || 'Transition failed.')
    }
  }

  const handleAdvanceDetailingStage = async (job, targetStage) => {
    setError(null)
    try {
      await apiClient.post(`/jobs/${job.id}/detailing-stage/`, {
        target_stage: targetStage,
      })
      await loadBoard()
    } catch (err) {
      const detail = err.response?.data?.detail
      setError(Array.isArray(detail) ? detail.join(', ') : detail || 'Stage move failed.')
    }
  }

  const openPaymentModal = (job) => {
    setPayJob(job)
    setCashPaid(String(job.cash_paid || '0'))
    setUpiPaid(String(job.balance_due || '0'))
    setCardPaid(String(job.card_paid || '0'))
    setExtraDiscount(String(job.extra_discount || '0'))
  }

  const submitPayment = async (e) => {
    e.preventDefault()
    if (!payJob) return
    try {
      await apiClient.post(`/jobs/${payJob.id}/settle-payment/`, {
        cash_paid: cashPaid || '0',
        upi_paid: upiPaid || '0',
        card_paid: cardPaid || '0',
        extra_discount: extraDiscount || '0',
      })
      setPayJob(null)
      await loadBoard()
    } catch (err) {
      const detail = err.response?.data?.detail
      setError(Array.isArray(detail) ? detail.join(', ') : detail || 'Payment settlement failed.')
    }
  }

  const handlePhotoUpload = async (job, file) => {
    if (!file) return
    const form = new FormData()
    form.append('image', file)
    form.append('panel_label', 'Intake Walkaround')
    try {
      await apiClient.post(`/jobs/${job.id}/photos/`, form, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
      await loadBoard()
    } catch {
      setError('Failed to upload intake photo.')
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-lg font-bold text-zinc-950">Live Bay Board</h2>
          <p className="text-xs text-zinc-500">
            Tracks wash &amp; detailing steps, Quality Check sign-off, and 5+1 billing.
          </p>
        </div>
        <button
          type="button"
          onClick={loadBoard}
          className="flex items-center gap-1.5 rounded-lg border border-zinc-300 bg-white px-3 py-1.5 text-xs font-semibold text-zinc-700 hover:bg-zinc-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
          Refresh Board
        </button>
      </div>

      {loading && jobs.length === 0 && (
        <LoadingSpinner label="Loading bay board..." />
      )}

      {error && (
        <div className="flex items-center gap-2 rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-sm text-rose-800">
          <ShieldAlert className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Mobile & Tablet Stage Filter Pills */}
      <div className="flex gap-1.5 overflow-x-auto pb-1 lg:hidden">
        <button
          type="button"
          onClick={() => setMobileStage('ALL')}
          className={`rounded-full px-3 py-1.5 text-xs font-bold whitespace-nowrap ${
            mobileStage === 'ALL'
              ? 'bg-zinc-950 text-yellow-400'
              : 'border border-zinc-300 bg-white text-zinc-700'
          }`}
        >
          All ({jobs.length})
        </button>
        {COLUMNS.map((col) => {
          const count = jobs.filter((j) => j.status === col.id).length
          return (
            <button
              key={col.id}
              type="button"
              onClick={() => setMobileStage(col.id)}
              className={`rounded-full px-3 py-1.5 text-xs font-bold whitespace-nowrap ${
                mobileStage === col.id
                  ? 'bg-zinc-950 text-yellow-400'
                  : 'border border-zinc-300 bg-white text-zinc-700'
              }`}
            >
              {col.title} ({count})
            </button>
          )
        })}
      </div>

      <div className="grid gap-4 lg:grid-cols-5">
        {COLUMNS.map((col) => {
          const colJobs = jobs.filter((j) => j.status === col.id)
          const hiddenOnMobile = mobileStage !== 'ALL' && mobileStage !== col.id
          return (
            <div
              key={col.id}
              className={`${
                hiddenOnMobile ? 'hidden lg:flex' : 'flex'
              } flex-col rounded-xl border border-zinc-200 bg-zinc-200/60 p-3`}
            >
              <div className="mb-3 flex items-center justify-between">
                <h3 className="text-xs font-bold uppercase tracking-wide text-slate-700">
                  {col.title}
                </h3>
                <span className="rounded-full bg-white px-2 py-0.5 text-xs font-bold text-slate-700 shadow-xs">
                  {colJobs.length}
                </span>
              </div>

              <div className="space-y-3">
                {colJobs.length === 0 ? (
                  <p className="py-6 text-center text-xs text-slate-400">No vehicles</p>
                ) : (
                  colJobs.map((job) => (
                    <div
                      key={job.id}
                      className="rounded-lg border border-slate-200 bg-white p-3 shadow-xs"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <p className="text-sm font-bold text-slate-900">
                            {job.vehicle_detail?.registration_number}
                          </p>
                          <p className="text-[11px] text-slate-500">
                            {job.job_number} &bull; {job.vehicle_detail?.owner_name}
                          </p>
                        </div>
                        <span
                          className={`rounded px-1.5 py-0.5 text-[10px] font-bold ${
                            job.payment_status === 'PAID'
                              ? 'bg-emerald-100 text-emerald-800'
                              : job.payment_status === 'PARTIAL'
                                ? 'bg-amber-100 text-amber-800'
                                : 'bg-slate-100 text-slate-700'
                          }`}
                        >
                          {job.payment_status}
                        </span>
                      </div>

                      <div className="mt-2 flex flex-wrap gap-1">
                        {job.line_items?.map((item) => (
                          <span
                            key={item.id}
                            className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] font-medium text-slate-700"
                          >
                            {item.service_name}
                          </span>
                        ))}
                      </div>

                      {job.is_free_loyalty_wash && (
                        <div className="mt-2 flex items-center gap-1 rounded bg-emerald-50 px-2 py-1 text-[11px] font-semibold text-emerald-800">
                          <Award className="h-3.5 w-3.5" /> 6th Wash FREE Applied
                        </div>
                      )}

                      <div className="mt-2 space-y-0.5 text-[11px] text-slate-600">
                        <p>
                          Bay: <span className="font-medium text-slate-800">{job.bay_name || 'Unassigned'}</span>
                        </p>
                        <p>
                          Total:{' '}
                          <span className="font-semibold text-slate-900">
                            &#8377;{Number(job.total_amount).toLocaleString('en-IN')}
                          </span>{' '}
                          {Number(job.balance_due) > 0 && (
                            <span className="text-rose-600">
                              (Due: &#8377;{Number(job.balance_due).toLocaleString('en-IN')})
                            </span>
                          )}
                        </p>
                      </div>

                      {/* Detailing Stage Stepper */}
                      {job.current_detailing_stage && (
                        <div className="mt-2 rounded border border-zinc-800 bg-zinc-950 p-2 text-white">
                          <p className="text-[10px] font-bold uppercase text-yellow-400">
                            Current Step:{' '}
                            {STAGE_LABELS[job.current_detailing_stage] ||
                              job.current_detailing_stage}
                          </p>
                          {job.next_detailing_stages?.length > 0 && (
                            <div className="mt-1 flex flex-wrap gap-1">
                              {job.next_detailing_stages.map((nxt) => (
                                <button
                                  key={nxt.code}
                                  type="button"
                                  onClick={() => handleAdvanceDetailingStage(job, nxt.code)}
                                  className="rounded bg-yellow-400 px-2 py-0.5 text-[10px] font-bold text-zinc-950 hover:bg-yellow-300"
                                >
                                  &rarr; {nxt.label}
                                </button>
                              ))}
                            </div>
                          )}
                        </div>
                      )}

                      {/* Warranties issued */}
                      {job.warranties?.length > 0 && (
                        <div className="mt-2 rounded bg-yellow-100 px-2 py-1 text-[10px] font-bold text-zinc-900">
                          Warranty: {job.warranties[0].certificate_code}
                        </div>
                      )}

                      <div className="mt-3 flex flex-wrap items-center gap-1.5 border-t border-slate-100 pt-2">
                        {col.next && (
                          <button
                            type="button"
                            onClick={() => {
                              if (col.id === 'FINAL_QC') {
                                setQcJob(job)
                                setQcInspectorId(
                                  String(job.qc_inspector || employees[0]?.id || '')
                                )
                              } else {
                                handleTransition(job, col.next)
                              }
                            }}
                            className="flex flex-1 items-center justify-center gap-1 rounded bg-zinc-950 px-2 py-1.5 text-[11px] font-bold text-yellow-400 hover:bg-zinc-800"
                          >
                            {col.nextLabel}
                            <ArrowRight className="h-3 w-3" />
                          </button>
                        )}

                        {job.payment_status !== 'PAID' && job.status !== 'CANCELLED' && (
                          <button
                            type="button"
                            onClick={() => openPaymentModal(job)}
                            className="flex items-center gap-1 rounded border border-zinc-900 bg-yellow-400 px-2 py-1.5 text-[11px] font-bold text-zinc-950 hover:bg-yellow-300"
                          >
                            <CreditCard className="h-3 w-3" /> Pay
                          </button>
                        )}

                        <label className="flex cursor-pointer items-center gap-1 rounded border border-slate-300 px-2 py-1.5 text-[11px] font-medium text-slate-600 hover:bg-slate-50">
                          <Camera className="h-3 w-3" />
                          <span>{job.photos?.length || 0}</span>
                          <input
                            type="file"
                            accept="image/*"
                            className="hidden"
                            onChange={(e) => handlePhotoUpload(job, e.target.files?.[0])}
                          />
                        </label>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>
          )
        })}
      </div>

      {/* QC Gate Modal */}
      {qcJob && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-zinc-950/70 p-4">
          <div className="max-h-[90vh] w-full max-w-md overflow-y-auto rounded-xl bg-white p-5 shadow-xl">
            <h3 className="flex items-center gap-2 text-base font-bold text-zinc-950">
              <CheckCircle2 className="h-5 w-5 text-yellow-500" />
              Final QC Gate Sign-Off
            </h3>
            <p className="mt-1 text-sm text-zinc-600">
              Confirm quality check for <strong>{qcJob.vehicle_detail?.registration_number}</strong>{' '}
              ({qcJob.job_number}) before notifying customer Ready for Pickup.
            </p>
            <div className="mt-4">
              <label className="mb-1 block text-xs font-medium text-zinc-600">
                Inspecting Supervisor
              </label>
              <select
                value={qcInspectorId}
                onChange={(e) => setQcInspectorId(e.target.value)}
                className="w-full rounded-lg border border-zinc-300 px-3 py-2 text-sm"
              >
                <option value="">Select Inspector</option>
                {employees.map((emp) => (
                  <option key={emp.id} value={emp.id}>
                    {emp.name} ({emp.role})
                  </option>
                ))}
              </select>
            </div>
            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setQcJob(null)}
                className="rounded-lg border border-zinc-300 px-4 py-2 text-sm font-medium text-zinc-700"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={async () => {
                  const target = qcJob
                  setQcJob(null)
                  await handleTransition(target, 'READY', {
                    qc_passed: true,
                    qc_inspector_id: qcInspectorId ? Number(qcInspectorId) : null,
                  })
                }}
                className="rounded-lg bg-yellow-400 px-4 py-2 text-sm font-bold text-zinc-950 hover:bg-yellow-300"
              >
                Approve QC &amp; Mark Ready
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Split-Tender Payment Modal */}
      {payJob && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-zinc-950/70 p-4">
          <form onSubmit={submitPayment} className="max-h-[90vh] w-full max-w-md overflow-y-auto rounded-xl bg-white p-5 shadow-xl">
            <h3 className="text-base font-bold text-zinc-950">
              Settle Split-Tender Payment
            </h3>
            <p className="mt-1 text-xs text-zinc-500">
              {payJob.job_number} &bull; {payJob.vehicle_detail?.registration_number} &bull; Balance Due:{' '}
              <strong>&#8377;{Number(payJob.balance_due).toLocaleString('en-IN')}</strong>
            </p>
            <div className="mt-4 grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-zinc-600">Cash (&#8377;)</label>
                <input
                  type="number"
                  step="0.01"
                  value={cashPaid}
                  onChange={(e) => setCashPaid(e.target.value)}
                  className="w-full rounded-lg border border-zinc-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-zinc-600">UPI / GPay (&#8377;)</label>
                <input
                  type="number"
                  step="0.01"
                  value={upiPaid}
                  onChange={(e) => setUpiPaid(e.target.value)}
                  className="w-full rounded-lg border border-zinc-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-zinc-600">Card (&#8377;)</label>
                <input
                  type="number"
                  step="0.01"
                  value={cardPaid}
                  onChange={(e) => setCardPaid(e.target.value)}
                  className="w-full rounded-lg border border-zinc-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-zinc-600">Extra Discount (&#8377;)</label>
                <input
                  type="number"
                  step="0.01"
                  value={extraDiscount}
                  onChange={(e) => setExtraDiscount(e.target.value)}
                  className="w-full rounded-lg border border-zinc-300 px-3 py-2 text-sm"
                />
              </div>
            </div>
            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setPayJob(null)}
                className="rounded-lg border border-zinc-300 px-4 py-2 text-sm font-medium text-zinc-700"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="rounded-lg bg-yellow-400 px-4 py-2 text-sm font-bold text-zinc-950 hover:bg-yellow-300"
              >
                Confirm Payment &amp; Stamp
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  )
}

