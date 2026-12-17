import { ArrowUpRight } from 'lucide-react'
import { Link } from 'react-router-dom'

export function Card({ children, className = '', hover = false }) {
  return (
    <div
      className={`min-w-0 rounded-xl border border-slate-200/90 bg-white shadow-[var(--shadow-card)] ${
        hover ? 'transition-all duration-150 hover:border-slate-300 hover:shadow-sm' : ''
      } ${className}`}
    >
      {children}
    </div>
  )
}

export function CardHeader({ title, subtitle, action, className = '' }) {
  return (
    <div
      className={`flex min-w-0 flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-5 py-3.5 ${className}`}
    >
      <div className="min-w-0 flex-1">
        <h2 className="truncate text-sm font-semibold text-slate-900">{title}</h2>
        {subtitle && <p className="mt-0.5 text-xs text-slate-500">{subtitle}</p>}
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  )
}

export function CardContent({ children, className = '' }) {
  return <div className={`min-w-0 p-5 ${className}`}>{children}</div>
}

export function StatCard({
  label,
  value,
  sublabel,
  icon: Icon,
  to,
  tone = 'indigo',
  loading = false,
}) {
  const toneMap = {
    indigo: 'bg-indigo-50 text-indigo-600 ring-1 ring-indigo-100',
    sky: 'bg-sky-50 text-sky-600 ring-1 ring-sky-100',
    amber: 'bg-amber-50 text-amber-600 ring-1 ring-amber-100',
    emerald: 'bg-emerald-50 text-emerald-600 ring-1 ring-emerald-100',
    rose: 'bg-rose-50 text-rose-600 ring-1 ring-rose-100',
  }

  const body = (
    <div className="group flex h-full flex-col justify-between rounded-xl border border-slate-200/90 bg-white p-5 shadow-[var(--shadow-card)] transition-all duration-150 hover:border-indigo-200 hover:shadow-sm">
      <div className="flex items-start justify-between gap-3">
        <div
          className={`flex h-9 w-9 items-center justify-center rounded-lg ${toneMap[tone] || toneMap.indigo}`}
        >
          <Icon className="h-4 w-4" />
        </div>
        {to && (
          <ArrowUpRight className="h-4 w-4 text-slate-300 transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:text-indigo-500" />
        )}
      </div>
      <div className="mt-4">
        {loading ? (
          <div className="h-7 w-14 animate-pulse rounded-md bg-slate-200" />
        ) : (
          <p className="text-2xl font-bold tracking-tight text-slate-900 tabular-nums">{value}</p>
        )}
        <p className="mt-1 text-xs font-medium text-slate-600">{label}</p>
        {sublabel && <p className="mt-0.5 text-[11px] text-slate-400">{sublabel}</p>}
      </div>
    </div>
  )

  return to ? <Link to={to}>{body}</Link> : body
}
