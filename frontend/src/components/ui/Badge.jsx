const TONES = {
  neutral: 'bg-slate-100 text-slate-700 border-slate-200',
  indigo: 'bg-indigo-50 text-indigo-700 border-indigo-200/80',
  emerald: 'bg-emerald-50 text-emerald-700 border-emerald-200/80',
  amber: 'bg-amber-50 text-amber-800 border-amber-200/80',
  rose: 'bg-rose-50 text-rose-700 border-rose-200/80',
  sky: 'bg-sky-50 text-sky-700 border-sky-200/80',
}

export function Badge({ children, tone = 'neutral', dot = false, className = '' }) {
  const dotColors = {
    neutral: 'bg-slate-400',
    indigo: 'bg-indigo-500',
    emerald: 'bg-emerald-500',
    amber: 'bg-amber-500',
    rose: 'bg-rose-500',
    sky: 'bg-sky-500',
  }

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold tracking-tight ${TONES[tone] || TONES.neutral} ${className}`}
    >
      {dot && <span className={`h-1.5 w-1.5 rounded-full ${dotColors[tone] || dotColors.neutral}`} />}
      {children}
    </span>
  )
}

export function StatusBadge({ status }) {
  const normalized = (status || '').toLowerCase()
  const tone =
    normalized === 'completed' || normalized === 'indexed' || normalized === 'healthy'
      ? 'emerald'
      : normalized === 'failed' || normalized === 'error'
        ? 'rose'
        : normalized === 'processing' || normalized === 'pending' || normalized === 'queued'
          ? 'amber'
          : 'neutral'

  return (
    <Badge tone={tone} dot className="capitalize">
      {status || 'unknown'}
    </Badge>
  )
}

export function RiskBadge({ severity }) {
  const tone =
    severity === 'High'
      ? 'rose'
      : severity === 'Medium'
        ? 'amber'
        : severity === 'Low'
          ? 'sky'
          : 'neutral'
  return (
    <Badge tone={tone} dot>
      {severity} Risk
    </Badge>
  )
}

export function FileTypeBadge({ fileType }) {
  const upper = (fileType || '').toUpperCase()
  const tone = upper === 'PDF' ? 'rose' : upper === 'DOCX' ? 'indigo' : 'emerald'
  return <Badge tone={tone}>{upper || 'FILE'}</Badge>
}
