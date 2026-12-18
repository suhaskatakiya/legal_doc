export function Tooltip({ content, children, position = 'right' }) {
  if (!content) return children
  const posCls =
    position === 'top'
      ? 'bottom-full left-1/2 mb-2 -translate-x-1/2'
      : position === 'bottom'
        ? 'top-full left-1/2 mt-2 -translate-x-1/2'
        : 'left-full top-1/2 ml-2.5 -translate-y-1/2'

  return (
    <span className="group/tooltip relative inline-flex">
      {children}
      <span
        role="tooltip"
        className={`pointer-events-none absolute z-50 hidden rounded-md bg-slate-900 px-2.5 py-1.5 text-[13px] font-medium whitespace-nowrap text-white shadow-md group-hover/tooltip:block group-focus-within/tooltip:block ${posCls}`}
      >
        {content}
      </span>
    </span>
  )
}
