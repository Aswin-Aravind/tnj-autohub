import { useEffect, useRef, useState } from 'react'
import {
  Camera,
  CheckCircle2,
  Clock,
  MapPin,
  RefreshCw,
  ShieldAlert,
  UserCheck,
  Users,
} from 'lucide-react'
import apiClient from '../api/client'
import { cachedGet, getCachedSnapshot, invalidateCache } from '../api/cache'
import { CalendarDateBar, getTodayIso } from './TnjCalendar'
import LoadingSpinner from './LoadingSpinner'

const STATUS_BUTTONS = [
  { id: 'PRESENT', label: 'Present', cls: 'bg-emerald-600 text-white' },
  { id: 'HALF_DAY', label: 'Half Day', cls: 'bg-amber-500 text-white' },
  { id: 'PAID_LEAVE', label: 'Paid Leave', cls: 'bg-blue-600 text-white' },
  { id: 'UNPAID_LEAVE', label: 'Unpaid Leave', cls: 'bg-rose-600 text-white' },
]

export default function AttendancePanel({ isSuperAdmin = false, isActive = true }) {
  const [subTab, setSubTab] = useState('employees')
  const [selectedDate, setSelectedDate] = useState(() => getTodayIso())
  const [selfieDateFilter, setSelfieDateFilter] = useState('')
  const sheetUrl = `/attendance/daily-sheet/?date=${selectedDate}`
  const [sheet, setSheet] = useState(() => getCachedSnapshot(sheetUrl))
  const [remarksByEmp, setRemarksByEmp] = useState({})
  const [loading, setLoading] = useState(() => !getCachedSnapshot(sheetUrl))
  const [feedback, setFeedback] = useState(null)

  // Live camera selfie state (Super Admins ONLY - no file upload fallback)
  const videoRef = useRef(null)
  const streamRef = useRef(null)
  const [cameraActive, setCameraActive] = useState(false)
  const [capturedBlob, setCapturedBlob] = useState(null)
  const [capturedPreview, setCapturedPreview] = useState(null)
  const [gpsCoords, setGpsCoords] = useState(null)
  const [gpsMessage, setGpsMessage] = useState('Waiting for camera & GPS...')
  const [selfieNotes, setSelfieNotes] = useState('')
  const [submittingSelfie, setSubmittingSelfie] = useState(false)
  const [partnerSelfies, setPartnerSelfies] = useState([])

  const stopCamera = () => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop())
      streamRef.current = null
    }
    setCameraActive(false)
  }

  useEffect(() => () => stopCamera(), [])

  useEffect(() => {
    if (!isActive) stopCamera()
  }, [isActive])

  const loadEmployeeSheet = async (force = false) => {
    const snap = getCachedSnapshot(sheetUrl)
    if (!snap) setLoading(true)
    else {
      setSheet(snap)
      const map = {}
      for (const row of snap.employees || []) map[row.employee_id] = row.notes || ''
      setRemarksByEmp(map)
    }
    try {
      const data = await cachedGet(sheetUrl, {
        ttlMs: 15000,
        force,
        onUpdate: (fresh) => {
          setSheet(fresh)
          const map = {}
          for (const row of fresh?.employees || []) map[row.employee_id] = row.notes || ''
          setRemarksByEmp(map)
        },
      })
      setSheet(data)
      const map = {}
      for (const row of data?.employees || []) {
        map[row.employee_id] = row.notes || ''
      }
      setRemarksByEmp(map)
    } catch {
      if (!snap) setFeedback({ type: 'error', text: 'Could not load employee attendance sheet.' })
    } finally {
      setLoading(false)
    }
  }

  const loadPartnerSelfies = async (force = false) => {
    if (!isSuperAdmin) return
    const url = selfieDateFilter
      ? `/super-admin-attendance/?date_from=${selfieDateFilter}&date_to=${selfieDateFilter}`
      : '/super-admin-attendance/'
    try {
      const data = await cachedGet(url, {
        ttlMs: 15000,
        force,
        onUpdate: (fresh) => setPartnerSelfies(fresh?.results || fresh || []),
      })
      setPartnerSelfies(data?.results || data || [])
    } catch {
      setPartnerSelfies([])
    }
  }

  useEffect(() => {
    loadEmployeeSheet(false)
  }, [selectedDate])

  useEffect(() => {
    if (subTab === 'partners' && isSuperAdmin) {
      loadPartnerSelfies(false)
    } else {
      stopCamera()
    }
  }, [subTab, isSuperAdmin, selfieDateFilter])

  const handleMarkEmployee = async (row, statusVal) => {
    setFeedback(null)
    let editReason = ''
    if (row.requires_edit_reason && row.status && row.status !== statusVal) {
      editReason = window.prompt(
        `Editing past attendance (>24h old) for ${row.employee_name}. Enter brief reason:`,
        ''
      )
      if (!editReason || !editReason.trim()) {
        setFeedback({ type: 'error', text: 'Edit reason is required for records older than 24 hours.' })
        return
      }
    }

    const prevSheet = sheet
    // Optimistic instant UI update
    setSheet((curr) =>
      curr
        ? {
            ...curr,
            employees: curr.employees.map((e) =>
              e.employee_id === row.employee_id
                ? { ...e, status: statusVal, notes: remarksByEmp[row.employee_id] || '' }
                : e
            ),
          }
        : curr
    )

    try {
      const res = await apiClient.post('/attendance/', {
        employee: row.employee_id,
        date: selectedDate,
        status: statusVal,
        notes: remarksByEmp[row.employee_id] || '',
        edit_reason: editReason.trim(),
      })
      const saved = res.data
      setSheet((curr) =>
        curr
          ? {
              ...curr,
              employees: curr.employees.map((e) =>
                e.employee_id === row.employee_id
                  ? {
                      ...e,
                      record_id: saved.id,
                      status: saved.status,
                      notes: saved.notes,
                      marked_by_name: saved.marked_by_name,
                      marked_at: saved.marked_at,
                      edit_logs: saved.edit_logs || e.edit_logs,
                    }
                  : e
              ),
            }
          : curr
      )
      invalidateCache(['/attendance/', '/dashboard/home/', '/payroll/'])
      setFeedback({
        type: 'success',
        text: `Marked ${row.employee_name} as ${statusVal.replace('_', ' ')} on ${selectedDate}.`,
      })
    } catch (err) {
      setSheet(prevSheet)
      const detail = err.response?.data?.detail
      setFeedback({
        type: 'error',
        text: Array.isArray(detail) ? detail.join(', ') : detail || 'Could not save attendance.',
      })
    }
  }

  const startLiveCamera = async () => {
    setFeedback(null)
    setCapturedBlob(null)
    if (capturedPreview) URL.revokeObjectURL(capturedPreview)
    setCapturedPreview(null)

    if (!navigator.mediaDevices?.getUserMedia) {
      setFeedback({
        type: 'error',
        text: 'Live camera requires HTTPS (or localhost) and camera permission.',
      })
      return
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: 'user', width: { ideal: 960 }, height: { ideal: 720 } },
        audio: false,
      })
      streamRef.current = stream
      setCameraActive(true)
      requestAnimationFrame(() => {
        if (videoRef.current) {
          videoRef.current.srcObject = stream
        }
      })

      if (navigator.geolocation) {
        setGpsMessage('Reading phone GPS location...')
        navigator.geolocation.getCurrentPosition(
          (pos) => {
            setGpsCoords({
              lat: pos.coords.latitude.toFixed(6),
              lng: pos.coords.longitude.toFixed(6),
            })
            setGpsMessage(`GPS Locked (${pos.coords.latitude.toFixed(4)}, ${pos.coords.longitude.toFixed(4)})`)
          },
          () => {
            setGpsCoords(null)
            setGpsMessage('GPS denied or unavailable (record will be flagged).')
          },
          { enableHighAccuracy: true, timeout: 8000 }
        )
      } else {
        setGpsMessage('GPS unsupported on this device.')
      }
    } catch {
      setFeedback({ type: 'error', text: 'Camera permission denied. Allow camera to capture live selfie.' })
    }
  }

  const captureSnapshot = () => {
    if (!videoRef.current) return
    const video = videoRef.current
    const canvas = document.createElement('canvas')
    canvas.width = video.videoWidth || 640
    canvas.height = video.videoHeight || 480
    const ctx = canvas.getContext('2d')
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height)
    canvas.toBlob(
      (blob) => {
        if (!blob) return
        setCapturedBlob(blob)
        setCapturedPreview(URL.createObjectURL(blob))
        stopCamera()
      },
      'image/jpeg',
      0.9
    )
  }

  const submitLiveSelfie = async () => {
    if (!capturedBlob) return
    setSubmittingSelfie(true)
    setFeedback(null)

    const form = new FormData()
    form.append('selfie', capturedBlob, `selfie_${Date.now()}.jpg`)
    if (gpsCoords) {
      form.append('latitude', gpsCoords.lat)
      form.append('longitude', gpsCoords.lng)
    }
    if (selfieNotes.trim()) form.append('notes', selfieNotes.trim())

    try {
      const res = await apiClient.post('/super-admin-attendance/', form, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
      setCapturedBlob(null)
      if (capturedPreview) URL.revokeObjectURL(capturedPreview)
      setCapturedPreview(null)
      setSelfieNotes('')
      setFeedback({
        type: res.data.gps_status === 'ON_SITE' ? 'success' : 'error',
        text:
          res.data.gps_status === 'ON_SITE'
            ? 'Partner attendance verified On-Site with IST timestamp watermark!'
            : `Attendance saved with flag: ${res.data.gps_status_label}.`,
      })
      setPartnerSelfies((prev) => [res.data, ...prev])
      invalidateCache(['/super-admin-attendance/'])
    } catch (err) {
      setFeedback({
        type: 'error',
        text: err.response?.data?.detail || 'Selfie upload rejected.',
      })
    } finally {
      setSubmittingSelfie(false)
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => setSubTab('employees')}
            className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-bold ${
              subTab === 'employees'
                ? 'bg-zinc-950 text-yellow-400'
                : 'border border-zinc-300 bg-white text-zinc-700'
            }`}
          >
            <Users className="h-4 w-4" /> Staff Daily Attendance
          </button>
          {isSuperAdmin && (
            <button
              type="button"
              onClick={() => setSubTab('partners')}
              className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-bold ${
                subTab === 'partners'
                  ? 'bg-zinc-950 text-yellow-400'
                  : 'border border-zinc-300 bg-white text-zinc-700'
              }`}
            >
              <Camera className="h-4 w-4" /> Partner Selfies (Super Admins)
            </button>
          )}
        </div>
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

      {subTab === 'employees' ? (
        <section className="space-y-4 rounded-xl border border-zinc-200 bg-white p-5 shadow-xs">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="flex items-center gap-2 text-lg font-bold text-zinc-950">
                <UserCheck className="h-5 w-5 text-yellow-500" />
                Staff Attendance Sheet
              </h2>
              <p className="text-xs text-zinc-500">
                One-tap instant attendance marking. Edits older than 24 hours require a logged audit reason.
              </p>
            </div>
          </div>

          <CalendarDateBar
            date={selectedDate}
            onDateChange={(d) => setSelectedDate(d || getTodayIso())}
            allowAll={false}
          />

          {loading ? (
            <LoadingSpinner label="Loading staff attendance..." />
          ) : (
            <div className="divide-y divide-zinc-100">
              {(sheet?.employees || []).map((row) => (
                <div
                  key={row.employee_id}
                  className="flex flex-col justify-between gap-3 py-3.5 md:flex-row md:items-center"
                >
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <p className="text-sm font-bold text-zinc-950">{row.employee_name}</p>
                      <span className="rounded bg-zinc-100 px-2 py-0.5 text-[10px] font-semibold text-zinc-600">
                        {row.employee_role}
                      </span>
                      {row.status && (
                        <span className="rounded-full bg-zinc-950 px-2.5 py-0.5 text-[10px] font-bold text-yellow-400">
                          {row.status.replace('_', ' ')}
                        </span>
                      )}
                    </div>
                    {row.marked_by_name && (
                      <p className="mt-0.5 text-[11px] text-zinc-500">
                        Marked by {row.marked_by_name}
                        {row.edit_logs?.length > 0 &&
                          ` • Edited ${row.edit_logs.length}x (Latest reason: ${row.edit_logs[0].edit_reason})`}
                      </p>
                    )}
                  </div>

                  <div className="flex flex-wrap items-center gap-1.5">
                    <input
                      type="text"
                      placeholder="Remarks (optional)"
                      value={remarksByEmp[row.employee_id] || ''}
                      onChange={(e) =>
                        setRemarksByEmp((prev) => ({
                          ...prev,
                          [row.employee_id]: e.target.value,
                        }))
                      }
                      className="w-40 rounded-lg border border-zinc-300 px-2.5 py-1 text-xs"
                    />
                    {STATUS_BUTTONS.map((btn) => (
                      <button
                        key={btn.id}
                        type="button"
                        onClick={() => handleMarkEmployee(row, btn.id)}
                        className={`rounded-lg px-2.5 py-1.5 text-xs font-bold transition ${
                          row.status === btn.id
                            ? `${btn.cls} ring-2 ring-zinc-950`
                            : 'border border-zinc-300 bg-white text-zinc-700 hover:bg-zinc-50'
                        }`}
                      >
                        {btn.label}
                      </button>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      ) : (
        isSuperAdmin && (
          <div className="grid gap-6 lg:grid-cols-3">
            {/* Live Camera Capture Only (No Gallery Input) */}
            <section className="space-y-3 rounded-xl border border-zinc-200 bg-white p-5 shadow-xs">
              <h3 className="flex items-center gap-2 text-base font-bold text-zinc-950">
                <Camera className="h-5 w-5 text-yellow-500" />
                Live Partner Selfie Check-In
              </h3>
              <p className="text-xs text-zinc-500">
                Live camera &amp; GPS only (gallery uploads blocked). Server adds IST time watermark automatically.
              </p>

              <div className="overflow-hidden rounded-xl border border-zinc-800 bg-zinc-950 text-center">
                {cameraActive ? (
                  <video
                    ref={videoRef}
                    autoPlay
                    playsInline
                    muted
                    className="h-60 w-full object-cover"
                  />
                ) : capturedPreview ? (
                  <img
                    src={capturedPreview}
                    alt="Captured live selfie preview"
                    className="h-60 w-full object-cover"
                  />
                ) : (
                  <div className="flex h-48 flex-col items-center justify-center p-4 text-zinc-400">
                    <Camera className="mb-2 h-8 w-8 text-yellow-400" />
                    <p className="text-xs">Tap Start Live Camera to verify attendance</p>
                  </div>
                )}
              </div>

              <div className="flex items-center gap-2 rounded-lg bg-zinc-50 px-3 py-2 text-xs text-zinc-700">
                <MapPin className="h-4 w-4 shrink-0 text-yellow-600" />
                <span>{gpsMessage}</span>
              </div>

              <input
                type="text"
                placeholder="Shift note (optional)"
                value={selfieNotes}
                onChange={(e) => setSelfieNotes(e.target.value)}
                className="w-full rounded-lg border border-zinc-300 px-3 py-2 text-xs"
              />

              <div className="flex flex-wrap gap-2">
                {!cameraActive && !capturedPreview && (
                  <button
                    type="button"
                    onClick={startLiveCamera}
                    className="w-full rounded-lg bg-zinc-950 py-2.5 text-sm font-bold text-yellow-400 hover:bg-zinc-800"
                  >
                    Start Live Camera
                  </button>
                )}
                {cameraActive && (
                  <button
                    type="button"
                    onClick={captureSnapshot}
                    className="w-full rounded-lg bg-yellow-400 py-2.5 text-sm font-extrabold text-zinc-950 hover:bg-yellow-300"
                  >
                    Capture Live Selfie
                  </button>
                )}
                {capturedPreview && (
                  <>
                    <button
                      type="button"
                      onClick={startLiveCamera}
                      className="flex-1 rounded-lg border border-zinc-300 py-2 text-xs font-bold text-zinc-700"
                    >
                      Retake
                    </button>
                    <button
                      type="button"
                      disabled={submittingSelfie}
                      onClick={submitLiveSelfie}
                      className="flex-1 rounded-lg bg-emerald-600 py-2 text-xs font-bold text-white hover:bg-emerald-700 disabled:opacity-60"
                    >
                      {submittingSelfie ? 'Verifying...' : 'Submit Attendance'}
                    </button>
                  </>
                )}
              </div>
            </section>

            {/* All 3 Super Admin Partner Attendance History */}
            <section className="space-y-3 rounded-xl border border-zinc-200 bg-white p-5 shadow-xs lg:col-span-2">
              <div className="flex items-center justify-between">
                <h3 className="text-base font-bold text-zinc-950">
                  Partner Check-In History (3 Super Admins)
                </h3>
                <button
                  type="button"
                  onClick={() => loadPartnerSelfies(true)}
                  className="inline-flex items-center gap-1 rounded-lg border border-zinc-300 px-3 py-1 text-xs font-semibold text-zinc-700"
                >
                  <RefreshCw className="h-3.5 w-3.5" /> Refresh
                </button>
              </div>

              <CalendarDateBar
                date={selfieDateFilter}
                onDateChange={setSelfieDateFilter}
                allowAll
                allLabel="All Dates"
              />

              {partnerSelfies.length === 0 ? (
                <p className="py-8 text-center text-sm text-zinc-400">
                  No partner live selfies submitted yet.
                </p>
              ) : (
                <div className="grid gap-3 sm:grid-cols-2">
                  {partnerSelfies.map((item) => {
                    const isOk = item.gps_status === 'ON_SITE'
                    const src = item.selfie?.startsWith('http')
                      ? item.selfie
                      : item.selfie?.startsWith('/')
                        ? item.selfie
                        : `/${item.selfie || ''}`
                    return (
                      <div
                        key={item.id}
                        className={`overflow-hidden rounded-xl border ${
                          isOk ? 'border-emerald-200 bg-white' : 'border-rose-300 bg-rose-50/40'
                        }`}
                      >
                        <img
                          src={src}
                          alt={item.user_name}
                          className="h-44 w-full object-cover"
                        />
                        <div className="p-3 text-xs">
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-bold text-zinc-950">{item.user_name}</span>
                            <span
                              className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-bold ${
                                isOk ? 'bg-emerald-100 text-emerald-800' : 'bg-rose-600 text-white'
                              }`}
                            >
                              {isOk ? (
                                <CheckCircle2 className="h-3 w-3" />
                              ) : (
                                <ShieldAlert className="h-3 w-3" />
                              )}
                              {item.gps_status_label}
                            </span>
                          </div>
                          <p className="mt-1 flex items-center gap-1 text-[11px] text-zinc-500">
                            <Clock className="h-3 w-3" />
                            {new Date(item.server_ist_timestamp).toLocaleString('en-IN', {
                              timeZone: 'Asia/Kolkata',
                            })}{' '}
                            IST
                          </p>
                          <p className="mt-0.5 text-[11px] text-zinc-500">
                            {item.distance_meters !== null && item.distance_meters !== undefined
                              ? `${Math.round(item.distance_meters)}m from studio`
                              : 'GPS location unavailable'}
                            {item.notes ? ` • ${item.notes}` : ''}
                          </p>
                        </div>
                      </div>
                    )
                  })}
                </div>
              )}
            </section>
          </div>
        )
      )}
    </div>
  )
}
