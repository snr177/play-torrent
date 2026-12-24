import { useLayoutEffect, useRef, useState } from 'react'
import { NavLink, useLocation } from 'react-router-dom'
import { ArrowDown, ArrowUp, Coffee, Download, Film, PlayCircle, Settings, WifiOff } from 'lucide-react'
import { SUPPORT_URL, isConfigured } from '../config'
import { useStore } from '../useStore'
import { speed } from '../format'

export function Sidebar() {
  const { state, connected } = useStore()
  const downloads = state?.torrents.filter((t) => !t.from_watch) ?? []
  const active = downloads.filter((t) => t.progress < 1).length
  // Speeds of downloads only: Watch Now shows no download numbers.
  const down = downloads.reduce((sum, t) => sum + t.down, 0)
  const up = downloads.reduce((sum, t) => sum + t.up, 0)
  const watching = state?.sessions.filter((s) => s.phase !== 'failed').length ?? 0
  const nav = useRef<HTMLElement>(null)
  const { pathname } = useLocation()
  const [pill, setPill] = useState<{ top: number; height: number; color: string } | null>(null)

  useLayoutEffect(() => {
    const measure = () => {
      const current = nav.current?.querySelector<HTMLElement>('.nav-item.active')
      setPill(current ? { top: current.offsetTop, height: current.offsetHeight, color: current.style.getPropertyValue('--c') } : null)
    }
    measure()
    // Fonts arriving (or the window changing size) can move the items.
    void document.fonts.ready.then(measure)
    const observer = new ResizeObserver(measure)
    if (nav.current) observer.observe(nav.current)
    return () => observer.disconnect()
  }, [pathname])
  return (
    <aside className="sidebar">
      <div className="brand">
        <div className="brand-mark">
          <PlayCircle size={22} />
        </div>
        <div>
          <div className="brand-name">Play Torrent</div>
          <div className="brand-sub">Watch torrents instantly</div>
        </div>
      </div>
      <nav ref={nav} className="nav">
        {pill && <span className="nav-pill" style={{ top: pill.top, height: pill.height, background: pill.color }} aria-hidden />}
        <NavLink to="/" end className="nav-item" style={{ ['--c' as string]: 'var(--pink)' }}>
          <PlayCircle size={18} /> Watch
          {watching > 0 && <span className="badge live">{watching}</span>}
        </NavLink>
        <NavLink to="/downloads" data-tour="nav-downloads" className="nav-item" style={{ ['--c' as string]: 'var(--mint)' }}>
          <Download size={18} /> Downloads
          {active > 0 && <span className="badge">{active}</span>}
        </NavLink>
        <NavLink to="/library" data-tour="nav-library" className="nav-item" style={{ ['--c' as string]: 'var(--violet)' }}>
          <Film size={18} /> Library
        </NavLink>
        <NavLink to="/settings" data-tour="nav-settings" className="nav-item" style={{ ['--c' as string]: 'var(--peach)' }}>
          <Settings size={18} /> Settings
        </NavLink>
      </nav>
      {isConfigured(SUPPORT_URL) && (
        <a className="coffee" href={SUPPORT_URL} target="_blank" rel="noreferrer">
          <Coffee size={16} /> Buy me a coffee
        </a>
      )}
      <div className="sidebar-foot">
        {connected ? (
          <div className="rates">
            <span><ArrowDown size={14} /> {speed(down)}</span>
            <span><ArrowUp size={14} /> {speed(up)}</span>
          </div>
        ) : (
          <div className="offline"><WifiOff size={14} /> Reconnecting…</div>
        )}
      </div>
    </aside>
  )
}
