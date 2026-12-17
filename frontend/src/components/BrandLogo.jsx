export function BrandMark({ size = 'md', className = '' }) {
  const dims =
    size === 'xs'
      ? 'h-5 w-5'
      : size === 'sm'
        ? 'h-7 w-7'
        : size === 'lg'
          ? 'h-10 w-10'
          : 'h-9 w-9'

  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 64 64"
      fill="none"
      aria-hidden="true"
      className={`shrink-0 ${dims} ${className}`}
    >
      <rect width="64" height="64" rx="16" fill="#0B1120" />
      <rect
        x="2"
        y="2"
        width="60"
        height="60"
        rx="14"
        stroke="#4F46E5"
        strokeOpacity="0.5"
        strokeWidth="2"
      />
      <path
        d="M20 15C18.3431 15 17 16.3431 17 18V46C17 47.6569 18.3431 49 20 49H44C45.6569 49 47 47.6569 47 46V25L37 15H20Z"
        fill="#EEF2FF"
      />
      <path d="M37 15V22C37 23.6569 38.3431 25 40 25H47L37 15Z" fill="#818CF8" />
      <rect x="23" y="29" width="14" height="3" rx="1.5" fill="#1E293B" />
      <rect x="23" y="35" width="18" height="3" rx="1.5" fill="#475569" />
      <rect x="23" y="41" width="11" height="3" rx="1.5" fill="#6366F1" />
      <circle cx="44" cy="43" r="6" fill="#10B981" stroke="#0B1120" strokeWidth="2" />
      <path
        d="M41.5 43.2L43.2 44.8L46.7 41.3"
        stroke="#FFFFFF"
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}
