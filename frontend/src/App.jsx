import { useEffect, useState } from 'react'
import {
  AlertCircle,
  BarChart3,
  BookOpen,
  Car,
  CheckCircle2,
  ClipboardList,
  FileText,
  Home,
  LayoutGrid,
  MessageSquare,
  MessageSquarePlus,
  Package,
  Receipt,
  Users,
  X,
} from 'lucide-react'
import apiClient from './api/client'
import HomeDashboard from './components/HomeDashboard'
import IntakePanel from './components/IntakePanel'
import EstimatesAndPickupsPanel from './components/EstimatesAndPickupsPanel'
import KanbanBoard from './components/KanbanBoard'
import PaymentsAndCashbookPanel from './components/PaymentsAndCashbookPanel'
import PayrollPanel from './components/PayrollPanel'
import InventoryPanel from './components/InventoryPanel'
import EnquiriesPanel from './components/EnquiriesPanel'
import WhatsAppFeed from './components/WhatsAppFeed'
import AnalyticsPanel from './components/AnalyticsPanel'
import StaffGuidePanel from './components/StaffGuidePanel'

const TABS = [
  { id: 'home', label: 'Home', icon: Home },
  { id: 'intake', label: 'Check-In', icon: Car },
  { id: 'quotes', label: 'Quotes & Pickups', icon: FileText },
  { id: 'kanban', label: 'Bay Kanban', icon: ClipboardList },
  { id: 'payments', label: 'Payments & Cashbook', icon: Receipt },
  { id: 'enquiries', label: 'Enquiries', icon: MessageSquarePlus },
  { id: 'payroll', label: 'Payroll', icon: Users },
  { id: 'inventory', label: 'Stock', icon: Package },
  { id: 'whatsapp', label: 'WhatsApp', icon: MessageSquare },
  { id: 'analytics', label: 'Analytics & Warranty', icon: BarChart3 },
  { id: 'guide', label: 'SOP Guide', icon: BookOpen },
]

const MOBILE_PRIMARY_IDS = ['home', 'intake', 'kanban', 'payments']

export default function App() {
  const [activeTab, setActiveTab] = useState('home')
  const [apiStatus, setApiStatus] = useState('checking')
  const [kanbanRefresh, setKanbanRefresh] = useState(0)
  const [leadPrefill, setLeadPrefill] = useState(null)
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)

  useEffect(() => {
    apiClient
      .get('/health/')
      .then((res) => {
        if (res.data?.status === 'ok') {
          setApiStatus('online')
        } else {
          setApiStatus('offline')
        }
      })
      .catch(() => setApiStatus('offline'))
  }, [])

  const navigateTo = (tabId) => {
    setActiveTab(tabId)
    setMobileMenuOpen(false)
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  const isSecondaryActive = !MOBILE_PRIMARY_IDS.includes(activeTab)

  return (
    <div className="min-h-screen bg-zinc-100 text-zinc-950">
      <header className="sticky top-0 z-30 border-b-2 border-yellow-400 bg-zinc-950 text-white shadow-md print:hidden">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-2 px-3 py-2.5 sm:px-6 sm:py-3">
          <button
            type="button"
            onClick={() => navigateTo('home')}
            className="flex min-w-0 items-center gap-2.5 text-left sm:gap-3"
          >
            <img
              src="/logo.png"
              alt="T&J AutoHub Logo"
              className="h-9 w-9 shrink-0 rounded-full object-cover ring-2 ring-yellow-400/80 sm:h-11 sm:w-11"
            />
            <div className="min-w-0">
              <h1 className="truncate text-base font-extrabold italic tracking-wide sm:text-xl">
                <span className="text-white">T&amp;J</span>{' '}
                <span className="text-yellow-400">AUTOHUB</span>
              </h1>
              <p className="truncate text-[10px] font-medium text-zinc-400 sm:text-[11px]">
                Kappela Junction, Ayamkudy &bull; Detailing Studio
              </p>
            </div>
          </button>

          <div className="flex shrink-0 items-center gap-1.5 rounded-full border border-zinc-800 bg-zinc-900 px-2.5 py-1 text-[11px] font-semibold sm:px-3 sm:py-1.5 sm:text-xs">
            {apiStatus === 'online' ? (
              <>
                <CheckCircle2 className="h-3.5 w-3.5 text-yellow-400 sm:h-4 sm:w-4" />
                <span className="hidden text-zinc-100 sm:inline">System Online</span>
                <span className="text-zinc-100 sm:hidden">Online</span>
              </>
            ) : apiStatus === 'checking' ? (
              <span className="text-zinc-400">Connecting...</span>
            ) : (
              <>
                <AlertCircle className="h-3.5 w-3.5 text-amber-400 sm:h-4 sm:w-4" />
                <span className="text-amber-300">Offline</span>
              </>
            )}
          </div>
        </div>

        {/* Desktop & Tablet Horizontal Tab Bar */}
        <nav className="mx-auto hidden max-w-7xl gap-1 overflow-x-auto border-t border-zinc-800/90 px-4 md:flex sm:px-6">
          {TABS.map(({ id, label, icon: Icon }) => {
            const active = activeTab === id
            return (
              <button
                key={id}
                type="button"
                onClick={() => navigateTo(id)}
                className={`flex items-center gap-1.5 border-b-2 px-3 py-2.5 text-xs font-semibold whitespace-nowrap transition lg:text-sm ${
                  active
                    ? 'border-yellow-400 bg-zinc-900/70 text-yellow-400'
                    : 'border-transparent text-zinc-400 hover:bg-zinc-900/40 hover:text-white'
                }`}
              >
                <Icon className="h-4 w-4" />
                {label}
              </button>
            )
          })}
        </nav>
      </header>

      <main className="mx-auto max-w-7xl px-3 pt-4 pb-24 sm:px-6 md:py-6">
        {activeTab === 'home' && <HomeDashboard onNavigate={navigateTo} />}
        {activeTab === 'intake' && (
          <IntakePanel
            initialLead={leadPrefill}
            onJobCreated={() => {
              setLeadPrefill(null)
              setKanbanRefresh((n) => n + 1)
              navigateTo('kanban')
            }}
          />
        )}
        {activeTab === 'quotes' && (
          <EstimatesAndPickupsPanel
            onJobConverted={() => {
              setKanbanRefresh((n) => n + 1)
              navigateTo('kanban')
            }}
          />
        )}
        {activeTab === 'kanban' && <KanbanBoard refreshTrigger={kanbanRefresh} />}
        {activeTab === 'payments' && <PaymentsAndCashbookPanel />}
        {activeTab === 'enquiries' && (
          <EnquiriesPanel
            onConvertLead={(lead) => {
              setLeadPrefill(lead)
              navigateTo('intake')
            }}
          />
        )}
        {activeTab === 'payroll' && <PayrollPanel />}
        {activeTab === 'inventory' && <InventoryPanel />}
        {activeTab === 'whatsapp' && <WhatsAppFeed />}
        {activeTab === 'analytics' && <AnalyticsPanel />}
        {activeTab === 'guide' && <StaffGuidePanel />}
      </main>

      {/* Mobile Bottom Navigation Bar */}
      <nav className="fixed inset-x-0 bottom-0 z-30 border-t border-zinc-800 bg-zinc-950 text-white md:hidden print:hidden">
        <div className="grid grid-cols-5">
          {MOBILE_PRIMARY_IDS.map((tabId) => {
            const tab = TABS.find((t) => t.id === tabId)
            const Icon = tab.icon
            const active = activeTab === tabId
            return (
              <button
                key={tabId}
                type="button"
                onClick={() => navigateTo(tabId)}
                className={`flex flex-col items-center justify-center gap-0.5 py-2 text-[10px] font-semibold ${
                  active ? 'text-yellow-400' : 'text-zinc-400'
                }`}
              >
                <Icon className="h-5 w-5" />
                <span className="truncate">{tab.label}</span>
              </button>
            )
          })}
          <button
            type="button"
            onClick={() => setMobileMenuOpen((v) => !v)}
            className={`flex flex-col items-center justify-center gap-0.5 py-2 text-[10px] font-semibold ${
              mobileMenuOpen || isSecondaryActive ? 'text-yellow-400' : 'text-zinc-400'
            }`}
          >
            <LayoutGrid className="h-5 w-5" />
            <span>More</span>
          </button>
        </div>
      </nav>

      {/* Mobile "More Modules" Slide-Up Sheet */}
      {mobileMenuOpen && (
        <div
          className="fixed inset-0 z-40 flex items-end bg-zinc-950/70 md:hidden print:hidden"
          onClick={() => setMobileMenuOpen(false)}
        >
          <div
            className="w-full rounded-t-2xl border-t-2 border-yellow-400 bg-zinc-950 p-4 pb-8 text-white"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="mb-3 flex items-center justify-between">
              <span className="text-sm font-bold text-yellow-400">All T&amp;J AutoHub Modules</span>
              <button
                type="button"
                onClick={() => setMobileMenuOpen(false)}
                className="rounded-lg p-1 text-zinc-400 hover:bg-zinc-800 hover:text-white"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <div className="grid grid-cols-3 gap-2">
              {TABS.map(({ id, label, icon: Icon }) => {
                const active = activeTab === id
                return (
                  <button
                    key={id}
                    type="button"
                    onClick={() => navigateTo(id)}
                    className={`flex flex-col items-center gap-1.5 rounded-xl border p-3 text-center text-[11px] font-semibold ${
                      active
                        ? 'border-yellow-400 bg-yellow-400 text-zinc-950'
                        : 'border-zinc-800 bg-zinc-900 text-zinc-200'
                    }`}
                  >
                    <Icon className="h-5 w-5" />
                    <span className="leading-tight">{label}</span>
                  </button>
                )
              })}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
