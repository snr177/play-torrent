import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { ArrowLeft, ArrowRight, X } from 'lucide-react'
import { TOUR_DONE_KEY as DONE_KEY, TOUR_START_EVENT as START_EVENT } from '../tour'

/** A guided tour of the app: each step lights up one part of the page and explains it. */


interface Step {
  /** The page the step is on. */
  route: string
  /** `data-tour` name of the element to light up; none = a card in the middle. */
  target?: string
  title: string
  body: ReactNode
  color: string
}

const STEPS: Step[] = [
  {
    route: '/',
    title: 'Welcome to Play Torrent',
    body: <>Watch torrents the moment you paste them, keep a tidy library, and play everything in your browser or VLC. This short tour shows you around. It takes about a minute.</>,
    color: 'pink',
  },
  {
    route: '/',
    target: 'magnet',
    title: 'Paste a magnet link',
    body: <>Paste a <b>magnet link</b> here. You can also press <kbd>⌘V</kbd> / <kbd>Ctrl V</kbd> anywhere in the app, or drop a <b>.torrent</b> file on the window.</>,
    color: 'pink',
  },
  {
    route: '/',
    target: 'player',
    title: 'Browser or VLC',
    body: <>Choose where it plays. <b>Browser</b> plays right here, with subtitles and every sound track. <b>VLC</b> opens it in VLC, which plays every format.</>,
    color: 'violet',
  },
  {
    route: '/',
    target: 'start',
    title: 'Watch now, or download',
    body: <><b>Watch Now</b> starts playing after a few megabytes and fetches what you're watching first. <b>Download</b> saves the whole thing to your library.</>,
    color: 'peach',
  },
  {
    route: '/downloads',
    target: 'nav-downloads',
    title: 'Downloads',
    body: <>Everything you chose to download, with progress, speed and time left. <b>Pause</b>, <b>Resume</b> or <b>Stop</b> each one, play it before it finishes, and delete it with the bin.</>,
    color: 'mint',
  },
  {
    route: '/library',
    target: 'nav-library',
    title: 'Your library',
    body: <>Finished videos, sorted into <b>Movies</b> and <b>TV Shows</b> from their file and folder names. A show's page lists its seasons and remembers which episode is next.</>,
    color: 'violet',
  },
  {
    route: '/settings',
    target: 'nav-settings',
    title: 'Settings',
    body: <>Choose your library folder, whether videos you watch are kept, and whether finished downloads keep sharing. You can replay this tour here too.</>,
    color: 'peach',
  },
  {
    route: '/',
    title: 'Player shortcuts',
    body: (
      <ul className="tour-keys">
        <li><kbd>Space</kbd> play / pause</li>
        <li><kbd>←</kbd> <kbd>→</kbd> 5 seconds back / forward</li>
        <li><kbd>F</kbd> full screen</li>
        <li><kbd>V</kbd> subtitles · <kbd>A</kbd> picture size</li>
        <li><kbd>M</kbd> mute · <kbd>↑</kbd> <kbd>↓</kbd> volume</li>
        <li><kbd>Esc</kbd> leave full screen, then the player</li>
      </ul>
    ),
    color: 'yellow',
  },
  {
    route: '/',
    title: "You're all set",
    body: <>Paste a magnet link to start. You can take this tour again any time from <b>Settings</b>.</>,
    color: 'mint',
  },
]

interface Box {
  top: number
  left: number
  width: number
  height: number
}

const PAD = 10
const CARD_W = 360
const GAP = 18

export function Tour() {
  const [index, setIndex] = useState<number | null>(null)
  const [box, setBox] = useState<Box | null>(null)
  const [card, setCard] = useState<{ top: number; left: number } | null>(null)
  const cardRef = useRef<HTMLDivElement>(null)
  const nextRef = useRef<HTMLButtonElement>(null)
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const step = index === null ? null : STEPS[index]

  const close = useCallback(() => {
    localStorage.setItem(DONE_KEY, '1')
    setIndex(null)
    navigate('/')
  }, [navigate])

  const go = useCallback((i: number) => {
    if (i < 0) return
    if (i >= STEPS.length) return close()
    setBox(null)
    setIndex(i)
  }, [close])

  // First visit: start on its own. Afterwards only from Settings.
  useEffect(() => {
    const begin = () => go(0)
    window.addEventListener(START_EVENT, begin)
    if (!localStorage.getItem(DONE_KEY) && pathname === '/') {
      const t = window.setTimeout(begin, 900)
      return () => {
        window.clearTimeout(t)
        window.removeEventListener(START_EVENT, begin)
      }
    }
    return () => window.removeEventListener(START_EVENT, begin)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Go to the step's page.
  useEffect(() => {
    if (step && pathname !== step.route) navigate(step.route)
  }, [step, pathname, navigate])

  // Find the element to light up (it may appear a moment after the page changes) and follow it.
  useEffect(() => {
    if (!step) return
    let frame = 0
    let tries = 0
    const measure = () => {
      const el = step.target ? document.querySelector<HTMLElement>(`[data-tour="${step.target}"]`) : null
      if (step.target && !el && tries++ < 60) {
        frame = requestAnimationFrame(measure)
        return
      }
      if (!el) return setBox(null)
      if (tries === 0 || !box) el.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
      const r = el.getBoundingClientRect()
      setBox({ top: r.top - PAD, left: r.left - PAD, width: r.width + PAD * 2, height: r.height + PAD * 2 })
    }
    measure()
    const update = () => {
      tries = 0
      cancelAnimationFrame(frame)
      frame = requestAnimationFrame(measure)
    }
    window.addEventListener('resize', update)
    window.addEventListener('scroll', update, true)
    return () => {
      cancelAnimationFrame(frame)
      window.removeEventListener('resize', update)
      window.removeEventListener('scroll', update, true)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [step, pathname])

  // Place the card next to the lit-up part: right, below, above or left, whichever fits.
  useLayoutEffect(() => {
    if (!step) return
    const h = cardRef.current?.offsetHeight ?? 220
    const vw = window.innerWidth
    const vh = window.innerHeight
    if (!box) {
      setCard({ top: Math.max(16, (vh - h) / 2), left: Math.max(16, (vw - CARD_W) / 2) })
      return
    }
    const clampTop = (t: number) => Math.min(Math.max(16, t), vh - h - 16)
    const clampLeft = (l: number) => Math.min(Math.max(16, l), vw - CARD_W - 16)
    if (box.left + box.width + GAP + CARD_W < vw - 16) setCard({ top: clampTop(box.top), left: box.left + box.width + GAP })
    else if (box.top + box.height + GAP + h < vh - 16) setCard({ top: box.top + box.height + GAP, left: clampLeft(box.left) })
    else if (box.top - GAP - h > 16) setCard({ top: box.top - GAP - h, left: clampLeft(box.left) })
    else setCard({ top: clampTop(box.top), left: clampLeft(box.left - GAP - CARD_W) })
  }, [box, step])

  // Keys: → / Enter next, ← back, Esc close. Focus stays on the card.
  useEffect(() => {
    if (index === null) return
    nextRef.current?.focus({ preventScroll: true })
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') close()
      else if (e.key === 'ArrowRight') go(index + 1)
      else if (e.key === 'ArrowLeft') go(index - 1)
      else return
      e.preventDefault()
      e.stopPropagation()
    }
    window.addEventListener('keydown', onKey, true)
    return () => window.removeEventListener('keydown', onKey, true)
  }, [index, go, close])

  if (index === null || !step) return null
  const last = index === STEPS.length - 1
  return (
    <div className="tour" role="dialog" aria-modal="true" aria-labelledby="tour-title" aria-describedby="tour-body">
      {/* Clicks outside the card do nothing (so the tour isn't lost by accident). */}
      <div className="tour-catch" />
      <div
        className={`tour-spot ${box ? '' : 'none'}`}
        style={box ? { top: box.top, left: box.left, width: box.width, height: box.height } : undefined}
        aria-hidden
      />
      <div ref={cardRef} className={`tour-card c-${step.color}`} style={card ?? { visibility: 'hidden' }} key={index}>
        <div className="tour-top">
          <span className="tour-count">{index + 1} / {STEPS.length}</span>
          <button className="tour-x" onClick={close} aria-label="Close the tour"><X size={16} /></button>
        </div>
        <h2 id="tour-title">{step.title}</h2>
        <div id="tour-body" className="tour-body" aria-live="polite">{step.body}</div>
        <div className="tour-dots" aria-hidden>
          {STEPS.map((_, i) => <span key={i} className={i === index ? 'on' : i < index ? 'seen' : ''} />)}
        </div>
        <div className="tour-actions">
          {index === 0 ? (
            <button className="btn ghost small" onClick={close}>Skip</button>
          ) : (
            <button className="btn ghost small" onClick={() => go(index - 1)}><ArrowLeft size={14} /> Back</button>
          )}
          <span className="spacer" />
          <button ref={nextRef} className="btn small tour-next" onClick={() => go(index + 1)}>
            {index === 0 ? 'Show me around' : last ? 'Start watching' : 'Next'} {!last && <ArrowRight size={14} />}
          </button>
        </div>
      </div>
    </div>
  )
}
