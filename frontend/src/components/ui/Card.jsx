import { ArrowUpRight } from 'lucide-react'
import { Link } from 'react-router-dom'

export function Card({ children, className = '', hover = false }) {
  return (
    <div
      className={`min-w-0 rounded-2xl border border-[#e1e6ef] bg-white shadow-[var(--shadow-card)] ${
        hover ? 'transition-all duration-150 hover:border-[#c2d4f8] hover:shadow-sm' : ''
      } ${className}`}
    >
      {children}
    </div>
  )
}

export function CardHeader({ title, subtitle, action, className = '' }) {
  return (
    <div
      className={`flex min-w-0 flex-wrap items-center justify-between gap-3 border-b border-[#eef2f6] px-6 py-4 ${className}`}
    >
      <div className="min-w-0 flex-1">
        <h2 className="truncate text-[18px] font-semibold tracking-tight text-[#1f1f1f]">{title}</h2>
        {subtitle && <p className="mt-1 text-[14px] text-[#5f6368]">{subtitle}</p>}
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
    indigo: 'bg-[#e8f0fe] text-[#0b57d0] ring-1 ring-[#d3e3fd]',
    sky: 'bg-sky-50 text-sky-700 ring-1 ring-sky-100',
    amber: 'bg-amber-50 text-amber-700 ring-1 ring-amber-100',
    emerald: 'bg-emerald-50 text-emerald-700 ring-1 ring-emerald-100',
    rose: 'bg-rose-50 text-rose-700 ring-1 ring-rose-100',
  }

  const body = (
    <div className="group flex h-full flex-col justify-between rounded-2xl border border-[#e1e6ef] bg-[#f8fafd] p-5 transition-all duration-150 hover:border-[#c2d4f8] hover:bg-white hover:shadow-sm">
      <div className="flex items-start justify-between gap-3">
        <div
          className={`flex h-10 w-10 items-center justify-center rounded-xl ${toneMap[tone] || toneMap.indigo}`}
        >
          <Icon className="h-5 w-5" />
        </div>
        {to && (
          <ArrowUpRight className="h-4 w-4 text-slate-400 transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:text-[#0b57d0]" />
        )}
      </div>
      <div className="mt-4">
        {loading ? (
          <div className="h-8 w-16 animate-pulse rounded-md bg-slate-200" />
        ) : (
          <p className="text-[28px] leading-tight font-bold tracking-tight text-[#1f1f1f] tabular-nums">{value}</p>
        )}
        <p className="mt-1.5 text-[14.5px] font-medium text-[#1f1f1f]">{label}</p>
        {sublabel && <p className="mt-0.5 text-[13px] text-[#5f6368]">{sublabel}</p>}
      </div>
    </div>
  )

  return to ? <Link to={to}>{body}</Link> : body
}
