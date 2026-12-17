import { AlertTriangle, CheckCircle2, Info, X, XCircle } from 'lucide-react'

const STYLES = {
  error: {
    box: 'border-rose-200 bg-rose-50 text-rose-900',
    icon: XCircle,
    iconColor: 'text-rose-600',
  },
  success: {
    box: 'border-emerald-200 bg-emerald-50 text-emerald-900',
    icon: CheckCircle2,
    iconColor: 'text-emerald-600',
  },
  warning: {
    box: 'border-amber-200 bg-amber-50 text-amber-900',
    icon: AlertTriangle,
    iconColor: 'text-amber-600',
  },
  info: {
    box: 'border-sky-200 bg-sky-50 text-sky-900',
    icon: Info,
    iconColor: 'text-sky-600',
  },
}

export function StatusBanner({ type = 'info', message, onDismiss, className = '' }) {
  if (!message) return null
  const cfg = STYLES[type] || STYLES.info
  const Icon = cfg.icon

  return (
    <div
      role="alert"
      className={`flex items-start justify-between gap-3 rounded-lg border px-4 py-3 text-sm ${cfg.box} ${className}`}
    >
      <div className="flex items-start gap-2.5">
        <Icon className={`mt-0.5 h-4 w-4 shrink-0 ${cfg.iconColor}`} />
        <p className="leading-relaxed">{message}</p>
      </div>
      {onDismiss && (
        <button
          type="button"
          onClick={onDismiss}
          className="rounded p-0.5 opacity-70 hover:opacity-100"
          aria-label="Dismiss message"
        >
          <X className="h-4 w-4" />
        </button>
      )}
    </div>
  )
}

export function LegalDisclaimer({ text }) {
  const defaultText =
    text ||
    'AI Legal Document Analyzer provides informational screening with verifiable source excerpts only. It does not constitute legal advice or replace review by a qualified attorney.'
  return (
    <div className="flex items-start gap-2.5 rounded-lg border border-slate-200 bg-slate-100/80 px-4 py-3 text-xs text-slate-600">
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
      <p>{defaultText}</p>
    </div>
  )
}
