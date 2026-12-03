import { useEffect, useMemo, useState } from 'react'
import { Bike, Car, CheckCircle2, Globe, RotateCcw, SlidersHorizontal, Sparkles } from 'lucide-react'
import apiClient from '../api/client'

export const VEHICLE_CLASSES = [
  { value: 'HATCHBACK', label: 'Hatchback' },
  { value: 'SEDAN', label: 'Sedan' },
  { value: 'COMPACT_SUV', label: 'Compact SUV' },
  { value: 'FULL_SUV', label: 'Full SUV / MUV' },
  { value: 'LUXURY', label: 'Luxury / Exotic' },
  { value: 'BIKE', label: 'Bike / Scooter' },
  { value: 'SUPERBIKE', label: 'Superbike / Cruiser' },
]

let cachedCatalog = null

export default function VehicleSelector({
  makeModel,
  vehicleClass,
  onChangeMakeModel,
  onChangeVehicleClass,
  compact = false,
}) {
  const [catalog, setCatalog] = useState(cachedCatalog)
  const [vehicleType, setVehicleType] = useState('ALL')
  const [selectedBrand, setSelectedBrand] = useState('')
  const [customBrand, setCustomBrand] = useState('')
  const [isCustomBrand, setIsCustomBrand] = useState(false)

  const [selectedModel, setSelectedModel] = useState('')
  const [customModel, setCustomModel] = useState('')
  const [isCustomModel, setIsCustomModel] = useState(false)

  const [liveModelsByBrand, setLiveModelsByBrand] = useState({})
  const [fetchingLive, setFetchingLive] = useState(false)
  const [classifying, setClassifying] = useState(false)
  const [autoDetectedClass, setAutoDetectedClass] = useState(null)
  const [classificationSource, setClassificationSource] = useState(null)
  const [manualOverride, setManualOverride] = useState(false)

  useEffect(() => {
    if (cachedCatalog) {
      setCatalog(cachedCatalog)
      return
    }
    apiClient
      .get('/vehicles/catalog/')
      .then((res) => {
        cachedCatalog = res.data
        setCatalog(res.data)
      })
      .catch(() => {})
  }, [])

  // Sync brand/model UI if parent pre-fills makeModel (e.g. from plate autocomplete or lead)
  useEffect(() => {
    if (!makeModel || !catalog?.brands) {
      if (!makeModel) {
        setSelectedBrand('')
        setCustomBrand('')
        setIsCustomBrand(false)
        setSelectedModel('')
        setCustomModel('')
        setIsCustomModel(false)
        setAutoDetectedClass(null)
        setManualOverride(false)
      }
      return
    }

    const lower = makeModel.trim().toLowerCase()
    const matchedBrand = [...catalog.brands]
      .sort((a, b) => b.brand.length - a.brand.length)
      .find((b) => lower === b.brand.toLowerCase() || lower.startsWith(`${b.brand.toLowerCase()} `))

    if (matchedBrand) {
      setIsCustomBrand(false)
      setSelectedBrand(matchedBrand.brand)
      const rest = makeModel.trim().slice(matchedBrand.brand.length).trim()
      const knownMod = matchedBrand.models.find((m) => m.name.toLowerCase() === rest.toLowerCase())
      if (knownMod) {
        setIsCustomModel(false)
        setSelectedModel(knownMod.name)
        setAutoDetectedClass(knownMod.vehicle_class)
        setClassificationSource('CATALOG')
        setManualOverride(vehicleClass !== knownMod.vehicle_class)
      } else if (rest) {
        setIsCustomModel(true)
        setCustomModel(rest)
      }
    }
  }, [makeModel, catalog])

  const filteredBrands = useMemo(() => {
    const list = catalog?.brands || []
    if (vehicleType === 'ALL') return list
    return list.filter((b) => b.vehicle_type === vehicleType)
  }, [catalog, vehicleType])

  const activeBrandObj = useMemo(() => {
    if (isCustomBrand) return null
    return (catalog?.brands || []).find((b) => b.brand === selectedBrand) || null
  }, [catalog, selectedBrand, isCustomBrand])

  const modelOptions = useMemo(() => {
    const brandName = isCustomBrand ? customBrand.trim() : selectedBrand
    if (!brandName) return []
    if (liveModelsByBrand[brandName]) {
      return liveModelsByBrand[brandName]
    }
    return activeBrandObj?.models || []
  }, [isCustomBrand, customBrand, selectedBrand, activeBrandObj, liveModelsByBrand])

  const runLiveClassify = async (brandText, modelText) => {
    if (!brandText && !modelText) return
    setClassifying(true)
    try {
      const res = await apiClient.get('/vehicles/classify/', {
        params: { brand: brandText, model: modelText, fetch_live: 1 },
      })
      const data = res.data
      if (data?.vehicle_class) {
        setAutoDetectedClass(data.vehicle_class)
        setClassificationSource(data.source || 'CATALOG')
        setManualOverride(false)
        onChangeVehicleClass(data.vehicle_class)
      }
      if (data?.make_model) {
        onChangeMakeModel(data.make_model)
      }
    } catch {
      // Keep user's current class if classify call fails
    } finally {
      setClassifying(false)
    }
  }

  const handleFetchBrandModelsLive = async () => {
    const targetBrand = (isCustomBrand ? customBrand : selectedBrand).trim()
    if (!targetBrand) return
    setFetchingLive(true)
    try {
      const res = await apiClient.get('/vehicles/catalog/', {
        params: { brand: targetBrand, fetch_live: 1 },
      })
      if (Array.isArray(res.data?.models) && res.data.models.length > 0) {
        setLiveModelsByBrand((prev) => ({
          ...prev,
          [targetBrand]: res.data.models,
        }))
      }
    } catch {
      // Offline / domain blocked gracefully ignored
    } finally {
      setFetchingLive(false)
    }
  }

  const handleBrandSelect = (val) => {
    if (val === '__CUSTOM__') {
      setIsCustomBrand(true)
      setSelectedBrand('')
      setSelectedModel('')
      setIsCustomModel(true)
      setAutoDetectedClass(null)
      return
    }
    setIsCustomBrand(false)
    setCustomBrand('')
    setSelectedBrand(val)
    setSelectedModel('')
    setCustomModel('')
    setIsCustomModel(false)

    const found = (catalog?.brands || []).find((b) => b.brand === val)
    if (found) {
      setAutoDetectedClass(found.default_class)
      setClassificationSource('CATALOG')
      setManualOverride(false)
      onChangeVehicleClass(found.default_class)
      onChangeMakeModel(val)
    }
  }

  const handleModelSelect = (val) => {
    const brandName = isCustomBrand ? customBrand.trim() : selectedBrand
    if (val === '__CUSTOM__') {
      setIsCustomModel(true)
      setSelectedModel('')
      return
    }
    setIsCustomModel(false)
    setCustomModel('')
    setSelectedModel(val)

    const match = modelOptions.find((m) => m.name === val)
    const combined = [brandName, val].filter(Boolean).join(' ')
    onChangeMakeModel(combined)
    if (match?.vehicle_class) {
      setAutoDetectedClass(match.vehicle_class)
      setClassificationSource(liveModelsByBrand[brandName] ? 'NHTSA_LIVE' : 'CATALOG')
      setManualOverride(false)
      onChangeVehicleClass(match.vehicle_class)
    } else {
      runLiveClassify(brandName, val)
    }
  }

  const handleManualClassChange = (newClass) => {
    onChangeVehicleClass(newClass)
    if (autoDetectedClass && newClass !== autoDetectedClass) {
      setManualOverride(true)
    } else {
      setManualOverride(false)
    }
  }

  const classLabel = (code) => VEHICLE_CLASSES.find((v) => v.value === code)?.label || code

  return (
    <div className="space-y-3 rounded-xl border border-zinc-200 bg-zinc-50/70 p-3.5 sm:col-span-2 lg:col-span-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wide text-zinc-700">
          <Sparkles className="h-3.5 w-3.5 text-yellow-500" />
          Vehicle Brand, Model &amp; Auto-Class
        </span>
        <div className="inline-flex rounded-lg border border-zinc-300 bg-white p-0.5 text-[11px] font-bold">
          {[
            { id: 'ALL', label: 'All' },
            { id: 'CAR', label: 'Cars', icon: Car },
            { id: 'BIKE', label: 'Bikes', icon: Bike },
          ].map((t) => {
            const Icon = t.icon
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => setVehicleType(t.id)}
                className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 transition ${
                  vehicleType === t.id
                    ? 'bg-zinc-950 text-yellow-400'
                    : 'text-zinc-600 hover:text-zinc-950'
                }`}
              >
                {Icon && <Icon className="h-3 w-3" />}
                {t.label}
              </button>
            )
          })}
        </div>
      </div>

      <div className={`grid gap-3 ${compact ? 'sm:grid-cols-2' : 'sm:grid-cols-3'}`}>
        {/* Brand Selector */}
        <div>
          <label className="mb-1 block text-xs font-medium text-zinc-600">
            1. Brand (Car / Bike)
          </label>
          {!isCustomBrand ? (
            <select
              value={selectedBrand}
              onChange={(e) => handleBrandSelect(e.target.value)}
              className="w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-sm text-zinc-900 focus:border-zinc-950 focus:outline-none"
            >
              <option value="">-- Select Brand ({filteredBrands.length}) --</option>
              {filteredBrands.map((b) => (
                <option key={b.brand} value={b.brand}>
                  {b.brand} ({b.vehicle_type === 'BIKE' ? 'Bike' : 'Car'})
                </option>
              ))}
              <option value="__CUSTOM__">+ Other / Type Brand Manually</option>
            </select>
          ) : (
            <div className="flex gap-1.5">
              <input
                type="text"
                value={customBrand}
                onChange={(e) => {
                  setCustomBrand(e.target.value)
                  onChangeMakeModel([e.target.value, customModel].filter(Boolean).join(' '))
                }}
                placeholder="Type any brand (e.g. Rivian)"
                className="w-full rounded-lg border border-zinc-300 bg-white px-2.5 py-2 text-sm focus:border-zinc-950 focus:outline-none"
              />
              <button
                type="button"
                onClick={handleFetchBrandModelsLive}
                disabled={fetchingLive || !customBrand.trim()}
                title="Fetch models online"
                className="shrink-0 rounded-lg bg-zinc-950 px-2.5 py-1 text-xs font-bold text-yellow-400 disabled:opacity-50"
              >
                {fetchingLive ? '...' : 'Fetch'}
              </button>
              <button
                type="button"
                onClick={() => {
                  setIsCustomBrand(false)
                  setCustomBrand('')
                }}
                className="shrink-0 rounded-lg border border-zinc-300 bg-white px-2 text-xs font-semibold text-zinc-600"
              >
                List
              </button>
            </div>
          )}
        </div>

        {/* Model Selector */}
        <div>
          <label className="mb-1 flex items-center justify-between text-xs font-medium text-zinc-600">
            <span>2. Model</span>
            {(selectedBrand || customBrand.trim()) && (
              <button
                type="button"
                onClick={handleFetchBrandModelsLive}
                disabled={fetchingLive}
                className="inline-flex items-center gap-1 text-[10px] font-bold text-zinc-700 hover:text-zinc-950"
              >
                <Globe className="h-3 w-3 text-yellow-600" />
                {fetchingLive ? 'Fetching...' : 'Fetch All Online'}
              </button>
            )}
          </label>
          {!isCustomModel && modelOptions.length > 0 ? (
            <select
              value={selectedModel}
              onChange={(e) => handleModelSelect(e.target.value)}
              className="w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-sm text-zinc-900 focus:border-zinc-950 focus:outline-none"
            >
              <option value="">-- Select Model ({modelOptions.length}) --</option>
              {modelOptions.map((m) => (
                <option key={m.name} value={m.name}>
                  {m.name} ({m.vehicle_class_label})
                </option>
              ))}
              <option value="__CUSTOM__">+ Type Custom Model</option>
            </select>
          ) : (
            <div className="flex gap-1.5">
              <input
                type="text"
                value={isCustomModel ? customModel : makeModel}
                onChange={(e) => {
                  const val = e.target.value
                  if (isCustomModel) {
                    setCustomModel(val)
                    const brandName = isCustomBrand ? customBrand.trim() : selectedBrand
                    onChangeMakeModel([brandName, val].filter(Boolean).join(' '))
                  } else {
                    onChangeMakeModel(val)
                  }
                }}
                onBlur={() => {
                  const brandName = isCustomBrand ? customBrand.trim() : selectedBrand
                  const modName = isCustomModel ? customModel.trim() : ''
                  if (brandName || modName || makeModel) {
                    runLiveClassify(brandName, modName || makeModel)
                  }
                }}
                placeholder={
                  selectedBrand ? `Type ${selectedBrand} model...` : 'Or type Make & Model'
                }
                className="w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-sm focus:border-zinc-950 focus:outline-none"
              />
              <button
                type="button"
                disabled={classifying}
                onClick={() => {
                  const brandName = isCustomBrand ? customBrand.trim() : selectedBrand
                  const modName = isCustomModel ? customModel.trim() : ''
                  runLiveClassify(brandName, modName || makeModel)
                }}
                className="shrink-0 rounded-lg bg-zinc-950 px-2.5 py-1 text-xs font-bold text-yellow-400 disabled:opacity-50"
              >
                {classifying ? '...' : 'Detect'}
              </button>
              {modelOptions.length > 0 && isCustomModel && (
                <button
                  type="button"
                  onClick={() => setIsCustomModel(false)}
                  className="shrink-0 rounded-lg border border-zinc-300 bg-white px-2 text-xs font-semibold text-zinc-600"
                >
                  List
                </button>
              )}
            </div>
          )}
        </div>

        {/* Vehicle Class with Manual Override */}
        <div className={compact ? 'sm:col-span-2' : ''}>
          <label className="mb-1 flex items-center justify-between text-xs font-medium text-zinc-600">
            <span>3. Vehicle Class (Pricing Tier)</span>
            {manualOverride && autoDetectedClass && (
              <button
                type="button"
                onClick={() => {
                  setManualOverride(false)
                  onChangeVehicleClass(autoDetectedClass)
                }}
                className="inline-flex items-center gap-1 text-[10px] font-bold text-amber-700 hover:underline"
              >
                <RotateCcw className="h-2.5 w-2.5" />
                Reset to {classLabel(autoDetectedClass)}
              </button>
            )}
          </label>
          <select
            value={vehicleClass}
            onChange={(e) => handleManualClassChange(e.target.value)}
            className={`w-full rounded-lg border px-3 py-2 text-sm font-semibold focus:outline-none ${
              manualOverride
                ? 'border-amber-400 bg-amber-50 text-amber-950 focus:border-amber-600'
                : 'border-zinc-300 bg-white text-zinc-950 focus:border-zinc-950'
            }`}
          >
            {VEHICLE_CLASSES.map((vc) => (
              <option key={vc.value} value={vc.value}>
                {vc.label}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Classification Status Pill */}
      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
        <div className="flex flex-wrap items-center gap-2">
          {classifying ? (
            <span className="font-medium text-zinc-600">Fetching vehicle data &amp; classifying...</span>
          ) : manualOverride ? (
            <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 px-2.5 py-0.5 font-bold text-amber-900">
              <SlidersHorizontal className="h-3 w-3" />
              Manual Override: {classLabel(vehicleClass)}
            </span>
          ) : autoDetectedClass ? (
            <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2.5 py-0.5 font-bold text-emerald-900">
              <CheckCircle2 className="h-3 w-3" />
              Auto-classified as {classLabel(autoDetectedClass)}
              {classificationSource === 'NHTSA_LIVE' ? ' (Live API)' : ''}
            </span>
          ) : (
            <span className="text-zinc-500">
              Pick any Car/Bike brand &amp; model to auto-select pricing class, or override manually.
            </span>
          )}
        </div>
        {makeModel && (
          <span className="font-semibold text-zinc-700">Selected: {makeModel}</span>
        )}
      </div>
    </div>
  )
}
