import { useEffect, useMemo, useState } from 'react'
import {
  AlertTriangle,
  Archive,
  Droplets,
  History,
  Layers,
  Package,
  Plus,
  PlusCircle,
  Wrench,
  X,
} from 'lucide-react'
import apiClient from '../api/client'
import { cachedGet, getCachedSnapshot, invalidateCache } from '../api/cache'
import { CalendarDateBar, TnjDatePicker, getTodayIso } from './TnjCalendar'
import LoadingSpinner from './LoadingSpinner'

const ITEM_CATEGORIES = [
  { id: 'ALL', label: 'All Stock' },
  { id: 'CHEMICAL_BULK', label: 'Bulk Chemicals' },
  { id: 'HIGH_VALUE_MEASURED', label: 'PPF & Ceramic' },
  { id: 'UTENSIL_TOOL', label: 'Tools & Utensils' },
]

const CATEGORY_BADGE = {
  CHEMICAL_BULK: { label: 'Bulk Chemical', cls: 'bg-blue-100 text-blue-800' },
  HIGH_VALUE_MEASURED: { label: 'High-Value PPF/Ceramic', cls: 'bg-amber-100 text-amber-900' },
  UTENSIL_TOOL: { label: 'Tool / Utensil', cls: 'bg-zinc-200 text-zinc-800' },
}

export default function InventoryPanel({ hierarchyRole = 'EMPLOYEE' }) {
  const isSuperAdmin = hierarchyRole === 'SUPER_ADMIN'
  const [items, setItems] = useState([])
  const [jobs, setJobs] = useState([])
  const [services, setServices] = useState([])
  const [movements, setMovements] = useState([])
  const [lowOnly, setLowOnly] = useState(false)
  const [categoryFilter, setCategoryFilter] = useState('ALL')
  const [stockDateFilter, setStockDateFilter] = useState('')
  const [activityDate, setActivityDate] = useState(() => getTodayIso())
  const [loading, setLoading] = useState(() => !getCachedSnapshot('/consumables/'))
  const [feedback, setFeedback] = useState(null)

  // Super Admin: Add Stock Item form
  const [showAddForm, setShowAddForm] = useState(false)
  const [newType, setNewType] = useState('CHEMICAL_BULK')
  const [newName, setNewName] = useState('')
  const [newSku, setNewSku] = useState('')
  const [newUnit, setNewUnit] = useState('ml')
  const [newSerial, setNewSerial] = useState('')
  const [newCanSize, setNewCanSize] = useState('500')
  const [newDefaultSvc, setNewDefaultSvc] = useState('')
  const [newDefaultQty, setNewDefaultQty] = useState('')
  const [newStock, setNewStock] = useState('')
  const [newReorder, setNewReorder] = useState('')
  const [newCost, setNewCost] = useState('')
  const [creatingItem, setCreatingItem] = useState(false)

  // Staff / Owner: Log usage form
  const [selectedItemId, setSelectedItemId] = useState('')
  const [selectedJobId, setSelectedJobId] = useState('')
  const [qtyUsed, setQtyUsed] = useState('')
  const [usageNotes, setUsageNotes] = useState('')

  // Damaged tool modal state
  const [damageItem, setDamageItem] = useState(null)
  const [damageQty, setDamageQty] = useState('1')
  const [damageReason, setDamageReason] = useState('')

  const loadData = async (force = false) => {
    const moveUrl = stockDateFilter ? `/stock-movements/?date=${stockDateFilter}` : '/stock-movements/'
    const cachedItems = getCachedSnapshot('/consumables/')
    if (!cachedItems && items.length === 0) setLoading(true)
    try {
      const [itemData, jobData, svcData, moveData] = await Promise.all([
        cachedGet('/consumables/', { ttlMs: 15000, force, onUpdate: (d) => setItems(d?.results || d || []) }),
        cachedGet('/jobs/', { ttlMs: 15000, force, onUpdate: (d) => setJobs(d?.results || d || []) }),
        cachedGet('/services/', { ttlMs: 300000, onUpdate: (d) => setServices(d || []) }),
        cachedGet(moveUrl, { ttlMs: 15000, force, onUpdate: (d) => setMovements(d?.results || d || []) }),
      ])
      const itemList = itemData?.results || itemData || []
      const jobList = jobData?.results || jobData || []
      setItems(itemList)
      setJobs(jobList)
      setServices(svcData || [])
      setMovements(moveData?.results || moveData || [])

      const usableItems = itemList.filter((i) => i.item_type !== 'UTENSIL_TOOL')
      if ((!selectedItemId || !usableItems.some((i) => String(i.id) === selectedItemId)) && usableItems[0]) {
        setSelectedItemId(String(usableItems[0].id))
      }
      if (!selectedJobId && jobList[0]) setSelectedJobId(String(jobList[0].id))
    } catch {
      if (!cachedItems) setFeedback({ type: 'error', text: 'Could not load stock items.' })
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadData(false)
  }, [stockDateFilter])

  const visibleItems = useMemo(() => {
    return items.filter((item) => {
      if (categoryFilter !== 'ALL' && item.item_type !== categoryFilter) return false
      if (lowOnly && !item.is_low_stock) return false
      return true
    })
  }, [items, categoryFilter, lowOnly])

  const consumableOnlyItems = useMemo(
    () => items.filter((i) => i.item_type !== 'UTENSIL_TOOL'),
    [items]
  )
  const lowStockCount = useMemo(
    () => items.filter((i) => i.is_low_stock).length,
    [items]
  )

  const handleCreateItem = async (e) => {
    e.preventDefault()
    if (!newName.trim() || !newSku.trim()) return
    setCreatingItem(true)
    setFeedback(null)
    try {
      const created = await apiClient.post('/consumables/', {
        item_type: newType,
        name: newName.trim(),
        sku: newSku.trim().toUpperCase(),
        unit: newUnit,
        serial_or_batch: newSerial.trim(),
        can_size: newType === 'CHEMICAL_BULK' ? Number(newCanSize || 0).toFixed(2) : '0.00',
        default_service: newDefaultSvc ? Number(newDefaultSvc) : null,
        default_usage_per_job: Number(newDefaultQty || 0).toFixed(2),
        current_stock: Number(newStock || 0).toFixed(2),
        reorder_threshold: Number(newReorder || 0).toFixed(2),
        cost_per_unit: Number(newCost || 0).toFixed(2),
        activity_date: activityDate || getTodayIso(),
      })
      setNewName('')
      setNewSku('')
      setNewSerial('')
      setNewStock('')
      setNewReorder('')
      setNewCost('')
      setShowAddForm(false)
      setFeedback({ type: 'success', text: `Added "${created.data?.name || 'item'}" to stock.` })
      invalidateCache(['/consumables/', '/stock-movements/', '/dashboard/home/'])
      loadData(true)
    } catch (err) {
      const detail = err.response?.data
      setFeedback({
        type: 'error',
        text: detail?.sku?.[0] || detail?.detail || 'Could not add item. Check unique SKU.',
      })
    } finally {
      setCreatingItem(false)
    }
  }

  const handleRestock = async (item) => {
    const qty = window.prompt(`Add stock to ${item.name} (${item.unit}):`, '10')
    if (!qty || Number(qty) <= 0) return
    const reason = window.prompt('Restock note (optional):', 'New purchase received') || 'Restocked'
    try {
      await apiClient.post(`/consumables/${item.id}/restock/`, {
        quantity_added: Number(qty).toFixed(2),
        reason,
        activity_date: activityDate || getTodayIso(),
      })
      setFeedback({ type: 'success', text: `Restocked ${item.name} (+${qty} ${item.unit}).` })
      invalidateCache(['/consumables/', '/stock-movements/', '/dashboard/home/'])
      loadData(true)
    } catch (err) {
      setFeedback({ type: 'error', text: err.response?.data?.detail || 'Restock failed.' })
    }
  }

  const handleOpenCan = async (item) => {
    setFeedback(null)
    try {
      await apiClient.post(`/consumables/${item.id}/open-can/`, {
        job_card_id: selectedJobId ? Number(selectedJobId) : null,
        reason: `Opened new ${item.can_size > 0 ? `${item.can_size} ${item.unit}` : 'can'} for shop floor`,
        activity_date: activityDate || getTodayIso(),
      })
      setFeedback({
        type: 'success',
        text: `Logged "Opened New Can" for ${item.name}.`,
      })
      invalidateCache(['/consumables/', '/stock-movements/', '/dashboard/home/'])
      loadData(true)
    } catch (err) {
      const d = err.response?.data?.detail
      setFeedback({ type: 'error', text: Array.isArray(d) ? d.join(', ') : d || 'Failed.' })
    }
  }

  const handleSubmitDamagedTool = async (e) => {
    e.preventDefault()
    if (!damageItem || !damageQty || !damageReason.trim()) return
    setFeedback(null)
    try {
      await apiClient.post(`/consumables/${damageItem.id}/report-damaged/`, {
        quantity_damaged: Number(damageQty).toFixed(2),
        reason: damageReason.trim(),
        activity_date: activityDate || getTodayIso(),
      })
      setFeedback({
        type: 'success',
        text: `Marked ${damageQty} ${damageItem.unit} of ${damageItem.name} as damaged/worn out.`,
      })
      setDamageItem(null)
      setDamageQty('1')
      setDamageReason('')
      invalidateCache(['/consumables/', '/stock-movements/', '/dashboard/home/'])
      loadData(true)
    } catch (err) {
      const d = err.response?.data?.detail
      setFeedback({ type: 'error', text: Array.isArray(d) ? d.join(', ') : d || 'Failed to update tool count.' })
    }
  }

  const handleSoftDeleteItem = async (item) => {
    if (!window.confirm(`Hide "${item.name}" from active stock? (Super Admins can restore it later from Records & Vault.)`)) {
      return
    }
    try {
      await apiClient.delete(`/consumables/${item.id}/`)
      setFeedback({ type: 'success', text: `Moved "${item.name}" to Soft-Deleted Archive.` })
      invalidateCache(['/consumables/', '/dashboard/home/'])
      loadData(true)
    } catch {
      setFeedback({ type: 'error', text: 'Could not remove item.' })
    }
  }

  const handleLogUsage = async (e) => {
    e.preventDefault()
    if (!selectedItemId || !selectedJobId || !qtyUsed) return
    setFeedback(null)
    try {
      await apiClient.post('/consumables/log-usage/', {
        consumable_id: Number(selectedItemId),
        job_card_id: Number(selectedJobId),
        quantity_used: Number(qtyUsed).toFixed(2),
        notes: usageNotes.trim(),
        activity_date: activityDate || getTodayIso(),
      })
      setQtyUsed('')
      setUsageNotes('')
      setFeedback({ type: 'success', text: 'Material usage logged & deducted from stock.' })
      invalidateCache(['/consumables/', '/stock-movements/', '/dashboard/home/'])
      loadData(true)
    } catch (err) {
      const detail = err.response?.data?.detail
      setFeedback({
        type: 'error',
        text: Array.isArray(detail) ? detail.join(', ') : detail || 'Failed to log usage.',
      })
    }
  }

  return (
    <div className="space-y-6">
      {lowStockCount > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-rose-300 bg-rose-50 px-4 py-3 text-sm font-semibold text-rose-900">
          <span className="flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 text-rose-600" />
            Low-Stock Alert: {lowStockCount} item(s) at or below reorder level!
          </span>
          <button
            type="button"
            onClick={() => setLowOnly((v) => !v)}
            className="rounded-lg bg-rose-700 px-3 py-1 text-xs font-bold text-white"
          >
            {lowOnly ? 'Show All' : 'View Low Stock'}
          </button>
        </div>
      )}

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

      <div className="grid gap-6 lg:grid-cols-3">
        {/* 3-Mode Inventory List */}
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-2">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="flex items-center gap-2 text-lg font-semibold text-slate-900">
                <Package className="h-5 w-5 text-yellow-500" />
                3-Mode Stock &amp; Utensils
              </h2>
              <p className="text-xs text-slate-500">
                Bulk Liquids, PPF Rolls / Ceramic Vials, and Microfiber / Polishing Tools.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <label className="flex items-center gap-1.5 text-xs font-medium text-slate-700">
                <input
                  type="checkbox"
                  checked={lowOnly}
                  onChange={(e) => setLowOnly(e.target.checked)}
                  className="h-4 w-4 rounded border-slate-300 text-zinc-950"
                />
                Low-Stock Only
              </label>
              {isSuperAdmin && (
                <button
                  type="button"
                  onClick={() => setShowAddForm((prev) => !prev)}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-zinc-950 px-3 py-1.5 text-xs font-bold text-yellow-400 hover:bg-zinc-800"
                >
                  {showAddForm ? <X className="h-3.5 w-3.5" /> : <Plus className="h-3.5 w-3.5" />}
                  {showAddForm ? 'Close' : '+ Add Stock Item'}
                </button>
              )}
            </div>
          </div>

          {/* Category Filter Tabs */}
          <div className="mb-4 flex flex-wrap gap-1.5">
            {ITEM_CATEGORIES.map((cat) => (
              <button
                key={cat.id}
                type="button"
                onClick={() => setCategoryFilter(cat.id)}
                className={`rounded-full px-3 py-1 text-xs font-bold ${
                  categoryFilter === cat.id
                    ? 'bg-zinc-950 text-yellow-400'
                    : 'border border-zinc-300 bg-white text-zinc-700 hover:bg-zinc-50'
                }`}
              >
                {cat.label}
              </button>
            ))}
          </div>

          {isSuperAdmin && showAddForm && (
            <form
              onSubmit={handleCreateItem}
              className="mb-4 grid gap-3 rounded-xl border border-yellow-300 bg-yellow-50/70 p-4 sm:grid-cols-3"
            >
              <div>
                <label className="mb-1 block text-xs font-semibold text-zinc-800">Category *</label>
                <select
                  value={newType}
                  onChange={(e) => {
                    const t = e.target.value
                    setNewType(t)
                    if (t === 'CHEMICAL_BULK') setNewUnit('ml')
                    else if (t === 'HIGH_VALUE_MEASURED') setNewUnit('sqft')
                    else setNewUnit('pcs')
                  }}
                  className="w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-sm"
                >
                  <option value="CHEMICAL_BULK">Bulk Chemical / Liquid</option>
                  <option value="HIGH_VALUE_MEASURED">PPF Roll / Ceramic Vial</option>
                  <option value="UTENSIL_TOOL">Tool / Utensil</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-zinc-800">Item Name *</label>
                <input
                  required
                  type="text"
                  placeholder="e.g. Snow Foam / Microfiber"
                  value={newName}
                  onChange={(e) => setNewName(e.target.value)}
                  className="w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-zinc-800">SKU Code *</label>
                <input
                  required
                  type="text"
                  placeholder="e.g. CHEM-01"
                  value={newSku}
                  onChange={(e) => setNewSku(e.target.value)}
                  className="w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-sm uppercase"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-zinc-800">Unit</label>
                <select
                  value={newUnit}
                  onChange={(e) => setNewUnit(e.target.value)}
                  className="w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-sm"
                >
                  <option value="ml">ml</option>
                  <option value="L">L</option>
                  <option value="sqft">sq ft</option>
                  <option value="bottle">bottle</option>
                  <option value="pcs">pcs</option>
                </select>
              </div>
              {newType === 'CHEMICAL_BULK' && (
                <div>
                  <label className="mb-1 block text-xs font-semibold text-zinc-800">
                    Can / Pack Size
                  </label>
                  <input
                    type="number"
                    step="0.01"
                    min="0"
                    value={newCanSize}
                    onChange={(e) => setNewCanSize(e.target.value)}
                    className="w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-sm"
                  />
                </div>
              )}
              {newType === 'HIGH_VALUE_MEASURED' && (
                <div>
                  <label className="mb-1 block text-xs font-semibold text-zinc-800">
                    Roll / Vial Serial No.
                  </label>
                  <input
                    type="text"
                    placeholder="e.g. PPF-BATCH-09"
                    value={newSerial}
                    onChange={(e) => setNewSerial(e.target.value)}
                    className="w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-sm"
                  />
                </div>
              )}
              <div>
                <label className="mb-1 block text-xs font-semibold text-zinc-800">Opening Stock *</label>
                <input
                  required
                  type="number"
                  step="0.01"
                  min="0"
                  value={newStock}
                  onChange={(e) => setNewStock(e.target.value)}
                  className="w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-zinc-800">Alert Level *</label>
                <input
                  required
                  type="number"
                  step="0.01"
                  min="0"
                  value={newReorder}
                  onChange={(e) => setNewReorder(e.target.value)}
                  className="w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-zinc-800">Cost/Unit (&#8377;)</label>
                <input
                  required
                  type="number"
                  step="0.01"
                  min="0"
                  value={newCost}
                  onChange={(e) => setNewCost(e.target.value)}
                  className="w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-zinc-800">
                  Link Service (Optional)
                </label>
                <select
                  value={newDefaultSvc}
                  onChange={(e) => setNewDefaultSvc(e.target.value)}
                  className="w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-sm"
                >
                  <option value="">None</option>
                  {services.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-zinc-800">
                  Default Qty / Job
                </label>
                <input
                  type="number"
                  step="0.01"
                  min="0"
                  placeholder="Optional"
                  value={newDefaultQty}
                  onChange={(e) => setNewDefaultQty(e.target.value)}
                  className="w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-sm"
                />
              </div>
              <TnjDatePicker
                compact
                label="Opening Date"
                value={activityDate}
                onChange={(d) => setActivityDate(d || getTodayIso())}
              />
              <div className="flex items-end">
                <button
                  type="submit"
                  disabled={creatingItem}
                  className="w-full rounded-lg bg-yellow-400 px-4 py-2 text-sm font-bold text-zinc-950 hover:bg-yellow-300 disabled:opacity-60"
                >
                  {creatingItem ? 'Saving...' : 'Save Item'}
                </button>
              </div>
            </form>
          )}

          {loading && items.length === 0 ? (
            <LoadingSpinner label="Loading stock items..." />
          ) : visibleItems.length === 0 ? (
            <div className="rounded-xl border border-dashed border-zinc-300 bg-zinc-50 p-6 text-center">
              <p className="text-sm font-medium text-zinc-600">
                {lowOnly ? 'No low-stock items right now.' : 'No stock items in this category yet.'}
              </p>
              {isSuperAdmin && !lowOnly && !showAddForm && (
                <button
                  type="button"
                  onClick={() => setShowAddForm(true)}
                  className="mt-3 inline-flex items-center gap-1.5 rounded-lg bg-yellow-400 px-3.5 py-2 text-xs font-bold text-zinc-950 hover:bg-yellow-300"
                >
                  <Plus className="h-3.5 w-3.5" /> + Add Stock Item
                </button>
              )}
            </div>
          ) : (
            <div className="space-y-3">
              {visibleItems.map((item) => {
                const badge = CATEGORY_BADGE[item.item_type] || CATEGORY_BADGE.CHEMICAL_BULK
                return (
                  <div
                    key={item.id}
                    className={`flex flex-wrap items-center justify-between gap-3 rounded-xl border p-3.5 ${
                      item.is_low_stock
                        ? 'border-rose-300 bg-rose-50/40'
                        : 'border-zinc-200 bg-zinc-50/60'
                    }`}
                  >
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <p className="text-sm font-bold text-zinc-950">{item.name}</p>
                        <span className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${badge.cls}`}>
                          {badge.label}
                        </span>
                        {item.serial_or_batch && (
                          <span className="rounded bg-zinc-900 px-2 py-0.5 font-mono text-[10px] text-yellow-400">
                            {item.serial_or_batch}
                          </span>
                        )}
                      </div>
                      <p className="mt-0.5 text-xs text-zinc-500">
                        {item.sku} &bull; Alert at {item.reorder_threshold} {item.unit} &bull; &#8377;
                        {Number(item.cost_per_unit).toLocaleString('en-IN')}/{item.unit}
                      </p>
                      <p
                        className={`mt-1 inline-flex items-center gap-1 text-xs font-extrabold ${
                          item.is_low_stock ? 'text-rose-700' : 'text-zinc-900'
                        }`}
                      >
                        {item.is_low_stock && <AlertTriangle className="h-3.5 w-3.5" />}
                        Available: {item.current_stock} {item.unit}
                      </p>
                    </div>

                    <div className="flex flex-wrap items-center gap-1.5">
                      {item.item_type === 'CHEMICAL_BULK' && (
                        <button
                          type="button"
                          onClick={() => handleOpenCan(item)}
                          className="inline-flex items-center gap-1 rounded-lg bg-yellow-400 px-2.5 py-1.5 text-xs font-bold text-zinc-950 hover:bg-yellow-300"
                        >
                          <Droplets className="h-3.5 w-3.5" />
                          Opened Can ({item.can_size > 0 ? item.can_size : 1} {item.unit})
                        </button>
                      )}
                      {item.item_type === 'UTENSIL_TOOL' && (
                        <button
                          type="button"
                          onClick={() => {
                            setDamageItem(item)
                            setDamageQty('1')
                            setDamageReason('')
                          }}
                          className="inline-flex items-center gap-1 rounded-lg border border-rose-300 bg-white px-2.5 py-1.5 text-xs font-bold text-rose-700 hover:bg-rose-50"
                        >
                          - Damaged / Worn Out
                        </button>
                      )}
                      {isSuperAdmin && (
                        <>
                          <button
                            type="button"
                            onClick={() => handleRestock(item)}
                            className="inline-flex items-center gap-1 rounded-lg bg-zinc-950 px-2.5 py-1.5 text-xs font-bold text-yellow-400 hover:bg-zinc-800"
                          >
                            <PlusCircle className="h-3.5 w-3.5" /> Restock
                          </button>
                          <button
                            type="button"
                            onClick={() => handleSoftDeleteItem(item)}
                            title="Soft-remove item"
                            className="rounded-lg border border-zinc-300 p-1.5 text-zinc-500 hover:border-rose-300 hover:text-rose-600"
                          >
                            <Archive className="h-3.5 w-3.5" />
                          </button>
                        </>
                      )}
                    </div>
                  </div>
                )
              })}
            </div>
          )}
        </section>

        {/* Log Job Usage Form (Allowed for any authorized Staff + Owners) */}
        <div className="space-y-4">
          <form
            onSubmit={handleLogUsage}
            className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
          >
            <h3 className="flex items-center gap-2 text-base font-bold text-zinc-950">
              <Wrench className="h-4 w-4 text-yellow-500" />
              Log Material Usage on Job
            </h3>
            <p className="text-xs text-zinc-500">
              Deducts chemicals, PPF sq ft, or Ceramic bottles directly against a vehicle Job Card.
            </p>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">
                Chemical / PPF / Ceramic
              </label>
              <select
                value={selectedItemId}
                onChange={(e) => setSelectedItemId(e.target.value)}
                disabled={loading || consumableOnlyItems.length === 0}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-zinc-50"
              >
                {loading ? (
                  <option value="">Loading...</option>
                ) : consumableOnlyItems.length === 0 ? (
                  <option value="">No chemicals/PPF yet</option>
                ) : (
                  consumableOnlyItems.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.name} ({item.current_stock} {item.unit})
                    </option>
                  ))
                )}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">
                Job Card / Vehicle Plate
              </label>
              <select
                value={selectedJobId}
                onChange={(e) => setSelectedJobId(e.target.value)}
                disabled={loading || jobs.length === 0}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-zinc-50"
              >
                {loading ? (
                  <option value="">Loading...</option>
                ) : jobs.length === 0 ? (
                  <option value="">No Job Cards yet</option>
                ) : (
                  jobs.map((j) => (
                    <option key={j.id} value={j.id}>
                      {j.vehicle_detail?.registration_number} ({j.job_number})
                    </option>
                  ))
                )}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">
                Quantity Used
              </label>
              <input
                type="number"
                step="0.01"
                min="0.01"
                placeholder="e.g. 45"
                value={qtyUsed}
                onChange={(e) => setQtyUsed(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <TnjDatePicker
              label="Stock Activity Date"
              value={activityDate}
              onChange={(d) => setActivityDate(d || getTodayIso())}
            />
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">
                Note (Optional)
              </label>
              <input
                type="text"
                placeholder="e.g. Bonnet PPF + front bumper"
                value={usageNotes}
                onChange={(e) => setUsageNotes(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <button
              type="submit"
              disabled={jobs.length === 0 || consumableOnlyItems.length === 0}
              className="w-full rounded-lg bg-yellow-400 py-2 text-sm font-bold text-zinc-950 hover:bg-yellow-300 disabled:opacity-50"
            >
              Deduct from Stock
            </button>
          </form>

          {/* Immutable Audit History */}
          <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <h4 className="flex items-center gap-1.5 text-sm font-bold text-zinc-950">
              <History className="h-4 w-4 text-yellow-500" />
              Immutable Stock Movement Log
            </h4>
            <TnjDatePicker
              compact
              clearable
              placeholder="Filter logs by date (All Dates)"
              value={stockDateFilter}
              onChange={setStockDateFilter}
            />
            <div className="max-h-72 space-y-2 overflow-y-auto pr-1 text-xs">
              {movements.length === 0 ? (
                <p className="text-slate-400">No stock movements logged yet.</p>
              ) : (
                movements.slice(0, 15).map((m) => (
                  <div
                    key={m.id}
                    className="rounded-lg border border-zinc-100 bg-zinc-50 px-2.5 py-2"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-bold text-zinc-900">{m.item_name}</span>
                      <span
                        className={`rounded px-1.5 py-0.5 text-[10px] font-bold ${
                          m.change_type === 'IN'
                            ? 'bg-emerald-100 text-emerald-800'
                            : m.change_type === 'DAMAGED'
                              ? 'bg-rose-100 text-rose-800'
                              : 'bg-amber-100 text-amber-800'
                        }`}
                      >
                        {m.change_type} ({Number(m.quantity_change) > 0 ? '+' : ''}
                        {m.quantity_change} {m.unit})
                      </span>
                    </div>
                    <p className="mt-0.5 text-[11px] text-zinc-600">
                      {m.vehicle_plate ? `${m.vehicle_plate} • ` : ''}
                      {m.reason || 'Stock event'}
                    </p>
                    <p className="mt-0.5 text-[10px] text-zinc-400">
                      {m.activity_date || new Date(m.created_at).toLocaleDateString('en-IN')} &bull; By{' '}
                      {m.performed_by_name}
                    </p>
                  </div>
                ))
              )}
            </div>
          </section>
        </div>
      </div>

      {/* Report Damaged Tool Modal */}
      {damageItem && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-zinc-950/70 p-4">
          <form
            onSubmit={handleSubmitDamagedTool}
            className="w-full max-w-md space-y-3 rounded-xl bg-white p-5 shadow-xl"
          >
            <h3 className="flex items-center gap-2 text-base font-bold text-zinc-950">
              <Layers className="h-4 w-4 text-rose-600" />
              Mark Damaged / Worn Out: {damageItem.name}
            </h3>
            <p className="text-xs text-zinc-500">
              Available count: {damageItem.current_stock} {damageItem.unit}
            </p>
            <div>
              <label className="mb-1 block text-xs font-semibold text-zinc-700">
                Quantity Damaged / Worn Out *
              </label>
              <input
                required
                type="number"
                step="0.01"
                min="0.01"
                value={damageQty}
                onChange={(e) => setDamageQty(e.target.value)}
                className="w-full rounded-lg border border-zinc-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-zinc-700">
                Mandatory Reason *
              </label>
              <input
                required
                type="text"
                placeholder="e.g. Pad tore during heavy cut polishing"
                value={damageReason}
                onChange={(e) => setDamageReason(e.target.value)}
                className="w-full rounded-lg border border-zinc-300 px-3 py-2 text-sm"
              />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setDamageItem(null)}
                className="rounded-lg border border-zinc-300 px-4 py-2 text-xs font-bold text-zinc-700"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="rounded-lg bg-rose-600 px-4 py-2 text-xs font-bold text-white hover:bg-rose-700"
              >
                Confirm Deduction
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  )
}
