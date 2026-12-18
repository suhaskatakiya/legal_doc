import { AlertTriangle, RefreshCw } from 'lucide-react'
import { Button } from './Button'

export function PageHeader({ title, description, badge = null, actions = null, backLink = null }) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-4 pb-1">
      <div className="min-w-0">
        {backLink && <div className="mb-2">{backLink}</div>}
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-[30px] leading-tight font-bold tracking-tight text-[#1f1f1f] sm:text-[34px]">
            {title}
          </h1>
          {badge}
        </div>
        {description && (
          <p className="mt-1.5 max-w-3xl text-[15.5px] leading-relaxed text-[#5f6368]">
            {description}
          </p>
        )}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-3">{actions}</div>}
    </div>
  )
}

export function EmptyState({ icon: Icon, title, description, action = null, className = '' }) {
  return (
    <div
      className={`flex flex-col items-center justify-center rounded-3xl border border-[#e1e6ef] bg-[#f8fafd] px-6 py-12 text-center ${className}`}
    >
      {Icon && (
        <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-[#e8f0fe] text-[#0b57d0]">
          <Icon className="h-6 w-6" />
        </div>
      )}
      <h3 className="mt-4 text-[18px] font-semibold text-[#1f1f1f]">{title}</h3>
      {description && (
        <p className="mt-1.5 max-w-lg text-[15px] leading-relaxed text-[#5f6368]">{description}</p>
      )}
      {action && <div className="mt-5">{action}</div>}
    </div>
  )
}

export function ErrorState({ title = 'Unable to load data', message, onRetry }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-rose-200 bg-rose-50/70 px-6 py-10 text-center">
      <div className="flex h-11 w-11 items-center justify-center rounded-full bg-rose-100 text-rose-600">
        <AlertTriangle className="h-5 w-5" />
      </div>
      <h3 className="mt-3.5 text-[18px] font-semibold text-rose-950">{title}</h3>
      {message && <p className="mt-1.5 max-w-lg text-[15px] text-rose-800">{message}</p>}
      {onRetry && (
        <Button variant="secondary" size="sm" icon={RefreshCw} onClick={onRetry} className="mt-4">
          Retry
        </Button>
      )}
    </div>
  )
}
