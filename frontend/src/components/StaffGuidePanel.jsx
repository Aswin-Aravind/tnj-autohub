import {
  Award,
  Car,
  CheckCircle2,
  ClipboardCheck,
  CreditCard,
  ShieldCheck,
  Sparkles,
} from 'lucide-react'

const DAILY_CHECKLIST = [
  {
    step: '1. Check-In Every Vehicle',
    detail:
      'Open "Check-In", type the plate number to auto-fill returning customers, pick the services, and choose the suggested free bay.',
  },
  {
    step: '2. Move Cars on the Bay Board',
    detail:
      'As work progresses, move the card from Checked In -> Washing / Detailing -> Final Inspection -> Ready for Pickup.',
  },
  {
    step: '3. Collect Payment at Delivery',
    detail:
      'Open "Payments", collect Cash or UPI/GPay, and close the Job Card. Customer gets an automatic receipt & loyalty stamp.',
  },
]

const SHOP_RULES = [
  {
    icon: Award,
    title: '5 + 1 Loyalty Wash Pass',
    text: 'Every paid wash automatically adds 1 stamp. On the 6th wash (after 5 stamps), apply the free wash at checkout.',
  },
  {
    icon: ShieldCheck,
    title: 'Ceramic & PPF Warranty',
    text: 'Check-In automatically records warranty expiry dates for Ceramic Coating and PPF packages.',
  },
  {
    icon: Sparkles,
    title: 'Staff vs. Owner Access',
    text: 'Staff logins only show Home, Check-In, Bay Board, Payments, and this Guide. Payroll, Stock, Quotes, Leads, Offers, and Analytics require an Owner login.',
  },
]

export default function StaffGuidePanel({ onNavigate }) {
  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="rounded-2xl bg-zinc-950 p-6 text-white shadow-sm ring-1 ring-yellow-400/25">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <span className="inline-flex items-center gap-1.5 rounded-full bg-yellow-400/15 px-3 py-1 text-xs font-bold text-yellow-400">
              <ClipboardCheck className="h-3.5 w-3.5" />
              T&amp;J AutoHub &bull; 1-Page Shop Guide
            </span>
            <h1 className="mt-2 text-2xl font-extrabold">Daily Counter &amp; Bay Checklist</h1>
            <p className="mt-1 text-sm text-zinc-300">
              Simple 3-step routine for front-desk staff and bay technicians at Ayamkudy.
            </p>
          </div>
          {onNavigate && (
            <button
              type="button"
              onClick={() => onNavigate('intake')}
              className="inline-flex items-center gap-2 rounded-xl bg-yellow-400 px-4 py-2.5 text-sm font-bold text-zinc-950 hover:bg-yellow-300"
            >
              <Car className="h-4 w-4" />
              Start Check-In
            </button>
          )}
        </div>
      </div>

      {/* 3-Step Daily Checklist */}
      <section className="rounded-2xl border border-zinc-200 bg-white p-5 shadow-xs">
        <h2 className="mb-4 text-base font-bold text-zinc-950">3-Step Job Workflow</h2>
        <div className="grid gap-3 md:grid-cols-3">
          {DAILY_CHECKLIST.map((item) => (
            <div
              key={item.step}
              className="rounded-xl border border-zinc-200 bg-zinc-50 p-4"
            >
              <p className="flex items-center gap-2 text-sm font-bold text-zinc-950">
                <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
                {item.step}
              </p>
              <p className="mt-2 text-xs leading-relaxed text-zinc-600">{item.detail}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Key Shop Rules */}
      <section className="grid gap-4 md:grid-cols-3">
        {SHOP_RULES.map((rule) => {
          const Icon = rule.icon
          return (
            <div
              key={rule.title}
              className="rounded-2xl border border-zinc-200 bg-white p-5 shadow-xs"
            >
              <div className="mb-2 inline-flex h-9 w-9 items-center justify-center rounded-xl bg-zinc-950 text-yellow-400">
                <Icon className="h-4 w-4" />
              </div>
              <h3 className="text-sm font-bold text-zinc-950">{rule.title}</h3>
              <p className="mt-1.5 text-xs leading-relaxed text-zinc-600">{rule.text}</p>
            </div>
          )
        })}
      </section>

      {/* Quick Shortcuts */}
      {onNavigate && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-zinc-200 bg-white p-4">
          <p className="text-xs font-medium text-zinc-600">
            Need to close a bill right now? Jump straight to the payment screen.
          </p>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => onNavigate('kanban')}
              className="rounded-lg border border-zinc-300 px-3 py-1.5 text-xs font-bold text-zinc-800 hover:bg-zinc-50"
            >
              Open Bay Board
            </button>
            <button
              type="button"
              onClick={() => onNavigate('payments')}
              className="inline-flex items-center gap-1.5 rounded-lg bg-zinc-950 px-3 py-1.5 text-xs font-bold text-yellow-400 hover:bg-zinc-800"
            >
              <CreditCard className="h-3.5 w-3.5" />
              Go to Payments
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
