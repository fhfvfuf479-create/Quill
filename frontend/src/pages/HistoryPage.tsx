import { useState, useEffect, useCallback } from 'react'
import { call } from '../hooks/useBackend'
import ConfirmDialog from '../components/ConfirmDialog'
import type { HistoryItem } from '../types'

type FilterStatus = 'all' | 'success' | 'failed'

export default function HistoryPage() {
  const [history, setHistory] = useState<HistoryItem[]>([])
  const [filter, setFilter] = useState<FilterStatus>('all')
  const [loading, setLoading] = useState(true)
  const [confirmClear, setConfirmClear] = useState(false)

  const loadHistory = useCallback(async () => {
    setLoading(true)
    try {
      const data = await call<HistoryItem[]>('get_history')
      setHistory(Array.isArray(data) ? data : [])
    } catch {
      setHistory([])
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadHistory()
  }, [loadHistory])

  const handleDelete = async (timestamp: string) => {
    await call('delete_history', timestamp)
    loadHistory()
  }

  const handleClear = () => {
    setConfirmClear(true)
  }

  const filtered = filter === 'all' ? history : history.filter((h) => h.status === filter)

  return (
    <div className="max-w-3xl mx-auto p-8">
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-2xl font-bold text-text">历史记录</h1>
        {history.length > 0 && (
          <button
            onClick={handleClear}
            className="text-sm text-red-500 hover:text-red-600"
          >
            清空全部
          </button>
        )}
      </div>

      {/* Filter */}
      <div className="flex gap-2 mb-4">
        {(['all', 'success', 'failed'] as FilterStatus[]).map((f) => (
          <button
            key={f}
            onClick={() => setFilter(f)}
            className={`px-3 py-1.5 rounded-lg text-sm transition-colors ${
              filter === f
                ? 'bg-primary text-white'
                : 'bg-surface-tertiary text-text-secondary hover:bg-primary-light'
            }`}
          >
            {f === 'all' ? '全部' : f === 'success' ? '成功' : '失败'}
          </button>
        ))}
      </div>

      {/* List */}
      {loading ? (
        <div className="flex justify-center py-12">
          <div className="w-8 h-8 border-2 border-primary border-t-transparent rounded-full animate-spin" />
        </div>
      ) : filtered.length === 0 ? (
        <div className="text-center py-12 text-text-tertiary">
          <p>暂无记录</p>
        </div>
      ) : (
        <div className="space-y-2">
          {filtered.map((item, idx) => (
            <div
              key={idx}
              className="bg-surface border border-border rounded-xl p-4 flex items-start gap-3"
            >
              {/* Status icon */}
              <div className={`mt-0.5 ${item.status === 'success' ? 'text-green-500' : 'text-red-500'}`}>
                {item.status === 'success' ? (
                  <svg width="18" height="18" viewBox="0 0 24 24" fill="none">
                    <path d="M5 13l4 4L19 7" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                ) : (
                  <svg width="18" height="18" viewBox="0 0 24 24" fill="none">
                    <path d="M6 6l12 12M18 6L6 18" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
                  </svg>
                )}
              </div>

              {/* Content */}
              <div className="flex-1 min-w-0">
                <p className="text-sm font-medium text-text truncate">
                  {item.title || '处理失败'}
                </p>
                <p className="text-xs text-text-tertiary truncate mt-0.5">{item.url}</p>
                {item.error && (
                  <p className="text-xs text-red-500 mt-1 truncate">{item.error}</p>
                )}
                <p className="text-xs text-text-tertiary mt-1">
                  {new Date(item.timestamp).toLocaleString('zh-CN')}
                </p>
              </div>

              {/* Delete */}
              <button
                onClick={() => handleDelete(item.timestamp)}
                className="text-text-tertiary hover:text-red-500 flex-shrink-0"
              >
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none">
                  <path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6M10 11v6M14 11v6" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              </button>
            </div>
          ))}
        </div>
      )}

      {/* Confirm Clear Dialog */}
      <ConfirmDialog
        open={confirmClear}
        title="清空历史记录"
        message={`确定要清空所有历史记录吗？共 ${history.length} 条记录。此操作无法撤销。`}
        confirmText="清空"
        danger
        onConfirm={async () => {
          setConfirmClear(false)
          await call('clear_history')
          loadHistory()
        }}
        onCancel={() => setConfirmClear(false)}
      />
    </div>
  )
}