import { useEffect, useState } from 'react'
import { ArrowRight, CheckCircle2, FileText, Truck } from 'lucide-react'
import apiClient from '../api/client'
import LoadingSpinner from './LoadingSpinner'

const VEHICLE_CLASSES = [
  { value: 'HATCHBACK', label: 'Hatchback' },
  { value: 'SEDAN', label: 'Sedan' },
  { value: 'COMPACT_SUV', label: 'Compact SUV' },
  { value: 'FULL_SUV', label: 'Full SUV / MUV' },
  { value: 'LUXURY', label: 'Luxury / Exotic' },
]

export default function EstimatesAndPickupsPanel({ onJobConverted }) {
  const [subTab, setSubTab] = useState('estimates')
  const [services, setServices] = useState([])
  const [estimates, setEstimates] = useState([])
  const [pickups, setPickups] = useState([])
  const [employees, setEmployees] = useState([])
  const [pickupFilter, setPickupFilter] = useState('ALL')
  const [loading, setLoading] = useState(true)
  const [feedback, setFeedback] = useState(null)

  // Estimate form
  const [estOwner, setEstOwner] = useState('')
  const [estPhone, setEstPhone] = useState('')
  const [estPlate, setEstPlate] = useState('')
  const [estClass, setEstClass] = useState('SEDAN')
  const [estModel, setEstModel] = useState('')
  const [estServices, setEstServices] = useState([])
  const [estDiscount, setEstDiscount] = useState('0')
  const [estNotes, setEstNotes] = useState('')

  // Pickup form
  const [pkType, setPkType] = useState('PICKUP')
  const [pkName, setPkName] = useState('')
  const [pkPhone, setPkPhone] = useState('')
  const [pkPlate, setPkPlate] = useState('')
  const [pkAddress, setPkAddress] = useState('')
  const [pkWhen, setPkWhen] = useState(new Date().toISOString().slice(0, 16))
  const [pkDriver, setPkDriver] = useState('')

  const loadData = async () => {
    setLoading(true)
    try {
      const [svcRes, estRes, pkRes, empRes] = await Promise.all([
        apiClient.get('/services/'),
        apiClient.get('/estimates/'),
        apiClient.get('/pickups/'),
        apiClient.get('/employees/'),
      ])
      setServices(svcRes.data || [])
      setEstimates(estRes.data?.results || estRes.data || [])
      setPickups(pkRes.data?.results || pkRes.data || [])
      setEmployees(empRes.data || [])
    } catch {
      setFeedback({ type: 'error', text: 'Failed to load estimates and pickups.' })
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadData()
  }, [])

  const toggleService = (id) => {
    setEstServices((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
    )
  }

  const handleCreateEstimate = async (e) => {
    e.preventDefault()
    if (!estOwner.trim() || !estPhone.trim() || estServices.length === 0) {
      setFeedback({ type: 'error', text: 'Owner, WhatsApp, and at least one service are required.' })
      return
    }
    setFeedback(null)
    try {
      const res = await apiClient.post('/estimates/', {
        owner_name: estOwner.trim(),
        whatsapp_number: estPhone.trim(),
        registration_number: estPlate.trim(),
        vehicle_class: estClass,
        make_model: estModel.trim(),
        service_ids: estServices,
        discount_amount: Number(estDiscount || 0).toFixed(2),
        notes: estNotes.trim(),
      })
      setFeedback({
        type: 'success',
        text: `Estimate ${res.data.estimate_number} created (Total Rs.${res.data.total_amount}).`,
      })
      setEstOwner('')
      setEstPhone('')
      setEstPlate('')
      setEstModel('')
      setEstServices([])
      setEstDiscount('0')
      setEstNotes('')
      await loadData()
    } catch (err) {
      setFeedback({
        type: 'error',
        text: err.response?.data?.detail || 'Could not create estimate.',
      })
    }
  }

  const handleConvertEstimate = async (est) => {
    let plate = est.registration_number
    if (!plate) {
      plate = window.prompt('Enter vehicle registration number (e.g. KL07AB1234):')
      if (!plate || !plate.trim()) return
    }
    try {
      const res = await apiClient.post(`/estimates/${est.id}/convert/`, {
        registration_number: plate.trim(),
      })
      setFeedback({
        type: 'success',
        text: `Converted ${est.estimate_number} into Job Card ${res.data.job_number}!`,
      })
      await loadData()
      if (onJobConverted) onJobConverted()
    } catch (err) {
      setFeedback({
        type: 'error',
        text: err.response?.data?.detail || 'Conversion failed.',
      })
    }
  }

  const handleCreatePickup = async (e) => {
    e.preventDefault()
    if (!pkName.trim() || !pkPhone.trim() || !pkPlate.trim() || !pkAddress.trim()) return
    await apiClient.post('/pickups/', {
      request_type: pkType,
      customer_name: pkName.trim(),
      phone: pkPhone.trim(),
      registration_number: pkPlate.trim().toUpperCase(),
      address: pkAddress.trim(),
      scheduled_at: new Date(pkWhen).toISOString(),
      assigned_driver: pkDriver ? Number(pkDriver) : null,
    })
    setPkName('')
    setPkPhone('')
    setPkPlate('')
    setPkAddress('')
    setFeedback({ type: 'success', text: `${pkType} scheduled.` })
    await loadData()
  }

  const handleCompletePickup = async (id) => {
    await apiClient.post(`/pickups/${id}/complete/`)
    await loadData()
  }

  const visiblePickups = pickups.filter(
    (p) => pickupFilter === 'ALL' || p.request_type === pickupFilter
  )

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => setSubTab('estimates')}
          className={`flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-bold ${
            subTab === 'estimates'
              ? 'bg-zinc-950 text-yellow-400'
              : 'border border-zinc-300 bg-white text-zinc-700'
          }`}
        >
          <FileText className="h-4 w-4" />
          Price Estimates ({estimates.length})
        </button>
        <button
          type="button"
          onClick={() => setSubTab('pickups')}
          className={`flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-bold ${
            subTab === 'pickups'
              ? 'bg-zinc-950 text-yellow-400'
              : 'border border-zinc-300 bg-white text-zinc-700'
          }`}
        >
          <Truck className="h-4 w-4" />
          Pickup / Drop ({pickups.length})
        </button>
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

      {loading && services.length === 0 ? (
        <LoadingSpinner label="Loading quotes and pickups..." />
      ) : subTab === 'estimates' ? (
        <div className="grid gap-6 lg:grid-cols-3">
          <form
            onSubmit={handleCreateEstimate}
            className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
          >
            <h3 className="text-base font-semibold text-slate-900">Create Price Quote</h3>
            <input
              type="text"
              placeholder="Customer Name *"
              value={estOwner}
              onChange={(e) => setEstOwner(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <input
              type="text"
              placeholder="WhatsApp Number *"
              value={estPhone}
              onChange={(e) => setEstPhone(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <div className="grid grid-cols-2 gap-2">
              <input
                type="text"
                placeholder="Plate (optional)"
                value={estPlate}
                onChange={(e) => setEstPlate(e.target.value.toUpperCase())}
                className="rounded-lg border border-slate-300 px-3 py-2 text-sm uppercase"
              />
              <select
                value={estClass}
                onChange={(e) => setEstClass(e.target.value)}
                className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
              >
                {VEHICLE_CLASSES.map((v) => (
                  <option key={v.value} value={v.value}>
                    {v.label}
                  </option>
                ))}
              </select>
            </div>
            <input
              type="text"
              placeholder="Make & Model (e.g. Honda City)"
              value={estModel}
              onChange={(e) => setEstModel(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <div className="space-y-1">
              <p className="text-xs font-semibold text-slate-600">Select Services *</p>
              <div className="max-h-44 space-y-1 overflow-y-auto rounded-lg border border-slate-200 p-2">
                {services.map((svc) => {
                  const p = svc.prices?.find((x) => x.vehicle_class === estClass)?.price || 0
                  return (
                    <label
                      key={svc.id}
                      className="flex cursor-pointer items-center justify-between rounded px-2 py-1 text-xs hover:bg-slate-50"
                    >
                      <span className="flex items-center gap-2">
                        <input
                          type="checkbox"
                          checked={estServices.includes(svc.id)}
                          onChange={() => toggleService(svc.id)}
                        />
                        {svc.name}
                      </span>
                      <span className="font-semibold">&#8377;{Number(p).toLocaleString('en-IN')}</span>
                    </label>
                  )
                })}
              </div>
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-zinc-700">
                Discount / Extra Off (&#8377;)
              </label>
              <input
                type="number"
                min="0"
                step="0.01"
                placeholder="0.00"
                value={estDiscount}
                onChange={(e) => setEstDiscount(e.target.value)}
                className="w-full rounded-lg border border-zinc-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-zinc-700">
                Quote Notes (Optional)
              </label>
              <textarea
                rows={2}
                placeholder="e.g. Valid for 14 days, includes free inspection..."
                value={estNotes}
                onChange={(e) => setEstNotes(e.target.value)}
                className="w-full rounded-lg border border-zinc-300 px-3 py-2 text-sm"
              />
            </div>
            <button
              type="submit"
              className="w-full rounded-lg bg-yellow-400 py-2 text-sm font-bold text-zinc-950 hover:bg-yellow-300"
            >
              Generate Quote
            </button>
          </form>

          <div className="space-y-3 lg:col-span-2">
            {estimates.length === 0 ? (
              <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-400">
                No quotes created yet.
              </div>
            ) : (
              estimates.map((est) => (
                <div
                  key={est.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-xs"
                >
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-bold text-slate-900">
                        {est.estimate_number}
                      </span>
                      <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-semibold text-slate-700">
                        {est.status}
                      </span>
                    </div>
                    <p className="mt-1 text-sm text-slate-700">
                      {est.owner_name} ({est.whatsapp_number}) &bull;{' '}
                      {est.registration_number || 'Plate TBD'} ({est.vehicle_class})
                    </p>
                    <p className="mt-1 text-xs text-slate-500">
                      Services: {est.service_names?.join(', ')} &bull; Valid until {est.valid_until}
                    </p>
                  </div>
                  <div className="text-right">
                    <p className="text-lg font-bold text-slate-900">
                      &#8377;{Number(est.total_amount).toLocaleString('en-IN')}
                    </p>
                    {est.status !== 'CONVERTED' ? (
                      <button
                        type="button"
                        onClick={() => handleConvertEstimate(est)}
                        className="mt-2 inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700"
                      >
                        Convert to Job Card <ArrowRight className="h-3.5 w-3.5" />
                      </button>
                    ) : (
                      <p className="mt-1 text-xs font-semibold text-emerald-700">
                        Job: {est.converted_job_number}
                      </p>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          <form
            onSubmit={handleCreatePickup}
            className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
          >
            <h3 className="text-base font-semibold text-slate-900">Schedule Pickup / Drop</h3>
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => setPkType('PICKUP')}
                className={`rounded-lg py-2 text-xs font-bold ${
                  pkType === 'PICKUP'
                    ? 'bg-zinc-950 text-yellow-400'
                    : 'border border-zinc-300 text-zinc-700'
                }`}
              >
                Pickup
              </button>
              <button
                type="button"
                onClick={() => setPkType('DROP')}
                className={`rounded-lg py-2 text-xs font-bold ${
                  pkType === 'DROP'
                    ? 'bg-zinc-950 text-yellow-400'
                    : 'border border-zinc-300 text-zinc-700'
                }`}
              >
                Drop
              </button>
            </div>
            <input
              type="text"
              placeholder="Customer Name *"
              value={pkName}
              onChange={(e) => setPkName(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <input
              type="text"
              placeholder="Phone *"
              value={pkPhone}
              onChange={(e) => setPkPhone(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <input
              type="text"
              placeholder="Vehicle Number (e.g. KL07AB1234) *"
              value={pkPlate}
              onChange={(e) => setPkPlate(e.target.value.toUpperCase())}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm uppercase"
            />
            <input
              type="text"
              placeholder="Pickup / Drop Address *"
              value={pkAddress}
              onChange={(e) => setPkAddress(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <input
              type="datetime-local"
              value={pkWhen}
              onChange={(e) => setPkWhen(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <select
              value={pkDriver}
              onChange={(e) => setPkDriver(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            >
              <option value="">Assign Driver (Optional)</option>
              {employees.map((e) => (
                <option key={e.id} value={e.id}>
                  {e.name}
                </option>
              ))}
            </select>
            <button
              type="submit"
              className="w-full rounded-lg bg-yellow-400 py-2 text-sm font-bold text-zinc-950 hover:bg-yellow-300"
            >
              Save {pkType}
            </button>
          </form>

          <div className="space-y-3 lg:col-span-2">
            <div className="flex gap-2">
              {['ALL', 'PICKUP', 'DROP'].map((f) => (
                <button
                  key={f}
                  type="button"
                  onClick={() => setPickupFilter(f)}
                  className={`rounded-full px-3 py-1 text-xs font-bold ${
                    pickupFilter === f
                      ? 'bg-zinc-950 text-yellow-400'
                      : 'border border-zinc-300 bg-white text-zinc-700'
                  }`}
                >
                  {f}
                </button>
              ))}
            </div>
            {visiblePickups.length === 0 ? (
              <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-400">
                No pickup/drop entries.
              </div>
            ) : (
              visiblePickups.map((p) => (
                <div
                  key={p.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-xs"
                >
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="rounded bg-purple-100 px-2 py-0.5 text-xs font-bold text-purple-800">
                        {p.request_type}
                      </span>
                      <span className="font-bold text-slate-900">{p.registration_number}</span>
                      <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-700">
                        {p.status}
                      </span>
                    </div>
                    <p className="mt-1 text-sm text-slate-700">
                      {p.customer_name} ({p.phone}) &bull; {p.address}
                    </p>
                    <p className="text-xs text-slate-500">
                      Driver: {p.driver_name || 'Unassigned'} &bull;{' '}
                      {new Date(p.scheduled_at).toLocaleString()}
                    </p>
                  </div>
                  {p.status !== 'COMPLETED' && (
                    <button
                      type="button"
                      onClick={() => handleCompletePickup(p.id)}
                      className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" /> Mark Done
                    </button>
                  )}
                </div>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  )
}

