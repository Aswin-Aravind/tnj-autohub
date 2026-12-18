import { useEffect, useMemo, useRef, useState } from 'react'
import {
  AlertCircle,
  Award,
  Camera,
  Car,
  CheckCircle2,
  Clock,
  Search,
  ShieldCheck,
  Sparkles,
  Wrench,
  X,
} from 'lucide-react'
import apiClient from '../api/client'
import { cachedGet, getCachedSnapshot, invalidateCache } from '../api/cache'
import { compressImageFile } from '../utils/imageCompress'
import { TnjDatePicker, getTodayIso } from './TnjCalendar'
import LoadingSpinner from './LoadingSpinner'
import VehicleSelector, { VEHICLE_CLASSES } from './VehicleSelector'
import { sanitizePlateInput, validateIndianPlate } from '../utils/plateValidator'

const CATEGORY_LABELS = {
  EXPRESS_WASH: 'Express & Fast-Track',
  STAGED_DETAILING: 'Staged Detailing',
  ADDON: 'Add-Ons',
}

export default function IntakePanel({ onJobCreated, initialLead }) {
  const [services, setServices] = useState([])
  const [bays, setBays] = useState([])
  const [employees, setEmployees] = useState([])
  const [loyaltyTarget, setLoyaltyTarget] = useState(5)

  // Plate autocomplete
  const [plateInput, setPlateInput] = useState('')
  const [suggestions, setSuggestions] = useState([])
  const [selectedVehicle, setSelectedVehicle] = useState(null)
  const plateInputRef = useRef(null)
  const isComposingPlateRef = useRef(false)

  // Before-service photos queued during Check-In
  const [beforePhotos, setBeforePhotos] = useState([])
  const [beforePhotoLabel, setBeforePhotoLabel] = useState('Full Walkaround')

  // Form state
  const [ownerName, setOwnerName] = useState('')
  const [whatsappNumber, setWhatsappNumber] = useState('')
  const [vehicleClass, setVehicleClass] = useState('HATCHBACK')
  const [makeModel, setMakeModel] = useState('')
  const [color, setColor] = useState('')
  const [selectedServiceIds, setSelectedServiceIds] = useState([])
  const [recommendedBay, setRecommendedBay] = useState(null)
  const [bayId, setBayId] = useState('')
  const [employeeId, setEmployeeId] = useState('')
  const [intakeNotes, setIntakeNotes] = useState('')
  const [belongingsNotes, setBelongingsNotes] = useState('')
  const [belongingsAck, setBelongingsAck] = useState(false)
  const [advancePaid, setAdvancePaid] = useState('0')
  const [activityDate, setActivityDate] = useState(() => getTodayIso())

  const [loadingCatalog, setLoadingCatalog] = useState(() => !getCachedSnapshot('/services/'))
  const [submitting, setSubmitting] = useState(false)
  const [feedback, setFeedback] = useState(null)

  useEffect(() => {
    if (!initialLead) return
    if (initialLead.vehicle_plate) setPlateInput(sanitizePlateInput(initialLead.vehicle_plate))
    if (initialLead.customer_name) setOwnerName(initialLead.customer_name)
    if (initialLead.phone) setWhatsappNumber(initialLead.phone)
    if (initialLead.vehicle_class) setVehicleClass(initialLead.vehicle_class)
  }, [initialLead])

  useEffect(() => {
    const cachedSvcs = getCachedSnapshot('/services/')
    const cachedBays = getCachedSnapshot('/bays/')
    const cachedEmps = getCachedSnapshot('/employees/')
    const cachedCfg = getCachedSnapshot('/settings/')
    if (cachedSvcs) setServices(cachedSvcs)
    if (cachedBays) setBays(cachedBays)
    if (cachedEmps) setEmployees(cachedEmps)
    if (cachedCfg?.loyalty_target_stamps) setLoyaltyTarget(cachedCfg.loyalty_target_stamps)
    setLoadingCatalog(!cachedSvcs)

    Promise.all([
      cachedGet('/services/', { ttlMs: 300000, onUpdate: setServices }),
      cachedGet('/bays/', { ttlMs: 60000, onUpdate: setBays }),
      cachedGet('/employees/', { ttlMs: 120000, onUpdate: setEmployees }),
      cachedGet('/settings/', {
        ttlMs: 300000,
        onUpdate: (cfg) => {
          if (cfg?.loyalty_target_stamps) setLoyaltyTarget(cfg.loyalty_target_stamps)
        },
      }),
    ])
      .then(([svcData, bayData, empData, cfgData]) => {
        setServices(svcData || [])
        setBays(bayData || [])
        setEmployees(empData || [])
        if (cfgData?.loyalty_target_stamps) {
          setLoyaltyTarget(cfgData.loyalty_target_stamps)
        }
      })
      .catch(() => {
        if (!cachedSvcs) {
          setFeedback({ type: 'error', text: 'Failed to load services or bays from API.' })
        }
      })
      .finally(() => setLoadingCatalog(false))
  }, [])

  // Debounced plate autocomplete
  const cleanPlate = useMemo(() => sanitizePlateInput(plateInput), [plateInput])
  const plateCheck = useMemo(() => validateIndianPlate(cleanPlate), [cleanPlate])

  useEffect(() => {
    if (cleanPlate.length < 2) {
      setSuggestions([])
      return
    }
    const timer = setTimeout(() => {
      apiClient
        .get(`/vehicles/autocomplete/?q=${encodeURIComponent(cleanPlate)}`)
        .then((res) => setSuggestions(res.data?.results || []))
        .catch(() => setSuggestions([]))
    }, 220)
    return () => clearTimeout(timer)
  }, [cleanPlate])

  // Min-Heap bay recommendation whenever selected services change
  useEffect(() => {
    if (selectedServiceIds.length === 0) {
      setRecommendedBay(null)
      return
    }
    apiClient
      .post('/bays/recommend/', { service_ids: selectedServiceIds })
      .then((res) => {
        setRecommendedBay(res.data)
        if (!bayId && res.data?.id) {
          setBayId(String(res.data.id))
        }
      })
      .catch(() => setRecommendedBay(null))
  }, [selectedServiceIds])

  const handlePickSuggestion = (v) => {
    setSelectedVehicle(v)
    setPlateInput(v.registration_number)
    setOwnerName(v.owner_name || '')
    setWhatsappNumber(v.whatsapp_number || '')
    setVehicleClass(v.vehicle_class || 'HATCHBACK')
    setMakeModel(v.make_model || '')
    setColor(v.color || '')
    setSuggestions([])
  }

  const toggleService = (id) => {
    setSelectedServiceIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    )
  }

  const getPriceForService = (svc) => {
    const match = svc.prices?.find((p) => p.vehicle_class === vehicleClass)
    return match ? Number(match.price) : 0
  }

  const getMinutesForService = (svc) => {
    const match = svc.prices?.find((p) => p.vehicle_class === vehicleClass)
    return match ? match.estimated_minutes : 0
  }

  const pricingSummary = useMemo(() => {
    const picked = services.filter((s) => selectedServiceIds.includes(s.id))
    let subtotal = 0
    let loyaltyDiscount = 0
    let totalMinutes = 0
    let freeApplied = false
    const eligibleForFree =
      selectedVehicle && selectedVehicle.wash_stamps >= loyaltyTarget

    for (const svc of picked) {
      const price = getPriceForService(svc)
      subtotal += price
      totalMinutes += getMinutesForService(svc)
      if (eligibleForFree && !freeApplied && svc.is_loyalty_stamp_eligible) {
        loyaltyDiscount = price
        freeApplied = true
      }
    }
    return {
      subtotal,
      loyaltyDiscount,
      total: Math.max(0, subtotal - loyaltyDiscount),
      totalMinutes,
      freeApplied,
    }
  }, [services, selectedServiceIds, vehicleClass, selectedVehicle, loyaltyTarget])

  const handlePlateChange = (e) => {
    const raw = e.target.value
    if (e.nativeEvent?.isComposing || isComposingPlateRef.current) {
      // Leave mobile IME composing buffer untouched so prefixes like "KL" are not wiped
      setPlateInput(raw)
      return
    }

    const cursor = e.target.selectionStart ?? raw.length
    const cleaned = sanitizePlateInput(raw)
    const strippedSomething = cleaned !== raw.toUpperCase()
    setPlateInput(cleaned)

    if (selectedVehicle && cleaned !== selectedVehicle.registration_number) {
      setSelectedVehicle(null)
    }

    if (strippedSomething && plateInputRef.current) {
      const validBeforeCursor = sanitizePlateInput(raw.slice(0, cursor)).length
      requestAnimationFrame(() => {
        if (plateInputRef.current && document.activeElement === plateInputRef.current) {
          plateInputRef.current.setSelectionRange(validBeforeCursor, validBeforeCursor)
        }
      })
    }
  }

  const handleBeforePhotosPicked = (fileList) => {
    if (!fileList || fileList.length === 0) return
    const next = Array.from(fileList).map((file) => ({
      id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
      file,
      previewUrl: URL.createObjectURL(file),
      panelLabel: beforePhotoLabel,
    }))
    setBeforePhotos((prev) => [...prev, ...next])
  }

  const removeQueuedBeforePhoto = (id) => {
    setBeforePhotos((prev) => {
      const target = prev.find((p) => p.id === id)
      if (target?.previewUrl) URL.revokeObjectURL(target.previewUrl)
      return prev.filter((p) => p.id !== id)
    })
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    setFeedback(null)
    const sanitized = sanitizePlateInput(plateInput)
    setPlateInput(sanitized)

    const validation = validateIndianPlate(sanitized)
    if (!validation.valid) {
      setFeedback({ type: 'error', text: validation.error })
      plateInputRef.current?.focus()
      return
    }
    if (!ownerName.trim() || !whatsappNumber.trim()) {
      setFeedback({ type: 'error', text: 'Owner name and WhatsApp number are required.' })
      return
    }
    if (selectedServiceIds.length === 0) {
      setFeedback({ type: 'error', text: 'Select at least one service.' })
      return
    }

    setSubmitting(true)
    try {
      const res = await apiClient.post('/jobs/', {
        registration_number: validation.normalized,
        owner_name: ownerName.trim(),
        whatsapp_number: whatsappNumber.trim(),
        vehicle_class: vehicleClass,
        make_model: makeModel.trim(),
        color: color.trim(),
        service_ids: selectedServiceIds,
        bay_id: bayId ? Number(bayId) : null,
        assigned_employee_id: employeeId ? Number(employeeId) : null,
        intake_notes: intakeNotes.trim(),
        belongings_notes: belongingsNotes.trim(),
        belongings_acknowledged: belongingsAck,
        advance_paid: Number(advancePaid || 0).toFixed(2),
        activity_date: activityDate || getTodayIso(),
      })

      let failedPhotos = 0
      if (beforePhotos.length > 0) {
        await Promise.all(
          beforePhotos.map(async (item) => {
            try {
              const compressed = await compressImageFile(item.file)
              const form = new FormData()
              form.append('image', compressed)
              form.append('photo_stage', 'BEFORE')
              form.append('panel_label', item.panelLabel || 'Full Walkaround')
              await apiClient.post(`/jobs/${res.data.id}/photos/`, form, {
                headers: { 'Content-Type': 'multipart/form-data' },
              })
            } catch {
              failedPhotos += 1
            } finally {
              if (item.previewUrl) URL.revokeObjectURL(item.previewUrl)
            }
          })
        )
      }
      invalidateCache(['/jobs/', '/dashboard/home/', '/bays/'])

      const photoNote =
        beforePhotos.length > 0
          ? failedPhotos === 0
            ? ` Uploaded ${beforePhotos.length} Before photo(s).`
            : ` ${beforePhotos.length - failedPhotos} Before photo(s) uploaded (${failedPhotos} failed).`
          : ''

      setFeedback({
        type: 'success',
        text: `Job Card ${res.data.job_number} checked in for ${res.data.vehicle_detail.registration_number}!${photoNote}`,
      })
      setPlateInput('')
      setSelectedVehicle(null)
      setOwnerName('')
      setWhatsappNumber('')
      setMakeModel('')
      setColor('')
      setSelectedServiceIds([])
      setBayId('')
      setEmployeeId('')
      setIntakeNotes('')
      setBelongingsNotes('')
      setBelongingsAck(false)
      setAdvancePaid('0')
      setBeforePhotos([])
      if (onJobCreated) onJobCreated(res.data)
    } catch (err) {
      const regErr = err.response?.data?.registration_number?.[0]
      const detail = err.response?.data?.detail
      setFeedback({
        type: 'error',
        text: regErr || (Array.isArray(detail) ? detail.join(', ') : detail) || 'Check-in failed.',
      })
    } finally {
      setSubmitting(false)
    }
  }

  const currentStamps = selectedVehicle?.wash_stamps ?? 0
  const isSixthWashFree = selectedVehicle && currentStamps >= loyaltyTarget

  if (loadingCatalog) {
    return <LoadingSpinner label="Loading services, bays, and staff..." />
  }

  return (
    <form onSubmit={handleSubmit} className="grid gap-6 lg:grid-cols-3">
      {/* Left 2 Columns */}
      <div className="space-y-6 lg:col-span-2">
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

        {/* Vehicle Plate & Loyalty Card */}
        <section className="rounded-xl border border-zinc-200 bg-white p-5 shadow-xs">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="flex items-center gap-2 text-base font-bold text-zinc-950">
              <Car className="h-5 w-5 text-yellow-500" />
              1. Plate-First Check-In &amp; Loyalty
            </h2>
            <span className="rounded-full bg-zinc-950 px-2.5 py-0.5 text-[11px] font-semibold text-yellow-400">
              Quick Plate Search
            </span>
          </div>

          <div className="relative mb-4">
            <label className="mb-1 block text-xs font-bold uppercase tracking-wide text-zinc-500">
              Vehicle Registration Number (India &bull; No Spaces / Symbols)
            </label>
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-zinc-400" />
              <input
                ref={plateInputRef}
                type="text"
                name="vehicleRegistrationPlate"
                autoComplete="off"
                autoCorrect="off"
                autoCapitalize="characters"
                spellCheck={false}
                inputMode="text"
                enterKeyHint="next"
                maxLength={11}
                value={plateInput}
                onCompositionStart={() => {
                  isComposingPlateRef.current = true
                }}
                onCompositionEnd={(e) => {
                  isComposingPlateRef.current = false
                  const cleaned = sanitizePlateInput(e.target.value)
                  setPlateInput(cleaned)
                  if (selectedVehicle && cleaned !== selectedVehicle.registration_number) {
                    setSelectedVehicle(null)
                  }
                }}
                onChange={handlePlateChange}
                placeholder="e.g. KL07AB1234 or 23BH1234AB"
                className={`w-full rounded-lg border py-2 pl-9 pr-3 text-sm font-bold uppercase tracking-wider text-zinc-950 focus:ring-2 focus:outline-none ${
                  cleanPlate.length === 0
                    ? 'border-zinc-300 focus:border-zinc-950 focus:ring-yellow-400/50'
                    : plateCheck.valid
                      ? 'border-emerald-500 bg-emerald-50/40 focus:border-emerald-600 focus:ring-emerald-200'
                      : 'border-amber-400 focus:border-zinc-950 focus:ring-yellow-400/50'
                }`}
              />
            </div>
            <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[11px]">
              {cleanPlate.length === 0 ? (
                <span className="text-zinc-500">
                  Only letters &amp; numbers allowed (e.g. KL07AB1234, DL1CAB1234, 23BH1234AB).
                </span>
              ) : plateCheck.valid ? (
                <span className="inline-flex items-center gap-1 font-semibold text-emerald-700">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  {plateCheck.formatLabel}: {plateCheck.normalized}
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 font-medium text-amber-700">
                  <AlertCircle className="h-3.5 w-3.5 shrink-0" />
                  {cleanPlate.length >= 6
                    ? plateCheck.error
                    : 'Keep typing valid Indian plate (State+RTO+Series+4 digits or YYBH####AA)'}
                </span>
              )}
            </div>
            {suggestions.length > 0 && (
              <div className="absolute z-20 mt-1 w-full rounded-lg border border-zinc-200 bg-white shadow-lg">
                {suggestions.map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => handlePickSuggestion(item)}
                    className="flex w-full items-center justify-between border-b border-zinc-100 px-4 py-2.5 text-left text-sm last:border-0 hover:bg-yellow-50"
                  >
                    <div>
                      <span className="font-bold text-zinc-950">{item.registration_number}</span>
                      <span className="ml-2 text-zinc-600">
                        {item.owner_name} {item.make_model ? `• ${item.make_model}` : ''}
                      </span>
                    </div>
                    <span
                      className={`rounded-full px-2.5 py-0.5 text-xs font-bold ${
                        item.free_wash_eligible
                          ? 'bg-yellow-400 text-zinc-950'
                          : 'bg-zinc-900 text-white'
                      }`}
                    >
                      {item.free_wash_eligible
                        ? '6th Wash FREE!'
                        : `${item.wash_stamps}/${loyaltyTarget} stamps`}
                    </span>
                  </button>
                ))}
              </div>
            )}
          </div>

          {/* Signature Black & Gold Digital 5-Stamp Card */}
          <div
            className={`mb-4 rounded-xl border p-4 ${
              isSixthWashFree
                ? 'border-yellow-400 bg-zinc-950 text-white'
                : 'border-zinc-800 bg-zinc-900 text-white'
            }`}
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <Award className="h-5 w-5 text-yellow-400" />
                <div>
                  <p className="text-sm font-bold text-white">
                    {isSixthWashFree
                      ? '6th Full Body Wash FREE Eligible!'
                      : selectedVehicle
                        ? `Loyalty Card: Wash ${currentStamps} of ${loyaltyTarget}`
                        : `New Loyalty Card: 0 of ${loyaltyTarget} Stamps`}
                  </p>
                  <p className="text-xs text-zinc-400">
                    Valid strictly for {plateInput || 'this registration number'} only.
                  </p>
                </div>
              </div>

              <div className="flex items-center gap-1.5">
                {Array.from({ length: loyaltyTarget }).map((_, idx) => {
                  const filled = idx < currentStamps
                  return (
                    <span
                      key={idx}
                      className={`flex h-7 w-7 items-center justify-center rounded-full text-xs font-extrabold ${
                        filled
                          ? 'bg-yellow-400 text-zinc-950'
                          : 'border border-zinc-700 bg-zinc-950 text-zinc-500'
                      }`}
                    >
                      {idx + 1}
                    </span>
                  )
                })}
              </div>
            </div>
          </div>

          {/* Owner & Vehicle Metadata */}
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            <div>
              <label className="mb-1 block text-xs font-medium text-zinc-600">Owner Name *</label>
              <input
                type="text"
                value={ownerName}
                onChange={(e) => setOwnerName(e.target.value)}
                placeholder="Customer Name"
                className="w-full rounded-lg border border-zinc-300 px-3 py-2 text-sm focus:border-zinc-950 focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-zinc-600">WhatsApp Number *</label>
              <input
                type="text"
                value={whatsappNumber}
                onChange={(e) => setWhatsappNumber(e.target.value)}
                placeholder="9895001122"
                className="w-full rounded-lg border border-zinc-300 px-3 py-2 text-sm focus:border-zinc-950 focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-zinc-600">Color</label>
              <input
                type="text"
                value={color}
                onChange={(e) => setColor(e.target.value)}
                placeholder="e.g. White"
                className="w-full rounded-lg border border-zinc-300 px-3 py-2 text-sm focus:border-zinc-950 focus:outline-none"
              />
            </div>

            <VehicleSelector
              makeModel={makeModel}
              vehicleClass={vehicleClass}
              onChangeMakeModel={setMakeModel}
              onChangeVehicleClass={setVehicleClass}
            />
          </div>
        </section>

        {/* Service Matrix */}
        <section className="rounded-xl border border-zinc-200 bg-white p-5 shadow-xs">
          <h2 className="mb-4 flex items-center gap-2 text-base font-bold text-zinc-950">
            <Sparkles className="h-5 w-5 text-yellow-500" />
            2. Select Services ({VEHICLE_CLASSES.find((v) => v.value === vehicleClass)?.label} Pricing)
          </h2>

          {['EXPRESS_WASH', 'STAGED_DETAILING', 'ADDON'].map((cat) => {
            const items = services.filter((s) => s.category === cat)
            if (items.length === 0) return null
            return (
              <div key={cat} className="mb-4 last:mb-0">
                <p className="mb-2 text-xs font-bold uppercase tracking-wider text-zinc-500">
                  {CATEGORY_LABELS[cat]}
                </p>
                <div className="grid gap-2.5 sm:grid-cols-2">
                  {items.map((svc) => {
                    const checked = selectedServiceIds.includes(svc.id)
                    const price = getPriceForService(svc)
                    const mins = getMinutesForService(svc)
                    return (
                      <button
                        key={svc.id}
                        type="button"
                        onClick={() => toggleService(svc.id)}
                        className={`flex items-start justify-between rounded-xl border p-3 text-left transition ${
                          checked
                            ? 'border-zinc-950 bg-yellow-50 ring-2 ring-yellow-400'
                            : 'border-zinc-200 bg-white hover:border-zinc-400'
                        }`}
                      >
                        <div className="pr-2">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="text-sm font-bold text-zinc-950">{svc.name}</span>
                            {svc.is_loyalty_stamp_eligible && (
                              <span className="rounded bg-zinc-950 px-1.5 py-0.5 text-[10px] font-bold text-yellow-400">
                                5+1 STAMP
                              </span>
                            )}
                            {svc.requires_warranty && (
                              <span className="rounded bg-yellow-400 px-1.5 py-0.5 text-[10px] font-bold text-zinc-950">
                                WARRANTY
                              </span>
                            )}
                          </div>
                          <p className="mt-0.5 flex items-center gap-1 text-xs text-zinc-500">
                            <Clock className="h-3 w-3" /> ~{mins} mins
                          </p>
                        </div>
                        <span className="text-sm font-extrabold text-zinc-950">
                          &#8377;{price.toLocaleString('en-IN')}
                        </span>
                      </button>
                    )
                  })}
                </div>
              </div>
            )
          })}
        </section>

        {/* Inspection & Belongings */}
        <section className="rounded-xl border border-zinc-200 bg-white p-5 shadow-xs">
          <h2 className="mb-3 flex items-center gap-2 text-base font-bold text-zinc-950">
            <ShieldCheck className="h-5 w-5 text-yellow-500" />
            3. Walkaround Notes &amp; Belongings Sign-Off
          </h2>
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-zinc-600">
                Pre-existing Scratches / Dents / Paint Readings
              </label>
              <textarea
                rows={2}
                value={intakeNotes}
                onChange={(e) => setIntakeNotes(e.target.value)}
                placeholder="e.g. Minor scratch on front left bumper..."
                className="w-full rounded-lg border border-zinc-300 px-3 py-2 text-sm focus:border-zinc-950 focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-zinc-600">
                Personal Belongings Inside Vehicle
              </label>
              <textarea
                rows={2}
                value={belongingsNotes}
                onChange={(e) => setBelongingsNotes(e.target.value)}
                placeholder="e.g. Sunglasses in console, phone cable..."
                className="w-full rounded-lg border border-zinc-300 px-3 py-2 text-sm focus:border-zinc-950 focus:outline-none"
              />
            </div>
          </div>
          <label className="mt-3 flex items-center gap-2 text-sm font-medium text-zinc-700">
            <input
              type="checkbox"
              checked={belongingsAck}
              onChange={(e) => setBelongingsAck(e.target.checked)}
              className="h-4 w-4 rounded border-zinc-300 accent-zinc-950"
            />
            Customer acknowledged intake condition &amp; valuables check
          </label>

          {/* Before-Service Photos Upload */}
          <div className="mt-4 rounded-xl border border-dashed border-zinc-300 bg-zinc-50 p-3.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <p className="flex items-center gap-1.5 text-xs font-bold text-zinc-900">
                  <Camera className="h-4 w-4 text-yellow-600" />
                  Before-Service Photos (Optional)
                </p>
                <p className="text-[11px] text-zinc-500">
                  Snap scratches or current paint condition before wash/detailing starts.
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <select
                  value={beforePhotoLabel}
                  onChange={(e) => setBeforePhotoLabel(e.target.value)}
                  className="rounded-lg border border-zinc-300 bg-white px-2.5 py-1.5 text-xs font-medium text-zinc-800"
                >
                  <option value="Full Walkaround">Full Walkaround</option>
                  <option value="Front & Bumper">Front &amp; Bumper</option>
                  <option value="Rear & Boot">Rear &amp; Boot</option>
                  <option value="Left Side">Left Side</option>
                  <option value="Right Side">Right Side</option>
                  <option value="Interior">Interior</option>
                  <option value="Scratch / Dent Close-up">Scratch / Dent Close-up</option>
                </select>
                <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg bg-zinc-950 px-3 py-1.5 text-xs font-bold text-yellow-400 hover:bg-zinc-800">
                  <Camera className="h-3.5 w-3.5" />
                  Add Before Photo(s)
                  <input
                    type="file"
                    accept="image/*"
                    multiple
                    className="hidden"
                    onChange={(e) => {
                      handleBeforePhotosPicked(e.target.files)
                      e.target.value = ''
                    }}
                  />
                </label>
              </div>
            </div>

            {beforePhotos.length > 0 && (
              <div className="mt-3 grid grid-cols-3 gap-2 sm:grid-cols-5">
                {beforePhotos.map((p) => (
                  <div
                    key={p.id}
                    className="group relative overflow-hidden rounded-lg border border-zinc-200 bg-white"
                  >
                    <img
                      src={p.previewUrl}
                      alt={p.panelLabel}
                      className="h-20 w-full object-cover"
                    />
                    <span className="block truncate px-1.5 py-1 text-[10px] font-semibold text-zinc-700">
                      {p.panelLabel}
                    </span>
                    <button
                      type="button"
                      onClick={() => removeQueuedBeforePhoto(p.id)}
                      className="absolute right-1 top-1 rounded-full bg-zinc-950/80 p-1 text-white hover:bg-rose-600"
                      aria-label="Remove photo"
                    >
                      <X className="h-3 w-3" />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        </section>
      </div>

      {/* Right Column: Bay Dispatch & Job Summary */}
      <div className="space-y-4">
        <div className="sticky top-4 rounded-xl border border-zinc-800 bg-zinc-950 p-5 text-white shadow-md">
          <h2 className="mb-4 flex items-center gap-2 text-base font-bold text-white">
            <Wrench className="h-5 w-5 text-yellow-400" />
            Dispatch &amp; Estimate
          </h2>

          <div className="space-y-3">
            <div>
              <label className="mb-1 flex items-center justify-between text-xs font-medium text-zinc-400">
                <span>Assigned Bay</span>
                {recommendedBay && (
                  <span className="text-[11px] font-bold text-yellow-400">
                    Suggested: {recommendedBay.name}
                  </span>
                )}
              </label>
              <select
                value={bayId}
                onChange={(e) => setBayId(e.target.value)}
                className="w-full rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-2 text-sm text-white"
              >
                <option value="">Auto-Pick Free Bay</option>
                {bays.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.name} ({b.is_available_now ? 'Free Now' : 'Busy'})
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-zinc-400">
                Assign Technician
              </label>
              <select
                value={employeeId}
                onChange={(e) => setEmployeeId(e.target.value)}
                className="w-full rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-2 text-sm text-white"
              >
                <option value="">Unassigned (Assign Later)</option>
                {employees.map((emp) => (
                  <option key={emp.id} value={emp.id}>
                    {emp.name} ({emp.role})
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-zinc-400">
                Check-In Calendar Date
              </label>
              <TnjDatePicker
                compact
                value={activityDate}
                onChange={(d) => setActivityDate(d || getTodayIso())}
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-zinc-400">
                Advance Paid (&#8377;)
              </label>
              <input
                type="number"
                min="0"
                step="0.01"
                value={advancePaid}
                onChange={(e) => setAdvancePaid(e.target.value)}
                className="w-full rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-2 text-sm text-white"
              />
            </div>
          </div>

          <div className="my-4 space-y-2 border-y border-zinc-800 py-3 text-sm">
            <div className="flex justify-between text-zinc-400">
              <span>Estimated Duration</span>
              <span className="font-semibold text-white">{pricingSummary.totalMinutes} mins</span>
            </div>
            <div className="flex justify-between text-zinc-400">
              <span>Subtotal</span>
              <span className="text-white">&#8377;{pricingSummary.subtotal.toLocaleString('en-IN')}</span>
            </div>
            {pricingSummary.freeApplied && (
              <div className="flex justify-between font-semibold text-yellow-400">
                <span>6th Wash Loyalty Free</span>
                <span>-&#8377;{pricingSummary.loyaltyDiscount.toLocaleString('en-IN')}</span>
              </div>
            )}
            <div className="flex justify-between pt-1 text-base font-extrabold text-yellow-400">
              <span>Estimated Total</span>
              <span>&#8377;{pricingSummary.total.toLocaleString('en-IN')}</span>
            </div>
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="flex w-full items-center justify-center gap-2 rounded-lg bg-yellow-400 px-4 py-2.5 text-sm font-extrabold text-zinc-950 transition hover:bg-yellow-300 disabled:opacity-50"
          >
            <CheckCircle2 className="h-4 w-4" />
            {submitting ? 'Creating Job Card...' : 'Check In Vehicle'}
          </button>
        </div>
      </div>
    </form>
  )
}
