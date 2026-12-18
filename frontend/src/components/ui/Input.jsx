import { useState } from 'react'
import { ChevronDown, Eye, EyeOff, Search, X } from 'lucide-react'

const BASE_FIELD =
  'w-full rounded-xl border bg-[#f8fafd] text-[15.5px] text-[#1f1f1f] placeholder:text-slate-400 transition-colors focus:bg-white focus:outline-none focus:ring-3 disabled:cursor-not-allowed disabled:bg-[#f0f4f9] disabled:text-slate-500'

export function Input({
  id,
  label,
  hint,
  error,
  leftIcon: LeftIcon = null,
  className = '',
  inputClassName = '',
  ...props
}) {
  return (
    <div className={className}>
      {label && (
        <label htmlFor={id} className="mb-1.5 block text-sm font-semibold text-slate-700">
          {label}
        </label>
      )}
      <div className="relative">
        {LeftIcon && (
          <LeftIcon className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-slate-400" />
        )}
        <input
          id={id}
          className={`${BASE_FIELD} py-2.5 ${LeftIcon ? 'pl-10' : 'pl-3.5'} pr-3.5 ${
            error
              ? 'border-rose-300 focus:border-rose-500 focus:ring-rose-500/15'
              : 'border-[#dde3ea] hover:border-[#c2d4f8] focus:border-[#1a73e8] focus:ring-[#1a73e8]/15'
          } ${inputClassName}`}
          {...props}
        />
      </div>
      {error && <p className="mt-1.5 text-[13.5px] font-medium text-rose-600">{error}</p>}
      {!error && hint && <p className="mt-1.5 text-[13.5px] text-slate-500">{hint}</p>}
    </div>
  )
}

export function PasswordInput({
  id,
  label,
  hint,
  error,
  className = '',
  inputClassName = '',
  ...props
}) {
  const [visible, setVisible] = useState(false)

  return (
    <div className={className}>
      {label && (
        <label htmlFor={id} className="mb-1.5 block text-sm font-semibold text-slate-700">
          {label}
        </label>
      )}
      <div className="relative">
        <input
          id={id}
          type={visible ? 'text' : 'password'}
          className={`${BASE_FIELD} py-2.5 pr-10 pl-3.5 ${
            error
              ? 'border-rose-300 focus:border-rose-500 focus:ring-rose-500/15'
              : 'border-[#dde3ea] hover:border-[#c2d4f8] focus:border-[#1a73e8] focus:ring-[#1a73e8]/15'
          } ${inputClassName}`}
          {...props}
        />
        <button
          type="button"
          onClick={() => setVisible((v) => !v)}
          aria-label={visible ? 'Hide password' : 'Show password'}
          className="absolute top-1/2 right-2 -translate-y-1/2 rounded-md p-1 text-slate-400 transition hover:bg-slate-100 hover:text-slate-600"
        >
          {visible ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
        </button>
      </div>
      {error && <p className="mt-1.5 text-[13.5px] font-medium text-rose-600">{error}</p>}
      {!error && hint && <p className="mt-1.5 text-[13.5px] text-slate-500">{hint}</p>}
    </div>
  )
}

export function Textarea({ id, label, hint, error, className = '', rows = 3, ...props }) {
  return (
    <div className={className}>
      {label && (
        <label htmlFor={id} className="mb-1.5 block text-sm font-semibold text-slate-700">
          {label}
        </label>
      )}
      <textarea
        id={id}
        rows={rows}
        className={`${BASE_FIELD} px-3.5 py-2.5 ${
          error
            ? 'border-rose-300 focus:border-rose-500 focus:ring-rose-500/15'
            : 'border-slate-200 hover:border-slate-300 focus:border-indigo-500 focus:ring-indigo-500/15'
        }`}
        {...props}
      />
      {error && <p className="mt-1.5 text-[13.5px] font-medium text-rose-600">{error}</p>}
      {!error && hint && <p className="mt-1.5 text-[13.5px] text-slate-500">{hint}</p>}
    </div>
  )
}

export function SearchInput({
  value,
  onChange,
  onClear,
  placeholder = 'Search…',
  className = '',
  inputClassName = '',
}) {
  return (
    <div className={`relative ${className}`}>
      <Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-slate-400" />
      <input
        type="text"
        value={value}
        onChange={onChange}
        placeholder={placeholder}
        className={`${BASE_FIELD} border-[#dde3ea] py-2.5 pr-9 pl-10 hover:border-[#c2d4f8] focus:border-[#1a73e8] focus:ring-[#1a73e8]/15 ${inputClassName}`}
      />
      {value && onClear && (
        <button
          type="button"
          onClick={onClear}
          aria-label="Clear search"
          className="absolute top-1/2 right-2 -translate-y-1/2 rounded p-0.5 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
        >
          <X className="h-3.5 w-3.5" />
        </button>
      )}
    </div>
  )
}

export function Select({ id, label, error, children, className = '', selectClassName = '', ...props }) {
  return (
    <div className={className}>
      {label && (
        <label htmlFor={id} className="mb-1.5 block text-sm font-semibold text-slate-700">
          {label}
        </label>
      )}
      <div className="relative">
        <select
          id={id}
          className={`${BASE_FIELD} appearance-none py-2.5 pr-9 pl-3.5 ${
            error
              ? 'border-rose-300 focus:border-rose-500 focus:ring-rose-500/15'
              : 'border-[#dde3ea] hover:border-[#c2d4f8] focus:border-[#1a73e8] focus:ring-[#1a73e8]/15'
          } ${selectClassName}`}
          {...props}
        >
          {children}
        </select>
        <ChevronDown className="pointer-events-none absolute top-1/2 right-2.5 h-4 w-4 -translate-y-1/2 text-slate-400" />
      </div>
      {error && <p className="mt-1.5 text-[13.5px] font-medium text-rose-600">{error}</p>}
    </div>
  )
}
