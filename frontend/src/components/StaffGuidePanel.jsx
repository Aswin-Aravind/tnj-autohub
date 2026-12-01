import { BookOpen, ShieldCheck } from 'lucide-react'

const APP_STEPS = [
  {
    title: '1. Home Dashboard',
    desc: 'View active jobs, pending bills, enquiries, and jump quickly to Check-In, Quotes, Cashbook, or Pickup/Drop.',
  },
  {
    title: '2. Create a New Job Card (5+1 Loyalty)',
    desc: 'Type the plate number (e.g. KL07...). Existing vehicles show their stamp count (0-5). On the 6th Full Body Wash, the base wash is discounted 100% automatically — locked to that plate only.',
  },
  {
    title: '3. Walkaround Photos & Belongings',
    desc: 'Record pre-existing scratches/dents and customer belongings at check-in, and upload walkaround photos on the Job Card.',
  },
  {
    title: '4. Bay Kanban & Detailing Order',
    desc: 'Move cars across Checked In -> In Bay -> Final QC -> Ready -> Delivered. Detailing jobs enforce stage order (Wash -> Clay -> Polishing -> Ceramic/PPF -> IR Cure -> QC).',
  },
  {
    title: '5. Final QC Gate & WhatsApp Alerts',
    desc: 'A supervisor must approve Final QC before marking a vehicle Ready. Ready alerts, invoices, and stamp passes log automatically to WhatsApp Outbox.',
  },
  {
    title: '6. Payments, Bills & Cashbook',
    desc: 'Record Cash + UPI + Card split payments, print customer bills, and log shop expenses (electricity, chemicals, rent) in the Cashbook.',
  },
  {
    title: '7. Attendance, Payroll & 20% Damage Cap',
    desc: 'Log staff leaves, salary advances, and owner-approved damage incidents. Monthly payroll deducts damages up to the 20% cap and rolls any balance forward.',
  },
  {
    title: '8. Quotes, Enquiries & Warranties',
    desc: 'Save customer leads in Enquiries, send formal Price Quotes (convert to Job Card in one tap), and track Ceramic/PPF warranty expiry dates.',
  },
]

const SHOP_SOPS = [
  'Full Body Wash: Pre-rinse -> Snow foam dwell -> Two-bucket wash -> Wheel arches -> Microfiber blow-dry.',
  'Underbody Coating: Must use Hydraulic Lift bay (Wash Bay 2); degrease & dry fully before rubberized spray.',
  'Car Polishing & Ceramic: Follow Wash Decon -> Clay Bar -> Paint Correction -> Alcohol Wipe -> Ceramic -> IR Curing Booth.',
  'PPF Installation: Dust-free booth, panel edge wrap inspection, and record film roll serial/usage in Consumables.',
]

export default function StaffGuidePanel() {
  return (
    <div className="space-y-6">
      <section className="rounded-xl border border-zinc-200 bg-white p-5 shadow-sm">
        <h2 className="flex items-center gap-2 text-lg font-bold text-zinc-950">
          <BookOpen className="h-5 w-5 text-yellow-500" />
          T&amp;J AutoHub Staff Quick Guide
        </h2>
        <p className="mt-1 text-xs text-zinc-500">
          Step-by-step guide for front-desk staff, wash technicians, and detailing specialists.
        </p>

        <div className="mt-4 grid gap-3 sm:grid-cols-2">
          {APP_STEPS.map((s) => (
            <div
              key={s.title}
              className="rounded-xl border border-zinc-200 bg-zinc-50 p-4"
            >
              <h3 className="text-sm font-bold text-zinc-950">{s.title}</h3>
              <p className="mt-1 text-xs leading-relaxed text-zinc-600">{s.desc}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="rounded-xl border border-zinc-800 bg-zinc-950 p-5 text-white shadow-sm">
        <h3 className="flex items-center gap-2 text-base font-bold text-yellow-400">
          <ShieldCheck className="h-5 w-5 text-yellow-400" />
          Workshop Service SOP Checklist
        </h3>
        <ul className="mt-3 space-y-2 text-xs text-zinc-100">
          {SHOP_SOPS.map((sop) => (
            <li
              key={sop}
              className="rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2.5 font-medium"
            >
              {sop}
            </li>
          ))}
        </ul>
      </section>
    </div>
  )
}
