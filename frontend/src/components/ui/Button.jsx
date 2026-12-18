import { Loader2 } from 'lucide-react'

const VARIANTS = {
  primary:
    'bg-[#0b57d0] text-white shadow-2xs hover:bg-[#0842a0] active:bg-[#06327a] border border-[#0b57d0] focus-visible:ring-[#1a73e8]/30',
  secondary:
    'bg-white text-[#1f1f1f] border border-[#dde3ea] shadow-2xs hover:bg-[#f0f4f9] hover:border-[#c2d4f8] focus-visible:ring-slate-400/30',
  dark:
    'bg-[#1f1f1f] text-white border border-[#1f1f1f] shadow-2xs hover:bg-[#303030] focus-visible:ring-slate-500/30',
  ghost:
    'bg-transparent text-[#444746] border border-transparent hover:bg-[#f0f4f9] hover:text-[#1f1f1f] focus-visible:ring-slate-400/30',
  subtle:
    'bg-[#e8f0fe] text-[#0b57d0] border border-[#d3e3fd] hover:bg-[#d3e3fd] focus-visible:ring-[#1a73e8]/30',
  danger:
    'bg-rose-600 text-white border border-rose-600 shadow-2xs hover:bg-rose-700 focus-visible:ring-rose-500/30',
  dangerSubtle:
    'bg-rose-50 text-rose-700 border border-rose-200 hover:bg-rose-100 focus-visible:ring-rose-500/30',
}

const SIZES = {
  xs: 'h-8.5 px-3.5 text-[13.5px] gap-1.5 rounded-full',
  sm: 'h-10 px-4.5 text-[14.5px] gap-2 rounded-full',
  md: 'h-11 px-5.5 text-[15px] gap-2 rounded-full',
  lg: 'h-12 px-6.5 text-[16px] gap-2.5 rounded-full',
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
        <Loader2 className="h-4 w-4 animate-spin" />
      ) : (
        Icon && <Icon className="h-4 w-4 shrink-0" />
      )}
      {children}
      {!loading && RightIcon && <RightIcon className="h-4 w-4 shrink-0" />}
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
  const box = size === 'xs' ? 'h-8 w-8 rounded-full' : 'h-9 w-9 rounded-full'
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
