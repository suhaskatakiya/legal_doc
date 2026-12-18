export function Tabs({ tabs, activeTab, onChange, className = '' }) {
  return (
    <div
      role="tablist"
      className={`inline-flex flex-wrap items-center gap-1 rounded-full border border-[#e1e6ef] bg-[#f0f4f9] p-1 ${className}`}
    >
      {tabs.map((tab) => {
        const isActive = tab.id === activeTab
        const Icon = tab.icon
        return (
          <button
            key={tab.id}
            role="tab"
            type="button"
            aria-selected={isActive}
            onClick={() => onChange(tab.id)}
            className={`inline-flex items-center gap-2 rounded-full px-4 py-2 text-[14px] font-semibold transition-all duration-150 ${
              isActive
                ? 'bg-white text-[#0b57d0] shadow-2xs'
                : 'text-[#444746] hover:text-[#1f1f1f]'
            }`}
          >
            {Icon && <Icon className="h-4 w-4" />}
            <span>{tab.label}</span>
            {typeof tab.count === 'number' && (
              <span
                className={`rounded-full px-2 py-0.5 text-[13px] tabular-nums ${
                  isActive ? 'bg-[#e8f0fe] text-[#0b57d0]' : 'bg-[#dde3ea]/80 text-[#444746]'
                }`}
              >
                {tab.count}
              </span>
            )}
          </button>
        )
      })}
    </div>
  )
}
