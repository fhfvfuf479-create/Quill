import { useState, useEffect } from 'react'
import { call, callVoid, onSignal } from '../hooks/useBackend'
import type { UpdateInfo } from '../types'
import QuillIcon from '../components/QuillIcon'

export default function AboutPage() {
  const [version, setVersion] = useState('')
  const [updateInfo, setUpdateInfo] = useState<UpdateInfo | null>(null)
  const [updateChecking, setUpdateChecking] = useState(false)
  const [updateError, setUpdateError] = useState('')
  const [upToDate, setUpToDate] = useState(false)

  useEffect(() => {
    call<string>('get_version').then(setVersion).catch(() => {})
  }, [])

  useEffect(() => {
    const offAvail = onSignal('update_available', (latest: string, url: string) => {
      setUpdateInfo({ latest_version: latest, download_url: url })
      setUpdateChecking(false)
      setUpToDate(false)
    })
    const offNo = onSignal('no_update', () => {
      setUpdateInfo(null)
      setUpdateChecking(false)
      setUpToDate(true)
    })
    const offErr = onSignal('update_check_error', (msg: string) => {
      setUpdateError(msg)
      setUpdateChecking(false)
      setUpToDate(false)
    })
    return () => {
      offAvail()
      offNo()
      offErr()
    }
  }, [])

  const handleCheckUpdate = () => {
    setUpdateChecking(true)
    setUpdateError('')
    setUpdateInfo(null)
    setUpToDate(false)
    callVoid('check_update').catch((err) => {
      setUpdateChecking(false)
      setUpdateError('调用后端失败：' + String(err))
    })
  }

  return (
    <div className="max-w-2xl mx-auto p-8">
      <h1 className="text-2xl font-bold text-text mb-6">关于</h1>

      {/* Brand card */}
      <div className="bg-surface border border-border rounded-2xl p-6 mb-6">
        <div className="flex items-center gap-4">
          <div className="w-14 h-14 bg-primary-light rounded-2xl flex items-center justify-center">
            <QuillIcon size={28} color="#DF6F2A" />
          </div>
          <div>
            <h2 className="text-lg font-semibold text-text">Quill</h2>
            <p className="text-xs text-text-tertiary">知识摘录工具</p>
          </div>
        </div>
        <div className="mt-4 pt-4 border-t border-border">
          <div className="flex items-center justify-between">
            <p className="text-sm text-text-secondary">
              当前版本：<span className="font-medium text-text">v{version || '0.2.0'}</span>
            </p>
            <button
              onClick={() => callVoid('open_url', 'https://github.com/Serendipity103/Quill')}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs text-text-secondary hover:text-primary hover:bg-primary-light rounded-lg transition-colors border border-border"
            >
              <svg className="w-3.5 h-3.5" viewBox="0 0 24 24" fill="currentColor">
                <path d="M12 0C5.37 0 0 5.37 0 12c0 5.3 3.44 9.8 8.2 11.39.6.11.82-.26.82-.58v-2.03c-3.34.73-4.04-1.61-4.04-1.61-.55-1.39-1.33-1.76-1.33-1.76-1.09-.74.08-.73.08-.73 1.21.08 1.84 1.24 1.84 1.24 1.07 1.83 2.8 1.3 3.49.99.11-.77.42-1.3.76-1.6-2.67-.3-5.47-1.33-5.47-5.93 0-1.31.47-2.38 1.23-3.22-.12-.3-.54-1.52.12-3.17 0 0 1.01-.32 3.3 1.23.96-.27 1.98-.4 3-.41 1.02.01 2.04.14 3 .41 2.29-1.55 3.3-1.23 3.3-1.23.66 1.65.24 2.87.12 3.17.77.84 1.23 1.91 1.23 3.22 0 4.61-2.81 5.62-5.49 5.92.43.37.81 1.1.81 2.22v3.29c0 .32.22.7.82.58 4.76-1.59 8.2-6.09 8.2-11.39C24 5.37 18.63 0 12 0z"/>
              </svg>
              GitHub
            </button>
          </div>
        </div>
      </div>

      {/* Update check */}
      <div className="bg-surface border border-border rounded-2xl p-5 mb-6">
        <h3 className="text-sm font-medium text-text mb-2">检查更新</h3>
        <p className="text-xs text-text-tertiary mb-4">
          从 GitHub Release 检查最新版本
        </p>
        <button
          onClick={handleCheckUpdate}
          disabled={updateChecking}
          className="px-4 py-2 bg-primary text-white rounded-lg text-sm hover:bg-primary-hover disabled:opacity-40 transition-colors"
        >
          {updateChecking ? '检查中...' : '检查更新'}
        </button>

        {updateInfo && (
          <div className="mt-4 p-3 bg-green-50 border border-green-200 rounded-lg">
            <p className="text-sm text-green-800">
              发现新版本：v{updateInfo.latest_version}
            </p>
            <button
              onClick={() => callVoid('open_url', updateInfo.download_url)}
              className="text-xs text-primary hover:text-primary-hover mt-1 inline-block"
            >
              前往下载 →
            </button>
          </div>
        )}

        {upToDate && !updateInfo && !updateError && (
          <div className="mt-4 p-3 bg-blue-50 border border-blue-200 rounded-lg">
            <p className="text-sm text-blue-800">当前已是最新版本 ✓</p>
          </div>
        )}

        {updateError && (
          <div className="mt-4 p-3 bg-red-50 border border-red-200 rounded-lg">
            <p className="text-xs text-red-600">{updateError.startsWith('检查失败') ? updateError : `检查失败：${updateError}`}</p>
          </div>
        )}
      </div>

      {/* Project info */}
      <div className="bg-surface border border-border rounded-2xl p-5">
        <h3 className="text-sm font-medium text-text mb-3">项目信息</h3>
        <div className="space-y-2 text-xs text-text-secondary">
          <p>从视频和文章中提取关键知识，自动保存到 Obsidian</p>
          <p>支持：B站 / 抖音 / YouTube / 微信公众号 / 网页文章</p>
          <p className="pt-2 border-t border-border mt-3 text-text-tertiary">
            Powered by PyQt6 + React + TypeScript
          </p>
        </div>
      </div>
    </div>
  )
}