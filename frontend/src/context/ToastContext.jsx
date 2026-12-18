import { useCallback, useMemo, useState } from 'react'
import { CheckCircle2, Info, AlertTriangle, X, XCircle } from 'lucide-react'
import { ToastContext } from './toastContextValue'

const TOAST_STYLES = {
  success: {
    wrap: 'border-emerald-200 bg-white text-slate-900 shadow-lg',
    accent: 'bg-emerald-500',
    icon: CheckCircle2,
    iconColor: 'text-emerald-600',
  },
  error: {
    wrap: 'border-rose-200 bg-white text-slate-900 shadow-lg',
    accent: 'bg-rose-500',
    icon: XCircle,
    iconColor: 'text-rose-600',
  },
  warning: {
    wrap: 'border-amber-200 bg-white text-slate-900 shadow-lg',
    accent: 'bg-amber-500',
    icon: AlertTriangle,
    iconColor: 'text-amber-600',
  },
  info: {
    wrap: 'border-slate-200 bg-white text-slate-900 shadow-lg',
    accent: 'bg-indigo-600',
    icon: Info,
    iconColor: 'text-indigo-600',
  },
}

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([])

  const dismiss = useCallback((id) => {
    setToasts((prev) => prev.filter((item) => item.id !== id))
  }, [])

  const push = useCallback(
    ({ title, message, type = 'info', duration = 3200 }) => {
      const id = `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
      setToasts((prev) => [...prev.slice(-1), { id, title, message, type }])
      if (duration > 0) {
        setTimeout(() => {
          dismiss(id)
        }, duration)
      }
      return id
    },
    [dismiss],
  )

  const toast = useMemo(
    () => ({
      success: (message, title = 'Success') => push({ type: 'success', title, message }),
      error: (message, title = 'Action failed') =>
        push({ type: 'error', title, message, duration: 6000 }),
      warning: (message, title = 'Attention') => push({ type: 'warning', title, message }),
      info: (message, title = 'Notice') => push({ type: 'info', title, message }),
      dismiss,
    }),
    [push, dismiss],
  )

  return (
    <ToastContext.Provider value={toast}>
      {children}
      <div
        aria-live="polite"
        className="pointer-events-none fixed right-4 bottom-4 z-50 flex w-full max-w-sm flex-col gap-2.5 sm:right-6 sm:bottom-6"
      >
        {toasts.map((item) => {
          const style = TOAST_STYLES[item.type] || TOAST_STYLES.info
          const Icon = style.icon
          return (
            <div
              key={item.id}
              role="status"
              className={`pointer-events-auto relative flex items-start gap-3 overflow-hidden rounded-xl border p-3.5 animate-toast-in ${style.wrap}`}
            >
              <div className={`absolute inset-y-0 left-0 w-1 ${style.accent}`} />
              <Icon className={`mt-0.5 ml-1 h-4 w-4 shrink-0 ${style.iconColor}`} />
              <div className="min-w-0 flex-1">
                {item.title && (
                  <p className="text-sm font-semibold text-slate-900">{item.title}</p>
                )}
                <p className="mt-0.5 text-[13.5px] leading-relaxed text-slate-600">{item.message}</p>
              </div>
              <button
                type="button"
                onClick={() => dismiss(item.id)}
                className="rounded-md p-1 text-slate-400 transition hover:bg-slate-100 hover:text-slate-600"
                aria-label="Dismiss notification"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          )
        })}
      </div>
    </ToastContext.Provider>
  )
}
