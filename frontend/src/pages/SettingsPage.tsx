import { useState, useEffect, useCallback } from 'react'
import { call, callVoid, onSignal } from '../hooks/useBackend'
import ConfirmDialog from '../components/ConfirmDialog'
import QuillIcon from '../components/QuillIcon'
import type { QuillConfig, ProviderInfo, UpdateInfo } from '../types'

interface SettingsPageProps {
  theme: 'light' | 'dark'
  onThemeChange: (theme: 'light' | 'dark') => void
  activeSection?: string
}

type Section = 'general' | 'providers' | 'speech' | 'extraction' | 'display' | 'about'

export default function SettingsPage({ theme, onThemeChange, activeSection }: SettingsPageProps) {
  const sectionMap: Record<string, Section> = {
    'general': 'general', 'settings-general': 'general',
    'ai': 'providers', 'settings-ai': 'providers',
    'speech': 'speech', 'settings-speech': 'speech',
    'extraction': 'extraction', 'settings-extraction': 'extraction',
    'display': 'display', 'settings-display': 'display',
    'about': 'about', 'settings-about': 'about',
  }
  const [section, setSection] = useState<Section>(
    activeSection ? (sectionMap[activeSection] || 'general') : 'general'
  )
  const [config, setConfig] = useState<QuillConfig | null>(null)
  const [saving, setSaving] = useState(false)
  const [saveMsg, setSaveMsg] = useState<{ ok: boolean; text: string } | null>(null)
  const [version, setVersion] = useState('')
  const [updateInfo, setUpdateInfo] = useState<UpdateInfo | null>(null)
  const [updateChecking, setUpdateChecking] = useState(false)
  const [updateError, setUpdateError] = useState('')
  const [upToDate, setUpToDate] = useState(false)

  const loadConfig = useCallback(async () => {
    try {
      const cfg = await call<QuillConfig>('get_config')
      setConfig(cfg)
    } catch {
      // ignore
    }
  }, [])

  useEffect(() => {
    loadConfig()
    call<string>('get_version').then(setVersion).catch(() => {})
  }, [loadConfig])

  // Listen to update check signals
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

  const handleSave = async (newConfig: QuillConfig) => {
    setSaving(true)
    setSaveMsg(null)
    try {
      const result = await call<{ success: boolean; error?: string }>(
        'save_config',
        JSON.stringify(newConfig)
      )
      if (result.success) {
        setConfig(newConfig)
        setSaveMsg({ ok: true, text: '保存成功' })
      } else {
        setSaveMsg({ ok: false, text: result.error || '保存失败' })
      }
    } catch (e) {
      setSaveMsg({ ok: false, text: '保存失败' })
    } finally {
      setSaving(false)
      setTimeout(() => setSaveMsg(null), 3000)
    }
  }

  const handleCheckUpdate = () => {
    setUpdateChecking(true)
    setUpdateError('')
    setUpdateInfo(null)
    setUpToDate(false)
    setSaveMsg(null)
    callVoid('check_update').catch((err) => {
      setUpdateChecking(false)
      setUpdateError('调用后端失败：' + String(err))
    })
  }

  if (!config) {
    return (
      <div className="flex items-center justify-center h-full">
        <div className="w-8 h-8 border-2 border-primary border-t-transparent rounded-full animate-spin" />
      </div>
    )
  }

  return (
    <div className="flex h-full flex-col">
      {/* Content */}
      <div className="flex-1 overflow-y-auto">
        <div className="max-w-2xl mx-auto p-8">
          {saveMsg && (
            <div
              className={`mb-4 p-3 rounded-xl text-sm ${
                saveMsg.ok
                  ? 'bg-green-50 text-green-700 border border-green-200'
                  : 'bg-red-50 text-red-700 border border-red-200'
              }`}
            >
              {saveMsg.text}
            </div>
          )}

          {section === 'general' && (
            <GeneralSection config={config} onSave={handleSave} saving={saving} />
          )}
          {section === 'providers' && (
            <ProvidersSection config={config} onConfigChange={setConfig} />
          )}
          {section === 'speech' && (
            <SpeechSection config={config} onSave={handleSave} saving={saving} />
          )}
          {section === 'extraction' && (
            <ExtractionSection config={config} onSave={handleSave} saving={saving} />
          )}
          {section === 'display' && (
            <DisplaySection
              config={config}
              onSave={handleSave}
              saving={saving}
              theme={theme}
              onThemeChange={onThemeChange}
            />
          )}
          {section === 'about' && (
            <AboutSection
              version={version}
              onCheckUpdate={handleCheckUpdate}
              updateChecking={updateChecking}
              updateInfo={updateInfo}
              updateError={updateError}
              upToDate={upToDate}
            />
          )}
        </div>
      </div>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Field components
// ---------------------------------------------------------------------------

function Field({
  label,
  hint,
  error,
  children,
}: {
  label: string
  hint?: string
  error?: string
  children: React.ReactNode
}) {
  return (
    <div className="mb-5">
      <label className="block text-sm font-medium text-text mb-1.5">{label}</label>
      {hint && <p className="text-xs text-text-tertiary mb-2">{hint}</p>}
      {children}
      {error && <p className="text-xs text-red-500 mt-1">{error}</p>}
    </div>
  )
}

function TextInput({
  value,
  onChange,
  placeholder,
  type = 'text',
}: {
  value: string
  onChange: (v: string) => void
  placeholder?: string
  type?: string
}) {
  return (
    <input
      type={type}
      value={value}
      onChange={(e) => onChange(e.target.value)}
      placeholder={placeholder}
      className="w-full px-3 py-2 bg-surface border border-border rounded-lg text-sm outline-none focus:border-primary"
    />
  )
}

function NumberInput({
  value,
  onChange,
  min,
  max,
  step = 1,
}: {
  value: number
  onChange: (v: number) => void
  min?: number
  max?: number
  step?: number
}) {
  return (
    <input
      type="number"
      value={value}
      onChange={(e) => onChange(Number(e.target.value))}
      min={min}
      max={max}
      step={step}
      className="w-full px-3 py-2 bg-surface border border-border rounded-lg text-sm outline-none focus:border-primary"
    />
  )
}

function Select({
  value,
  onChange,
  options,
}: {
  value: string
  onChange: (v: string) => void
  options: { value: string; label: string }[]
}) {
  return (
    <select
      value={value}
      onChange={(e) => onChange(e.target.value)}
      className="w-full px-3 py-2 bg-surface border border-border rounded-lg text-sm outline-none focus:border-primary"
    >
      {options.map((opt) => (
        <option key={opt.value} value={opt.value}>
          {opt.label}
        </option>
      ))}
    </select>
  )
}

function Toggle({
  checked,
  onChange,
  label,
}: {
  checked: boolean
  onChange: (v: boolean) => void
  label: string
}) {
  return (
    <label className="flex items-center gap-3 cursor-pointer">
      <button
        type="button"
        onClick={() => onChange(!checked)}
        className={`relative w-10 h-6 rounded-full transition-colors ${
          checked ? 'bg-primary' : 'bg-surface-tertiary'
        }`}
      >
        <span
          className={`absolute top-0.5 left-0.5 w-5 h-5 bg-white rounded-full transition-transform ${
            checked ? 'translate-x-4' : ''
          }`}
        />
      </button>
      <span className="text-sm text-text">{label}</span>
    </label>
  )
}

function SaveButton({
  onSave,
  saving,
}: {
  onSave: () => void
  saving: boolean
}) {
  return (
    <button
      onClick={onSave}
      disabled={saving}
      className="px-6 py-2.5 bg-primary text-white rounded-xl text-sm font-medium hover:bg-primary-hover disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
    >
      {saving ? '保存中...' : '保存'}
    </button>
  )
}

// ---------------------------------------------------------------------------
// Sections
// ---------------------------------------------------------------------------

function GeneralSection({
  config,
  onSave,
  saving,
}: {
  config: QuillConfig
  onSave: (c: QuillConfig) => void
  saving: boolean
}) {
  const [local, setLocal] = useState<QuillConfig>(config)

  useEffect(() => setLocal(config), [config])

  return (
    <div>
      <h3 className="text-lg font-semibold text-text mb-6">通用设置</h3>

      <Field label="笔记保存路径" hint="Obsidian Vault 中存放 Quill 笔记的目录">
        <TextInput
          value={local.notes_save_path}
          onChange={(v) => setLocal({ ...local, notes_save_path: v })}
          placeholder="D:\Obsidian Vault\Knowledge Base\Quill KB"
        />
      </Field>

      <Field label="Obsidian 子文件夹" hint="留空则保存在根目录">
        <TextInput
          value={local.obsidian_subfolder || ''}
          onChange={(v) => setLocal({ ...local, obsidian_subfolder: v || null })}
          placeholder="Quill"
        />
      </Field>

      <Field label="打开方式" hint="双击笔记时使用的应用">
        <Select
          value={local.open_method}
          onChange={(v) => setLocal({ ...local, open_method: v })}
          options={[
            { value: 'obsidian', label: 'Obsidian (URI)' },
            { value: 'system', label: '系统默认' },
            { value: 'custom', label: '自定义应用' },
          ]}
        />
      </Field>

      {local.open_method === 'custom' && (
        <Field label="自定义应用路径">
          <TextInput
            value={local.custom_open_path}
            onChange={(v) => setLocal({ ...local, custom_open_path: v })}
            placeholder="C:\Path\To\App.exe"
          />
        </Field>
      )}

      <Field label="Bilibili SESSDATA" hint="访问 B 站字幕所需 Cookie（可选）">
        <TextInput
          value={local.bilibili_sessdata}
          onChange={(v) => setLocal({ ...local, bilibili_sessdata: v })}
          placeholder="留空则不使用 Cookie"
        />
      </Field>

      <Field label="临时目录" hint="下载视频时的临时目录（留空使用默认）">
        <TextInput
          value={local.temp_dir}
          onChange={(v) => setLocal({ ...local, temp_dir: v })}
          placeholder="留空使用默认目录"
        />
      </Field>

      <Field label="自定义播放器路径" hint="用于预览视频的播放器（如 PotPlayer）">
        <TextInput
          value={local.custom_player_path}
          onChange={(v) => setLocal({ ...local, custom_player_path: v })}
          placeholder="留空使用系统默认"
        />
      </Field>

      <div className="mt-8">
        <SaveButton onSave={() => onSave(local)} saving={saving} />
      </div>
    </div>
  )
}

function ProvidersSection({
  config,
  onConfigChange,
}: {
  config: QuillConfig
  onConfigChange: (c: QuillConfig) => void
}) {
  const [editing, setEditing] = useState<ProviderInfo | null>(null)
  const [showForm, setShowForm] = useState(false)
  const [removeId, setRemoveId] = useState<string | null>(null)

  const refresh = async () => {
    try {
      const result = await call<{
        providers: ProviderInfo[]
        active_provider_id: string
      }>('get_providers')
      const providers = Array.isArray(result.providers) ? result.providers : []
      onConfigChange({ ...config, providers, active_provider_id: result.active_provider_id || '' })
    } catch {
      // ignore
    }
  }

  const handleAdd = async (provider: ProviderInfo) => {
    // Generate id if empty
    if (!provider.id) {
      provider.id = 'p_' + Date.now().toString(36)
    }
    await call('add_provider', JSON.stringify(provider))
    setShowForm(false)
    refresh()
  }

  const handleUpdate = async (id: string, updates: Partial<ProviderInfo>) => {
    await call('update_provider', id, JSON.stringify(updates))
    setEditing(null)
    refresh()
  }

  const handleRemove = (id: string) => {
    setRemoveId(id)
  }

  const handleSetActive = async (id: string) => {
    callVoid('set_active_provider', id)
    onConfigChange({ ...config, active_provider_id: id })
  }

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <h3 className="text-lg font-semibold text-text">AI 供应商</h3>
        <button
          onClick={() => {
            setEditing(null)
            setShowForm(true)
          }}
          className="px-4 py-2 bg-primary text-white rounded-lg text-sm hover:bg-primary-hover"
        >
          + 添加供应商
        </button>
      </div>

      <p className="text-sm text-text-secondary mb-4">
        支持配置多个 LLM 供应商，可随时切换。当前激活：
        <span className="font-medium text-text">
          {(config?.providers ?? []).find((p) => p.id === config?.active_provider_id)?.name || '未设置'}
        </span>
      </p>

      {/* Provider list */}
      <div className="space-y-3 mb-6">
        {(config?.providers ?? []).length === 0 ? (
          <div className="text-center py-8 text-text-tertiary text-sm">
            暂无供应商，请点击"添加供应商"
          </div>
        ) : (
          (config?.providers ?? []).map((p) => (
            <div
              key={p.id}
              className={`bg-surface border rounded-xl p-4 ${
                p.id === config?.active_provider_id
                  ? 'border-primary'
                  : 'border-border'
              }`}
            >
              <div className="flex items-start justify-between mb-2">
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-medium text-text">{p.name}</span>
                    {p.id === config?.active_provider_id && (
                      <span className="text-xs text-primary bg-primary-light px-2 py-0.5 rounded">
                        当前
                      </span>
                    )}
                    {!p.enabled && (
                      <span className="text-xs text-text-tertiary bg-surface-tertiary px-2 py-0.5 rounded">
                        已禁用
                      </span>
                    )}
                  </div>
                  {p.remark && (
                    <p className="text-xs text-text-tertiary mt-0.5">{p.remark}</p>
                  )}
                </div>
                <div className="flex gap-2 flex-shrink-0">
                  <button
                    onClick={() => {
                      setEditing(p)
                      setShowForm(true)
                    }}
                    className="text-xs text-primary hover:text-primary-hover"
                  >
                    编辑
                  </button>
                  <button
                    onClick={() => handleRemove(p.id)}
                    className="text-xs text-red-500 hover:text-red-600"
                  >
                    删除
                  </button>
                </div>
              </div>
              <div className="text-xs text-text-tertiary space-y-0.5">
                <p>模型：{p.model || '-'}</p>
                <p>Base URL：{p.base_url || '-'}</p>
                <p>API Key：{p.api_key ? '••••••••' : '未设置'}</p>
              </div>
              {p.id !== config?.active_provider_id && p.enabled && (
                <button
                  onClick={() => handleSetActive(p.id)}
                  className="mt-3 text-xs text-primary hover:text-primary-hover"
                >
                  设为当前
                </button>
              )}
            </div>
          ))
        )}
      </div>

      {/* Form */}
      {showForm && (
        <ProviderForm
          provider={editing}
          onAdd={handleAdd}
          onUpdate={handleUpdate}
          onCancel={() => {
            setShowForm(false)
            setEditing(null)
          }}
        />
      )}

      <ConfirmDialog
        open={removeId !== null}
        title="删除供应商"
        message="确定要删除此供应商吗？删除后需要重新配置。"
        confirmText="删除"
        danger
        onConfirm={async () => {
          if (removeId) {
            await call('remove_provider', removeId)
            setRemoveId(null)
            refresh()
          }
        }}
        onCancel={() => setRemoveId(null)}
      />
    </div>
  )
}

function ProviderForm({
  provider,
  onAdd,
  onUpdate,
  onCancel,
}: {
  provider: ProviderInfo | null
  onAdd: (p: ProviderInfo) => void
  onUpdate: (id: string, updates: Partial<ProviderInfo>) => void
  onCancel: () => void
}) {
  const [form, setForm] = useState<ProviderInfo>(
    provider || {
      id: '',
      name: '',
      remark: '',
      website: '',
      api_key: '',
      get_key_url: '',
      base_url: '',
      model: '',
      enabled: true,
      is_full_url: false,
    }
  )
  const [nameError, setNameError] = useState(false)

  const handleSubmit = () => {
    if (!form.name.trim()) {
      setNameError(true)
      return
    }
    if (provider) {
      onUpdate(provider.id, form)
    } else {
      onAdd(form)
    }
  }

  return (
    <div className="bg-surface border border-primary rounded-xl p-5">
      <h4 className="text-sm font-medium text-text mb-4">
        {provider ? '编辑供应商' : '新增供应商'}
      </h4>

      <div className="grid grid-cols-2 gap-4">
        <Field label="名称" error={nameError ? '请填写供应商名称' : undefined}>
          <TextInput
            value={form.name}
            onChange={(v) => {
              setForm({ ...form, name: v })
              if (nameError) setNameError(false)
            }}
            placeholder="DeepSeek"
          />
        </Field>
        <Field label="备注">
          <TextInput
            value={form.remark}
            onChange={(v) => setForm({ ...form, remark: v })}
            placeholder="默认供应商"
          />
        </Field>
        <Field label="官网">
          <TextInput
            value={form.website}
            onChange={(v) => setForm({ ...form, website: v })}
            placeholder="https://..."
          />
        </Field>
        <Field label="获取 Key 链接">
          <TextInput
            value={form.get_key_url}
            onChange={(v) => setForm({ ...form, get_key_url: v })}
            placeholder="https://..."
          />
        </Field>
        <Field label="Base URL">
          <TextInput
            value={form.base_url}
            onChange={(v) => setForm({ ...form, base_url: v })}
            placeholder="https://api.deepseek.com"
          />
        </Field>
        <Field label="模型">
          <TextInput
            value={form.model}
            onChange={(v) => setForm({ ...form, model: v })}
            placeholder="deepseek-chat"
          />
        </Field>
      </div>

      <Field label="API Key" hint={provider ? '留空保持原值不变' : ''}>
        <TextInput
          value={form.api_key === '***' ? '' : form.api_key}
          onChange={(v) => setForm({ ...form, api_key: v })}
          placeholder="sk-..."
          type="password"
        />
      </Field>

      <div className="flex items-center gap-6 mb-4">
        <Toggle
          checked={form.enabled}
          onChange={(v) => setForm({ ...form, enabled: v })}
          label="启用"
        />
        <Toggle
          checked={form.is_full_url}
          onChange={(v) => setForm({ ...form, is_full_url: v })}
          label="Base URL 已含 /v1"
        />
      </div>

      <div className="flex gap-2">
        <button
          onClick={handleSubmit}
          className="px-4 py-2 bg-primary text-white rounded-lg text-sm hover:bg-primary-hover"
        >
          {provider ? '更新' : '添加'}
        </button>
        <button
          onClick={onCancel}
          className="px-4 py-2 bg-surface-tertiary text-text rounded-lg text-sm hover:bg-border"
        >
          取消
        </button>
      </div>
    </div>
  )
}

function SpeechSection({
  config,
  onSave,
  saving,
}: {
  config: QuillConfig
  onSave: (c: QuillConfig) => void
  saving: boolean
}) {
  const [local, setLocal] = useState<QuillConfig>(config)

  useEffect(() => setLocal(config), [config])

  return (
    <div>
      <h3 className="text-lg font-semibold text-text mb-6">语音识别</h3>

      <Field label="语音识别供应商" hint="Whisper 本地模型（已内置，开箱即用）或 SiliconFlow 云端">
        <Select
          value={local.speech_provider}
          onChange={(v) => setLocal({ ...local, speech_provider: v })}
          options={[
            { value: 'whisper', label: 'Whisper 本地（已内置）' },
            { value: 'siliconflow', label: 'SiliconFlow 云端' },
          ]}
        />
      </Field>

      {local.speech_provider === 'whisper' && (
        <>
          <Field label="本地语音识别" hint="使用内置 Whisper tiny 模型，无需下载，启动最快">
            <div className="text-xs text-green-600 p-2 bg-green-50 rounded">
              ✓ 已内置模型，开箱即用
            </div>
          </Field>

          <Field label="模型缓存目录" hint="模型缓存位置（可选，留空使用默认）">
            <TextInput
              value={local.whisper_cache_dir}
              onChange={(v) => setLocal({ ...local, whisper_cache_dir: v })}
              placeholder="留空使用默认"
            />
          </Field>
        </>
      )}

      {local.speech_provider === 'siliconflow' && (
        <Field label="SiliconFlow API Key">
          <TextInput
            value={local.siliconflow_api_key === '***' ? '' : local.siliconflow_api_key}
            onChange={(v) => setLocal({ ...local, siliconflow_api_key: v })}
            placeholder="sk-..."
            type="password"
          />
        </Field>
      )}

      <Field
        label="最大处理时长（秒）"
        hint="0 = 不限制，处理完整视频；设置上限可避免过长时间消耗"
      >
        <NumberInput
          value={local.speech_max_duration}
          onChange={(v) => setLocal({ ...local, speech_max_duration: v })}
          min={0}
          step={60}
        />
      </Field>

      <div className="mt-8">
        <SaveButton onSave={() => onSave(local)} saving={saving} />
      </div>
    </div>
  )
}

function ExtractionSection({
  config,
  onSave,
  saving,
}: {
  config: QuillConfig
  onSave: (c: QuillConfig) => void
  saving: boolean
}) {
  const [local, setLocal] = useState<QuillConfig>(config)

  useEffect(() => setLocal(config), [config])

  return (
    <div>
      <h3 className="text-lg font-semibold text-text mb-6">提取参数</h3>

      <div className="mb-5">
        <Toggle
          checked={local.enable_todos}
          onChange={(v) => setLocal({ ...local, enable_todos: v })}
          label="生成待办事项"
        />
      </div>

      <div className="mb-5">
        <Toggle
          checked={local.include_raw_transcript}
          onChange={(v) => setLocal({ ...local, include_raw_transcript: v })}
          label="保留原始字幕"
        />
      </div>

      <Field label="最大要点数" hint="提取的关键知识点数量上限">
        <NumberInput
          value={local.max_key_points}
          onChange={(v) => setLocal({ ...local, max_key_points: v })}
          min={1}
          max={50}
        />
      </Field>

      <Field label="最大金句数" hint="提取的金句数量上限">
        <NumberInput
          value={local.max_quotes}
          onChange={(v) => setLocal({ ...local, max_quotes: v })}
          min={0}
          max={30}
        />
      </Field>

      <Field label="最大标签数" hint="生成的标签数量上限">
        <NumberInput
          value={local.max_tags}
          onChange={(v) => setLocal({ ...local, max_tags: v })}
          min={1}
          max={20}
        />
      </Field>

      <div className="mt-8">
        <SaveButton onSave={() => onSave(local)} saving={saving} />
      </div>
    </div>
  )
}

function DisplaySection({
  config,
  onSave,
  saving,
  theme,
  onThemeChange,
}: {
  config: QuillConfig
  onSave: (c: QuillConfig) => void
  saving: boolean
  theme: 'light' | 'dark'
  onThemeChange: (t: 'light' | 'dark') => void
}) {
  const [local, setLocal] = useState<QuillConfig>(config)

  useEffect(() => setLocal(config), [config])

  return (
    <div>
      <h3 className="text-lg font-semibold text-text mb-6">显示</h3>

      <Field label="主题">
        <div className="flex gap-2">
          {(['light', 'dark'] as const).map((t) => (
            <button
              key={t}
              onClick={() => onThemeChange(t)}
              className={`px-4 py-2 rounded-lg text-sm transition-colors ${
                theme === t
                  ? 'bg-primary text-white'
                  : 'bg-surface-tertiary text-text-secondary hover:bg-primary-light'
              }`}
            >
              {t === 'light' ? '浅色' : '深色'}
            </button>
          ))}
        </div>
      </Field>

      <Field
        label="首页最近笔记数量"
        hint="0 = 隐藏最近笔记区域，最大 10"
      >
        <NumberInput
          value={local.recent_notes_count}
          onChange={(v) => setLocal({ ...local, recent_notes_count: v })}
          min={0}
          max={10}
        />
      </Field>

      <div className="mb-5">
        <Toggle
          checked={local.save_history}
          onChange={(v) => setLocal({ ...local, save_history: v })}
          label="保存历史记录"
        />
      </div>

      <Field label="历史记录文件名">
        <TextInput
          value={local.history_file}
          onChange={(v) => setLocal({ ...local, history_file: v })}
          placeholder="quill_history.json"
        />
      </Field>

      <div className="mt-8">
        <SaveButton onSave={() => onSave(local)} saving={saving} />
      </div>
    </div>
  )
}

function AboutSection({
  version,
  onCheckUpdate,
  updateChecking,
  updateInfo,
  updateError,
  upToDate,
}: {
  version: string
  onCheckUpdate: () => void
  updateChecking: boolean
  updateInfo: UpdateInfo | null
  updateError: string
  upToDate: boolean
}) {
  return (
    <div>
      <h3 className="text-lg font-semibold text-text mb-6">关于</h3>

      <div className="bg-surface border border-border rounded-xl p-6 mb-6">
        <div className="flex items-center gap-3 mb-4">
          <div className="w-12 h-12 bg-primary-light rounded-xl flex items-center justify-center">
            <QuillIcon size={26} color="#DF6F2A" />
          </div>
          <div>
            <h4 className="text-base font-semibold text-text">Quill</h4>
            <p className="text-xs text-text-tertiary">知识摘录工具</p>
          </div>
        </div>
        <div className="flex items-center justify-between">
          <p className="text-sm text-text-secondary">
            当前版本：<span className="font-medium text-text">v{version || '0.2.0'}</span>
          </p>
          <button
            onClick={() => callVoid('open_url', 'https://github.com/Serendipity103/Quill')}
            className="inline-flex items-center gap-1.5 px-2.5 py-1 text-xs text-text-secondary hover:text-primary hover:bg-primary-light rounded-md transition-colors border border-border"
          >
            <svg className="w-3.5 h-3.5" viewBox="0 0 24 24" fill="currentColor">
              <path d="M12 0C5.37 0 0 5.37 0 12c0 5.3 3.44 9.8 8.2 11.39.6.11.82-.26.82-.58v-2.03c-3.34.73-4.04-1.61-4.04-1.61-.55-1.39-1.33-1.76-1.33-1.76-1.09-.74.08-.73.08-.73 1.21.08 1.84 1.24 1.84 1.24 1.07 1.83 2.8 1.3 3.49.99.11-.77.42-1.3.76-1.6-2.67-.3-5.47-1.33-5.47-5.93 0-1.31.47-2.38 1.23-3.22-.12-.3-.54-1.52.12-3.17 0 0 1.01-.32 3.3 1.23.96-.27 1.98-.4 3-.41 1.02.01 2.04.14 3 .41 2.29-1.55 3.3-1.23 3.3-1.23.66 1.65.24 2.87.12 3.17.77.84 1.23 1.91 1.23 3.22 0 4.61-2.81 5.62-5.49 5.92.43.37.81 1.1.81 2.22v3.29c0 .32.22.7.82.58 4.76-1.59 8.2-6.09 8.2-11.39C24 5.37 18.63 0 12 0z"/>
            </svg>
            GitHub
          </button>
        </div>
      </div>

      {/* Update check */}
      <div className="bg-surface border border-border rounded-xl p-5 mb-6">
        <h4 className="text-sm font-medium text-text mb-2">检查更新</h4>
        <p className="text-xs text-text-tertiary mb-3">
          从 GitHub Release 检查最新版本
        </p>
        <button
          onClick={onCheckUpdate}
          disabled={updateChecking}
          className="px-4 py-2 bg-primary text-white rounded-lg text-sm hover:bg-primary-hover disabled:opacity-40"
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

      <div className="bg-surface border border-border rounded-xl p-5">
        <h4 className="text-sm font-medium text-text mb-3">项目信息</h4>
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
