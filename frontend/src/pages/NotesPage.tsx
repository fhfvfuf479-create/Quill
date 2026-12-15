import { useState, useEffect, useCallback, useRef } from 'react'
import { call, callVoid } from '../hooks/useBackend'
import ContextMenu, { type ContextMenuItem } from '../components/ContextMenu'
import ConfirmDialog from '../components/ConfirmDialog'
import type { NoteMeta, TagInfo, Backlink, NoteGroup, TrashItem } from '../types'

type GroupBy = 'none' | 'platform' | 'tag' | 'month'
type ViewMode = 'notes' | 'trash'

interface Props {
  initialView?: ViewMode
}

export default function NotesPage({ initialView = 'notes' }: Props) {
  const [viewMode, setViewMode] = useState<ViewMode>(initialView)
  const [notes, setNotes] = useState<NoteMeta[]>([])
  const [trashItems, setTrashItems] = useState<TrashItem[]>([])
  const [allTags, setAllTags] = useState<TagInfo[]>([])
  const [searchQuery, setSearchQuery] = useState('')
  const [selectedTags, setSelectedTags] = useState<string[]>([])
  const [loading, setLoading] = useState(true)
  const [selectedNote, setSelectedNote] = useState<NoteMeta | null>(null)
  const [noteContent, setNoteContent] = useState('')
  const [backlinks, setBacklinks] = useState<Backlink[]>([])
  const [groupBy, setGroupBy] = useState<GroupBy>('none')
  const [groups, setGroups] = useState<NoteGroup[]>([])
  const [exportMsg, setExportMsg] = useState<string | null>(null)
  const [tagInput, setTagInput] = useState('')
  const [tagSuggestions, setTagSuggestions] = useState<string[]>([])
  const [actionMsg, setActionMsg] = useState<string | null>(null)
  const [ctxMenu, setCtxMenu] = useState<{ x: number; y: number; note: NoteMeta } | null>(null)
  const [propsDialog, setPropsDialog] = useState<{ note: NoteMeta; props: any } | null>(null)
  const [renameDialog, setRenameDialog] = useState<{ note: NoteMeta; value: string } | null>(null)
  const [convertDialog, setConvertDialog] = useState<{ note: NoteMeta } | null>(null)
  const [saveAsDialog, setSaveAsDialog] = useState<{ note: NoteMeta } | null>(null)
  const [confirmDialog, setConfirmDialog] = useState<{
    title: string
    message: string
    confirmText?: string
    badge?: string
    action: () => Promise<void>
  } | null>(null)

  const loadTrash = useCallback(async () => {
    setLoading(true)
    try {
      const items = await call<TrashItem[]>('list_trash')
      setTrashItems(Array.isArray(items) ? items : [])
      setNotes([])
      setGroups([])
    } catch {
      setTrashItems([])
    } finally {
      setLoading(false)
    }
  }, [])

  const loadNotes = useCallback(async () => {
    if (viewMode === 'trash') {
      await loadTrash()
      return
    }
    setLoading(true)
    try {
      if (groupBy !== 'none' && !searchQuery.trim() && selectedTags.length === 0) {
        const result = await call<{ groups: NoteGroup[] }>('list_notes_grouped', groupBy)
        setGroups(Array.isArray(result?.groups) ? result.groups : [])
        setNotes([])
      } else {
        let result: NoteMeta[]
        if (searchQuery.trim()) {
          result = await call<NoteMeta[]>('search_notes', searchQuery)
        } else if (selectedTags.length > 0) {
          result = await call<NoteMeta[]>('search_by_tag', JSON.stringify(selectedTags))
        } else {
          result = await call<NoteMeta[]>('list_notes')
        }
        setNotes(Array.isArray(result) ? result : [])
        setGroups([])
      }
    } catch {
      setNotes([])
      setGroups([])
    } finally {
      setLoading(false)
    }
  }, [searchQuery, selectedTags, groupBy, viewMode, loadTrash])

  const loadTags = useCallback(async () => {
    try {
      const tags = await call<TagInfo[]>('get_all_tags')
      setAllTags(Array.isArray(tags) ? tags : [])
    } catch {
      setAllTags([])
    }
  }, [])

  useEffect(() => {
    loadNotes()
  }, [loadNotes])

  useEffect(() => {
    loadTags()
  }, [loadTags])

  const handleNoteClick = async (note: NoteMeta) => {
    if (selectedNote?.file_path === note.file_path) {
      setSelectedNote(null)
      return
    }
    setSelectedNote(note)
    setBacklinks([])
    try {
      const [contentResult, backlinkResult] = await Promise.all([
        call<{ content: string }>('get_note_content', note.file_path),
        call<Backlink[]>('get_backlinks', note.file_path),
      ])
      setNoteContent(contentResult.content)
      setBacklinks(Array.isArray(backlinkResult) ? backlinkResult : [])
    } catch {
      setNoteContent('无法加载内容')
      setBacklinks([])
    }
  }

  const handleDelete = (filePath: string) => {
    setConfirmDialog({
      title: '确认删除',
      message: '确定删除这篇笔记？将移入回收站。',
      confirmText: '删除',
      action: async () => {
        const r = await call<{ success: boolean; error?: string }>('delete_note', filePath)
        if (r.success) {
          setActionMsg('已移入回收站')
          setTimeout(() => setActionMsg(null), 2000)
        } else if (r.error) {
          setActionMsg('删除失败：' + r.error)
          setTimeout(() => setActionMsg(null), 2500)
        }
        loadNotes()
        loadTags()
        if (selectedNote?.file_path === filePath) {
          setSelectedNote(null)
        }
      },
    })
  }

  const handleRestore = async (trashPath: string) => {
    const r = await call<{ success: boolean; error?: string }>('restore_note', trashPath)
    if (r.success) {
      setActionMsg('已恢复')
    } else if (r.error) {
      setActionMsg('恢复失败：' + r.error)
    }
    setTimeout(() => setActionMsg(null), 2000)
    loadTrash()
    loadTags()
  }

  const handlePermanentDelete = (trashPath: string) => {
    setConfirmDialog({
      title: '永久删除',
      message: '此操作无法撤销。确定要永久删除这篇笔记吗？',
      confirmText: '永久删除',
      action: async () => {
        const r = await call<{ success: boolean; error?: string }>('permanent_delete', trashPath)
        if (r.success) setActionMsg('已永久删除')
        else if (r.error) setActionMsg('删除失败：' + r.error)
        setTimeout(() => setActionMsg(null), 2000)
        loadTrash()
      },
    })
  }

  const handleEmptyTrash = () => {
    if (trashItems.length === 0) return
    setConfirmDialog({
      title: '清空回收站',
      message: '确定要永久清空回收站吗？此操作无法撤销。',
      confirmText: '清空',
      badge: `${trashItems.length} 篇`,
      action: async () => {
        const r = await call<{ success: boolean; error?: string }>('empty_trash')
        if (r.success) setActionMsg('回收站已清空')
        else if (r.error) setActionMsg('清空失败：' + r.error)
        setTimeout(() => setActionMsg(null), 2000)
        loadTrash()
      },
    })
  }

  const handleOpen = (filePath: string) => {
    callVoid('open_note', filePath)
  }

  const handleExport = async (format: 'pdf' | 'word') => {
    if (!selectedNote) return
    setExportMsg('正在导出...')
    const result = await call<{ success: boolean; output_path?: string; error?: string }>(
      'export_note', selectedNote.file_path, format
    )
    if (result.success) {
      setExportMsg(`已导出到：${result.output_path}`)
    } else {
      setExportMsg(`导出失败：${result.error}`)
    }
    setTimeout(() => setExportMsg(null), 4000)
  }

  const showMsg = (msg: string, isError = false) => {
    setActionMsg(msg)
    setTimeout(() => setActionMsg(null), 3000)
    if (isError) console.error(msg)
  }

  const handleSaveAs = async (filePath: string, format: string) => {
    setSaveAsDialog(null)
    showMsg('正在打开保存对话框...')
    try {
      const r = await call<{ success: boolean; output_path?: string; error?: string }>(
        'save_as_file', filePath, format
      )
      if (r.success) {
        showMsg(`✅ 已保存到：${r.output_path}`)
      } else {
        if (r.error !== '用户取消') showMsg(`❌ ${r.error}`, true)
      }
    } catch (e: any) {
      showMsg(`❌ ${e.message}`, true)
    }
  }

  const handleRename = async (filePath: string, newName: string) => {
    setRenameDialog(null)
    try {
      const r = await call<{ success: boolean; file_path?: string; error?: string }>(
        'rename_note', filePath, newName
      )
      if (r.success) {
        showMsg('✅ 重命名成功')
        await loadNotes()
      } else {
        showMsg(`❌ ${r.error}`, true)
      }
    } catch (e: any) {
      showMsg(`❌ ${e.message}`, true)
    }
  }

  const handleCopy = async (filePath: string) => {
    try {
      const r = await call<{ success: boolean; char_count?: number; error?: string }>(
        'copy_to_clipboard', filePath
      )
      if (r.success) showMsg(`✅ 已复制 ${r.char_count} 字符到剪贴板`)
      else showMsg(`❌ ${r.error}`, true)
    } catch (e: any) {
      showMsg(`❌ ${e.message}`, true)
    }
  }

  const handleShowProps = async (note: NoteMeta) => {
    try {
      const r = await call<{ success: boolean; properties?: any; error?: string }>(
        'get_file_properties', note.file_path
      )
      if (r.success) setPropsDialog({ note, props: r.properties })
      else showMsg(`❌ ${r.error}`, true)
    } catch (e: any) {
      showMsg(`❌ ${e.message}`, true)
    }
  }

  const handleShowInFolder = async (filePath: string) => {
    try {
      const r = await call<{ success: boolean; error?: string }>('show_in_folder', filePath)
      if (!r.success) showMsg(`❌ ${r.error}`, true)
    } catch (e: any) {
      showMsg(`❌ ${e.message}`, true)
    }
  }

  const handleConvert = async (filePath: string, format: string) => {
    setConvertDialog(null)
    showMsg(`正在转换为 ${format.toUpperCase()}...`)
    try {
      const r = await call<{ success: boolean; output_path?: string; error?: string }>(
        'convert_format', filePath, format
      )
      if (r.success) showMsg(`✅ 已转换为：${r.output_path}`)
      else showMsg(`❌ ${r.error}`, true)
    } catch (e: any) {
      showMsg(`❌ ${e.message}`, true)
    }
  }

  const handleCompress = async (filePath: string) => {
    showMsg('正在压缩 PDF...')
    try {
      const r = await call<{ success: boolean; output_path?: string; compressed_size?: number; original_size?: number; error?: string }>(
        'compress_pdf', filePath
      )
      if (r.success) showMsg(`✅ 压缩完成：${r.output_path}`)
      else showMsg(`❌ ${r.error}`, true)
    } catch (e: any) {
      showMsg(`❌ ${e.message}`, true)
    }
  }

  const buildContextMenu = (note: NoteMeta, x: number, y: number): ContextMenuItem[] => [
    { id: 'open', label: '打开笔记', icon: 'folder', onClick: () => handleOpen(note.file_path) },
    { id: 'open_folder', label: '打开所在文件夹', icon: 'folder', onClick: () => handleShowInFolder(note.file_path) },
    { id: 'sep1', separator: true, label: '', onClick: () => {} },
    { id: 'save_as', label: '另存为...', icon: 'download', onClick: () => setSaveAsDialog({ note }) },
    { id: 'sep2', separator: true, label: '', onClick: () => {} },
    { id: 'convert', label: '转换格式', icon: 'convert', onClick: () => setConvertDialog({ note }) },
    { id: 'compress', label: '压缩 PDF', icon: 'compress', onClick: () => handleCompress(note.file_path), disabled: !note.file_path.endsWith('.pdf') },
    { id: 'sep3', separator: true, label: '', onClick: () => {} },
    { id: 'rename', label: '重命名', icon: 'edit', onClick: () => setRenameDialog({ note, value: note.title || '' }) },
    { id: 'copy', label: '复制内容', icon: 'copy', onClick: () => handleCopy(note.file_path) },
    { id: 'props', label: '属性', icon: 'info', onClick: () => handleShowProps(note) },
    { id: 'sep4', separator: true, label: '', onClick: () => {} },
    { id: 'delete', label: '删除', icon: 'trash', danger: true, onClick: () => handleDelete(note.file_path) },
  ]

  const toggleTag = (tag: string) => {
    setSelectedTags((prev) =>
      prev.includes(tag) ? prev.filter((t) => t !== tag) : [...prev, tag]
    )
  }

  // Tag input suggestions
  const handleTagInputChange = (value: string) => {
    setTagInput(value)
    if (!value.trim()) {
      setTagSuggestions([])
      return
    }
    const lower = value.toLowerCase()
    const matches = allTags
      .filter(t => t.tag.toLowerCase().includes(lower) && !selectedTags.includes(t.tag))
      .slice(0, 5)
      .map(t => t.tag)
    setTagSuggestions(matches)
  }

  const addTagFilter = (tag: string) => {
    if (!selectedTags.includes(tag)) {
      setSelectedTags([...selectedTags, tag])
    }
    setTagInput('')
    setTagSuggestions([])
  }

  const renderNoteCard = (note: NoteMeta) => (
    <div
      key={note.file_path}
      className={`bg-surface border rounded-xl p-4 transition-all cursor-pointer ${
        selectedNote?.file_path === note.file_path
          ? 'border-primary shadow-sm'
          : 'border-border hover:border-primary'
      }`}
      onClick={() => handleNoteClick(note)}
      onContextMenu={(e) => {
        e.preventDefault()
        setCtxMenu({ x: e.clientX, y: e.clientY, note })
      }}
    >
      <div className="flex items-center justify-between mb-1">
        <span className="text-sm font-medium text-text truncate flex-1">
          {note.title || '未命名'}
        </span>
        {note.platform && (
          <span className="text-xs text-text-tertiary bg-surface-tertiary px-2 py-0.5 rounded ml-2">
            {note.platform}
          </span>
        )}
      </div>
      {note.snippet ? (
        <p className="text-xs text-text-secondary line-clamp-2">{note.snippet}</p>
      ) : note.summary ? (
        <p className="text-xs text-text-secondary line-clamp-2">{note.summary}</p>
      ) : null}
      {Array.isArray(note.tags) && note.tags.length > 0 && (
        <div className="flex gap-1 mt-2 flex-wrap">
          {note.tags.slice(0, 5).map((tag) => (
            <span key={tag} className="text-xs text-primary bg-primary-light px-1.5 py-0.5 rounded">
              #{tag}
            </span>
          ))}
        </div>
      )}
    </div>
  )

  return (
    <div className="contents">
    <div className="flex h-full">
      {/* Note list */}
      <div className="flex-1 overflow-y-auto p-6">
        <div className="max-w-3xl mx-auto">
          <div className="flex items-center justify-between mb-4">
            <h1 className="text-2xl font-bold text-text">
              {viewMode === 'trash' ? '回收站' : '笔记库'}
            </h1>
            <div className="flex items-center gap-2">
              {viewMode === 'notes' && (
                <>
                  <span className="text-xs text-text-tertiary">分组</span>
                  <select
                    value={groupBy}
                    onChange={(e) => setGroupBy(e.target.value as GroupBy)}
                    className="text-xs bg-surface border border-border rounded-lg px-2 py-1 outline-none focus:border-primary"
                  >
                    <option value="none">不分组</option>
                    <option value="platform">按平台</option>
                    <option value="tag">按标签</option>
                    <option value="month">按月份</option>
                  </select>
                </>
              )}
              {viewMode === 'trash' && trashItems.length > 0 && (
                <button
                  onClick={handleEmptyTrash}
                  className="text-xs px-3 py-1 bg-red-50 text-red-600 border border-red-200 rounded-lg hover:bg-red-100"
                >
                  清空回收站
                </button>
              )}
            </div>
          </div>

          {actionMsg && (
            <div className="mb-3 px-3 py-1.5 bg-primary-light text-primary-hover rounded-lg text-xs inline-block">
              {actionMsg}
            </div>
          )}

          {/* Search / tag filters (only in notes mode) */}
          {viewMode === 'notes' && (
            <>
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="搜索笔记内容..."
                className="w-full mb-4 px-4 py-2.5 bg-surface border border-border rounded-xl text-sm outline-none focus:border-primary"
              />

              {allTags.length > 0 && (
            <div className="mb-4">
              <div className="flex flex-wrap gap-2 mb-2">
                {allTags.slice(0, 15).map((tag) => (
                  <button
                    key={tag.tag}
                    onClick={() => toggleTag(tag.tag)}
                    className={`text-xs px-2.5 py-1 rounded-lg transition-colors ${
                      selectedTags.includes(tag.tag)
                        ? 'bg-primary text-white'
                        : 'bg-surface-tertiary text-text-secondary hover:bg-primary-light'
                    }`}
                  >
                    #{tag.tag} ({tag.count})
                  </button>
                ))}
              </div>
              {/* Tag autocomplete input */}
              <div className="relative">
                <input
                  type="text"
                  value={tagInput}
                  onChange={(e) => handleTagInputChange(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' && tagInput.trim()) {
                      addTagFilter(tagInput.trim())
                    }
                  }}
                  placeholder="输入标签名筛选... (回车添加)"
                  className="w-full px-3 py-1.5 bg-surface border border-border rounded-lg text-xs outline-none focus:border-primary"
                />
                {tagSuggestions.length > 0 && (
                  <div className="absolute z-10 mt-1 w-full bg-surface border border-border rounded-lg shadow-lg max-h-40 overflow-y-auto">
                    {tagSuggestions.map((tag) => (
                      <button
                        key={tag}
                        onClick={() => addTagFilter(tag)}
                        className="w-full text-left px-3 py-1.5 text-xs text-text hover:bg-primary-light"
                      >
                        #{tag}
                      </button>
                    ))}
                  </div>
                 )}
               </div>
             </div>
           )}
           </>
          )}

          {/* Notes or trash list */}
          {loading ? (
            <div className="flex justify-center py-12">
              <div className="w-8 h-8 border-2 border-primary border-t-transparent rounded-full animate-spin" />
            </div>
          ) : viewMode === 'trash' ? (
            trashItems.length === 0 ? (
              <div className="text-center py-12 text-text-tertiary">
                <p>回收站为空</p>
              </div>
            ) : (
              <div className="space-y-2">
                {trashItems.map((item) => (
                  <div
                    key={item.trash_path}
                    className="bg-surface border border-border rounded-xl p-4 flex items-center justify-between gap-3"
                  >
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2 mb-1">
                        <span className="text-sm font-medium text-text truncate">
                          {item.title || '未命名'}
                        </span>
                        {item.platform && (
                          <span className="text-xs text-text-tertiary bg-surface-tertiary px-2 py-0.5 rounded flex-shrink-0">
                            {item.platform}
                          </span>
                        )}
                      </div>
                      <p className="text-xs text-text-tertiary">
                        删除于 {new Date(item.deleted_at * 1000).toLocaleString()}
                      </p>
                    </div>
                    <div className="flex items-center gap-2 flex-shrink-0">
                      <button
                        onClick={() => handleRestore(item.trash_path)}
                        className="px-3 py-1.5 bg-primary-light text-primary-hover rounded-lg text-xs hover:bg-primary hover:text-white transition-colors"
                      >
                        恢复
                      </button>
                      <button
                        onClick={() => handlePermanentDelete(item.trash_path)}
                        className="px-3 py-1.5 bg-red-50 text-red-600 border border-red-200 rounded-lg text-xs hover:bg-red-100 transition-colors"
                      >
                        永久删除
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )
          ) : groups.length > 0 ? (
            <div className="space-y-6">
              {groups.map((group) => (
                <div key={group.key}>
                  <h2 className="text-sm font-semibold text-text-secondary mb-2">
                    {group.key} ({Array.isArray(group.notes) ? group.notes.length : 0})
                  </h2>
                  <div className="space-y-2">
                    {(Array.isArray(group.notes) ? group.notes : []).map(renderNoteCard)}
                  </div>
                </div>
              ))}
            </div>
          ) : notes.length === 0 ? (
            <div className="text-center py-12 text-text-tertiary">
              <p>暂无笔记</p>
            </div>
          ) : (
            <div className="space-y-2">
              {notes.map(renderNoteCard)}
            </div>
          )}
        </div>
      </div>

      {/* Detail panel */}
      {selectedNote && (
        <div className="w-96 border-l border-border bg-surface overflow-y-auto flex-shrink-0">
          <div className="p-4 border-b border-border flex items-center justify-between">
            <h3 className="text-sm font-medium text-text truncate">{selectedNote.title}</h3>
            <button
              onClick={() => setSelectedNote(null)}
              className="text-text-tertiary hover:text-text"
            >
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none">
                <path d="M6 6l12 12M18 6L6 18" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
              </svg>
            </button>
          </div>
          <div className="p-4 flex gap-2 border-b border-border flex-wrap">
            <button
              onClick={() => handleOpen(selectedNote.file_path)}
              className="flex-1 px-3 py-1.5 bg-primary text-white rounded-lg text-xs hover:bg-primary-hover"
            >
              打开
            </button>
            <button
              onClick={() => setSaveAsDialog({ note: selectedNote })}
              className="px-3 py-1.5 bg-primary-light text-primary rounded-lg text-xs hover:bg-primary hover:text-white transition-colors"
              title="另存为..."
            >
              另存为
            </button>
            <button
              onClick={() => handleDelete(selectedNote.file_path)}
              className="px-3 py-1.5 bg-red-50 text-red-600 border border-red-200 rounded-lg text-xs hover:bg-red-100"
            >
              删除
            </button>
          </div>
          {exportMsg && (
            <div className="px-4 py-2 text-xs text-primary bg-primary-light border-b border-border">
              {exportMsg}
            </div>
          )}
          <pre className="p-4 text-xs text-text whitespace-pre-wrap break-words font-mono">
            {noteContent}
          </pre>
          {/* Backlinks */}
          {backlinks.length > 0 && (
            <div className="p-4 border-t border-border">
              <h4 className="text-xs font-medium text-text-secondary mb-2">
                反向链接 ({backlinks.length})
              </h4>
              <div className="space-y-2">
                {backlinks.map((bl) => (
                  <button
                    key={bl.file_path}
                    onClick={() => {
                      const note: NoteMeta = {
                        file_path: bl.file_path,
                        title: bl.title,
                        platform: '', tags: [], summary: '',
                        source_url: '', author: '', captured_at: '',
                        modified_time: 0,
                      }
                      handleNoteClick(note)
                    }}
                    className="w-full text-left p-2 rounded-lg hover:bg-surface-tertiary transition-colors"
                  >
                    <p className="text-xs font-medium text-text truncate">{bl.title}</p>
                    <p className="text-xs text-text-tertiary mt-0.5 line-clamp-2">{bl.snippet}</p>
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>

    {/* Context Menu */}
    {ctxMenu && (
      <ContextMenu
        x={ctxMenu.x}
        y={ctxMenu.y}
        items={buildContextMenu(ctxMenu.note, ctxMenu.x, ctxMenu.y)}
        onClose={() => setCtxMenu(null)}
      />
    )}

    {/* Action Toast */}
    {actionMsg && (
      <div className="fixed bottom-6 left-1/2 -translate-x-1/2 z-50 bg-surface border border-border shadow-lg px-4 py-2 rounded-lg text-sm text-text animate-fade-in">
        {actionMsg}
      </div>
    )}

    {/* Save As Dialog */}
    {saveAsDialog && (
      <div className="fixed inset-0 bg-black/40 z-50 flex items-center justify-center" onClick={() => setSaveAsDialog(null)}>
        <div className="bg-white rounded-xl shadow-2xl p-6 w-80" onClick={(e) => e.stopPropagation()}>
          <h3 className="text-base font-semibold mb-4">另存为</h3>
          <div className="space-y-2">
            <button
              onClick={() => handleSaveAs(saveAsDialog.note.file_path, 'pdf')}
              className="w-full p-3 border border-border rounded-lg hover:border-primary hover:bg-primary-light text-left flex items-center gap-3 transition-colors"
            >
              <span className="w-8 h-8 bg-red-100 text-red-600 rounded-lg flex items-center justify-center text-xs font-bold">PDF</span>
              <div>
                <p className="text-sm font-medium">保存为 PDF</p>
                <p className="text-xs text-text-tertiary">便携式文档格式，适合打印和分享</p>
              </div>
            </button>
            <button
              onClick={() => handleSaveAs(saveAsDialog.note.file_path, 'word')}
              className="w-full p-3 border border-border rounded-lg hover:border-primary hover:bg-primary-light text-left flex items-center gap-3 transition-colors"
            >
              <span className="w-8 h-8 bg-blue-100 text-blue-600 rounded-lg flex items-center justify-center text-xs font-bold">DOC</span>
              <div>
                <p className="text-sm font-medium">保存为 Word</p>
                <p className="text-xs text-text-tertiary">可编辑文档格式</p>
              </div>
            </button>
            <button
              onClick={() => handleSaveAs(saveAsDialog.note.file_path, 'html')}
              className="w-full p-3 border border-border rounded-lg hover:border-primary hover:bg-primary-light text-left flex items-center gap-3 transition-colors"
            >
              <span className="w-8 h-8 bg-orange-100 text-orange-600 rounded-lg flex items-center justify-center text-xs font-bold">HTML</span>
              <div>
                <p className="text-sm font-medium">保存为 HTML</p>
                <p className="text-xs text-text-tertiary">网页格式，可在浏览器中查看</p>
              </div>
            </button>
          </div>
          <button onClick={() => setSaveAsDialog(null)} className="mt-4 w-full px-4 py-2 text-sm text-text-tertiary hover:text-text">取消</button>
        </div>
      </div>
    )}

    {/* Rename Dialog */}
    {renameDialog && (
      <div className="fixed inset-0 bg-black/40 z-50 flex items-center justify-center" onClick={() => setRenameDialog(null)}>
        <div className="bg-white rounded-xl shadow-2xl p-6 w-96" onClick={(e) => e.stopPropagation()}>
          <h3 className="text-base font-semibold mb-4">重命名笔记</h3>
          <input
            type="text"
            value={renameDialog.value}
            onChange={(e) => setRenameDialog({ ...renameDialog, value: e.target.value })}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && renameDialog.value.trim()) {
                handleRename(renameDialog.note.file_path, renameDialog.value.trim())
              }
            }}
            autoFocus
            className="w-full px-3 py-2 border border-border rounded-lg text-sm focus:outline-none focus:border-primary"
            placeholder="输入新名称"
          />
          <div className="mt-4 flex gap-2 justify-end">
            <button onClick={() => setRenameDialog(null)} className="px-4 py-2 text-sm text-text-secondary hover:text-text">取消</button>
            <button
              onClick={() => renameDialog.value.trim() && handleRename(renameDialog.note.file_path, renameDialog.value.trim())}
              disabled={!renameDialog.value.trim()}
              className="px-4 py-2 bg-primary text-white rounded-lg text-sm hover:bg-primary-hover disabled:opacity-50"
            >
              确定
            </button>
          </div>
        </div>
      </div>
    )}

    {/* Convert Dialog */}
    {convertDialog && (
      <div className="fixed inset-0 bg-black/40 z-50 flex items-center justify-center" onClick={() => setConvertDialog(null)}>
        <div className="bg-white rounded-xl shadow-2xl p-6 w-80" onClick={(e) => e.stopPropagation()}>
          <h3 className="text-base font-semibold mb-4">转换格式</h3>
          <div className="grid grid-cols-2 gap-2">
            {['pdf', 'word', 'html', 'txt', 'md'].map((fmt) => (
              <button
                key={fmt}
                onClick={() => handleConvert(convertDialog.note.file_path, fmt)}
                className="p-3 border border-border rounded-lg hover:border-primary hover:bg-primary-light text-sm font-medium uppercase transition-colors"
              >
                {fmt}
              </button>
            ))}
          </div>
          <button onClick={() => setConvertDialog(null)} className="mt-4 w-full px-4 py-2 text-sm text-text-tertiary hover:text-text">取消</button>
        </div>
      </div>
    )}

    {/* Properties Dialog */}
    {propsDialog && (
      <div className="fixed inset-0 bg-black/40 z-50 flex items-center justify-center" onClick={() => setPropsDialog(null)}>
        <div className="bg-white rounded-xl shadow-2xl p-6 w-96" onClick={(e) => e.stopPropagation()}>
          <h3 className="text-base font-semibold mb-4">文件属性</h3>
          <div className="space-y-2 text-sm">
            {Object.entries(propsDialog.props).map(([key, value]) => (
              <div key={key} className="flex justify-between border-b border-border pb-1.5">
                <span className="text-text-secondary">{key}</span>
                <span className="text-text font-medium break-all text-right">{String(value)}</span>
              </div>
            ))}
          </div>
          <button onClick={() => setPropsDialog(null)} className="mt-4 w-full px-4 py-2 bg-primary text-white rounded-lg text-sm hover:bg-primary-hover">关闭</button>
        </div>
      </div>
    )}

    {/* Confirm Dialog */}
    <ConfirmDialog
      open={confirmDialog !== null}
      title={confirmDialog?.title ?? ''}
      message={confirmDialog?.message ?? ''}
      confirmText={confirmDialog?.confirmText ?? '确定'}
      badge={confirmDialog?.badge}
      danger
      onConfirm={async () => {
        if (confirmDialog) {
          await confirmDialog.action()
          setConfirmDialog(null)
        }
      }}
      onCancel={() => setConfirmDialog(null)}
    />
  </div>
  )
}
