import { useState } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import {
  Activity,
  ChevronLeft,
  ChevronRight,
  FileCheck2,
  FileDown,
  FolderOpen,
  GitCompare,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquareText,
  Scale,
  Settings,
  ShieldAlert,
  ShieldCheck,
  UploadCloud,
  X,
} from 'lucide-react'
import { useAuth } from '../hooks/useAuth'
import { Tooltip } from './ui'

const NAV_GROUPS = [
  {
    heading: 'Overview',
    items: [
      { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
      { to: '/upload', label: 'Upload Document', icon: UploadCloud },
      { to: '/documents', label: 'Document Library', icon: FolderOpen },
      { to: '/jobs', label: 'Processing Jobs', icon: Activity },
    ],
  },
  {
    heading: 'Legal Intelligence',
    items: [
      { to: '/chat', label: 'AI Document Chat', icon: MessageSquareText },
      { to: '/analysis/clauses', label: 'Clause Analysis', icon: FileCheck2 },
      { to: '/analysis/risks', label: 'Risk Analysis', icon: ShieldAlert },
      { to: '/comparisons', label: 'Contract Comparison', icon: GitCompare },
      { to: '/reports', label: 'PDF Reports', icon: FileDown },
    ],
  },
  {
    heading: 'Workspace',
    items: [{ to: '/settings', label: 'Settings & Profile', icon: Settings }],
  },
]

const PAGE_TITLES = [
  { match: /^\/dashboard/, title: 'Workspace Overview' },
  { match: /^\/upload/, title: 'Upload Document' },
  { match: /^\/documents\/.+/, title: 'Document Viewer' },
  { match: /^\/documents/, title: 'Document Library' },
  { match: /^\/jobs/, title: 'Processing Jobs' },
  { match: /^\/chat/, title: 'AI Document Chat' },
  { match: /^\/analysis\/clauses/, title: 'Clause Analysis' },
  { match: /^\/analysis\/risks/, title: 'Risk Screening' },
  { match: /^\/comparisons/, title: 'Contract Comparison' },
  { match: /^\/reports/, title: 'PDF Reports' },
  { match: /^\/settings/, title: 'Settings & Profile' },
]

export function Layout() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [mobileOpen, setMobileOpen] = useState(false)
  const [collapsed, setCollapsed] = useState(false)

  const handleLogout = () => {
    logout('You have signed out safely.')
    navigate('/login')
  }

  const currentSection =
    PAGE_TITLES.find((item) => item.match.test(location.pathname))?.title || 'Legal Workspace'

  const initials = (user?.full_name || user?.email || 'U')
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0])
    .join('')
    .toUpperCase()

  const renderSidebar = (isMobile = false) => {
    const compact = !isMobile && collapsed
    return (
      <div className="flex h-full flex-col border-r border-slate-800/80 bg-[#0b1120] text-slate-100 select-none">
        {/* Brand header */}
        <div
          className={`flex h-15 items-center border-b border-slate-800/80 ${
            compact ? 'justify-center px-2' : 'justify-between px-4'
          }`}
        >
          <NavLink
            to="/dashboard"
            onClick={() => setMobileOpen(false)}
            className="flex min-w-0 items-center gap-2.5"
          >
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-indigo-600 text-white shadow-sm ring-1 ring-indigo-400/30">
              <Scale className="h-4 w-4" />
            </div>
            {!compact && (
              <div className="min-w-0">
                <p className="truncate text-sm font-semibold tracking-tight text-white">
                  LexGuard AI
                </p>
                <p className="truncate text-[11px] font-medium text-slate-400">
                  Legal RAG Platform
                </p>
              </div>
            )}
          </NavLink>

          {isMobile ? (
            <button
              type="button"
              className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
              onClick={() => setMobileOpen(false)}
              aria-label="Close navigation"
            >
              <X className="h-4 w-4" />
            </button>
          ) : (
            !compact && (
              <button
                type="button"
                onClick={() => setCollapsed(true)}
                aria-label="Collapse sidebar"
                className="hidden rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-800 hover:text-white lg:inline-flex"
              >
                <ChevronLeft className="h-4 w-4" />
              </button>
            )
          )}
        </div>

        {compact && !isMobile && (
          <div className="flex justify-center border-b border-slate-800/80 py-2">
            <button
              type="button"
              onClick={() => setCollapsed(false)}
              aria-label="Expand sidebar"
              className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-800 hover:text-white"
            >
              <ChevronRight className="h-4 w-4" />
            </button>
          </div>
        )}

        {/* Navigation groups */}
        <nav className="flex-1 space-y-5 overflow-y-auto px-2.5 py-4">
          {NAV_GROUPS.map((group) => (
            <div key={group.heading}>
              {!compact && (
                <p className="mb-1.5 px-2.5 text-[10px] font-semibold tracking-wider text-slate-500 uppercase">
                  {group.heading}
                </p>
              )}
              <div className="space-y-0.5">
                {group.items.map(({ to, label, icon: Icon }) => {
                  const navLink = (
                    <NavLink
                      key={to}
                      to={to}
                      onClick={() => setMobileOpen(false)}
                      className={({ isActive }) =>
                        `group flex items-center rounded-lg text-[13px] font-medium transition-all duration-150 ${
                          compact ? 'justify-center p-2.5' : 'gap-2.5 px-2.5 py-2'
                        } ${
                          isActive
                            ? 'bg-indigo-600/95 text-white shadow-xs ring-1 ring-indigo-400/30'
                            : 'text-slate-300/90 hover:bg-slate-800/75 hover:text-white'
                        }`
                      }
                    >
                      <Icon className="h-4 w-4 shrink-0" />
                      {!compact && <span className="truncate">{label}</span>}
                    </NavLink>
                  )
                  return compact ? (
                    <Tooltip key={to} content={label} position="right">
                      {navLink}
                    </Tooltip>
                  ) : (
                    navLink
                  )
                })}
              </div>
            </div>
          ))}
        </nav>

        {/* User profile & sign out */}
        <div className="border-t border-slate-800/80 p-3">
          {!compact ? (
            <div className="mb-2.5 flex items-center gap-2.5 rounded-xl border border-slate-800 bg-slate-900/75 px-3 py-2.5">
              <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-indigo-500/20 text-xs font-semibold text-indigo-300 ring-1 ring-indigo-500/30">
                {initials}
              </div>
              <div className="min-w-0 flex-1">
                <p className="truncate text-xs font-semibold text-white">
                  {user?.full_name || 'Legal Reviewer'}
                </p>
                <p className="truncate text-[11px] text-slate-400">{user?.email}</p>
              </div>
            </div>
          ) : (
            <div className="mb-2 flex justify-center">
              <Tooltip content={user?.email || 'Account'} position="right">
                <div className="flex h-8 w-8 items-center justify-center rounded-full bg-indigo-500/20 text-xs font-semibold text-indigo-300 ring-1 ring-indigo-500/30">
                  {initials}
                </div>
              </Tooltip>
            </div>
          )}

          <button
            type="button"
            onClick={handleLogout}
            aria-label="Sign Out"
            className={`flex w-full items-center justify-center rounded-lg border border-slate-800 bg-slate-900/50 text-xs font-medium text-slate-300 transition hover:border-slate-700 hover:bg-slate-800 hover:text-white ${
              compact ? 'p-2' : 'gap-2 px-3 py-2'
            }`}
          >
            <LogOut className="h-3.5 w-3.5 shrink-0" />
            {!compact && <span>Sign Out</span>}
          </button>
        </div>
      </div>
    )
  }

  return (
    <div className="flex min-h-screen overflow-x-clip bg-[#f8fafc] text-slate-900">
      {/* Desktop persistent sidebar */}
      <aside
        className={`hidden shrink-0 transition-[width] duration-200 lg:block ${
          collapsed ? 'w-[72px]' : 'w-64'
        }`}
      >
        <div className="sticky top-0 h-screen">{renderSidebar(false)}</div>
      </aside>

      {/* Mobile slide-over drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-slate-950/60 backdrop-blur-[2px]"
            onClick={() => setMobileOpen(false)}
          />
          <div className="relative z-10 w-64 max-w-[85vw]">{renderSidebar(true)}</div>
        </div>
      )}

      {/* Main workspace column */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-15 items-center justify-between gap-4 border-b border-slate-200/90 bg-white/90 px-4 backdrop-blur-md sm:px-6 lg:px-8">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="rounded-lg border border-slate-200 bg-white p-2 text-slate-600 transition hover:bg-slate-100 lg:hidden"
              aria-label="Open menu"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div className="min-w-0">
              <p className="truncate text-sm font-semibold text-slate-900">{currentSection}</p>
              <p className="hidden items-center gap-1.5 text-[11px] text-slate-500 sm:flex">
                <ShieldCheck className="h-3 w-3 text-emerald-600" />
                <span>Evidence-Grounded Legal Review • Not Legal Advice</span>
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <Link
              to="/upload"
              className="hidden items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-700 transition hover:border-indigo-200 hover:bg-indigo-50 hover:text-indigo-700 sm:inline-flex"
            >
              <UploadCloud className="h-3.5 w-3.5" />
              <span>Quick Upload</span>
            </Link>
            <div className="hidden items-center gap-2 rounded-full border border-slate-200 bg-slate-50/80 px-3 py-1 text-xs text-slate-600 md:flex">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
              <span className="max-w-[200px] truncate font-medium text-slate-800">
                {user?.email}
              </span>
            </div>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6 lg:p-8">
          <div className="mx-auto max-w-7xl animate-fade-slide-up">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  )
}
