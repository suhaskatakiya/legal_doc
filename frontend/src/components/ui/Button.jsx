import { Loader2 } from 'lucide-react'

const VARIANTS = {
  primary:
    'bg-indigo-600 text-white shadow-xs hover:bg-indigo-700 active:bg-indigo-800 border border-indigo-600 focus-visible:ring-indigo-500/30',
  secondary:
    'bg-white text-slate-700 border border-slate-200 shadow-xs hover:bg-slate-50 hover:border-slate-300 hover:text-slate-900 focus-visible:ring-slate-400/30',
  dark:
    'bg-slate-900 text-white border border-slate-900 shadow-xs hover:bg-slate-800 focus-visible:ring-slate-500/30',
  ghost:
    'bg-transparent text-slate-600 border border-transparent hover:bg-slate-100 hover:text-slate-900 focus-visible:ring-slate-400/30',
  subtle:
    'bg-indigo-50 text-indigo-700 border border-indigo-200/70 hover:bg-indigo-100 focus-visible:ring-indigo-500/30',
  danger:
    'bg-rose-600 text-white border border-rose-600 shadow-xs hover:bg-rose-700 focus-visible:ring-rose-500/30',
  dangerSubtle:
    'bg-rose-50 text-rose-700 border border-rose-200 hover:bg-rose-100 focus-visible:ring-rose-500/30',
}

const SIZES = {
  xs: 'h-7 px-2.5 text-xs gap-1.5 rounded-md',
  sm: 'h-8 px-3 text-xs gap-1.5 rounded-lg',
  md: 'h-9 px-4 text-sm gap-2 rounded-lg',
  lg: 'h-11 px-5 text-sm gap-2 rounded-xl',
}

export function Button({
  children,
  variant = 'primary',
  size = 'md',
  loading = false,
  disabled = false,
  icon: Icon = null,
  rightIcon: RightIcon = null,
  type = 'button',
  className = '',
  ...props
}) {
  const isDisabled = disabled || loading

  return (
    <button
      type={type}
      disabled={isDisabled}
      className={`inline-flex shrink-0 items-center justify-center font-medium transition-all duration-150 focus-visible:ring-4 focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-55 ${VARIANTS[variant] || VARIANTS.primary} ${SIZES[size] || SIZES.md} ${className}`}
      {...props}
    >
      {loading ? (
        <Loader2 className="h-3.5 w-3.5 animate-spin" />
      ) : (
        Icon && <Icon className="h-3.5 w-3.5 shrink-0" />
      )}
      {children}
      {!loading && RightIcon && <RightIcon className="h-3.5 w-3.5 shrink-0" />}
    </button>
  )
}

export function IconButton({
  icon: Icon,
  label,
  variant = 'ghost',
  size = 'sm',
  className = '',
  ...props
}) {
  const box = size === 'xs' ? 'h-7 w-7 rounded-md' : 'h-8 w-8 rounded-lg'
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      className={`inline-flex shrink-0 items-center justify-center transition-colors focus-visible:ring-4 focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-50 ${VARIANTS[variant] || VARIANTS.ghost} ${box} ${className}`}
      {...props}
    >
      <Icon className="h-4 w-4" />
    </button>
  )
}
