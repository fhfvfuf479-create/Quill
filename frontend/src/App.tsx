import { useState, useEffect } from 'react'
import { useBackendReady, call, callVoid, onSignal } from './hooks/useBackend'
import TitleBar from './components/TitleBar'
import Sidebar, { type PageId } from './components/Sidebar'
import HomePage from './pages/HomePage'
import ExtractPage from './pages/ExtractPage'
import NotesPage from './pages/NotesPage'
import GraphPage from './pages/GraphPage'
import HistoryPage from './pages/HistoryPage'
import SettingsPage from './pages/SettingsPage'
import AboutPage from './pages/AboutPage'

export type { PageId }

export default function App() {
  const ready = useBackendReady()
  const [page, setPage] = useState<PageId>('home')
  const [theme, setTheme] = useState<'light' | 'dark'>(() => {
    const saved = localStorage.getItem('quill-theme')
    return saved === 'dark' ? 'dark' : 'light'
  })

  // Sync theme to both frontend CSS and backend Qt
  useEffect(() => {
    document.documentElement.classList.toggle('dark', theme === 'dark')
    localStorage.setItem('quill-theme', theme)
    // Notify Qt backend so context menus use matching theme
    if (ready) {
      callVoid('set_theme', theme)
    }
  }, [theme, ready])

  useEffect(() => {
    const handleKey = (e: KeyboardEvent) => {
      if (e.ctrlKey && e.shiftKey && e.key.toLowerCase() === 'v') {
        e.preventDefault()
        setPage('extract')
      }
      if (e.ctrlKey && e.shiftKey && e.key.toLowerCase() === 'e') {
        e.preventDefault()
        setPage('extract')
      }
      if (e.ctrlKey && !e.shiftKey && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setPage('notes')
      }
    }
    window.addEventListener('keydown', handleKey)
    return () => window.removeEventListener('keydown', handleKey)
  }, [])

  if (!ready) {
    return (
      <div className="flex items-center justify-center h-screen bg-surface-secondary">
        <div className="text-center">
          <div className="w-12 h-12 mx-auto mb-4 border-3 border-primary border-t-transparent rounded-full animate-spin" />
          <p className="text-text-secondary text-sm">正在加载 Quill...</p>
        </div>
      </div>
    )
  }

  return (
    <div className="flex flex-col h-screen bg-surface">
      <TitleBar />
      <div className="flex flex-1 overflow-hidden">
        <Sidebar current={page} onChange={setPage} />
        <main className="flex-1 overflow-y-auto bg-surface-secondary">
          {page === 'home' && <HomePage onNavigate={setPage} />}
          {page === 'extract' && <ExtractPage />}
          {page === 'notes' && <NotesPage initialView="notes" />}
          {page === 'notes-list' && <NotesPage initialView="notes" />}
          {page === 'notes-trash' && <NotesPage initialView="trash" />}
          {page === 'graph' && <GraphPage />}
          {page === 'history' && <HistoryPage />}
          {page === 'settings' && <SettingsPage activeSection="general" theme={theme} onThemeChange={setTheme} />}
          {page === 'settings-general' && <SettingsPage activeSection="general" theme={theme} onThemeChange={setTheme} />}
          {page === 'settings-ai' && <SettingsPage activeSection="ai" theme={theme} onThemeChange={setTheme} />}
          {page === 'settings-speech' && <SettingsPage activeSection="speech" theme={theme} onThemeChange={setTheme} />}
          {page === 'settings-extraction' && <SettingsPage activeSection="extraction" theme={theme} onThemeChange={setTheme} />}
          {page === 'settings-display' && <SettingsPage activeSection="display" theme={theme} onThemeChange={setTheme} />}
          {page === 'about' && <AboutPage />}
        </main>
      </div>
    </div>
  )
}