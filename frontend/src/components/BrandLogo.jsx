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
      <defs>
        <linearGradient id="geminiLegalGrad" x1="8" y1="8" x2="56" y2="56" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#1A73E8" />
          <stop offset="55%" stopColor="#4F46E5" />
          <stop offset="100%" stopColor="#06B6D4" />
        </linearGradient>
      </defs>
      <rect width="64" height="64" rx="18" fill="url(#geminiLegalGrad)" />
      {/* Gemini four-point star */}
      <path
        d="M32 11C32.9 22.8 41.2 31.1 53 32C41.2 32.9 32.9 41.2 32 53C31.1 41.2 22.8 32.9 11 32C22.8 31.1 31.1 22.8 32 11Z"
        fill="#FFFFFF"
      />
      {/* Verified accent dot */}
      <circle cx="48" cy="17" r="4.5" fill="#A7F3D0" stroke="#1A73E8" strokeWidth="1.8" />
    </svg>
  )
}
