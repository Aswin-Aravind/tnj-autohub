import { useEffect, useState } from 'react'
import {
  ArrowDownCircle,
  ArrowUpCircle,
  CreditCard,
  Printer,
  Receipt,
  Wallet,
  X,
} from 'lucide-react'
import apiClient from '../api/client'
import { cachedGet, getCachedSnapshot, invalidateCache } from '../api/cache'
import { CalendarDateBar, TnjDatePicker, getTodayIso } from './TnjCalendar'
import LoadingSpinner from './LoadingSpinner'

export default function PaymentsAndCashbookPanel({ isOwner = true }) {
  const [subTab, setSubTab] = useState('payments')
  const [payFilter, setPayFilter] = useState('ALL')
  const [dateFilter, setDateFilter] = useState('')
  const [jobs, setJobs] = useState([])
  const [summary, setSummary] = useState(null)
  const [transactions, setTransactions] = useState([])
  const [invoiceJob, setInvoiceJob] = useState(null)
  const [loading, setLoading] = useState(true)

  // Cashbook form
  const [txType, setTxType] = useState('EXPENSE')
  const [accountType, setAccountType] = useState('GENERAL')
  const [method, setMethod] = useState('CASH')
  const [category, setCategory] = useState('UTILITIES')
  const [amount, setAmount] = useState('')
  const [description, setDescription] = useState('')
  const [txDate, setTxDate] = useState(() => getTodayIso())
  const [feedback, setFeedback] = useState(null)

  const buildQuery = (extra = {}) => {
    const p = new URLSearchParams()
    if (dateFilter) p.set('date', dateFilter)
    for (const [k, v] of Object.entries(extra)) {
      if (v) p.set(k, v)
    }
    const qs = p.toString()
    return qs ? `?${qs}` : ''
  }

  const loadAll = async (force = false) => {
    const jobsUrl = `/jobs/${buildQuery({ payment_status: payFilter === 'ALL' ? '' : payFilter })}`
    const sumUrl = `/cashbook/summary/${buildQuery()}`
    const txUrl = `/cashbook/${buildQuery()}`

    const snapJobs = getCachedSnapshot(jobsUrl)
    if (!snapJobs && jobs.length === 0) setLoading(true)
    try {
      if (isOwner) {
        const [jobData, sumData, txData] = await Promise.all([
          cachedGet(jobsUrl, { ttlMs: 12000, force, onUpdate: (d) => setJobs(d?.results || d || []) }),
          cachedGet(sumUrl, { ttlMs: 12000, force, onUpdate: setSummary }),
          cachedGet(txUrl, { ttlMs: 12000, force, onUpdate: (d) => setTransactions(d?.results || d || []) }),
        ])
        setJobs(jobData?.results || jobData || [])
        setSummary(sumData)
        setTransactions(txData?.results || txData || [])
      } else {
        const jobData = await cachedGet(jobsUrl, {
          ttlMs: 12000,
          force,
          onUpdate: (d) => setJobs(d?.results || d || []),
        })
        setJobs(jobData?.results || jobData || [])
      }
    } catch {
      setFeedback({ type: 'error', text: 'Could not load payments.' })
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadAll(false)
  }, [payFilter, isOwner, dateFilter])

  const handleAddTx = async (e) => {
    e.preventDefault()
    if (!amount || !description.trim()) return
    setFeedback(null)
    const res = await apiClient.post('/cashbook/', {
      tx_type: txType,
      account_type: accountType,
      payment_method: method,
      category,
      amount: Number(amount).toFixed(2),
      description: description.trim(),
      tx_date: txDate || getTodayIso(),
    })
    setAmount('')
    setDescription('')
    setFeedback({ type: 'success', text: `${txType} entry saved to Cashbook.` })
    if (!dateFilter || dateFilter === (txDate || getTodayIso())) {
      setTransactions((prev) => [res.data, ...prev])
    }
    invalidateCache(['/cashbook/', '/dashboard/home/'])
    loadAll(true)
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => setSubTab('payments')}
          className={`flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-bold ${
            subTab === 'payments'
              ? 'bg-zinc-950 text-yellow-400'
              : 'border border-zinc-300 bg-white text-zinc-700'
          }`}
        >
          <Receipt className="h-4 w-4" />
          Payments &amp; Bills ({jobs.length})
        </button>
        {isOwner && (
          <button
            type="button"
            onClick={() => setSubTab('cashbook')}
            className={`flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-bold ${
              subTab === 'cashbook'
                ? 'bg-zinc-950 text-yellow-400'
                : 'border border-zinc-300 bg-white text-zinc-700'
            }`}
          >
            <Wallet className="h-4 w-4" />
            Shop Cashbook (Income / Expense)
          </button>
        )}
      </div>

      {loading && jobs.length === 0 && (
        <LoadingSpinner label="Loading bills and payments..." />
      )}

      <CalendarDateBar
        date={dateFilter}
        onDateChange={setDateFilter}
        allowAll
        allLabel="All Dates"
        subtitle={
          dateFilter
            ? `Filtering bills & cashbook for ${dateFilter}`
            : 'Showing all-time cashbook & bills'
        }
      />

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

      {subTab === 'payments' ? (
        <div className="space-y-4">
          <div className="flex flex-wrap gap-2">
            {[
              { id: 'ALL', label: 'All' },
              { id: 'PAID', label: 'Paid' },
              { id: 'PENDING', label: 'Unpaid' },
              { id: 'PARTIAL', label: 'Partially Paid' },
            ].map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setPayFilter(tab.id)}
                className={`rounded-full px-3.5 py-1.5 text-xs font-bold ${
                  payFilter === tab.id
                    ? 'bg-zinc-950 text-yellow-400'
                    : 'border border-zinc-300 bg-white text-zinc-700'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            {jobs.map((job) => {
              const paid =
                Number(job.advance_paid) +
                Number(job.cash_paid) +
                Number(job.upi_paid) +
                Number(job.card_paid)
              return (
                <div
                  key={job.id}
                  className="rounded-xl border border-slate-200 bg-white p-4 shadow-xs"
                >
                  <div className="flex items-start justify-between">
                    <div>
                      <p className="text-base font-bold text-slate-900">
                        {job.vehicle_detail?.owner_name} &bull;{' '}
                        {job.vehicle_detail?.registration_number}
                      </p>
                      <p className="text-xs text-slate-500">
                        Invoice #{job.job_number} &bull;{' '}
                        {job.line_items?.map((l) => l.service_name).join(', ')}
                      </p>
                    </div>
                    <div className="flex gap-1.5">
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                          job.payment_status === 'PAID'
                            ? 'bg-emerald-100 text-emerald-800'
                            : 'bg-amber-100 text-amber-800'
                        }`}
                      >
                        {job.payment_status}
                      </span>
                      <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-bold text-slate-700">
                        {job.status}
                      </span>
                    </div>
                  </div>

                  <div className="mt-3 grid grid-cols-3 rounded-lg bg-slate-50 p-3 text-xs">
                    <div>
                      <p className="text-slate-500">Total Amount</p>
                      <p className="text-sm font-bold text-slate-900">
                        &#8377;{Number(job.total_amount).toLocaleString('en-IN')}
                      </p>
                    </div>
                    <div>
                      <p className="text-slate-500">Paid</p>
                      <p className="text-sm font-bold text-emerald-700">
                        &#8377;{paid.toLocaleString('en-IN')}
                      </p>
                    </div>
                    <div>
                      <p className="text-slate-500">Balance Due</p>
                      <p className="text-sm font-bold text-rose-700">
                        &#8377;{Number(job.balance_due).toLocaleString('en-IN')}
                      </p>
                    </div>
                  </div>

                  <div className="mt-3 flex items-center justify-between text-xs text-slate-500">
                    <span>
                      Cash: &#8377;{job.cash_paid} | UPI: &#8377;{job.upi_paid} | Card: &#8377;{job.card_paid}
                    </span>
                    <button
                      type="button"
                      onClick={() => setInvoiceJob(job)}
                      className="inline-flex items-center gap-1 rounded-lg border border-emerald-600 px-3 py-1 font-semibold text-emerald-700 hover:bg-emerald-50"
                    >
                      <CreditCard className="h-3.5 w-3.5" /> View / Print Bill
                    </button>
                  </div>
                </div>
              )
            })}
          </div>
        </div>
      ) : (
        <div className="space-y-6">
          {summary && (
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
              <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-4">
                <p className="text-xs font-medium text-emerald-800">Available Balance</p>
                <p className="mt-1 text-xl font-bold text-emerald-950">
                  &#8377;{Number(summary.available_balance).toLocaleString('en-IN')}
                </p>
              </div>
              <div className="rounded-xl border border-slate-200 bg-white p-4">
                <p className="text-xs text-slate-500">Cash in Drawer</p>
                <p className="mt-1 text-lg font-bold text-slate-900">
                  &#8377;{Number(summary.cash_balance).toLocaleString('en-IN')}
                </p>
              </div>
              <div className="rounded-xl border border-slate-200 bg-white p-4">
                <p className="text-xs text-slate-500">UPI / GPay Balance</p>
                <p className="mt-1 text-lg font-bold text-slate-900">
                  &#8377;{Number(summary.upi_balance).toLocaleString('en-IN')}
                </p>
              </div>
              <div className="rounded-xl border border-slate-200 bg-white p-4">
                <p className="text-xs text-slate-500">Card / Bank</p>
                <p className="mt-1 text-lg font-bold text-slate-900">
                  &#8377;
                  {(Number(summary.card_balance) + Number(summary.bank_balance)).toLocaleString(
                    'en-IN'
                  )}
                </p>
              </div>
              <div className="rounded-xl border border-rose-200 bg-rose-50 p-4">
                <p className="text-xs font-medium text-rose-800">Total Shop Expenses</p>
                <p className="mt-1 text-lg font-bold text-rose-950">
                  &#8377;{Number(summary.total_expense).toLocaleString('en-IN')}
                </p>
              </div>
            </div>
          )}

          <div className="grid gap-6 lg:grid-cols-3">
            <form
              onSubmit={handleAddTx}
              className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
            >
              <h3 className="text-base font-semibold text-slate-900">Add Transaction</h3>
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() => setTxType('INCOME')}
                  className={`flex items-center justify-center gap-1 rounded-lg py-2 text-xs font-bold ${
                    txType === 'INCOME'
                      ? 'bg-emerald-600 text-white'
                      : 'border border-slate-300 text-slate-700'
                  }`}
                >
                  <ArrowDownCircle className="h-4 w-4" /> Income
                </button>
                <button
                  type="button"
                  onClick={() => setTxType('EXPENSE')}
                  className={`flex items-center justify-center gap-1 rounded-lg py-2 text-xs font-bold ${
                    txType === 'EXPENSE'
                      ? 'bg-orange-600 text-white'
                      : 'border border-slate-300 text-slate-700'
                  }`}
                >
                  <ArrowUpCircle className="h-4 w-4" /> Expense
                </button>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <select
                  value={accountType}
                  onChange={(e) => setAccountType(e.target.value)}
                  className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                >
                  <option value="GENERAL">General Shop</option>
                  <option value="OWNER">Owner / Partner</option>
                  <option value="STAFF">Staff</option>
                </select>
                <select
                  value={method}
                  onChange={(e) => setMethod(e.target.value)}
                  className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                >
                  <option value="CASH">Cash</option>
                  <option value="UPI">UPI / GPay</option>
                  <option value="CARD">Card</option>
                  <option value="BANK">Bank Transfer</option>
                </select>
              </div>
              <select
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              >
                <option value="UTILITIES">Electricity &amp; Water</option>
                <option value="CHEMICAL_PURCHASE">Chemicals &amp; Consumables</option>
                <option value="RENT">Shop Rent</option>
                <option value="SALARY_PAYOUT">Staff Salary / Draw</option>
                <option value="OWNER_DRAW">Owner Draw / Capital</option>
                <option value="MAINTENANCE">Equipment Maintenance</option>
                <option value="JOB_INCOME">Service / Accessories Income</option>
                <option value="OTHER">Other</option>
              </select>
              <input
                type="number"
                step="0.01"
                min="0.01"
                placeholder="Amount (Rs.) *"
                value={amount}
                onChange={(e) => setAmount(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
              <input
                type="text"
                placeholder="Description (e.g. KSEB bill, 5L shampoo) *"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
              <TnjDatePicker
                label="Entry Date"
                value={txDate}
                onChange={(d) => setTxDate(d || getTodayIso())}
              />
              <button
                type="submit"
                className={`w-full rounded-lg py-2 text-sm font-semibold text-white ${
                  txType === 'INCOME'
                    ? 'bg-emerald-600 hover:bg-emerald-700'
                    : 'bg-orange-600 hover:bg-orange-700'
                }`}
              >
                Save {txType === 'INCOME' ? 'Income' : 'Expense'}
              </button>
            </form>

            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-2">
              <h3 className="mb-3 text-base font-semibold text-slate-900">
                Cashbook Entries
              </h3>
              <div className="divide-y divide-slate-100">
                {transactions.length === 0 ? (
                  <p className="py-6 text-center text-sm text-slate-400">
                    No manual cashbook entries yet.
                  </p>
                ) : (
                  transactions.map((t) => (
                    <div key={t.id} className="flex items-center justify-between py-2.5 text-sm">
                      <div>
                        <p className="font-semibold text-slate-900">{t.description}</p>
                        <p className="text-xs text-slate-500">
                          {t.tx_date} &bull; {t.category} &bull; {t.account_type} &bull;{' '}
                          {t.payment_method}
                        </p>
                      </div>
                      <span
                        className={`font-bold ${
                          t.tx_type === 'INCOME' ? 'text-emerald-700' : 'text-rose-700'
                        }`}
                      >
                        {t.tx_type === 'INCOME' ? '+' : '-'}&#8377;
                        {Number(t.amount).toLocaleString('en-IN')}
                      </span>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Printable Invoice Modal */}
      {invoiceJob && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-zinc-950/70 p-3 sm:p-4">
          <div className="max-h-[92vh] w-full max-w-lg overflow-y-auto rounded-2xl border border-zinc-200 bg-white p-4 shadow-2xl sm:p-6">
            <div className="flex items-start justify-between rounded-xl bg-zinc-950 p-4 text-white">
              <div className="flex items-center gap-3">
                <img
                  src="/logo.png"
                  alt="T&J AutoHub"
                  className="h-11 w-11 rounded-full object-cover ring-2 ring-yellow-400"
                />
                <div>
                  <h3 className="text-lg font-extrabold italic tracking-wide">
                    <span className="text-white">T&amp;J</span>{' '}
                    <span className="text-yellow-400">AUTOHUB</span>
                  </h3>
                  <p className="text-[11px] text-zinc-400">
                    Kappela Junction, Ayamkudy &bull; Car Wash &amp; Detailing Studio
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setInvoiceJob(null)}
                className="rounded-lg p-1 text-zinc-400 hover:bg-zinc-800 hover:text-white print:hidden"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="my-4 grid grid-cols-2 gap-2 text-xs text-slate-700">
              <div>
                <p className="text-slate-500">Customer</p>
                <p className="font-bold text-slate-900">{invoiceJob.vehicle_detail?.owner_name}</p>
                <p>{invoiceJob.vehicle_detail?.whatsapp_number}</p>
              </div>
              <div className="text-right">
                <p className="text-slate-500">Invoice / Job #</p>
                <p className="font-bold text-slate-900">{invoiceJob.job_number}</p>
                <p>
                  {invoiceJob.vehicle_detail?.registration_number} (
                  {invoiceJob.vehicle_detail?.vehicle_class})
                </p>
              </div>
            </div>

            <table className="w-full border-y border-slate-200 text-left text-xs">
              <thead className="bg-slate-50 text-slate-500">
                <tr>
                  <th className="py-2">Service</th>
                  <th className="py-2 text-right">Amount</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {invoiceJob.line_items?.map((item) => (
                  <tr key={item.id}>
                    <td className="py-2 font-medium text-slate-800">
                      {item.service_name}{' '}
                      {item.is_loyalty_free && (
                        <span className="ml-1 rounded bg-emerald-100 px-1.5 py-0.5 text-[10px] font-bold text-emerald-800">
                          6th WASH FREE
                        </span>
                      )}
                    </td>
                    <td className="py-2 text-right font-semibold">
                      &#8377;{Number(item.unit_price).toLocaleString('en-IN')}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>

            <div className="mt-4 space-y-1 text-xs">
              <div className="flex justify-between text-slate-600">
                <span>Subtotal</span>
                <span>&#8377;{Number(invoiceJob.subtotal).toLocaleString('en-IN')}</span>
              </div>
              {Number(invoiceJob.loyalty_discount) > 0 && (
                <div className="flex justify-between text-emerald-700">
                  <span>5+1 Loyalty Discount</span>
                  <span>-&#8377;{Number(invoiceJob.loyalty_discount).toLocaleString('en-IN')}</span>
                </div>
              )}
              {Number(invoiceJob.extra_discount) > 0 && (
                <div className="flex justify-between text-slate-600">
                  <span>Extra Discount</span>
                  <span>-&#8377;{Number(invoiceJob.extra_discount).toLocaleString('en-IN')}</span>
                </div>
              )}
              <div className="flex justify-between border-t border-slate-200 pt-2 text-base font-bold text-slate-900">
                <span>Net Total ({invoiceJob.payment_status})</span>
                <span>&#8377;{Number(invoiceJob.total_amount).toLocaleString('en-IN')}</span>
              </div>
              <p className="pt-1 text-[11px] text-slate-500">
                Loyalty Card ({invoiceJob.vehicle_detail?.registration_number}):{' '}
                <strong>{invoiceJob.vehicle_detail?.wash_stamps}/5 stamps</strong>
              </p>
            </div>

            <div className="mt-5 flex justify-end gap-2 print:hidden">
              <button
                type="button"
                onClick={() => window.print()}
                className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800"
              >
                <Printer className="h-4 w-4" /> Print / Save PDF
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

