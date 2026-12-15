import { useState, useEffect, useRef } from 'react'
import { call, callVoid, onSignal } from '../hooks/useBackend'
import type { ExtractionResult, BatchSummary, UrlPreview, DuplicateCheck, DiffResult, NoteMeta } from '../types'

interface ProgressState {
  status: string
  percent: number  // -1 = indeterminate
}

export default function ExtractPage() {
  const [input, setInput] = useState('')
  const [processing, setProcessing] = useState(false)
  const [progress, setProgress] = useState<ProgressState | null>(null)
  const [result, setResult] = useState<ExtractionResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [cancelled, setCancelled] = useState(false)
  const [batchMode, setBatchMode] = useState(false)
  const [batchSummary, setBatchSummary] = useState<BatchSummary | null>(null)
  const [preview, setPreview] = useState<UrlPreview | null>(null)
  const [previewLoading, setPreviewLoading] = useState(false)
  const [duplicate, setDuplicate] = useState<DuplicateCheck | null>(null)
  const [dragOver, setDragOver] = useState(false)
  const [diffResult, setDiffResult] = useState<DiffResult | null>(null)
  const [diffLoading, setDiffLoading] = useState(false)
  const [toast, setToast] = useState<string | null>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)
  // Store the file path of an already-extracted duplicate to compare against after re-extract
  const pendingCompareRef = useRef<string | null>(null)

  // Listen to extraction signals
  useEffect(() => {
    const offProgress = onSignal('extraction_progress', (status: string, percent: number) => {
      setProgress({ status, percent })
    })
    const offDone = onSignal('extraction_done', async (resultJson: string) => {
      try {
        const r = JSON.parse(resultJson) as ExtractionResult
        setResult(r)
        setProcessing(false)
        setProgress(null)
        setInput('')
        setPreview(null)

        // If user confirmed a re-extract, auto-show version comparison
        if (pendingCompareRef.current) {
          const oldPath = pendingCompareRef.current
          pendingCompareRef.current = null
          setDiffLoading(true)
          const diff = await call<DiffResult>('compare_notes', oldPath, r.file_path)
          setDiffLoading(false)
          setDiffResult(diff)
        } else {
          setDuplicate(null)
        }
      } catch {
        setProcessing(false)
        setProgress(null)
      }
    })
    const offError = onSignal('extraction_error', (msg: string) => {
      setProcessing(false)
      setProgress(null)
      setDiffLoading(false)
      // Check if error contains "已取消" - treat as cancel not error
      if (msg.includes('已取消')) {
        setCancelled(true)
        setError(null)
      } else {
        setError(msg)
      }
    })

    // Batch signals
    const offBatchProgress = onSignal('batch_progress', (url: string, current: number, total: number) => {
      setProgress({ status: `[${current}/${total}] ${url.slice(0, 50)}`, percent: (current / total) * 100 })
    })
    const offBatchDone = onSignal('batch_finished', (summaryJson: string) => {
      try {
        const s = JSON.parse(summaryJson) as BatchSummary
        setBatchSummary(s)
        setProcessing(false)
        setProgress(null)
        setInput('')
      } catch {
        setProcessing(false)
        setProgress(null)
      }
    })

    return () => {
      offProgress()
      offDone()
      offError()
      offBatchProgress()
      offBatchDone()
    }
  }, [])

  // Preview URL when single link is pasted (debounced)
  useEffect(() => {
    if (batchMode) return
    const text = input.trim()
    if (!text) {
      setPreview(null)
      setDuplicate(null)
      return
    }
    const urls = text.split('\n').map((l) => l.trim()).filter(Boolean)
    if (urls.length !== 1) {
      setPreview(null)
      setDuplicate(null)
      return
    }

    const timer = setTimeout(async () => {
      const urlInfo = await call<{ url: string; platform: string }>('extract_url', text)
      if (!urlInfo.url) {
        setPreview(null)
        setDuplicate(null)
        return
      }
      const dup = await call<DuplicateCheck>('check_duplicate', urlInfo.url)
      setDuplicate(dup)
      if (dup.duplicate) {
        setPreview(null)
        return
      }
      setPreviewLoading(true)
      const pv = await call<UrlPreview>('preview_url', urlInfo.url)
      setPreview(pv)
      setPreviewLoading(false)
    }, 600)

    return () => clearTimeout(timer)
  }, [input, batchMode])

  const handleExtract = async () => {
    const text = input.trim()
    if (!text) return

    setError(null)
    setCancelled(false)
    setResult(null)
    setBatchSummary(null)
    setDiffResult(null)

    const urls = text.split('\n').map((l) => l.trim()).filter(Boolean)

    if (urls.length > 1 || batchMode) {
      setProcessing(true)
      setProgress({ status: '准备批量摘录...', percent: -1 })
      callVoid('start_batch_extraction', JSON.stringify(urls))
    } else {
      const urlInfo = await call<{ url: string; platform: string }>('extract_url', text)
      if (!urlInfo.url) {
        setError('未找到有效链接')
        return
      }
      // If this is a duplicate that user decided to re-extract, mark for auto-compare
      if (duplicate?.duplicate && duplicate.note) {
        pendingCompareRef.current = duplicate.note.file_path
      }
      setProcessing(true)
      setProgress({ status: '正在初始化...', percent: -1 })
      callVoid('start_extraction', urlInfo.url)
    }
  }

  const handleCancel = () => {
    if (!processing) return
    callVoid('cancel_extraction')
    setProgress({ status: '正在取消...', percent: progress?.percent ?? -1 })
  }

  const handlePasteClipboard = async () => {
    const result = await call<{ url: string; platform: string }>('get_clipboard_url')
    if (result.url) {
      setInput(result.url)
      inputRef.current?.focus()
    }
  }

  const handleDrop = async (e: React.DragEvent) => {
    e.preventDefault()
    setDragOver(false)
    const files = Array.from(e.dataTransfer.files)
    if (files.length === 0) return
    const file = files[0]
    if (!file.name.endsWith('.txt') && !file.name.endsWith('.md')) {
      setError('只支持 .txt 或 .md 文件')
      return
    }
    try {
      const text = await file.text()
      const urls = text.split('\n')
        .map((l) => l.trim())
        .filter((l) => l && !l.startsWith('#'))
        .filter((l) => l.match(/^https?:\/\//))
      if (urls.length === 0) {
        setError('文件中未找到链接')
        return
      }
      setInput(urls.join('\n'))
      if (urls.length > 1) setBatchMode(true)
    } catch {
      setError('读取文件失败')
    }
  }

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
      e.preventDefault()
      handleExtract()
    }
    // Esc cancels extraction
    if (e.key === 'Escape' && processing) {
      e.preventDefault()
      handleCancel()
    }
  }

  return (
    <div className="max-w-3xl mx-auto p-8">
      <h1 className="text-2xl font-bold text-text mb-2">知识摘录</h1>
      <p className="text-text-secondary text-sm mb-8">
        粘贴链接（B站/抖音/文章），AI 自动提取关键知识并保存到 Obsidian
      </p>

      {/* Input with drag-drop */}
      <div
        className={`bg-surface rounded-2xl border p-4 mb-4 transition-colors ${
          dragOver ? 'border-primary border-2' : 'border-border'
        }`}
        onDragOver={(e) => { e.preventDefault(); setDragOver(true) }}
        onDragLeave={() => setDragOver(false)}
        onDrop={handleDrop}
      >
        <textarea
          ref={inputRef}
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={handleKeyDown}
          disabled={processing}
          placeholder="在此粘贴链接...&#10;多个链接请换行分隔（批量摘录）&#10;或拖入 .txt 文件批量导入&#10;Ctrl+Enter 开始摘录，Esc 取消"
          className="w-full h-32 resize-none outline-none text-sm text-text placeholder:text-text-tertiary bg-transparent"
        />
      </div>

      {/* Duplicate warning */}
      {duplicate?.duplicate && duplicate.note && (
        <div className="bg-yellow-50 border border-yellow-200 rounded-xl p-4 mb-4">
          <div className="flex items-start gap-3">
            <svg className="w-5 h-5 text-yellow-600 flex-shrink-0 mt-0.5" viewBox="0 0 24 24" fill="none">
              <path d="M12 9v4m0 4h.01M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
            <div className="flex-1">
              <p className="text-sm font-medium text-yellow-800">
                此链接已摘录过（{duplicate.reason}）
              </p>
              <p className="text-xs text-yellow-700 mt-1">
                已有笔记：{duplicate.note.title}
              </p>
              <div className="flex flex-wrap gap-3 mt-2">
                <button
                  onClick={() => callVoid('open_note', duplicate.note!.file_path)}
                  className="text-xs text-yellow-800 underline hover:text-yellow-900"
                >
                  查看已有笔记
                </button>
                <button
                  onClick={() => setDuplicate(null)}
                  className="text-xs text-yellow-800 underline hover:text-yellow-900"
                >
                  仍然重新摘录（完成后自动对比）
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* URL Preview card */}
      {preview && !duplicate?.duplicate && (
        <div className="bg-surface border border-border rounded-xl p-4 mb-4">
          <div className="flex items-center gap-2 mb-2">
            <span className="text-xs text-text-tertiary bg-surface-tertiary px-2 py-0.5 rounded">
              {preview.platform}
            </span>
            {previewLoading && (
              <span className="text-xs text-text-tertiary">获取信息中...</span>
            )}
          </div>
          {preview.title && (
            <p className="text-sm font-medium text-text mb-1">{preview.title}</p>
          )}
          {preview.author && (
            <p className="text-xs text-text-secondary">作者：{preview.author}</p>
          )}
          {preview.error && (
            <p className="text-xs text-text-tertiary mt-1">无法获取预览（{preview.error}）</p>
          )}
        </div>
      )}

      {/* Controls */}
      <div className="flex items-center gap-3 mb-6">
        <button
          onClick={handleExtract}
          disabled={processing || !input.trim()}
          className="px-6 py-2.5 bg-primary text-white rounded-xl text-sm font-medium hover:bg-primary-hover disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
        >
          {processing ? '处理中...' : batchMode ? '批量摘录' : '开始摘录'}
        </button>
        {processing && (
          <button
            onClick={handleCancel}
            className="px-4 py-2.5 bg-red-50 text-red-600 border border-red-200 rounded-xl text-sm hover:bg-red-100 transition-colors"
          >
            取消
          </button>
        )}
        {!processing && (
          <button
            onClick={handlePasteClipboard}
            className="px-4 py-2.5 bg-surface-tertiary text-text-secondary rounded-xl text-sm hover:bg-border transition-colors"
            title="从剪贴板读取链接"
          >
            粘贴链接
          </button>
        )}
        <label className="flex items-center gap-2 text-sm text-text-secondary cursor-pointer ml-auto">
          <input
            type="checkbox"
            checked={batchMode}
            onChange={(e) => setBatchMode(e.target.checked)}
            className="accent-primary"
          />
          批量模式
        </label>
      </div>

      {/* Progress */}
      {progress && (
        <div className="bg-primary-subtle border border-primary-light rounded-xl p-4 mb-4">
          <div className="flex items-center justify-between mb-2">
            <span className="text-sm text-primary-hover font-medium">{progress.status}</span>
            {progress.percent >= 0 && (
              <span className="text-sm text-primary font-semibold">
                {Math.round(progress.percent)}%
              </span>
            )}
          </div>
          {progress.percent >= 0 ? (
            <div className="h-2 bg-primary-light rounded-full overflow-hidden">
              <div
                className="h-full bg-primary rounded-full transition-all duration-300"
                style={{ width: `${progress.percent}%` }}
              />
            </div>
          ) : (
            <div className="h-2 bg-primary-light rounded-full overflow-hidden">
              <div className="h-full bg-primary rounded-full animate-pulse" style={{ width: '40%' }} />
            </div>
          )}
        </div>
      )}

      {/* Cancelled */}
      {cancelled && !processing && (
        <div className="bg-surface border border-border rounded-xl p-4 mb-4">
          <p className="text-sm text-text-secondary">✂️ 已取消摘录</p>
        </div>
      )}

      {/* Success result */}
      {result && (
        <div className={`border rounded-xl p-4 mb-4 ${result.warning ? 'bg-amber-50 border-amber-200' : 'bg-green-50 border-green-200'}`}>
          <div className="flex items-start gap-3">
            <svg className={`w-5 h-5 flex-shrink-0 mt-0.5 ${result.warning ? 'text-amber-600' : 'text-green-600'}`} viewBox="0 0 24 24" fill="none">
              {result.warning ? (
                <path d="M12 9v4m0 4h.01M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
              ) : (
                <path d="M5 13l4 4L19 7" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
              )}
            </svg>
            <div className="flex-1">
              <p className={`text-sm font-medium ${result.warning ? 'text-amber-800' : 'text-green-800'}`}>
                {result.warning ? '笔记已保存' : '笔记已保存'}
              </p>
              <p className={`text-xs mt-1 ${result.warning ? 'text-amber-600' : 'text-green-600'}`}>
                标题：{result.title}
              </p>
              <p className="text-xs text-text-tertiary mt-1 break-all">
                路径：{result.file_path}
              </p>
              {result.warning && (
                <p className="text-xs text-amber-700 mt-2 p-2 bg-amber-100 rounded">
                  ⚠ {result.warning}
                </p>
              )}
            </div>
            <div className="flex flex-col gap-1">
              <button
                onClick={() => callVoid('open_note', result.file_path)}
                className={`text-xs underline ${result.warning ? 'text-amber-800 hover:text-amber-900' : 'text-green-800 hover:text-green-900'}`}
              >
                打开
              </button>
              <button
                onClick={async () => {
                  try {
                    const r = await call<any>('export_note', result.file_path, 'pdf');
                    if (r?.success) {
                      setToast('PDF 已导出到：' + r.output_path);
                    } else {
                      setToast('导出失败：' + (r?.error || '未知错误'));
                    }
                  } catch (e: any) {
                    setToast('导出出错：' + e.message);
                  }
                  setTimeout(() => setToast(null), 3000);
                }}
                className={`text-xs underline ${result.warning ? 'text-amber-700 hover:text-amber-900' : 'text-green-700 hover:text-green-900'}`}
              >
                导出PDF
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Version comparison diff */}
      {diffLoading && (
        <div className="bg-surface border border-border rounded-xl p-4 mb-4">
          <div className="flex items-center gap-2">
            <div className="w-4 h-4 border-2 border-primary border-t-transparent rounded-full animate-spin" />
            <p className="text-sm text-text-secondary">正在对比新旧版本差异...</p>
          </div>
        </div>
      )}
      {diffResult && !diffLoading && (
        <div className="bg-surface border border-border rounded-xl overflow-hidden mb-4">
          <div className="px-4 py-2 bg-surface-tertiary border-b border-border flex items-center justify-between">
            <div className="flex items-center gap-3">
              <span className="text-sm font-medium text-text">版本对比结果</span>
              {diffResult.success && (
                <>
                  <span className="text-xs px-2 py-0.5 bg-green-100 text-green-800 rounded">+{diffResult.added_lines} 新增</span>
                  <span className="text-xs px-2 py-0.5 bg-red-100 text-red-800 rounded">-{diffResult.removed_lines} 删除</span>
                </>
              )}
            </div>
            <button
              onClick={() => setDiffResult(null)}
              className="text-xs text-text-tertiary hover:text-text"
            >
              关闭
            </button>
          </div>
          {diffResult.success && diffResult.diff_html ? (
            <div
              className="p-4 overflow-x-auto text-xs"
              dangerouslySetInnerHTML={{ __html: diffResult.diff_html }}
            />
          ) : (
            <p className="p-4 text-sm text-red-600">对比失败：{diffResult.error}</p>
          )}
        </div>
      )}

      {/* Batch summary */}
      {batchSummary && (
        <div className="bg-surface border border-border rounded-xl p-4 mb-4">
          <h3 className="text-sm font-medium text-text mb-3">批量处理完成</h3>
          <div className="grid grid-cols-3 gap-4 mb-3">
            <div className="text-center">
              <p className="text-2xl font-bold text-text">{batchSummary.total}</p>
              <p className="text-xs text-text-secondary">总计</p>
            </div>
            <div className="text-center">
              <p className="text-2xl font-bold text-green-600">{batchSummary.success}</p>
              <p className="text-xs text-text-secondary">成功</p>
            </div>
            <div className="text-center">
              <p className="text-2xl font-bold text-red-500">{batchSummary.failed}</p>
              <p className="text-xs text-text-secondary">失败</p>
            </div>
          </div>
          <p className="text-xs text-text-tertiary">耗时 {batchSummary.elapsed_seconds}s</p>
        </div>
      )}

      {/* Error */}
      {error && (
        <div className="bg-red-50 border border-red-200 rounded-xl p-4 mb-4">
          <div className="flex items-start gap-3">
            <svg className="w-5 h-5 text-red-500 flex-shrink-0 mt-0.5" viewBox="0 0 24 24" fill="none">
              <path d="M12 9v4m0 4h.01M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
            <div>
              <p className="text-sm font-medium text-red-800">处理失败</p>
              <p className="text-xs text-red-600 mt-1">{error}</p>
            </div>
          </div>
        </div>
      )}

      {/* Toast */}
      {toast && (
        <div className="fixed bottom-6 left-1/2 -translate-x-1/2 z-50 bg-surface border border-border shadow-lg px-4 py-2 rounded-lg text-sm text-text animate-fade-in">
          {toast}
        </div>
      )}
    </div>
  )
}
