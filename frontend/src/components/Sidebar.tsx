import { useState, useRef, useEffect, type ReactNode } from 'react'
import QuillIcon from './QuillIcon'

export type PageId =
  | 'home'
  | 'extract'
  | 'notes'
  | 'notes-list'
  | 'notes-trash'
  | 'graph'
  | 'history'
  | 'settings'
  | 'settings-general'
  | 'settings-ai'
  | 'settings-speech'
  | 'settings-extraction'
  | 'settings-display'
  | 'about'

interface NavItem {
  id: PageId
  label: string
  icon: ReactNode | ((active: boolean) => ReactNode)
  children?: { id: PageId; label: string }[]
}

// SVG icon components
const HomeIcon = () => (
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M3 9l9-7 9 7v11a2 2 0 01-2 2H5a2 2 0 01-2-2z" />
    <polyline points="9 22 9 12 15 12 15 22" />
  </svg>
)

const ExtractIcon = () => (
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M21 15v4a2 2 0 01-2 2H5a2 2 0 01-2-2v-4" />
    <polyline points="7 10 12 15 17 10" />
    <line x1="12" y1="15" x2="12" y2="3" />
  </svg>
)

const NotesIcon = () => (
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z" />
    <polyline points="14 2 14 8 20 8" />
    <line x1="16" y1="13" x2="8" y2="13" />
    <line x1="16" y1="17" x2="8" y2="17" />
    <polyline points="10 9 9 9 8 9" />
  </svg>
)

const GraphIcon = () => (
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <circle cx="18" cy="5" r="3" />
    <circle cx="6" cy="12" r="3" />
    <circle cx="18" cy="19" r="3" />
    <line x1="8.59" y1="13.51" x2="15.42" y2="17.49" />
    <line x1="15.41" y1="6.51" x2="8.59" y2="10.49" />
  </svg>
)

const HistoryIcon = () => (
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <circle cx="12" cy="12" r="10" />
    <polyline points="12 6 12 12 16 14" />
  </svg>
)

const SettingsIcon = () => (
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <circle cx="12" cy="12" r="3" />
    <path d="M19.4 15a1.65 1.65 0 00.33 1.82l.06.06a2 2 0 01-2.83 2.83l-.06-.06a1.65 1.65 0 00-1.82-.33 1.65 1.65 0 00-1 1.51V21a2 2 0 01-4 0v-.09A1.65 1.65 0 009 19.4a1.65 1.65 0 00-1.82.33l-.06.06a2 2 0 01-2.83-2.83l.06-.06a1.65 1.65 0 00.33-1.82 1.65 1.65 0 00-1.51-1H3a2 2 0 010-4h.09A1.65 1.65 0 004.6 9a1.65 1.65 0 00-.33-1.82l-.06-.06a2 2 0 012.83-2.83l.06.06a1.65 1.65 0 001.82.33H9a1.65 1.65 0 001-1.51V3a2 2 0 014 0v.09a1.65 1.65 0 001 1.51 1.65 1.65 0 001.82-.33l.06-.06a2 2 0 012.83 2.83l-.06.06a1.65 1.65 0 00-.33 1.82V9a1.65 1.65 0 001.51 1H21a2 2 0 010 4h-.09a1.65 1.65 0 00-1.51 1z" />
  </svg>
)

const NAV_ITEMS: NavItem[] = [
  { id: 'home', label: '首页', icon: <HomeIcon /> },
  { id: 'extract', label: '摘录', icon: <ExtractIcon /> },
  { id: 'notes', label: '笔记库', icon: <NotesIcon />, children: [
    { id: 'notes-list', label: '全部笔记' },
    { id: 'notes-trash', label: '回收站' },
  ]},
  { id: 'graph', label: '图谱', icon: <GraphIcon /> },
  { id: 'history', label: '历史', icon: <HistoryIcon /> },
  { id: 'settings', label: '设置', icon: <SettingsIcon />, children: [
    { id: 'settings-general', label: '通用' },
    { id: 'settings-ai', label: 'AI 供应商' },
    { id: 'settings-speech', label: '语音识别' },
    { id: 'settings-extraction', label: '提取参数' },
    { id: 'settings-display', label: '显示' },
  ]},
  { id: 'about', label: '关于', icon: (active: boolean) => (
    <QuillIcon size={18} color={active ? '#DF6F2A' : '#666666'} />
  )},
]

interface Props {
  current: PageId
  onChange: (page: PageId) => void
}

const COLLAPSED_WIDTH = 56
const EXPANDED_WIDTH = 208
const HOVER_DELAY_MS = 120
const LEAVE_DELAY_MS = 180

export default function Sidebar({ current, onChange }: Props) {
  const [pinnedGroup, setPinnedGroup] = useState<string | null>(null)
  const [hoveredGroup, setHoveredGroup] = useState<string | null>(null)
  const [sidebarHovered, setSidebarHovered] = useState(false)

  const enterTimer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const leaveTimer = useRef<ReturnType<typeof setTimeout> | null>(null)

  useEffect(() => {
    return () => {
      if (enterTimer.current) clearTimeout(enterTimer.current)
      if (leaveTimer.current) clearTimeout(leaveTimer.current)
    }
  }, [])

  const onSidebarEnter = () => {
    if (leaveTimer.current) { clearTimeout(leaveTimer.current); leaveTimer.current = null }
    if (enterTimer.current) return
    enterTimer.current = setTimeout(() => {
      setSidebarHovered(true)
      enterTimer.current = null
    }, HOVER_DELAY_MS)
  }

  const onSidebarLeave = () => {
    if (enterTimer.current) { clearTimeout(enterTimer.current); enterTimer.current = null }
    if (leaveTimer.current) return
    leaveTimer.current = setTimeout(() => {
      setSidebarHovered(false)
      setHoveredGroup(null)
      leaveTimer.current = null
    }, LEAVE_DELAY_MS)
  }

  const isActive = (id: PageId) => {
    if (current === id) return true
    if (id === 'notes' && (current === 'notes-list' || current === 'notes-trash')) return true
    if (id === 'settings' && current.startsWith('settings-')) return true
    return false
  }

  const activeGroupId = (() => {
    if (current === 'notes-list' || current === 'notes-trash') return 'notes'
    if (current.startsWith('settings-')) return 'settings'
    return null
  })()

  const showFullLabels = sidebarHovered

  const groupExpanded = (groupId: string): boolean => {
    if (showFullLabels && pinnedGroup === groupId) return true
    if (showFullLabels && hoveredGroup === groupId) return true
    if (activeGroupId === groupId) return true
    return false
  }

  const togglePinned = (groupId: string) => {
    setPinnedGroup(prev => prev === groupId ? null : groupId)
  }

  const onChildClicked = (parentId: string, childId: PageId) => {
    setPinnedGroup(parentId)
    onChange(childId)
  }

  const outerWidth = showFullLabels ? EXPANDED_WIDTH : COLLAPSED_WIDTH

  return (
    <nav
      onMouseEnter={onSidebarEnter}
      onMouseLeave={onSidebarLeave}
      style={{ width: outerWidth }}
      className={[
        'shrink-0 h-full bg-surface border-r border-border flex flex-col py-2 relative',
        'transition-[width] duration-200 ease-out overflow-hidden',
        showFullLabels ? 'shadow-[2px_0_12px_rgba(0,0,0,0.05)] z-20' : '',
      ].join(' ')}
    >
      {NAV_ITEMS.map((item) => {
        const active = isActive(item.id)
        const icon = typeof item.icon === 'function' ? item.icon(active) : item.icon
        const isGroup = !!item.children
        const expanded = isGroup ? groupExpanded(item.id) : false

        return (
          <div
            key={item.id}
            onMouseEnter={() => {
              if (isGroup && showFullLabels) setHoveredGroup(item.id)
            }}
            onMouseLeave={() => {
              if (isGroup && hoveredGroup === item.id) setHoveredGroup(null)
            }}
          >
            <button
              onClick={() => {
                if (!isGroup) {
                  onChange(item.id)
                  return
                }

                if (!showFullLabels) {
                  onChildClicked(item.id, item.children![0].id)
                  return
                }

                const wasPinned = pinnedGroup === item.id
                if (!wasPinned) {
                  togglePinned(item.id)
                  onChange(item.children![0].id)
                } else {
                  togglePinned(item.id)
                }
              }}
              title={showFullLabels ? undefined : item.label}
              className={[
                'w-full flex items-center gap-3 px-3 py-2 text-sm transition-colors relative',
                active
                  ? 'bg-primary-light text-primary-hover font-medium'
                  : 'text-text-secondary hover:bg-surface-tertiary hover:text-text',
              ].join(' ')}
            >
              <span className="w-5 h-5 flex items-center justify-center shrink-0">
                {icon}
              </span>
              <span
                className={[
                  'flex-1 text-left whitespace-nowrap transition-all duration-150 ease-out',
                  showFullLabels
                    ? 'opacity-100 w-auto overflow-visible'
                    : 'opacity-0 w-0 overflow-hidden',
                ].join(' ')}
              >
                {item.label}
              </span>
              {item.children && showFullLabels && (
                <span
                  className={[
                    'text-xs shrink-0 transition-transform',
                    expanded ? 'rotate-90' : '',
                  ].join(' ')}
                >
                  ▶
                </span>
              )}
            </button>

            {item.children && (
              <div
                onMouseEnter={() => {
                  if (showFullLabels) setHoveredGroup(item.id)
                }}
                onMouseLeave={() => {
                  if (hoveredGroup === item.id
                      && pinnedGroup !== item.id
                      && activeGroupId !== item.id) {
                    setHoveredGroup(null)
                  }
                }}
                className={[
                  'overflow-hidden transition-[max-height,opacity,padding] duration-200 ease-out',
                  expanded
                    ? 'max-h-[480px] opacity-100 py-1 bg-surface-secondary'
                    : 'max-h-0 opacity-0 py-0 bg-surface',
                ].join(' ')}
              >
                {item.children.map((child) => (
                  <button
                    key={child.id}
                    onClick={() => onChildClicked(item.id, child.id)}
                    title={showFullLabels ? undefined : child.label}
                    className={[
                      'w-full flex items-center gap-3 py-1.5 text-xs transition-colors',
                      showFullLabels ? 'pl-10 pr-3' : 'pl-3 pr-3 justify-start',
                      current === child.id
                        ? 'text-primary font-medium bg-primary-light'
                        : 'text-text-tertiary hover:text-text hover:bg-surface-tertiary',
                    ].join(' ')}
                  >
                    {showFullLabels ? (
                      <span className="flex-1 text-left truncate">{child.label}</span>
                    ) : (
                      <span className="w-5 flex items-center justify-center">
                        <span
                          className={[
                            'block h-[3px] rounded-full transition-all duration-200',
                            current === child.id
                              ? 'w-4 bg-primary'
                              : 'w-2 bg-border hover:bg-text-tertiary',
                          ].join(' ')}
                        />
                      </span>
                    )}
                  </button>
                ))}
              </div>
            )}
          </div>
        )
      })}
    </nav>
  )
}
