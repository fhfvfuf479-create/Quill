import { useState, useEffect } from 'react'
import { call, callVoid, onSignal } from '../hooks/useBackend'
import type { Stats, NoteMeta } from '../types'
import type { PageId } from '../App'

interface EnvCheckItem {
  name: string
  status: 'checking' | 'ok' | 'warning' | 'error'
  detail: string
}

interface HomePageProps {
  onNavigate: (page: PageId) => void
}

const STATUS_INFO: Record<EnvCheckItem['status'], { label: string; color: string; bg: string; icon: string }> = {
  checking: { label: '检测中', color: '#a0a0a0', bg: 'rgba(160,160,160,0.12)', icon: '○' },
  ok:       { label: '正常',   color: '#4CAF50', bg: 'rgba(76,175,80,0.12)',  icon: '✓' },
  warning:  { label: '警告',   color: '#FF9800', bg: 'rgba(255,152,0,0.12)',  icon: '⚠' },
  error:    { label: '错误',   color: '#E81123', bg: 'rgba(232,17,35,0.12)',  icon: '✗' },
}

export default function HomePage({ onNavigate }: HomePageProps) {
  const [stats, setStats] = useState<Stats | null>(null)
  const [recentNotes, setRecentNotes] = useState<NoteMeta[]>([])
  const [loading, setLoading] = useState(true)
  const [weeklySummary, setWeeklySummary] = useState<string | null>(null)
  const [summaryLoading, setSummaryLoading] = useState(false)
  const [summaryError, setSummaryError] = useState<string | null>(null)

  // 环境检测对话框
  const [showEnvDialog, setShowEnvDialog] = useState(false)
  const [envItems, setEnvItems] = useState<EnvCheckItem[]>([])
  const [envLoading, setEnvLoading] = useState(false)
  const [envFixing, setEnvFixing] = useState(false)

  const runCheck = async () => {
    setEnvLoading(true)
    try {
      const result = await call<EnvCheckItem[]>('check_environment')
      setEnvItems(Array.isArray(result) ? result : [])
    } catch (e) {
      console.error(e)
    } finally {
      setEnvLoading(false)
    }
  }

  const runFix = async () => {
    setEnvFixing(true)
    try {
      // auto_fix_environment now runs asynchronously in a background thread.
      // It returns immediately with {"status":"started"}.
      // The actual result arrives via the env_fix_finished signal.
      await call('auto_fix_environment', JSON.stringify(envItems))
      // Do NOT setEnvFixing(false) here — wait for the signal.
    } catch (e) {
      console.error(e)
      setEnvFixing(false)
    }
  }

  // Listen for async env fix completion
  useEffect(() => {
    const offFinished = onSignal('env_fix_finished', (resultJson: string) => {
      try {
        const parsed = typeof resultJson === 'string' ? JSON.parse(resultJson) : resultJson
        if (Array.isArray(parsed)) setEnvItems(parsed)
      } catch { /* ignore parse errors */ }
      setEnvFixing(false)
    })
    const offError = onSignal('env_fix_error', (_msg: string) => {
      setEnvFixing(false)
    })
    return () => { offFinished(); offError() }
  }, [])

  const openEnvDialog = () => {
    setShowEnvDialog(true)
    void runCheck()
  }

  const hasErrors = envItems.some((i) => i.status === 'error')
  const hasWarnings = envItems.some((i) => i.status === 'warning')
  const summaryText = hasErrors ? '存在严重问题' : hasWarnings ? '有可优化项' : envItems.length > 0 ? '全部正常' : ''

  useEffect(() => {
    Promise.all([
      call<Stats>('get_stats'),
      call<NoteMeta[]>('list_notes'),
    ]).then(([s, notes]) => {
      setStats(s)
      setRecentNotes(Array.isArray(notes) ? notes.slice(0, 5) : [])
      setLoading(false)
    }).catch(() => setLoading(false))
  }, [])

  // Listen for weekly summary signals
  useEffect(() => {
    const offReady = onSignal('weekly_summary_ready', (text: string) => {
      setWeeklySummary(text)
      setSummaryLoading(false)
    })
    const offError = onSignal('weekly_summary_error', (msg: string) => {
      setSummaryError(msg)
      setSummaryLoading(false)
    })
    return () => { offReady(); offError() }
  }, [])

  const handleGenerateSummary = () => {
    setSummaryLoading(true)
    setSummaryError(null)
    setWeeklySummary(null)
    callVoid('generate_weekly_summary')
  }

  if (loading) {
    return (
      <div className="flex items-center justify-center h-full">
        <div className="w-8 h-8 border-2 border-primary border-t-transparent rounded-full animate-spin" />
      </div>
    )
  }

  return (
    <div className="max-w-4xl mx-auto p-8">
      {/* Welcome + env button */}
      <div className="flex items-start justify-between mb-8">
        <div>
          <h1 className="text-3xl font-bold text-text mb-2">
            欢迎使用 Quill
          </h1>
          <p className="text-text-secondary">从视频和文章中提取关键知识，自动保存到 Obsidian</p>
        </div>
        <button
          type="button"
          onClick={openEnvDialog}
          className={[
            'flex items-center gap-2 px-3.5 py-2 rounded-lg text-sm',
            'border border-border bg-surface hover:border-primary hover:bg-primary-light',
            'transition-colors text-text-secondary hover:text-primary',
          ].join(' ')}
          title="环境检测"
        >
          <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
            <circle cx="8" cy="8" r="5.5" stroke="currentColor" strokeWidth="1.3" />
            <path d="M8 5 L8 8.5 L10.5 10" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
          环境检测
        </button>
      </div>

      {/* Quick action */}
      <button
        onClick={() => onNavigate('extract')}
        className="w-full bg-primary text-white rounded-2xl p-6 mb-8 hover:bg-primary-hover transition-colors text-left group"
      >
        <div className="flex items-center justify-between">
          <div>
            <p className="text-lg font-medium mb-1">开始摘录</p>
            <p className="text-sm text-white/80">粘贴链接，AI 自动提取知识</p>
          </div>
          <svg className="w-8 h-8 group-hover:translate-x-1 transition-transform" viewBox="0 0 24 24" fill="none">
            <path d="M5 12h14M13 6l6 6-6 6" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </div>
      </button>

      {/* Stats cards */}
      <div className="grid grid-cols-3 gap-4 mb-8">
        <StatCard
          label="总笔记"
          value={stats?.total_notes ?? 0}
          onClick={() => onNavigate('notes')}
        />
        <StatCard
          label="本月摘录"
          value={stats?.this_month ?? 0}
          onClick={() => onNavigate('history')}
        />
        <StatCard
          label="标签数"
          value={stats?.total_tags ?? 0}
          onClick={() => onNavigate('graph')}
        />
      </div>

      {/* Recent notes */}
      {recentNotes.length > 0 && (
        <div>
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-lg font-semibold text-text">最近笔记</h2>
            <button
              onClick={() => onNavigate('notes')}
              className="text-sm text-primary hover:text-primary-hover"
            >
              查看全部
            </button>
          </div>
          <div className="space-y-2">
            {recentNotes.map((note) => (
              <button
                key={note.file_path}
                onClick={() => onNavigate('notes')}
                className="w-full bg-surface border border-border rounded-xl p-4 hover:border-primary hover:shadow-sm transition-all text-left"
              >
                <div className="flex items-center justify-between mb-1">
                  <span className="text-sm font-medium text-text truncate">
                    {note.title || '未命名'}
                  </span>
                  {note.platform && (
                    <span className="text-xs text-text-tertiary bg-surface-tertiary px-2 py-0.5 rounded">
                      {note.platform}
                    </span>
                  )}
                </div>
                {note.summary && (
                  <p className="text-xs text-text-secondary truncate">{note.summary}</p>
                )}
                {Array.isArray(note.tags) && note.tags.length > 0 && (
                  <div className="flex gap-1 mt-2">
                    {note.tags.slice(0, 3).map((tag) => (
                      <span key={tag} className="text-xs text-primary bg-primary-light px-2 py-0.5 rounded">
                        #{tag}
                      </span>
                    ))}
                  </div>
                )}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Weekly summary */}
      <div className="mt-8">
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-lg font-semibold text-text">本周回顾</h2>
          <button
            onClick={handleGenerateSummary}
            disabled={summaryLoading}
            className="text-sm text-primary hover:text-primary-hover disabled:opacity-40"
          >
            {summaryLoading ? '生成中...' : '生成 AI 周报'}
          </button>
        </div>
        {summaryError && (
          <div className="bg-red-50 border border-red-200 rounded-xl p-4 text-sm text-red-600">
            {summaryError}
          </div>
        )}
        {summaryLoading && (
          <div className="bg-surface border border-border rounded-xl p-4 flex items-center gap-3">
            <div className="w-5 h-5 border-2 border-primary border-t-transparent rounded-full animate-spin" />
            <p className="text-sm text-text-secondary">AI 正在总结本周笔记...</p>
          </div>
        )}
        {weeklySummary && !summaryLoading && (
          <div className="bg-surface border border-border rounded-xl p-4">
            <pre className="text-sm text-text whitespace-pre-wrap break-words font-sans">
              {weeklySummary}
            </pre>
          </div>
        )}
        {!weeklySummary && !summaryLoading && !summaryError && (
          <div className="bg-surface border border-border rounded-xl p-4 text-sm text-text-tertiary">
            点击「生成 AI 周报」让 AI 帮你回顾本周学习的笔记
          </div>
        )}
      </div>

      {/* ====== 环境检测对话框 ====== */}
      {showEnvDialog && (
        <div
          className="fixed inset-0 z-[9998] flex items-center justify-center"
          style={{ backgroundColor: 'rgba(0,0,0,0.35)' }}
          onClick={(e) => {
            // 只在点击遮罩层（非对话框）时关闭，检测中不允许关闭
            if (e.target === e.currentTarget && !envLoading && !envFixing) {
              setShowEnvDialog(false)
            }
          }}
        >
          <div
            className="bg-surface rounded-2xl shadow-2xl border border-border"
            style={{ width: '460px', maxWidth: '90vw' }}
          >
            {/* Header */}
            <div className="flex items-center justify-between px-6 pt-5 pb-4 border-b border-border">
              <div>
                <div className="flex items-center gap-2">
                  <div
                    className="flex items-center justify-center rounded-md"
                    style={{ width: 28, height: 28, backgroundColor: 'rgba(223,111,42,0.1)' }}
                  >
                    <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
                      <circle cx="8" cy="8" r="5.5" stroke="#DF6F2A" strokeWidth="1.3" />
                      <path d="M8 5 L8 8.5 L10.5 10" stroke="#DF6F2A" strokeWidth="1.3" strokeLinecap="round" strokeLinejoin="round" />
                    </svg>
                  </div>
                  <h3 className="text-[16px] font-semibold text-text">环境检测</h3>
                </div>
                <p className="text-[12px] text-text-secondary mt-1.5 ml-10">
                  检查 Quill 运行所需的依赖和配置
                </p>
              </div>
              <button
                type="button"
                onClick={() => { if (!envLoading && !envFixing) setShowEnvDialog(false) }}
                disabled={envLoading || envFixing}
                className={[
                  'w-8 h-8 rounded-lg flex items-center justify-center',
                  'text-text-secondary hover:bg-surface-tertiary hover:text-text transition-colors',
                  'disabled:opacity-40',
                ].join(' ')}
                aria-label="关闭"
              >
                <svg width="14" height="14" viewBox="0 0 14 14">
                  <path d="M2 2 L12 12 M12 2 L2 12" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
                </svg>
              </button>
            </div>

            {/* 检测结果列表 */}
            <div className="px-6 py-4 max-h-[420px] overflow-y-auto">
              {envLoading && envItems.length === 0 && (
                <div className="flex flex-col items-center justify-center py-10 text-text-secondary">
                  <div className="w-7 h-7 border-2 border-primary border-t-transparent rounded-full animate-spin mb-3" />
                  <p className="text-sm">正在检测环境...</p>
                </div>
              )}
              {envItems.length > 0 && (
                <div className="space-y-1.5">
                  {envItems.map((item, idx) => {
                    const info = STATUS_INFO[item.status] || STATUS_INFO.checking
                    return (
                      <div
                        key={`${item.name}-${idx}`}
                        className="flex items-center gap-3 px-3 py-2.5 rounded-xl border border-transparent"
                        style={{ backgroundColor: info.bg }}
                      >
                        <div
                          className="shrink-0 flex items-center justify-center rounded-full font-semibold text-[13px]"
                          style={{
                            width: 24,
                            height: 24,
                            color: info.color,
                            backgroundColor: 'white',
                            border: `1.5px solid ${info.color}`,
                          }}
                        >
                          {info.icon}
                        </div>
                        <div className="flex-1 min-w-0">
                          <div className="text-[13px] font-medium text-text">{item.name}</div>
                          {item.detail && (
                            <div className="text-[11px] text-text-secondary mt-0.5 truncate">
                              {item.detail}
                            </div>
                          )}
                        </div>
                        <span
                          className="text-[11px] shrink-0 px-2 py-0.5 rounded-full"
                          style={{ color: info.color, backgroundColor: 'white', border: `1px solid ${info.color}30` }}
                        >
                          {info.label}
                        </span>
                      </div>
                    )
                  })}
                </div>
              )}
            </div>

            {/* Summary + Buttons */}
            <div className="px-6 pb-5 pt-3 border-t border-border">
              <div className="flex items-center justify-between">
                {summaryText && (
                  <div
                    className="text-[12px]"
                    style={{
                      color: hasErrors ? '#E81123' : hasWarnings ? '#FF9800' : '#4CAF50',
                    }}
                  >
                    {summaryText}
                  </div>
                )}
                <div className="flex gap-2 ml-auto">
                  <button
                    type="button"
                    onClick={() => void runCheck()}
                    disabled={envLoading || envFixing}
                    className={[
                      'px-3.5 py-1.5 text-[13px] rounded-lg border border-border',
                      'text-text-secondary hover:bg-surface-tertiary hover:text-text transition-colors',
                      'disabled:opacity-40 disabled:cursor-not-allowed',
                    ].join(' ')}
                  >
                    {envLoading ? '检测中...' : '重新检测'}
                  </button>
                  {(hasErrors || hasWarnings) && (
                    <button
                      type="button"
                      onClick={() => void runFix()}
                      disabled={envLoading || envFixing}
                      className={[
                        'px-3.5 py-1.5 text-[13px] rounded-lg text-white transition-colors',
                        'disabled:opacity-40 disabled:cursor-not-allowed',
                      ].join(' ')}
                      style={{ backgroundColor: '#DF6F2A' }}
                      onMouseEnter={(e) => { if (!envLoading && !envFixing) e.currentTarget.style.backgroundColor = '#C55D1E' }}
                      onMouseLeave={(e) => { e.currentTarget.style.backgroundColor = '#DF6F2A' }}
                    >
                      {envFixing ? '修复中...' : '一键修复'}
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => setShowEnvDialog(false)}
                    disabled={envLoading || envFixing}
                    className={[
                      'px-4 py-1.5 text-[13px] rounded-lg text-white transition-colors',
                      'disabled:opacity-40 disabled:cursor-not-allowed',
                    ].join(' ')}
                    style={{ backgroundColor: '#DF6F2A' }}
                    onMouseEnter={(e) => { if (!envLoading && !envFixing) e.currentTarget.style.backgroundColor = '#C55D1E' }}
                    onMouseLeave={(e) => { e.currentTarget.style.backgroundColor = '#DF6F2A' }}
                  >
                    关闭
                  </button>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

function StatCard({ label, value, onClick }: { label: string; value: number; onClick: () => void }) {
  return (
    <button
      onClick={onClick}
      className="bg-surface border border-border rounded-xl p-4 hover:border-primary hover:shadow-sm transition-all text-left"
    >
      <p className="text-3xl font-bold text-text">{value}</p>
      <p className="text-sm text-text-secondary mt-1">{label}</p>
    </button>
  )
}
