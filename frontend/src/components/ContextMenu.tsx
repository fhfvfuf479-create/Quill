import { useEffect, useRef } from 'react'

export interface ContextMenuItem {
  id: string
  label: string
  icon?: string
  onClick: () => void
  danger?: boolean
  disabled?: boolean
  separator?: boolean
  children?: ContextMenuItem[]
}

interface Props {
  x: number
  y: number
  items: ContextMenuItem[]
  onClose: () => void
}

export default function ContextMenu({ x, y, items, onClose }: Props) {
  const ref = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) {
        onClose()
      }
    }
    const keyHandler = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    document.addEventListener('mousedown', handler)
    document.addEventListener('keydown', keyHandler)
    return () => {
      document.removeEventListener('mousedown', handler)
      document.removeEventListener('keydown', keyHandler)
    }
  }, [onClose])

  // Adjust position to keep menu on screen
  useEffect(() => {
    if (ref.current) {
      const rect = ref.current.getBoundingClientRect()
      const vw = window.innerWidth
      const vh = window.innerHeight
      let adjX = x
      let adjY = y
      if (x + rect.width > vw) adjX = vw - rect.width - 8
      if (y + rect.height > vh) adjY = vh - rect.height - 8
      if (adjX < 0) adjX = 4
      if (adjY < 0) adjY = 4
      ref.current.style.left = `${adjX}px`
      ref.current.style.top = `${adjY}px`
    }
  }, [x, y])

  const Icon = ({ name }: { name: string }) => {
    const common = 'w-4 h-4'
    switch (name) {
      case 'trash':
        return <svg className={common} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M3 6h18M19 6v14a2 2 0 01-2 2H7a2 2 0 01-2-2V6m3 0V4a2 2 0 012-2h4a2 2 0 012 2v2"/></svg>
      case 'folder':
        return <svg className={common} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M3 7a2 2 0 012-2h4l2 2h8a2 2 0 012 2v9a2 2 0 01-2 2H5a2 2 0 01-2-2V7z"/></svg>
      case 'pdf':
        return <svg className={common} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8l-6-6z"/><path d="M14 2v6h6"/></svg>
      case 'word':
        return <svg className={common} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8l-6-6z"/><path d="M14 2v6h6"/></svg>
      case 'edit':
        return <svg className={common} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M11 4H4a2 2 0 00-2 2v14a2 2 0 002 2h14a2 2 0 002-2v-7"/><path d="M18.5 2.5a2.121 2.121 0 013 3L12 15l-4 1 1-4 9.5-9.5z"/></svg>
      case 'copy':
        return <svg className={common} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 01-2-2V4a2 2 0 012-2h9a2 2 0 012 2v1"/></svg>
      case 'info':
        return <svg className={common} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><circle cx="12" cy="12" r="10"/><path d="M12 16v-4M12 8h.01"/></svg>
      case 'compress':
        return <svg className={common} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M4 14h6v6M20 10h-6V4M14 10l-4 4M10 6L6 10l4 4 4-4-4-4z"/></svg>
      case 'convert':
        return <svg className={common} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M17 1l4 4-4 4M3 11V9a4 4 0 014-4h14M7 23l-4-4 4-4M21 13v2a4 4 0 01-4 4H3"/></svg>
      case 'download':
        return <svg className={common} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M21 15v4a2 2 0 01-2 2H5a2 2 0 01-2-2v-4M7 10l5 5 5-5M12 15V3"/></svg>
      default:
        return null
    }
  }

  return (
    <div
      ref={ref}
      className="fixed z-50 bg-white rounded-xl shadow-xl border border-border py-1.5 min-w-[200px]"
      style={{ left: x, top: y }}
      onClick={(e) => e.stopPropagation()}
    >
      {items.map((item) => (
        <div key={item.id}>
          {item.separator ? (
            <div className="h-px bg-border my-1 mx-2" />
          ) : (
            <button
              disabled={item.disabled}
              onClick={() => {
                item.onClick()
                onClose()
              }}
              className={`w-full text-left px-3 py-2 text-sm flex items-center gap-2.5 transition-colors
                ${item.danger ? 'text-red-600 hover:bg-red-50' : 'text-text hover:bg-surface-tertiary'}
                ${item.disabled ? 'opacity-40 cursor-not-allowed hover:bg-transparent' : ''}`}
            >
              {item.icon && <Icon name={item.icon} />}
              <span className="flex-1">{item.label}</span>
            </button>
          )}
        </div>
      ))}
    </div>
  )
}