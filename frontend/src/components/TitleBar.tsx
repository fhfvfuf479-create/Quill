import { useState } from 'react'
import { callVoid } from '../hooks/useBackend'
import QuillIcon from './QuillIcon'

/**
 * Custom title bar for the frameless window.
 *
 * Layout:
 *   [brand area] ─── [drag area] ─── [window controls]
 *
 * Design notes:
 *   • Height = 36 px (slimmer, closer to native Windows 11 title bar)
 *   • Brand area: 16px left padding, balanced spacing between icon and name
 *   • Drag area is `flex-1` so brand & controls don't overlap it
 *   • Window controls: 46px-wide hit areas (matches native Windows hit targets)
 *     with rounded hover corners and a solid red close button
 */
export default function TitleBar() {
  const [showQuitConfirm, setShowQuitConfirm] = useState(false)

  const handleDrag = (e: React.MouseEvent) => {
    e.preventDefault()
    e.stopPropagation()
    callVoid('start_window_drag')
  }

  const handleDragBrand = (e: React.MouseEvent) => {
    e.preventDefault()
    e.stopPropagation()
    callVoid('start_window_drag')
  }

  const handleBtnMouseDown = (e: React.MouseEvent) => {
    // CRITICAL: stop outer onMouseDown which triggers start_window_drag.
    // If drag starts, button click is swallowed.
    e.stopPropagation()
    e.preventDefault()
  }

  const handleMinimize = (e?: React.MouseEvent) => {
    if (e) { e.stopPropagation(); e.preventDefault() }
    callVoid('minimize_window')
  }
  const handleMaximize = (e?: React.MouseEvent) => {
    if (e) { e.stopPropagation(); e.preventDefault() }
    callVoid('toggle_maximize')
  }
  const handleClose = (e?: React.MouseEvent) => {
    if (e) { e.stopPropagation(); e.preventDefault() }
    setShowQuitConfirm(true)
  }

  const confirmQuit = () => {
    console.log('[TitleBar] confirm quit')
    ;(window as any).__shouldQuit = true
    callVoid('close_window').catch(() => {})
  }

  // Shared classes for the three window control buttons.
  // Keep them in a single variable to guarantee visual consistency.
  const WIN_CTRL_BTN = [
    'relative w-[46px] h-full',
    'flex items-center justify-center',
    'text-text-secondary',
    'transition-[background-color,color] duration-100',
    'hover:bg-surface-tertiary hover:text-text',
    'active:bg-border',
  ].join(' ')

  return (
    <>
      <div
        className="flex items-center h-[36px] bg-surface border-b border-border select-none"
        onMouseDown={handleDrag}
        style={{ WebkitUserSelect: 'none', cursor: 'default' }}
      >
        {/* Logo + brand name – draggable too */}
        <div
          className="flex items-center gap-2 px-4 h-full"
          onMouseDown={handleDragBrand}
          style={{ cursor: 'default' }}
        >
          <QuillIcon size={16} color="#DF6F2A" />
          <span
            className="text-[13px] font-medium text-text tracking-[0.02em]"
            style={{ marginTop: '1px' }}
          >
            Quill
          </span>
        </div>

        {/* Main draggable spacer between brand and controls */}
        <div className="flex-1 h-full" />

        {/* Window controls – each button is the full 36px height for easy clicks */}
        <div className="flex items-stretch h-full">
          <button
            type="button"
            onMouseDown={handleBtnMouseDown}
            onClick={handleMinimize}
            className={WIN_CTRL_BTN}
            title="最小化"
            aria-label="最小化"
          >
            <svg width="12" height="12" viewBox="0 0 12 12">
              <rect x="1" y="5.5" width="10" height="1.1" fill="currentColor" rx="0.5" />
            </svg>
          </button>

          <button
            type="button"
            onMouseDown={handleBtnMouseDown}
            onClick={handleMaximize}
            className={WIN_CTRL_BTN}
            title="最大化/还原"
            aria-label="最大化"
          >
            <svg width="12" height="12" viewBox="0 0 12 12" fill="none">
              <rect
                x="1.8" y="1.8" width="8.4" height="8.4"
                stroke="currentColor" strokeWidth="1.1" rx="1.1"
              />
            </svg>
          </button>

          <button
            type="button"
            onMouseDown={handleBtnMouseDown}
            onClick={handleClose}
            className={[
              'relative w-[46px] h-full',
              'flex items-center justify-center',
              'text-text-secondary',
              'transition-[background-color,color] duration-100',
              'hover:bg-[#E81123] hover:text-white',
              'active:bg-[#c41a29] active:text-white',
            ].join(' ')}
            title="关闭"
            aria-label="关闭"
          >
            <svg width="12" height="12" viewBox="0 0 12 12">
              <path
                d="M2.0 2.0 L 10.0 10.0 M 10.0 2.0 L 2.0 10.0"
                stroke="currentColor"
                strokeWidth="1.25"
                strokeLinecap="round"
              />
            </svg>
          </button>
        </div>
      </div>

      {/* 退出确认对话框 */}
      {showQuitConfirm && (
        <div
          className="fixed inset-0 z-[9999] flex items-center justify-center"
          style={{ backgroundColor: 'rgba(0,0,0,0.35)' }}
          onMouseDown={(e) => { e.stopPropagation(); e.preventDefault() }}
        >
          <div
            className="bg-surface rounded-xl shadow-2xl border border-border"
            style={{ width: '340px', maxWidth: '90vw' }}
            onMouseDown={(e) => e.stopPropagation()}
          >
            {/* 标题 */}
            <div className="flex items-center gap-3 px-5 pt-5 pb-3">
              <div
                className="flex items-center justify-center rounded-full shrink-0"
                style={{ width: 36, height: 36, backgroundColor: 'rgba(232,17,35,0.1)' }}
              >
                <svg width="18" height="18" viewBox="0 0 18 18" fill="none">
                  <path
                    d="M9 2 L16 14.5 L2 14.5 Z"
                    stroke="#E81123" strokeWidth="1.5" strokeLinejoin="round"
                  />
                  <line x1="9" y1="7" x2="9" y2="10.5" stroke="#E81123" strokeWidth="1.5" strokeLinecap="round" />
                  <circle cx="9" cy="12.5" r="0.8" fill="#E81123" />
                </svg>
              </div>
              <div>
                <div className="text-[15px] font-semibold text-text">退出 Quill</div>
                <div className="text-[12px] text-text-secondary mt-0.5">确定要关闭软件吗？</div>
              </div>
            </div>

            {/* 按钮 */}
            <div className="flex justify-end gap-2 px-5 pb-5 pt-1">
              <button
                type="button"
                onClick={() => setShowQuitConfirm(false)}
                className="px-4 py-1.5 text-[13px] rounded-lg border border-border text-text-secondary transition-colors hover:bg-surface-tertiary hover:text-text"
              >
                取消
              </button>
              <button
                type="button"
                onClick={confirmQuit}
                className="px-4 py-1.5 text-[13px] rounded-lg text-white transition-colors"
                style={{ backgroundColor: '#E81123' }}
                onMouseEnter={(e) => { e.currentTarget.style.backgroundColor = '#c41a29' }}
                onMouseLeave={(e) => { e.currentTarget.style.backgroundColor = '#E81123' }}
              >
                退出
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  )
}
