import { useEffect, useState } from 'react'
import {
  Archive,
  ArrowRight,
  Award,
  Camera,
  CheckCircle2,
  CreditCard,
  History,
  Plus,
  RefreshCw,
  ShieldAlert,
  Trash2,
  X,
  ZoomIn,
} from 'lucide-react'
import apiClient from '../api/client'
import { cachedGet, getCachedSnapshot, invalidateCache } from '../api/cache'
import { compressImageFile } from '../utils/imageCompress'
import { CalendarDateBar } from './TnjCalendar'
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

export default function KanbanBoard({ refreshTrigger, isOwner = false }) {
  const [dateFilter, setDateFilter] = useState('')
  const jobsUrl = dateFilter ? `/jobs/?date=${dateFilter}` : '/jobs/'
  const [jobs, setJobs] = useState(() => {
    const snap = getCachedSnapshot(jobsUrl)
    return snap?.results || snap || []
  })
  const [employees, setEmployees] = useState(() => getCachedSnapshot('/employees/') || [])
  const [loading, setLoading] = useState(() => !getCachedSnapshot(jobsUrl))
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

  // Before & After Photos Modal
  const [photoJobId, setPhotoJobId] = useState(null)
  const [photoLabel, setPhotoLabel] = useState('Full Walkaround')
  const [photoNote, setPhotoNote] = useState('')
  const [uploadingStage, setUploadingStage] = useState(null)
  const [photoFeedback, setPhotoFeedback] = useState(null)
  const [previewPhoto, setPreviewPhoto] = useState(null)
  const [activityJobId, setActivityJobId] = useState(null)

  const photoJob = jobs.find((j) => j.id === photoJobId) || null
  const activityJob = jobs.find((j) => j.id === activityJobId) || null

  const loadBoard = async (force = false) => {
    const cachedJobs = getCachedSnapshot(jobsUrl)
    if (!cachedJobs) setLoading(true)
    setError(null)
    try {
      const [jobsData, empData] = await Promise.all([
        cachedGet(jobsUrl, {
          ttlMs: 12000,
          force,
          onUpdate: (fresh) => setJobs(fresh?.results || fresh || []),
        }),
        cachedGet('/employees/', {
          ttlMs: 120000,
          onUpdate: (fresh) => setEmployees(fresh || []),
        }),
      ])
      setJobs(jobsData?.results || jobsData || [])
      setEmployees(empData || [])
    } catch {
      if (!cachedJobs) {
        setError('Could not load Job Cards. Check your connection and retry.')
      }
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadBoard(refreshTrigger > 0)
  }, [refreshTrigger, dateFilter])

  const patchJobInState = (updatedJob) => {
    if (!updatedJob?.id) return
    setJobs((prev) => prev.map((j) => (j.id === updatedJob.id ? updatedJob : j)))
    invalidateCache(['/jobs/', '/dashboard/home/', '/cashbook/'])
  }

  const handleTransition = async (job, targetStatus, extraPayload = {}) => {
    setError(null)
    try {
      const res = await apiClient.post(`/jobs/${job.id}/transition/`, {
        target_status: targetStatus,
        ...extraPayload,
      })
      patchJobInState(res.data)
    } catch (err) {
      const detail = err.response?.data?.detail
      setError(Array.isArray(detail) ? detail.join(', ') : detail || 'Transition failed.')
    }
  }

  const handleAdvanceDetailingStage = async (job, targetStage) => {
    setError(null)
    try {
      const res = await apiClient.post(`/jobs/${job.id}/detailing-stage/`, {
        target_stage: targetStage,
      })
      patchJobInState(res.data)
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
      const res = await apiClient.post(`/jobs/${payJob.id}/settle-payment/`, {
        cash_paid: cashPaid || '0',
        upi_paid: upiPaid || '0',
        card_paid: cardPaid || '0',
        extra_discount: extraDiscount || '0',
      })
      setPayJob(null)
      patchJobInState(res.data)
    } catch (err) {
      const detail = err.response?.data?.detail
      setError(Array.isArray(detail) ? detail.join(', ') : detail || 'Payment settlement failed.')
    }
  }

  const getPhotoSrc = (rawUrl) => {
    if (!rawUrl) return ''
    if (rawUrl.startsWith('http://') || rawUrl.startsWith('https://')) return rawUrl
    return rawUrl.startsWith('/') ? rawUrl : `/${rawUrl}`
  }

  const handlePhotoUpload = async (job, fileList, stage = 'BEFORE') => {
    const files = Array.from(fileList || [])
    if (!job || files.length === 0) return
    setUploadingStage(stage)
    setPhotoFeedback(null)

    const uploadedPhotos = []
    let failed = 0
    await Promise.all(
      files.map(async (file) => {
        try {
          const compressed = await compressImageFile(file)
          const form = new FormData()
          form.append('image', compressed)
          form.append('photo_stage', stage)
          form.append('panel_label', photoLabel || 'Full Walkaround')
          if (photoNote.trim()) form.append('notes', photoNote.trim())
          const res = await apiClient.post(`/jobs/${job.id}/photos/`, form, {
            headers: { 'Content-Type': 'multipart/form-data' },
          })
          if (res.data) uploadedPhotos.push(res.data)
        } catch {
          failed += 1
        }
      })
    )

    if (uploadedPhotos.length > 0) {
      setJobs((prev) =>
        prev.map((j) =>
          j.id === job.id ? { ...j, photos: [...(j.photos || []), ...uploadedPhotos] } : j
        )
      )
      invalidateCache(['/jobs/'])
      setPhotoNote('')
      setPhotoFeedback({
        type: failed > 0 ? 'error' : 'success',
        text:
          failed > 0
            ? `Uploaded ${uploadedPhotos.length} photo(s), ${failed} failed.`
            : `Uploaded ${uploadedPhotos.length} ${stage === 'AFTER' ? 'After' : 'Before'} photo(s).`,
      })
    } else if (failed > 0) {
      setPhotoFeedback({ type: 'error', text: 'Photo upload failed. Please try again.' })
    }
    setUploadingStage(null)
  }

  const handleDeletePhoto = async (job, photoId) => {
    if (!window.confirm('Remove this photo from view? (Super Admins can retrieve soft-deleted photos.)')) return
    setPhotoFeedback(null)
    const prevPhotos = job.photos || []
    // Optimistic instant removal
    setJobs((prev) =>
      prev.map((j) =>
        j.id === job.id ? { ...j, photos: (j.photos || []).filter((p) => p.id !== photoId) } : j
      )
    )
    if (previewPhoto?.id === photoId) setPreviewPhoto(null)

    try {
      await apiClient.delete(`/jobs/${job.id}/photos/${photoId}/`)
      invalidateCache(['/jobs/'])
    } catch {
      // Rollback on failure
      setJobs((prev) =>
        prev.map((j) => (j.id === job.id ? { ...j, photos: prevPhotos } : j))
      )
      setPhotoFeedback({ type: 'error', text: 'Failed to remove photo.' })
    }
  }

  const handleSoftDeleteJob = async (job) => {
    if (!window.confirm(`Archive Job Card ${job.job_number}? (Only Super Admins can restore soft-deleted bills.)`)) return
    setError(null)
    const prevJobs = jobs
    setJobs((prev) => prev.filter((j) => j.id !== job.id))
    try {
      await apiClient.delete(`/jobs/${job.id}/`)
      invalidateCache(['/jobs/', '/dashboard/home/'])
    } catch {
      setJobs(prevJobs)
      setError('Could not archive job card.')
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
          onClick={() => loadBoard(true)}
          className="flex items-center gap-1.5 rounded-lg border border-zinc-300 bg-white px-3 py-1.5 text-xs font-semibold text-zinc-700 hover:bg-zinc-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
          Refresh Board
        </button>
      </div>

      <CalendarDateBar
        date={dateFilter}
        onDateChange={setDateFilter}
        allowAll
        allLabel="All Live Jobs"
        subtitle={
          dateFilter
            ? `Showing Check-Ins & Deliveries for ${dateFilter}`
            : 'Showing all shop jobs'
        }
      />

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
                          <p className="text-[10px] text-zinc-400">
                            In: {new Date(job.checked_in_at).toLocaleDateString('en-IN')}
                            {job.delivered_at
                              ? ` • Delivered: ${new Date(job.delivered_at).toLocaleDateString('en-IN')}`
                              : ''}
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

                        <button
                          type="button"
                          onClick={() => {
                            setPhotoJobId(job.id)
                            setPhotoFeedback(null)
                            setPreviewPhoto(null)
                          }}
                          title="View & upload Before / After photos"
                          className={`flex items-center gap-1 rounded border px-2 py-1.5 text-[11px] font-semibold transition ${
                            (job.photos?.length || 0) > 0
                              ? 'border-zinc-900 bg-zinc-100 text-zinc-900 hover:bg-yellow-100'
                              : 'border-slate-300 text-slate-600 hover:bg-slate-50'
                          }`}
                        >
                          <Camera className="h-3 w-3" />
                          <span>{job.photos?.length || 0}</span>
                        </button>

                        <button
                          type="button"
                          onClick={() => setActivityJobId(job.id)}
                          title="View Job Card Activity Timeline"
                          className="flex items-center gap-1 rounded border border-slate-300 px-2 py-1.5 text-[11px] font-medium text-slate-600 hover:bg-slate-50"
                        >
                          <History className="h-3 w-3" />
                        </button>

                        {isOwner && (
                          <button
                            type="button"
                            onClick={() => handleSoftDeleteJob(job)}
                            title="Archive / Soft-Delete Job Card"
                            className="flex items-center rounded border border-slate-300 px-1.5 py-1.5 text-slate-400 hover:border-rose-300 hover:text-rose-600"
                          >
                            <Archive className="h-3 w-3" />
                          </button>
                        )}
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

      {/* Before & After Photos Modal */}
      {photoJob && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-zinc-950/75 p-3 sm:p-4">
          <div className="flex max-h-[92vh] w-full max-w-3xl flex-col overflow-hidden rounded-2xl bg-white shadow-2xl">
            <div className="flex items-center justify-between border-b border-zinc-200 bg-zinc-950 px-5 py-3.5 text-white">
              <div>
                <h3 className="flex items-center gap-2 text-base font-bold">
                  <Camera className="h-4 w-4 text-yellow-400" />
                  Vehicle Photos &bull; {photoJob.vehicle_detail?.registration_number}
                </h3>
                <p className="text-xs text-zinc-400">
                  {photoJob.job_number} &bull; {photoJob.vehicle_detail?.owner_name}
                </p>
              </div>
              <button
                type="button"
                onClick={() => {
                  setPhotoJobId(null)
                  setPreviewPhoto(null)
                }}
                className="rounded-lg p-1.5 text-zinc-300 hover:bg-zinc-800 hover:text-white"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="space-y-4 overflow-y-auto p-4 sm:p-5">
              {photoFeedback && (
                <div
                  className={`rounded-lg border px-3.5 py-2 text-xs font-semibold ${
                    photoFeedback.type === 'success'
                      ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                      : 'border-rose-200 bg-rose-50 text-rose-800'
                  }`}
                >
                  {photoFeedback.text}
                </div>
              )}

              {/* Photo Details for Next Upload */}
              <div className="grid gap-3 rounded-xl border border-zinc-200 bg-zinc-50 p-3 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-[11px] font-bold uppercase text-zinc-600">
                    Vehicle Area / Angle
                  </label>
                  <select
                    value={photoLabel}
                    onChange={(e) => setPhotoLabel(e.target.value)}
                    className="w-full rounded-lg border border-zinc-300 bg-white px-2.5 py-1.5 text-xs font-medium text-zinc-900"
                  >
                    <option value="Full Walkaround">Full Walkaround</option>
                    <option value="Front & Bumper">Front &amp; Bumper</option>
                    <option value="Rear & Boot">Rear &amp; Boot</option>
                    <option value="Left Side">Left Side</option>
                    <option value="Right Side">Right Side</option>
                    <option value="Interior">Interior</option>
                    <option value="Scratch / Dent Close-up">Scratch / Dent Close-up</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-[11px] font-bold uppercase text-zinc-600">
                    Optional Note
                  </label>
                  <input
                    type="text"
                    value={photoNote}
                    onChange={(e) => setPhotoNote(e.target.value)}
                    placeholder="e.g. Scuff on left door, swirl marks..."
                    className="w-full rounded-lg border border-zinc-300 bg-white px-2.5 py-1.5 text-xs text-zinc-900"
                  />
                </div>
              </div>

              {/* Before vs After Columns */}
              <div className="grid gap-4 md:grid-cols-2">
                {[
                  {
                    stage: 'BEFORE',
                    title: 'Before Service',
                    subtitle: 'Condition at check-in',
                    badgeClass: 'bg-amber-100 text-amber-800',
                    photos: (photoJob.photos || []).filter((p) => p.photo_stage !== 'AFTER'),
                  },
                  {
                    stage: 'AFTER',
                    title: 'After Service',
                    subtitle: 'Finished wash / detailing look',
                    badgeClass: 'bg-emerald-100 text-emerald-800',
                    photos: (photoJob.photos || []).filter((p) => p.photo_stage === 'AFTER'),
                  },
                ].map((section) => (
                  <div
                    key={section.stage}
                    className="flex flex-col rounded-xl border border-zinc-200 bg-white p-3.5"
                  >
                    <div className="mb-3 flex items-center justify-between gap-2">
                      <div>
                        <div className="flex items-center gap-2">
                          <h4 className="text-sm font-bold text-zinc-950">{section.title}</h4>
                          <span
                            className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${section.badgeClass}`}
                          >
                            {section.photos.length}
                          </span>
                        </div>
                        <p className="text-[11px] text-zinc-500">{section.subtitle}</p>
                      </div>
                      <label className="inline-flex cursor-pointer items-center gap-1 rounded-lg bg-zinc-950 px-2.5 py-1.5 text-xs font-bold text-yellow-400 hover:bg-zinc-800">
                        <Plus className="h-3.5 w-3.5" />
                        {uploadingStage === section.stage ? 'Uploading...' : 'Upload'}
                        <input
                          type="file"
                          accept="image/*"
                          multiple
                          disabled={uploadingStage !== null}
                          className="hidden"
                          onChange={(e) => {
                            handlePhotoUpload(photoJob, e.target.files, section.stage)
                            e.target.value = ''
                          }}
                        />
                      </label>
                    </div>

                    {section.photos.length === 0 ? (
                      <div className="flex flex-1 items-center justify-center rounded-lg border border-dashed border-zinc-200 bg-zinc-50 p-6 text-center text-xs text-zinc-400">
                        No {section.title.toLowerCase()} photos yet.
                      </div>
                    ) : (
                      <div className="grid grid-cols-2 gap-2.5">
                        {section.photos.map((p) => (
                          <div
                            key={p.id}
                            className="group relative overflow-hidden rounded-lg border border-zinc-200 bg-zinc-50"
                          >
                            <button
                              type="button"
                              onClick={() => setPreviewPhoto(p)}
                              className="relative block w-full text-left"
                            >
                              <img
                                src={getPhotoSrc(p.image)}
                                alt={p.panel_label}
                                className="h-28 w-full object-cover transition group-hover:scale-105"
                              />
                              <span className="absolute bottom-1.5 right-1.5 rounded bg-zinc-950/75 p-1 text-white opacity-90">
                                <ZoomIn className="h-3 w-3" />
                              </span>
                            </button>
                            <div className="flex items-center justify-between gap-1 px-2 py-1.5">
                              <div className="min-w-0">
                                <p className="truncate text-[11px] font-bold text-zinc-900">
                                  {p.panel_label}
                                </p>
                                {p.notes && (
                                  <p className="truncate text-[10px] text-zinc-500">{p.notes}</p>
                                )}
                              </div>
                              <button
                                type="button"
                                onClick={() => handleDeletePhoto(photoJob, p.id)}
                                className="shrink-0 rounded p-1 text-zinc-400 hover:bg-rose-50 hover:text-rose-600"
                                title="Delete photo"
                              >
                                <Trash2 className="h-3.5 w-3.5" />
                              </button>
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Full-Size Photo Lightbox */}
      {previewPhoto && (
        <div
          className="fixed inset-0 z-[60] flex items-center justify-center bg-black/90 p-4"
          onClick={() => setPreviewPhoto(null)}
        >
          <div
            className="relative max-h-[90vh] max-w-4xl overflow-hidden rounded-xl bg-zinc-950 p-2"
            onClick={(e) => e.stopPropagation()}
          >
            <button
              type="button"
              onClick={() => setPreviewPhoto(null)}
              className="absolute right-3 top-3 rounded-full bg-black/70 p-2 text-white hover:bg-black"
            >
              <X className="h-5 w-5" />
            </button>
            <img
              src={getPhotoSrc(previewPhoto.image)}
              alt={previewPhoto.panel_label}
              className="max-h-[78vh] w-auto rounded-lg object-contain"
            />
            <div className="mt-2 flex flex-wrap items-center justify-between gap-2 px-2 pb-1 text-xs text-zinc-200">
              <span className="font-bold">
                {previewPhoto.photo_stage === 'AFTER' ? 'After Service' : 'Before Service'} &bull;{' '}
                {previewPhoto.panel_label}
              </span>
              {previewPhoto.notes && <span className="text-zinc-400">{previewPhoto.notes}</span>}
            </div>
          </div>
        </div>
      )}

      {/* Permanent Job Card Activity Timeline Modal */}
      {activityJob && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-zinc-950/75 p-4"
          onClick={() => setActivityJobId(null)}
        >
          <div
            className="max-h-[85vh] w-full max-w-lg overflow-hidden rounded-2xl bg-white shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between border-b border-zinc-200 bg-zinc-950 px-5 py-3.5 text-white">
              <div>
                <h3 className="flex items-center gap-2 text-base font-bold">
                  <History className="h-4 w-4 text-yellow-400" />
                  Activity Timeline &bull; {activityJob.vehicle_detail?.registration_number}
                </h3>
                <p className="text-xs text-zinc-400">
                  {activityJob.job_number} &bull; Permanent audit record
                </p>
              </div>
              <button
                type="button"
                onClick={() => setActivityJobId(null)}
                className="rounded-lg p-1 text-zinc-300 hover:bg-zinc-800 hover:text-white"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <div className="max-h-[65vh] space-y-2.5 overflow-y-auto p-5">
              {(activityJob.activity_logs || []).length === 0 ? (
                <p className="py-6 text-center text-sm text-zinc-400">
                  No activity events recorded yet for this job card.
                </p>
              ) : (
                activityJob.activity_logs.map((log) => (
                  <div
                    key={log.id}
                    className="rounded-xl border border-zinc-200 bg-zinc-50 px-3.5 py-2.5 text-xs"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-bold text-zinc-950">{log.summary}</span>
                      <span className="shrink-0 rounded bg-zinc-950 px-2 py-0.5 text-[10px] font-bold text-yellow-400">
                        {log.action.replace('_', ' ')}
                      </span>
                    </div>
                    <p className="mt-1 text-[11px] text-zinc-500">
                      By {log.performed_by_name} &bull;{' '}
                      {new Date(log.created_at).toLocaleString('en-IN', {
                        timeZone: 'Asia/Kolkata',
                      })}
                    </p>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

