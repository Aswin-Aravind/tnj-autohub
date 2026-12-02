import { useEffect, useState } from 'react'
import { AlertTriangle, Package, Plus, PlusCircle, Wrench, X } from 'lucide-react'
import apiClient from '../api/client'
import LoadingSpinner from './LoadingSpinner'

export default function InventoryPanel() {
  const [items, setItems] = useState([])
  const [jobs, setJobs] = useState([])
  const [usages, setUsages] = useState([])
  const [lowOnly, setLowOnly] = useState(false)
  const [loading, setLoading] = useState(true)

  // Add new stock item form
  const [showAddForm, setShowAddForm] = useState(false)
  const [newName, setNewName] = useState('')
  const [newSku, setNewSku] = useState('')
  const [newUnit, setNewUnit] = useState('ml')
  const [newStock, setNewStock] = useState('')
  const [newReorder, setNewReorder] = useState('')
  const [newCost, setNewCost] = useState('')
  const [creatingItem, setCreatingItem] = useState(false)

  // Log usage form
  const [selectedItemId, setSelectedItemId] = useState('')
  const [selectedJobId, setSelectedJobId] = useState('')
  const [qtyUsed, setQtyUsed] = useState('')
  const [feedback, setFeedback] = useState(null)

  const loadData = async () => {
    setLoading(true)
    try {
      const [itemRes, jobRes, usageRes] = await Promise.all([
        apiClient.get(`/consumables/${lowOnly ? '?low_stock=true' : ''}`),
        apiClient.get('/jobs/'),
        apiClient.get('/consumable-usages/'),
      ])
      const itemList = itemRes.data?.results || itemRes.data || []
      const jobList = jobRes.data?.results || jobRes.data || []
      setItems(itemList)
      setJobs(jobList)
      setUsages(usageRes.data?.results || usageRes.data || [])
      if (!selectedItemId && itemList[0]) setSelectedItemId(String(itemList[0].id))
      if (!selectedJobId && jobList[0]) setSelectedJobId(String(jobList[0].id))
    } catch {
      setFeedback({ type: 'error', text: 'Could not load consumable inventory.' })
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadData()
  }, [lowOnly])

  const handleCreateItem = async (e) => {
    e.preventDefault()
    if (!newName.trim() || !newSku.trim()) return
    setCreatingItem(true)
    setFeedback(null)
    try {
      const created = await apiClient.post('/consumables/', {
        name: newName.trim(),
        sku: newSku.trim().toUpperCase(),
        unit: newUnit,
        current_stock: Number(newStock || 0).toFixed(2),
        reorder_threshold: Number(newReorder || 0).toFixed(2),
        cost_per_unit: Number(newCost || 0).toFixed(2),
      })
      setNewName('')
      setNewSku('')
      setNewStock('')
      setNewReorder('')
      setNewCost('')
      setShowAddForm(false)
      if (created.data?.id) setSelectedItemId(String(created.data.id))
      setFeedback({ type: 'success', text: `Added "${created.data?.name || 'stock item'}" to inventory.` })
      await loadData()
    } catch (err) {
      const detail = err.response?.data
      setFeedback({
        type: 'error',
        text:
          detail?.sku?.[0] ||
          detail?.detail ||
          'Could not add stock item. Check that the SKU code is unique.',
      })
    } finally {
      setCreatingItem(false)
    }
  }

  const handleRestock = async (item) => {
    const qty = window.prompt(`Add stock to ${item.name} (${item.unit}):`, '10')
    if (!qty || Number(qty) <= 0) return
    try {
      await apiClient.post(`/consumables/${item.id}/restock/`, {
        quantity_added: Number(qty).toFixed(2),
      })
      setFeedback({ type: 'success', text: `Restocked ${item.name} (+${qty} ${item.unit}).` })
      await loadData()
    } catch {
      setFeedback({ type: 'error', text: 'Restock failed.' })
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
      })
      setQtyUsed('')
      setFeedback({ type: 'success', text: 'Consumable usage logged against Job Card.' })
      await loadData()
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
        {/* Stock Table */}
        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-2">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
            <h2 className="flex items-center gap-2 text-lg font-semibold text-slate-900">
              <Package className="h-5 w-5 text-yellow-500" />
              Detailing Chemicals, PPF &amp; Ceramic Stock
            </h2>
            <div className="flex flex-wrap items-center gap-3">
              <label className="flex items-center gap-2 text-xs font-medium text-slate-700">
                <input
                  type="checkbox"
                  checked={lowOnly}
                  onChange={(e) => setLowOnly(e.target.checked)}
                  className="h-4 w-4 rounded border-slate-300 text-zinc-950"
                />
                Low-Stock Only
              </label>
              <button
                type="button"
                onClick={() => setShowAddForm((prev) => !prev)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-zinc-950 px-3 py-1.5 text-xs font-bold text-yellow-400 hover:bg-zinc-800"
              >
                {showAddForm ? <X className="h-3.5 w-3.5" /> : <Plus className="h-3.5 w-3.5" />}
                {showAddForm ? 'Close Form' : '+ Add Stock Item'}
              </button>
            </div>
          </div>

          {showAddForm && (
            <form
              onSubmit={handleCreateItem}
              className="mb-4 grid gap-3 rounded-xl border border-yellow-300 bg-yellow-50/70 p-4 sm:grid-cols-3"
            >
              <div className="sm:col-span-2">
                <label className="mb-1 block text-xs font-semibold text-zinc-800">Item Name *</label>
                <input
                  required
                  type="text"
                  placeholder="e.g. CarPro CQuartz Ceramic 50ml"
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
                  placeholder="e.g. CER-50ML"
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
                  <option value="liters">liters</option>
                  <option value="pcs">pcs</option>
                  <option value="meters">meters</option>
                  <option value="grams">grams</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-zinc-800">
                  Opening Stock
                </label>
                <input
                  required
                  type="number"
                  step="0.01"
                  min="0"
                  placeholder="e.g. 500"
                  value={newStock}
                  onChange={(e) => setNewStock(e.target.value)}
                  className="w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-zinc-800">
                  Low-Stock Alert Level
                </label>
                <input
                  required
                  type="number"
                  step="0.01"
                  min="0"
                  placeholder="e.g. 100"
                  value={newReorder}
                  onChange={(e) => setNewReorder(e.target.value)}
                  className="w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold text-zinc-800">
                  Cost per Unit (&#8377;)
                </label>
                <input
                  required
                  type="number"
                  step="0.01"
                  min="0"
                  placeholder="e.g. 15"
                  value={newCost}
                  onChange={(e) => setNewCost(e.target.value)}
                  className="w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-sm"
                />
              </div>
              <div className="flex items-end sm:col-span-2">
                <button
                  type="submit"
                  disabled={creatingItem}
                  className="w-full rounded-lg bg-yellow-400 px-4 py-2 text-sm font-bold text-zinc-950 hover:bg-yellow-300 disabled:opacity-60"
                >
                  {creatingItem ? 'Saving Item...' : 'Save Stock Item'}
                </button>
              </div>
            </form>
          )}

          {loading ? (
            <LoadingSpinner label="Loading stock items..." />
          ) : items.length === 0 ? (
            <div className="rounded-xl border border-dashed border-zinc-300 bg-zinc-50 p-6 text-center">
              <p className="text-sm font-medium text-zinc-600">
                {lowOnly ? 'No low-stock items right now.' : 'No stock items added yet.'}
              </p>
              {!lowOnly && !showAddForm && (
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
            <>

          {/* Mobile Card View */}
          <div className="space-y-3 md:hidden">
            {items.map((item) => (
              <div
                key={item.id}
                className="flex items-center justify-between gap-3 rounded-xl border border-zinc-200 bg-zinc-50 p-3.5"
              >
                <div>
                  <p className="text-sm font-bold text-zinc-950">{item.name}</p>
                  <p className="text-xs text-zinc-500">
                    {item.sku} &bull; &#8377;{Number(item.cost_per_unit).toLocaleString('en-IN')}/
                    {item.unit}
                  </p>
                  <p
                    className={`mt-1 inline-flex items-center gap-1 text-xs font-bold ${
                      item.is_low_stock ? 'text-rose-700' : 'text-zinc-900'
                    }`}
                  >
                    {item.is_low_stock && <AlertTriangle className="h-3.5 w-3.5" />}
                    Stock: {item.current_stock} {item.unit} (min {item.reorder_threshold})
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => handleRestock(item)}
                  className="inline-flex shrink-0 items-center gap-1 rounded-lg bg-zinc-950 px-3 py-1.5 text-xs font-bold text-yellow-400"
                >
                  <PlusCircle className="h-3.5 w-3.5" /> Restock
                </button>
              </div>
            ))}
          </div>

          {/* Desktop Table View */}
          <div className="hidden overflow-x-auto md:block">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-3 py-2.5">Item / SKU</th>
                  <th className="px-3 py-2.5">In Stock</th>
                  <th className="px-3 py-2.5">Reorder At</th>
                  <th className="px-3 py-2.5">Unit Cost</th>
                  <th className="px-3 py-2.5">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {items.map((item) => (
                  <tr key={item.id}>
                    <td className="px-3 py-2.5">
                      <p className="font-semibold text-slate-900">{item.name}</p>
                      <p className="text-xs text-slate-500">{item.sku}</p>
                    </td>
                    <td className="px-3 py-2.5">
                      <span
                        className={`inline-flex items-center gap-1 font-bold ${
                          item.is_low_stock ? 'text-rose-700' : 'text-slate-900'
                        }`}
                      >
                        {item.is_low_stock && <AlertTriangle className="h-3.5 w-3.5" />}
                        {item.current_stock} {item.unit}
                      </span>
                    </td>
                    <td className="px-3 py-2.5 text-slate-600">
                      {item.reorder_threshold} {item.unit}
                    </td>
                    <td className="px-3 py-2.5 text-slate-700">
                      &#8377;{Number(item.cost_per_unit).toLocaleString('en-IN')}
                    </td>
                    <td className="px-3 py-2.5">
                      <button
                        type="button"
                        onClick={() => handleRestock(item)}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-2.5 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                      >
                        <PlusCircle className="h-3.5 w-3.5" /> Restock
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
            </>
          )}
        </section>

        {/* Log Job Usage */}
        <div className="space-y-4">
          <form
            onSubmit={handleLogUsage}
            className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
          >
            <h3 className="flex items-center gap-2 text-base font-bold text-zinc-950">
              <Wrench className="h-4 w-4 text-yellow-500" />
              Log Job Material Usage
            </h3>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">Consumable</label>
              <select
                value={selectedItemId}
                onChange={(e) => setSelectedItemId(e.target.value)}
                disabled={loading || items.length === 0}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-zinc-50"
              >
                {loading ? (
                  <option value="">Loading stock items...</option>
                ) : items.length === 0 ? (
                  <option value="">No stock items yet — add one first</option>
                ) : (
                  items.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.name} ({item.current_stock} {item.unit})
                    </option>
                  ))
                )}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">Job Card</label>
              <select
                value={selectedJobId}
                onChange={(e) => setSelectedJobId(e.target.value)}
                disabled={loading || jobs.length === 0}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm disabled:bg-zinc-50"
              >
                {loading ? (
                  <option value="">Loading job cards...</option>
                ) : jobs.length === 0 ? (
                  <option value="">No Job Cards yet — check in a vehicle first</option>
                ) : (
                  jobs.map((j) => (
                    <option key={j.id} value={j.id}>
                      {j.job_number} - {j.vehicle_detail?.registration_number}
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
                placeholder="e.g. 120"
                value={qtyUsed}
                onChange={(e) => setQtyUsed(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <button
              type="submit"
              disabled={jobs.length === 0 || items.length === 0}
              className="w-full rounded-lg bg-yellow-400 py-2 text-sm font-bold text-zinc-950 hover:bg-yellow-300 disabled:opacity-50"
            >
              Deduct from Stock
            </button>
          </form>

          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <h4 className="mb-2 text-xs font-bold uppercase tracking-wide text-slate-500">
              Recent Usage Log
            </h4>
            <div className="space-y-2 text-xs">
              {usages.length === 0 ? (
                <p className="text-slate-400">No material usage logged yet.</p>
              ) : (
                usages.slice(0, 8).map((u) => (
                  <div key={u.id} className="flex justify-between border-b border-slate-100 pb-1.5">
                    <span className="font-medium text-slate-800">
                      {u.job_number}: {u.consumable_name}
                    </span>
                    <span className="font-bold text-slate-900">
                      -{u.quantity_used} {u.unit}
                    </span>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}

