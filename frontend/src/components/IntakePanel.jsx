import { useEffect, useMemo, useState } from 'react'
import {
  Award,
  Car,
  CheckCircle2,
  Clock,
  Search,
  ShieldCheck,
  Sparkles,
  Wrench,
} from 'lucide-react'
import apiClient from '../api/client'
import LoadingSpinner from './LoadingSpinner'

const VEHICLE_CLASSES = [
  { value: 'HATCHBACK', label: 'Hatchback' },
  { value: 'SEDAN', label: 'Sedan' },
  { value: 'COMPACT_SUV', label: 'Compact SUV' },
  { value: 'FULL_SUV', label: 'Full SUV / MUV' },
  { value: 'LUXURY', label: 'Luxury / Exotic' },
]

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

  // Plate autocomplete (Trie)
  const [plateInput, setPlateInput] = useState('')
  const [suggestions, setSuggestions] = useState([])
  const [selectedVehicle, setSelectedVehicle] = useState(null)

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

  const [loadingCatalog, setLoadingCatalog] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [feedback, setFeedback] = useState(null)

  useEffect(() => {
    if (!initialLead) return
    if (initialLead.vehicle_plate) setPlateInput(initialLead.vehicle_plate)
    if (initialLead.customer_name) setOwnerName(initialLead.customer_name)
    if (initialLead.phone) setWhatsappNumber(initialLead.phone)
    if (initialLead.vehicle_class) setVehicleClass(initialLead.vehicle_class)
  }, [initialLead])

  useEffect(() => {
    setLoadingCatalog(true)
    Promise.all([
      apiClient.get('/services/'),
      apiClient.get('/bays/'),
      apiClient.get('/employees/'),
      apiClient.get('/settings/'),
    ])
      .then(([svcRes, bayRes, empRes, cfgRes]) => {
        setServices(svcRes.data || [])
        setBays(bayRes.data || [])
        setEmployees(empRes.data || [])
        if (cfgRes.data?.loyalty_target_stamps) {
          setLoyaltyTarget(cfgRes.data.loyalty_target_stamps)
        }
      })
      .catch(() => {
        setFeedback({ type: 'error', text: 'Failed to load services or bays from API.' })
      })
      .finally(() => setLoadingCatalog(false))
  }, [])

  // Debounced Trie autocomplete
  useEffect(() => {
    const clean = plateInput.trim()
    if (clean.length < 2) {
      setSuggestions([])
      return
    }
    const timer = setTimeout(() => {
      apiClient
        .get(`/vehicles/autocomplete/?q=${encodeURIComponent(clean)}`)
        .then((res) => setSuggestions(res.data?.results || []))
        .catch(() => setSuggestions([]))
    }, 220)
    return () => clearTimeout(timer)
  }, [plateInput])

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

  const handleSubmit = async (e) => {
    e.preventDefault()
    setFeedback(null)
    if (!plateInput.trim() || !ownerName.trim() || !whatsappNumber.trim()) {
      setFeedback({ type: 'error', text: 'Plate number, owner name, and WhatsApp number are required.' })
      return
    }
    if (selectedServiceIds.length === 0) {
      setFeedback({ type: 'error', text: 'Select at least one service.' })
      return
    }

    setSubmitting(true)
    try {
      const res = await apiClient.post('/jobs/', {
        registration_number: plateInput.trim(),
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
      })

      setFeedback({
        type: 'success',
        text: `Job Card ${res.data.job_number} checked in for ${res.data.vehicle_detail.registration_number}!`,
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
      if (onJobCreated) onJobCreated(res.data)
    } catch (err) {
      const detail = err.response?.data?.detail
      setFeedback({
        type: 'error',
        text: Array.isArray(detail) ? detail.join(', ') : detail || 'Check-in failed.',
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
              Vehicle Registration Number (e.g. KL07AB1234)
            </label>
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-zinc-400" />
              <input
                type="text"
                value={plateInput}
                onChange={(e) => {
                  setPlateInput(e.target.value.toUpperCase())
                  if (selectedVehicle && e.target.value.toUpperCase() !== selectedVehicle.registration_number) {
                    setSelectedVehicle(null)
                  }
                }}
                placeholder="Type plate prefix like KL07 or KL05..."
                className="w-full rounded-lg border border-zinc-300 py-2 pl-9 pr-3 text-sm font-bold uppercase tracking-wider text-zinc-950 focus:border-zinc-950 focus:ring-2 focus:ring-yellow-400/50 focus:outline-none"
              />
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
              <label className="mb-1 block text-xs font-medium text-zinc-600">Vehicle Size Class</label>
              <select
                value={vehicleClass}
                onChange={(e) => setVehicleClass(e.target.value)}
                className="w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-sm focus:border-zinc-950 focus:outline-none"
              >
                {VEHICLE_CLASSES.map((vc) => (
                  <option key={vc.value} value={vc.value}>
                    {vc.label}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-zinc-600">Make &amp; Model</label>
              <input
                type="text"
                value={makeModel}
                onChange={(e) => setMakeModel(e.target.value)}
                placeholder="e.g. Hyundai Creta"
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
