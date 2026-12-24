import { useEffect, useState } from 'react'
import { BrowserRouter, Link, Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import { AlertTriangle, FileUp } from 'lucide-react'
import { api } from './api'
import { StoreProvider } from './store'
import { useStore } from './useStore'
import { isMagnet } from './format'
import { Sidebar } from './components/Sidebar'
import { Toasts } from './components/Toasts'
import { WatchHome } from './pages/WatchHome'
import { WatchSession } from './pages/WatchSession'
import { PlayVideo } from './pages/PlayVideo'
import { ShowPage } from './pages/ShowPage'
import { Tour } from './components/Tour'
import { Downloads } from './pages/Downloads'
import { Library } from './pages/Library'
import { Settings } from './pages/Settings'

function Shell() {
  const { state, toast, setMagnetDraft } = useStore()
  const navigate = useNavigate()
  const location = useLocation()
  const [dragging, setDragging] = useState(false)

  // ⌘V / Ctrl+V anywhere (outside a text field) with a magnet link: fill the Watch box.
  useEffect(() => {
    const onPaste = (e: ClipboardEvent) => {
      const target = e.target as HTMLElement
      if (target.closest('input, textarea')) return
      const text = e.clipboardData?.getData('text') ?? ''
      if (isMagnet(text)) {
        setMagnetDraft(text.trim())
        if (location.pathname !== '/') navigate('/')
      }
    }
    window.addEventListener('paste', onPaste)
    return () => window.removeEventListener('paste', onPaste)
  }, [location.pathname, navigate, setMagnetDraft])

  async function onDrop(e: React.DragEvent) {
    e.preventDefault()
    setDragging(false)
    // A subtitle file goes to the video that's playing.
    const subtitle = [...e.dataTransfer.files].find((f) => /\.(srt|vtt|ass|ssa)$/i.test(f.name))
    if (subtitle) {
      if (/^\/(watch|play)\//.test(location.pathname)) window.dispatchEvent(new CustomEvent('tc-subtitle-file', { detail: subtitle }))
      else toast('info', 'Open a video first, then drop the subtitle file on it.')
      return
    }
    const files = [...e.dataTransfer.files].filter((f) => f.name.endsWith('.torrent'))
    const text = e.dataTransfer.getData('text')
    if (!files.length && isMagnet(text)) {
      setMagnetDraft(text.trim())
      navigate('/')
      return
    }
    for (const file of files) {
      try {
        const result = await api.addTorrentFile(file)
        toast('success', `Added ${result.name}`)
      } catch (err) {
        toast('error', (err as Error).message)
      }
    }
    if (files.length) navigate('/downloads')
  }

  return (
    <div
      className="app"
      onDragOver={(e) => {
        e.preventDefault()
        setDragging(true)
      }}
      onDragLeave={(e) => e.currentTarget === e.target && setDragging(false)}
      onDrop={onDrop}
    >
      <Sidebar />
      <main className="main">
        {state?.system.library_missing && (
          <div className="banner" role="alert">
            <AlertTriangle size={16} />
            <span>
              Your library folder <code>{state.system.library_dir}</code> can't be reached. Reconnect the drive, or{' '}
              <Link to="/settings" className="link">choose another folder</Link>.
            </span>
          </div>
        )}
        <Routes>
          <Route path="/" element={<WatchHome />} />
          <Route path="/watch/:id" element={<WatchSession />} />
          <Route path="/play/:id" element={<PlayVideo />} />
          <Route path="/library/show/:group" element={<ShowPage />} />
          <Route path="/downloads" element={<Downloads />} />
          <Route path="/library" element={<Library />} />
          <Route path="/settings" element={<Settings />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
      {dragging && (
        <div className="drop-overlay" onDragLeave={() => setDragging(false)}>
          <FileUp size={44} />
          <div>Drop a .torrent file, magnet link or subtitle file</div>
        </div>
      )}
      <Toasts />
      <Tour />
    </div>
  )
}

export default function App() {
  return (
    <StoreProvider>
      <BrowserRouter>
        <Shell />
      </BrowserRouter>
    </StoreProvider>
  )
}
