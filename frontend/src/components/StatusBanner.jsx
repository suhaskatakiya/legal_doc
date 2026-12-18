import { AlertTriangle, CheckCircle2, Info, ShieldAlert, X, XCircle } from 'lucide-react'

const STYLES = {
  error: {
    box: 'border-rose-200 bg-rose-50/90 text-rose-950',
    icon: XCircle,
    iconColor: 'text-rose-600',
  },
  success: {
    box: 'border-emerald-200 bg-emerald-50/90 text-emerald-950',
    icon: CheckCircle2,
    iconColor: 'text-emerald-600',
  },
  warning: {
    box: 'border-amber-200 bg-amber-50/90 text-amber-950',
    icon: AlertTriangle,
    iconColor: 'text-amber-600',
  },
  info: {
    box: 'border-indigo-200 bg-indigo-50/80 text-indigo-950',
    icon: Info,
    iconColor: 'text-indigo-600',
  },
}

export function StatusBanner({ type = 'info', message, onDismiss, className = '' }) {
  if (!message) return null
  const cfg = STYLES[type] || STYLES.info
  const Icon = cfg.icon

  return (
    <div
      role="alert"
      className={`flex items-start justify-between gap-3 rounded-xl border px-4 py-3.5 text-[15px] shadow-2xs animate-fade-slide-up ${cfg.box} ${className}`}
    >
      <div className="flex items-start gap-3">
        <Icon className={`mt-0.5 h-[18px] w-[18px] shrink-0 ${cfg.iconColor}`} />
        <p className="text-[14.5px] font-medium leading-relaxed sm:text-[15px]">{message}</p>
      </div>
      {onDismiss && (
        <button
          type="button"
          onClick={onDismiss}
          className="rounded-md p-1 opacity-65 transition hover:bg-black/5 hover:opacity-100"
          aria-label="Dismiss message"
        >
          <X className="h-3.5 w-3.5" />
        </button>
      )}
    </div>
  )
}

export function LegalDisclaimer({ text }) {
  const defaultText =
    text ||
    'Legal Assistance AI performs informational document screening with verifiable source excerpts only. Outputs do not constitute legal advice or replace review by a qualified attorney.'
  return (
    <div className="flex items-start gap-3 rounded-2xl border border-[#e1e6ef] bg-[#f8fafd] px-4 py-3.5 text-[14px] text-[#444746]">
      <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-amber-100/90 text-amber-700">
        <ShieldAlert className="h-4 w-4" />
      </div>
      <p className="leading-relaxed">
        <span className="font-semibold text-slate-800">Informational Notice: </span>
        {defaultText}
      </p>
    </div>
  )
}
