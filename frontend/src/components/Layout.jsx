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
  Settings,
  ShieldAlert,
  ShieldCheck,
  UploadCloud,
  X,
} from 'lucide-react'
import { useAuth } from '../hooks/useAuth'
import { BrandMark } from './BrandLogo'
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
      <div className="flex h-full flex-col border-r border-[#e1e6ef] bg-[#f0f4f9] text-[#1f1f1f] select-none">
        {/* Brand header */}
        <div
          className={`flex h-16 items-center ${
            compact ? 'justify-center px-2' : 'justify-between px-4'
          }`}
        >
          <NavLink
            to="/dashboard"
            onClick={() => setMobileOpen(false)}
            className="flex min-w-0 items-center gap-2.5"
          >
            <BrandMark size="sm" />
            {!compact && (
              <div className="min-w-0">
                <p className="truncate text-[16px] font-semibold tracking-tight text-[#1f1f1f]">
                  Legal Assistance AI
                </p>
                <p className="truncate text-[12.5px] font-medium text-[#5f6368]">
                  Gemini Legal Workspace
                </p>
              </div>
            )}
          </NavLink>

          {isMobile ? (
            <button
              type="button"
              className="rounded-full p-2 text-[#444746] hover:bg-[#e1e6ee] hover:text-[#1f1f1f]"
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
                className="hidden rounded-full p-2 text-[#444746] transition hover:bg-[#e1e6ee] hover:text-[#1f1f1f] lg:inline-flex"
              >
                <ChevronLeft className="h-4 w-4" />
              </button>
            )
          )}
        </div>

        {compact && !isMobile && (
          <div className="flex justify-center py-2">
            <button
              type="button"
              onClick={() => setCollapsed(false)}
              aria-label="Expand sidebar"
              className="rounded-full p-2 text-[#444746] transition hover:bg-[#e1e6ee] hover:text-[#1f1f1f]"
            >
              <ChevronRight className="h-4 w-4" />
            </button>
          </div>
        )}

        {/* Gemini-style Quick New Chat Pill */}
        <div className="px-3 pt-1 pb-2">
          <Link
            to="/chat"
            onClick={() => setMobileOpen(false)}
            className={`flex items-center rounded-full bg-[#dde3ea]/80 text-[14.5px] font-semibold text-[#1f1f1f] transition hover:bg-[#d3e3fd] hover:text-[#041e49] ${
              compact ? 'justify-center p-2.5' : 'gap-2.5 px-4 py-2.5'
            }`}
          >
            <MessageSquareText className="h-[18px] w-[18px] shrink-0 text-[#0b57d0]" />
            {!compact && <span>New chat</span>}
          </Link>
        </div>

        {/* Navigation groups */}
        <nav className="flex-1 space-y-5 overflow-y-auto px-3 py-3">
          {NAV_GROUPS.map((group) => (
            <div key={group.heading}>
              {!compact && (
                <p className="mb-1.5 px-3 text-[12px] font-semibold tracking-wider text-[#5f6368] uppercase">
                  {group.heading}
                </p>
              )}
              <div className="space-y-1">
                {group.items.map(({ to, label, icon: Icon }) => {
                  const navLink = (
                    <NavLink
                      key={to}
                      to={to}
                      onClick={() => setMobileOpen(false)}
                      className={({ isActive }) =>
                        `group flex items-center rounded-full text-[15px] font-medium transition-all duration-150 ${
                          compact ? 'justify-center p-2.5' : 'gap-3 px-3.5 py-2.5'
                        } ${
                          isActive
                            ? 'bg-[#d3e3fd] font-semibold text-[#041e49]'
                            : 'text-[#444746] hover:bg-[#e1e6ee]/80 hover:text-[#1f1f1f]'
                        }`
                      }
                    >
                      <Icon className="h-[18px] w-[18px] shrink-0" />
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
        <div className="border-t border-[#dde3ea] p-3">
          {!compact ? (
            <div className="mb-2.5 flex items-center gap-2.5 rounded-2xl bg-white/80 px-3 py-2.5 ring-1 ring-[#dde3ea]">
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#d3e3fd] text-[13px] font-bold text-[#041e49]">
                {initials}
              </div>
              <div className="min-w-0 flex-1">
                <p className="truncate text-[14px] font-semibold text-[#1f1f1f]">
                  {user?.full_name || 'Legal Reviewer'}
                </p>
                <p className="truncate text-[13px] text-[#5f6368]">{user?.email}</p>
              </div>
            </div>
          ) : (
            <div className="mb-2 flex justify-center">
              <Tooltip content={user?.email || 'Account'} position="right">
                <div className="flex h-9 w-9 items-center justify-center rounded-full bg-[#d3e3fd] text-xs font-bold text-[#041e49]">
                  {initials}
                </div>
              </Tooltip>
            </div>
          )}

          <button
            type="button"
            onClick={handleLogout}
            aria-label="Sign Out"
            className={`flex w-full items-center justify-center rounded-full border border-[#dde3ea] bg-white/80 text-[14.5px] font-medium text-[#444746] transition hover:bg-white hover:text-[#1f1f1f] ${
              compact ? 'p-2.5' : 'gap-2 px-3 py-2.5'
            }`}
          >
            <LogOut className="h-4 w-4 shrink-0" />
            {!compact && <span>Sign Out</span>}
          </button>
        </div>
      </div>
    )
  }

  return (
    <div className="flex min-h-screen overflow-x-clip bg-white text-[#1f1f1f]">
      {/* Desktop persistent sidebar */}
      <aside
        className={`hidden shrink-0 transition-[width] duration-200 lg:block ${
          collapsed ? 'w-[76px]' : 'w-[276px]'
        }`}
      >
        <div className="sticky top-0 h-screen">{renderSidebar(false)}</div>
      </aside>

      {/* Mobile slide-over drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-slate-950/35 backdrop-blur-[2px]"
            onClick={() => setMobileOpen(false)}
          />
          <div className="relative z-10 w-[276px] max-w-[85vw]">{renderSidebar(true)}</div>
        </div>
      )}

      {/* Main workspace column */}
      <div className="flex min-w-0 flex-1 flex-col bg-white">
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-4 border-b border-[#eef2f6] bg-white/95 px-4 backdrop-blur-md sm:px-6 lg:px-8">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="rounded-full p-2 text-[#444746] transition hover:bg-[#f0f4f9] lg:hidden"
              aria-label="Open menu"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="min-w-0">
              <p className="truncate text-[17px] font-semibold text-[#1f1f1f]">{currentSection}</p>
              <p className="hidden items-center gap-1.5 text-[13px] text-[#5f6368] sm:flex">
                <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />
                <span>Evidence-Grounded Legal Review • Not Legal Advice</span>
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <Link
              to="/upload"
              className="hidden items-center gap-2 rounded-full bg-[#f0f4f9] px-4 py-2 text-[14px] font-medium text-[#1f1f1f] transition hover:bg-[#d3e3fd] hover:text-[#041e49] sm:inline-flex"
            >
              <UploadCloud className="h-4 w-4 text-[#0b57d0]" />
              <span>Quick Upload</span>
            </Link>
            <div className="hidden items-center gap-2 rounded-full border border-[#e1e6ef] bg-[#f8fafd] px-3.5 py-1.5 text-[13.5px] text-[#444746] md:flex">
              <span className="h-2 w-2 rounded-full bg-emerald-500" />
              <span className="max-w-[220px] truncate font-medium text-[#1f1f1f]">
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
