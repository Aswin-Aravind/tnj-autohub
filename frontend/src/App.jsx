import { useEffect, useRef, useState } from 'react'
import {
  AlertCircle,
  BarChart3,
  Bell,
  BookOpen,
  Car,
  CheckCircle2,
  ChevronDown,
  ClipboardList,
  FileText,
  FolderSearch,
  Home,
  LayoutGrid,
  LogOut,
  MessageSquare,
  MessageSquarePlus,
  Package,
  Receipt,
  Shield,
  UserCheck,
  Users,
  X,
} from 'lucide-react'
import apiClient, { clearStoredAuth, getStoredAuth } from './api/client'
import LoginScreen from './components/LoginScreen'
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
import AttendancePanel from './components/AttendancePanel'
import PushAlertsAndArchivePanel from './components/PushAlertsAndArchivePanel'

const PRIMARY_TABS = [
  { id: 'home', label: 'Home', icon: Home },
  { id: 'intake', label: 'Check-In', icon: Car },
  { id: 'kanban', label: 'Bay Board', icon: ClipboardList },
  { id: 'payments', label: 'Payments', icon: Receipt },
]

const ADMIN_TABS = [
  { id: 'attendance', label: 'Attendance & Selfies', icon: UserCheck },
  { id: 'inventory', label: 'Stock & Utensils', icon: Package },
  { id: 'payroll', label: 'Payroll & Leaves', icon: Users },
  { id: 'records', label: 'Records, Alerts & Vault', icon: FolderSearch },
  { id: 'quotes', label: 'Quotes & Pickups', icon: FileText },
  { id: 'enquiries', label: 'Enquiries (Leads)', icon: MessageSquarePlus },
  { id: 'whatsapp', label: 'WhatsApp Offers', icon: MessageSquare },
  { id: 'analytics', label: 'Analytics & Warranty', icon: BarChart3 },
  { id: 'guide', label: 'Staff Guide', icon: BookOpen },
]

export default function App() {
  const [auth, setAuth] = useState(() => getStoredAuth())
  const [activeTab, setActiveTab] = useState('home')
  const [visitedTabs, setVisitedTabs] = useState(() => new Set(['home']))
  const [apiStatus, setApiStatus] = useState('checking')
  const [kanbanRefresh, setKanbanRefresh] = useState(0)
  const [leadPrefill, setLeadPrefill] = useState(null)
  const [adminDropdownOpen, setAdminDropdownOpen] = useState(false)
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
  const dropdownRef = useRef(null)

  const isOwner = auth?.user?.role === 'OWNER'
  const hierarchyRole = auth?.user?.hierarchy_role || (isOwner ? 'SUPER_ADMIN' : 'EMPLOYEE')
  const isSuperAdmin = hierarchyRole === 'SUPER_ADMIN'

  useEffect(() => {
    apiClient
      .get('/health/')
      .then((res) => setApiStatus(res.data?.status === 'ok' ? 'online' : 'offline'))
      .catch(() => setApiStatus('offline'))
  }, [])

  useEffect(() => {
    const onExpired = () => {
      clearStoredAuth()
      setAuth(null)
      setActiveTab('home')
    }
    window.addEventListener('tnj:auth-expired', onExpired)
    return () => window.removeEventListener('tnj:auth-expired', onExpired)
  }, [])

  useEffect(() => {
    const handleOutsideClick = (e) => {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target)) {
        setAdminDropdownOpen(false)
      }
    }
    document.addEventListener('mousedown', handleOutsideClick)
    return () => document.removeEventListener('mousedown', handleOutsideClick)
  }, [])

  const handleLogout = () => {
    clearStoredAuth()
    setAuth(null)
    setActiveTab('home')
    setVisitedTabs(new Set(['home']))
    setAdminDropdownOpen(false)
    setMobileMenuOpen(false)
  }

  const navigateTo = (tabId) => {
    const ownerOnlyIds = [
      'attendance',
      'payroll',
      'records',
      'quotes',
      'enquiries',
      'whatsapp',
      'analytics',
    ]
    if (!isOwner && ownerOnlyIds.includes(tabId)) {
      return
    }
    setVisitedTabs((prev) => {
      if (prev.has(tabId)) return prev
      const next = new Set(prev)
      next.add(tabId)
      return next
    })
    setActiveTab(tabId)
    setAdminDropdownOpen(false)
    setMobileMenuOpen(false)
    window.scrollTo({ top: 0, behavior: 'auto' })
  }

  if (!auth?.access) {
    return (
      <LoginScreen
        onLoggedIn={(data) => {
          setAuth(data)
          setActiveTab('home')
          setVisitedTabs(new Set(['home']))
        }}
      />
    )
  }

  const activeAdminTab = ADMIN_TABS.find((t) => t.id === activeTab)
  const isPrimaryTab = PRIMARY_TABS.some((t) => t.id === activeTab)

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

          <div className="flex shrink-0 items-center gap-2">
            {/* Role Badge */}
            <span
              className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[11px] font-bold ${
                isSuperAdmin
                  ? 'bg-yellow-400 text-zinc-950'
                  : isOwner
                    ? 'bg-emerald-400 text-zinc-950'
                    : 'border border-zinc-700 bg-zinc-900 text-zinc-200'
              }`}
            >
              {isOwner && <Shield className="h-3 w-3" />}
              <span className="hidden sm:inline">{auth.user?.display_name} &bull;</span>{' '}
              {isSuperAdmin
                ? 'Super Admin'
                : isOwner
                  ? `Branch (${auth.user?.branch_code || 'Franchise'})`
                  : 'Staff'}
            </span>

            {isOwner && (
              <button
                type="button"
                onClick={() => navigateTo('records')}
                title="Alerts & Records"
                className="inline-flex items-center gap-1 rounded-lg border border-zinc-800 bg-zinc-900 px-2.5 py-1.5 text-xs font-semibold text-yellow-400 hover:border-yellow-400"
              >
                <Bell className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">Alerts</span>
              </button>
            )}

            {/* API Status */}
            <div className="hidden items-center gap-1.5 rounded-full border border-zinc-800 bg-zinc-900 px-2.5 py-1 text-[11px] font-semibold sm:flex">
              {apiStatus === 'online' ? (
                <>
                  <CheckCircle2 className="h-3.5 w-3.5 text-yellow-400" />
                  <span className="text-zinc-200">Online</span>
                </>
              ) : (
                <>
                  <AlertCircle className="h-3.5 w-3.5 text-amber-400" />
                  <span className="text-amber-300">Offline</span>
                </>
              )}
            </div>

            <button
              type="button"
              onClick={handleLogout}
              title="Sign Out"
              className="inline-flex items-center gap-1 rounded-lg border border-zinc-800 bg-zinc-900 px-2.5 py-1.5 text-xs font-semibold text-zinc-300 hover:border-yellow-400 hover:text-yellow-400"
            >
              <LogOut className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Logout</span>
            </button>
          </div>
        </div>

        {/* Clean Top Navigation: 4 Primary Tabs + Admin Dropdown (Owner Only) */}
        <nav className="mx-auto hidden max-w-7xl items-center justify-between border-t border-zinc-800/90 px-4 md:flex sm:px-6">
          <div className="flex items-center gap-1">
            {PRIMARY_TABS.map(({ id, label, icon: Icon }) => {
              const active = activeTab === id
              return (
                <button
                  key={id}
                  type="button"
                  onClick={() => navigateTo(id)}
                  className={`flex items-center gap-2 border-b-2 px-4 py-2.5 text-sm font-semibold whitespace-nowrap transition ${
                    active
                      ? 'border-yellow-400 bg-zinc-900/70 text-yellow-400'
                      : 'border-transparent text-zinc-300 hover:bg-zinc-900/40 hover:text-white'
                  }`}
                >
                  <Icon className="h-4 w-4" />
                  {label}
                </button>
              )
            })}

            {isOwner ? (
              <div className="relative" ref={dropdownRef}>
                <button
                  type="button"
                  onClick={() => setAdminDropdownOpen((o) => !o)}
                  className={`flex items-center gap-1.5 border-b-2 px-4 py-2.5 text-sm font-semibold whitespace-nowrap transition ${
                    activeAdminTab
                      ? 'border-yellow-400 bg-zinc-900/70 text-yellow-400'
                      : 'border-transparent text-zinc-300 hover:bg-zinc-900/40 hover:text-white'
                  }`}
                >
                  <Shield className="h-4 w-4 text-yellow-400" />
                  {activeAdminTab ? `Admin: ${activeAdminTab.label}` : 'Admin Tools'}
                  <ChevronDown className="h-4 w-4" />
                </button>

                {adminDropdownOpen && (
                  <div className="absolute left-0 z-50 mt-1 w-56 rounded-xl border border-zinc-700 bg-zinc-950 p-1.5 shadow-2xl">
                    {ADMIN_TABS.map(({ id, label, icon: Icon }) => {
                      const active = activeTab === id
                      return (
                        <button
                          key={id}
                          type="button"
                          onClick={() => navigateTo(id)}
                          className={`flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-xs font-semibold transition ${
                            active
                              ? 'bg-yellow-400 text-zinc-950'
                              : 'text-zinc-200 hover:bg-zinc-800'
                          }`}
                        >
                          <Icon className="h-4 w-4 shrink-0" />
                          {label}
                        </button>
                      )
                    })}
                  </div>
                )}
              </div>
            ) : (
              <>
                <button
                  type="button"
                  onClick={() => navigateTo('inventory')}
                  className={`flex items-center gap-1.5 border-b-2 px-4 py-2.5 text-sm font-semibold whitespace-nowrap transition ${
                    activeTab === 'inventory'
                      ? 'border-yellow-400 bg-zinc-900/70 text-yellow-400'
                      : 'border-transparent text-zinc-300 hover:bg-zinc-900/40 hover:text-white'
                  }`}
                >
                  <Package className="h-4 w-4" />
                  Stock Usage
                </button>
                <button
                  type="button"
                  onClick={() => navigateTo('guide')}
                  className={`flex items-center gap-1.5 border-b-2 px-4 py-2.5 text-sm font-semibold whitespace-nowrap transition ${
                    activeTab === 'guide'
                      ? 'border-yellow-400 bg-zinc-900/70 text-yellow-400'
                      : 'border-transparent text-zinc-300 hover:bg-zinc-900/40 hover:text-white'
                  }`}
                >
                  <BookOpen className="h-4 w-4" />
                  Staff Guide
                </button>
              </>
            )}
          </div>
        </nav>
      </header>

      <main className="mx-auto max-w-7xl px-3 pt-4 pb-24 sm:px-6 md:py-6">
        {visitedTabs.has('home') && (
          <div className={activeTab === 'home' ? 'block' : 'hidden'}>
            <HomeDashboard onNavigate={navigateTo} isOwner={isOwner} />
          </div>
        )}
        {visitedTabs.has('intake') && (
          <div className={activeTab === 'intake' ? 'block' : 'hidden'}>
            <IntakePanel
              initialLead={leadPrefill}
              onJobCreated={() => {
                setLeadPrefill(null)
                setKanbanRefresh((n) => n + 1)
                navigateTo('kanban')
              }}
            />
          </div>
        )}
        {visitedTabs.has('kanban') && (
          <div className={activeTab === 'kanban' ? 'block' : 'hidden'}>
            <KanbanBoard refreshTrigger={kanbanRefresh} isOwner={isOwner} />
          </div>
        )}
        {visitedTabs.has('payments') && (
          <div className={activeTab === 'payments' ? 'block' : 'hidden'}>
            <PaymentsAndCashbookPanel isOwner={isOwner} />
          </div>
        )}
        {visitedTabs.has('inventory') && (
          <div className={activeTab === 'inventory' ? 'block' : 'hidden'}>
            <InventoryPanel hierarchyRole={hierarchyRole} />
          </div>
        )}
        {isOwner && visitedTabs.has('attendance') && (
          <div className={activeTab === 'attendance' ? 'block' : 'hidden'}>
            <AttendancePanel isSuperAdmin={isSuperAdmin} isActive={activeTab === 'attendance'} />
          </div>
        )}
        {isOwner && visitedTabs.has('records') && (
          <div className={activeTab === 'records' ? 'block' : 'hidden'}>
            <PushAlertsAndArchivePanel
              isSuperAdmin={isSuperAdmin}
              branchName={auth.user?.branch_name || 'Your Branch'}
            />
          </div>
        )}
        {isOwner && visitedTabs.has('quotes') && (
          <div className={activeTab === 'quotes' ? 'block' : 'hidden'}>
            <EstimatesAndPickupsPanel
              onJobConverted={() => {
                setKanbanRefresh((n) => n + 1)
                navigateTo('kanban')
              }}
            />
          </div>
        )}
        {isOwner && visitedTabs.has('enquiries') && (
          <div className={activeTab === 'enquiries' ? 'block' : 'hidden'}>
            <EnquiriesPanel
              onConvertLead={(lead) => {
                setLeadPrefill(lead)
                navigateTo('intake')
              }}
            />
          </div>
        )}
        {isOwner && visitedTabs.has('payroll') && (
          <div className={activeTab === 'payroll' ? 'block' : 'hidden'}>
            <PayrollPanel />
          </div>
        )}
        {isOwner && visitedTabs.has('whatsapp') && (
          <div className={activeTab === 'whatsapp' ? 'block' : 'hidden'}>
            <WhatsAppFeed />
          </div>
        )}
        {isOwner && visitedTabs.has('analytics') && (
          <div className={activeTab === 'analytics' ? 'block' : 'hidden'}>
            <AnalyticsPanel />
          </div>
        )}
        {visitedTabs.has('guide') && (
          <div className={activeTab === 'guide' ? 'block' : 'hidden'}>
            <StaffGuidePanel onNavigate={navigateTo} />
          </div>
        )}
      </main>

      {/* Mobile Bottom Navigation Bar */}
      <nav className="fixed inset-x-0 bottom-0 z-30 border-t border-zinc-800 bg-zinc-950 text-white md:hidden print:hidden">
        <div className="grid grid-cols-5">
          {PRIMARY_TABS.map(({ id, label, icon: Icon }) => {
            const active = activeTab === id
            return (
              <button
                key={id}
                type="button"
                onClick={() => navigateTo(id)}
                className={`flex flex-col items-center justify-center gap-0.5 py-2 text-[10px] font-semibold ${
                  active ? 'text-yellow-400' : 'text-zinc-400'
                }`}
              >
                <Icon className="h-5 w-5" />
                <span className="truncate">{label}</span>
              </button>
            )
          })}
          <button
            type="button"
            onClick={() => setMobileMenuOpen((v) => !v)}
            className={`flex flex-col items-center justify-center gap-0.5 py-2 text-[10px] font-semibold ${
              mobileMenuOpen || !isPrimaryTab ? 'text-yellow-400' : 'text-zinc-400'
            }`}
          >
            <LayoutGrid className="h-5 w-5" />
            <span>{isOwner ? 'Admin' : 'Menu'}</span>
          </button>
        </div>
      </nav>

      {/* Mobile Drawer */}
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
              <span className="text-sm font-bold text-yellow-400">
                {isOwner ? 'Owner Admin Tools' : 'Staff Menu'}
              </span>
              <button
                type="button"
                onClick={() => setMobileMenuOpen(false)}
                className="rounded-lg p-1 text-zinc-400 hover:bg-zinc-800 hover:text-white"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <div className="grid grid-cols-3 gap-2">
              {(isOwner
                ? ADMIN_TABS
                : [
                    { id: 'inventory', label: 'Stock Usage', icon: Package },
                    { id: 'guide', label: 'Staff Guide', icon: BookOpen },
                  ]
              ).map(
                ({ id, label, icon: Icon }) => {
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
                }
              )}
              <button
                type="button"
                onClick={handleLogout}
                className="flex flex-col items-center gap-1.5 rounded-xl border border-rose-500/40 bg-zinc-900 p-3 text-center text-[11px] font-semibold text-rose-300"
              >
                <LogOut className="h-5 w-5" />
                <span>Logout</span>
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
