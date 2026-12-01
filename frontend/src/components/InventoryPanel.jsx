import { useEffect, useState } from 'react'
import { AlertTriangle, Package, PlusCircle, Wrench } from 'lucide-react'
import apiClient from '../api/client'

export default function InventoryPanel() {
  const [items, setItems] = useState([])
  const [jobs, setJobs] = useState([])
  const [usages, setUsages] = useState([])
  const [lowOnly, setLowOnly] = useState(false)

  // Log usage form
  const [selectedItemId, setSelectedItemId] = useState('')
  const [selectedJobId, setSelectedJobId] = useState('')
  const [qtyUsed, setQtyUsed] = useState('')
  const [feedback, setFeedback] = useState(null)

  const loadData = async () => {
    try {
      const [itemRes, jobRes, usageRes] = await Promise.all([
        apiClient.get(`/consumables/${lowOnly ? '?low_stock=true' : ''}`),
        apiClient.get('/jobs/'),
        apiClient.get('/consumable-usages/'),
      ])
      const itemList = itemRes.data || []
      const jobList = jobRes.data?.results || jobRes.data || []
      setItems(itemList)
      setJobs(jobList)
      setUsages(usageRes.data?.results || usageRes.data || [])
      if (!selectedItemId && itemList[0]) setSelectedItemId(String(itemList[0].id))
      if (!selectedJobId && jobList[0]) setSelectedJobId(String(jobList[0].id))
    } catch {
      setFeedback({ type: 'error', text: 'Could not load consumable inventory.' })
    }
  }

  useEffect(() => {
    loadData()
  }, [lowOnly])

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
              <Package className="h-5 w-5 text-blue-600" />
              Detailing Chemicals, PPF &amp; Ceramic Stock
            </h2>
            <label className="flex items-center gap-2 text-xs font-medium text-slate-700">
              <input
                type="checkbox"
                checked={lowOnly}
                onChange={(e) => setLowOnly(e.target.checked)}
                className="h-4 w-4 rounded border-slate-300 text-blue-600"
              />
              Low-Stock Only
            </label>
          </div>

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
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              >
                {items.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.name} ({item.current_stock} {item.unit})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-600">Job Card</label>
              <select
                value={selectedJobId}
                onChange={(e) => setSelectedJobId(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              >
                {jobs.length === 0 ? (
                  <option value="">No Job Cards yet</option>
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
              disabled={jobs.length === 0}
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

