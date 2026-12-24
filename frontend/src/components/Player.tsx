import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { CSSProperties, PointerEvent as ReactPointerEvent, ReactNode } from 'react'
import { Captions, Check, ChevronDown, FileUp, Maximize, Minimize, Pause, Play, RotateCcw, RotateCw, Settings2, Volume1, Volume2, VolumeX, X } from 'lucide-react'
import { api } from '../api'
import { clock } from '../format'
import type { ProbeInfo, SoundTrack, SubtitleTrack } from '../types'
import { cueAt, parseVtt } from '../subtitles'
import { RESUME_PREFIX, markWatched, readResume } from '../resume'
import { CompatFeed, compatSupported } from '../compatFeed'
import type { Cue } from '../subtitles'

type Mode = 'direct' | 'compat'

interface Props {
  /** The video as it is on disk / in the torrent. */
  src: string
  /** Finds out what's inside the video (sound format, tracks, length). */
  probe: () => Promise<ProbeInfo>
  /** Where to start, in seconds (overrides the remembered position). */
  startAt?: number
  /** Remember the position under this key, and continue from it next time. */
  resumeKey?: string
  title?: string
  /** Subtitles found for this video, and their text (WebVTT). */
  subtitles?: () => Promise<SubtitleTrack[]>
  subtitleText?: (id: string) => Promise<string>
  /** Keyboard shortcuts for the whole page. */
  hotkeys?: boolean
  /** A soft glow around the player in the video's colours. */
  ambient?: boolean
  compact?: boolean
  ffmpegHint?: string
  onTime?: (seconds: number) => void
  /** The video can't continue: `network` tells a broken connection from an unplayable format. */
  onFatal?: (network: boolean, at: number) => void
  /** Esc (when not in full screen): leave the player. */
  onExit?: () => void
  children?: ReactNode
}

interface SubOption {
  id: string
  label: string
  language: string | null
  cues?: Cue[] // a file the user loaded: already read
}

const VOLUME_KEY = 'tc.volume'
const SPEEDS = [0.75, 1, 1.25, 1.5, 2]
const ASPECTS = [
  { id: 'fit', label: 'Fit' },
  { id: 'fill', label: 'Fill screen' },
  { id: 'stretch', label: 'Stretch' },
  { id: '16:9', label: '16:9' },
  { id: '4:3', label: '4:3' },
  { id: '21:9', label: '21:9' },
] as const
type Aspect = (typeof ASPECTS)[number]['id']
const SUB_EXTENSIONS = ['srt', 'vtt', 'ass', 'ssa']

function trackLabel(track: SoundTrack) {
  const lang = track.title || (track.language && track.language !== 'und' ? track.language.toUpperCase() : `Track ${track.index + 1}`)
  const layout = track.channels === 6 ? '5.1' : track.channels === 8 ? '7.1' : track.channels === 2 ? 'Stereo' : track.channels === 1 ? 'Mono' : ''
  return { name: lang, detail: [track.codec.toUpperCase(), layout].filter(Boolean).join(' · ') }
}

/** The languages this person reads: the browser's languages, plus English. */
function preferredLanguages(): string[] {
  const list = [...(navigator.languages ?? [navigator.language]), 'en'].map((l) => l.slice(0, 2).toLowerCase())
  return [...new Set(list)]
}

export function Player({ src, probe, startAt, resumeKey, title, subtitles, subtitleText, hotkeys = false, ambient = false, compact = false, ffmpegHint, onTime, onFatal, onExit, children }: Props) {
  const video = useRef<HTMLVideoElement>(null)
  const shell = useRef<HTMLDivElement>(null)
  const frame = useRef<HTMLDivElement>(null)
  const glow = useRef<HTMLCanvasElement>(null)
  const hideTimer = useRef<number>(0)
  const osdTimer = useRef<number>(0)
  const feed = useRef<CompatFeed | null>(null)
  const leftFullscreen = useRef(0)
  const lastSaved = useRef(0)
  const fileInput = useRef<HTMLInputElement>(null)

  const [resume] = useState(() => (startAt ? null : readResume(resumeKey)))
  const start = startAt ?? resume?.t ?? 0
  const pendingSeek = useRef(start)

  const [info, setInfo] = useState<ProbeInfo | null | undefined>(undefined)
  const [forced, setForced] = useState<Mode | null>(null)
  const [track, setTrack] = useState(0)
  const [triedCompat, setTriedCompat] = useState(false)

  const [playing, setPlaying] = useState(false)
  const [waiting, setWaiting] = useState(true)
  const [blocked, setBlocked] = useState(false)
  const [current, setCurrent] = useState(start)
  const [mediaDuration, setMediaDuration] = useState<number | null>(null)
  const [bufferedEnd, setBufferedEnd] = useState(0)
  const [volume, setVolume] = useState(() => Number(localStorage.getItem(VOLUME_KEY) ?? 1))
  const [muted, setMuted] = useState(false)
  const [speed, setSpeed] = useState(1)
  const [fullscreen, setFullscreen] = useState(false)
  const [menu, setMenu] = useState(false)
  const [moreSubs, setMoreSubs] = useState(false)
  const [chrome, setChrome] = useState(true)
  const [scrub, setScrub] = useState<number | null>(null)
  const [hover, setHover] = useState<{ x: number; t: number } | null>(null)
  const [notice, setNotice] = useState(true)
  const [osd, setOsd] = useState<string | null>(resume ? `Continuing from ${clock(resume.t)}` : null)
  const [natural, setNatural] = useState(16 / 9)
  const [aspect, setAspect] = useState<Aspect>('fit')
  const [box, setBox] = useState({ w: 0, h: 0 })
  const [serverSubs, setServerSubs] = useState<SubtitleTrack[]>([])
  const [userSubs, setUserSubs] = useState<SubOption[]>([])
  const [subChoice, setSubChoice] = useState<string | null | undefined>(undefined) // undefined: pick automatically
  const [loadedSubs, setLoadedSubs] = useState<{ id: string; cues: Cue[] } | null>(null)
  const [caption, setCaption] = useState('')

  const flash = useCallback((text: string) => {
    setOsd(text)
    window.clearTimeout(osdTimer.current)
    osdTimer.current = window.setTimeout(() => setOsd(null), 1400)
  }, [])

  useEffect(() => {
    if (!resume) return
    osdTimer.current = window.setTimeout(() => setOsd(null), 3500)
    return () => window.clearTimeout(osdTimer.current)
  }, [resume])

  // Find out what's inside before playing, so AC3/DTS sound is converted from the first second.
  useEffect(() => {
    let done = false
    const giveUp = window.setTimeout(() => !done && setInfo(null), 12000)
    probe().then(
      (result) => { done = true; setInfo(result) },
      () => { done = true; setInfo(null) },
    )
    return () => window.clearTimeout(giveUp)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [src])

  const mode: Mode | null = info === undefined ? null : forced ?? (info?.needs_compat && info.ffmpeg ? 'compat' : 'direct')
  const canConvert = !!info?.ffmpeg

  // Converted mode: the player feeds FFmpeg's stream to the browser itself (see compatFeed.ts).
  useEffect(() => {
    const v = video.current
    if (mode !== 'compat' || !info || !v) return
    if (!compatSupported(info.video)) {
      onFatal?.(false, pendingSeek.current)
      return
    }
    const url = (t: number) => `${info.compat_url}${info.compat_url.includes('?') ? '&' : '?'}start=${t.toFixed(3)}&audio=${track}`
    const f = new CompatFeed(v, url, info, (network) => onFatal?.(network, f.position()))
    feed.current = f
    void f.load(pendingSeek.current)
    return () => {
      f.destroy()
      if (feed.current === f) feed.current = null
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode, track, info])

  // ---- subtitles ---------------------------------------------------------------
  useEffect(() => {
    if (!subtitles || info === undefined) return
    let stop = false
    subtitles().then((list) => !stop && setServerSubs(list), () => {})
    return () => {
      stop = true
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [info])

  const languages = preferredLanguages()
  const options: SubOption[] = [...userSubs, ...serverSubs]
  const mine = options.filter((o) => o.cues || (o.language && languages.includes(o.language)))
  const main = mine.length ? mine : options
  const more = options.filter((o) => !main.includes(o))
  const autoSub = languages.map((l) => serverSubs.find((s) => s.language === l)).find(Boolean) ?? serverSubs[0]
  const activeSub = subChoice === undefined ? autoSub?.id ?? null : subChoice
  const activeOption = options.find((o) => o.id === activeSub)

  useEffect(() => {
    if (!activeSub || !subtitleText || activeOption?.cues) return
    let stop = false
    let timer = 0
    let tries = 0
    const load = () =>
      subtitleText(activeSub).then(
        (text) => !stop && setLoadedSubs({ id: activeSub, cues: parseVtt(text) }),
        () => {
          // A subtitle file in a torrent may still be downloading: try again shortly.
          if (!stop && ++tries < 40) timer = window.setTimeout(load, 3000)
        },
      )
    load()
    return () => {
      stop = true
      window.clearTimeout(timer)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeSub])

  const cues = activeOption?.cues ?? (loadedSubs && loadedSubs.id === activeSub ? loadedSubs.cues : null)

  function chooseSub(id: string | null) {
    setSubChoice(id)
    const label = options.find((o) => o.id === id)?.label
    flash(label ? `Subtitles: ${label}` : 'Subtitles off')
  }

  async function loadSubtitleFile(file: File | undefined) {
    if (!file) return
    const ext = file.name.split('.').pop()?.toLowerCase() ?? ''
    if (!SUB_EXTENSIONS.includes(ext)) return flash('Choose a .srt, .vtt, .ass or .ssa file')
    try {
      const cuesFromFile = parseVtt(await api.convertSubtitle(file, ext))
      if (!cuesFromFile.length) return flash('No subtitles found in that file')
      const option = { id: `user:${Date.now()}`, label: file.name.replace(/\.[^.]+$/, ''), language: null, cues: cuesFromFile }
      setUserSubs((list) => [option, ...list])
      setSubChoice(option.id)
      flash(`Subtitles: ${option.label}`)
    } catch (e) {
      flash((e as Error).message)
    }
  }

  // A subtitle file dropped anywhere on the page (App passes it on).
  useEffect(() => {
    const onFile = (e: Event) => void loadSubtitleFile((e as CustomEvent<File>).detail)
    window.addEventListener('tc-subtitle-file', onFile)
    return () => window.removeEventListener('tc-subtitle-file', onFile)
  })

  // ---- playback ----------------------------------------------------------------
  const duration = (mode === 'compat' ? info?.duration : mediaDuration ?? info?.duration) ?? null
  const shown = scrub ?? current
  const videoKey = mode === 'compat' ? `compat:${track}` : mode === 'direct' ? `direct:${src}` : null

  const now = useCallback(() => feed.current?.position() ?? video.current?.currentTime ?? 0, [])

  // The subtitle on screen, checked every frame so it appears exactly on time.
  useEffect(() => {
    if (!cues) return
    let raf = 0
    let last = ''
    const tick = () => {
      const text = cueAt(cues, video.current?.currentTime ?? 0)
      if (text !== last) {
        last = text
        setCaption(text)
      }
      raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [cues])

  // Volume and speed survive source changes (a seek in converted mode loads a new stream).
  useEffect(() => {
    const v = video.current
    if (!v) return
    v.volume = volume
    v.muted = muted
    v.playbackRate = speed
    localStorage.setItem(VOLUME_KEY, String(volume))
  }, [volume, muted, speed, videoKey])

  const seek = useCallback((target: number) => {
    const end = duration ?? Infinity
    const t = Math.max(0, Math.min(target, end - 0.5))
    const v = video.current
    setCurrent(t)
    // Converted: instant within what has arrived, otherwise a new stream from there.
    if (feed.current) feed.current.seek(t)
    else if (v) v.currentTime = t
  }, [duration])

  const switchMode = useCallback((next: Mode, nextTrack = track) => {
    const t = now()
    setMenu(false)
    setWaiting(true)
    setTrack(nextTrack)
    setForced(next)
    pendingSeek.current = t // the new stream (or the original file) continues from here
  }, [now, track])

  const cycleAudio = useCallback(() => {
    const tracks = info?.audio ?? []
    if (tracks.length < 2) return flash(tracks.length ? `Sound: ${trackLabel(tracks[0]).name}` : 'No other sound tracks')
    if (!canConvert) return flash('Install FFmpeg to switch sound tracks')
    const current = mode === 'compat' ? track : 0
    const next = tracks[(current + 1) % tracks.length]
    switchMode('compat', next.index)
    const label = trackLabel(next)
    flash(`Sound: ${label.name} · ${label.detail}`)
  }, [info, canConvert, mode, track, switchMode, flash])

  function cycleSubs() {
    const order = [null, ...main, ...more].map((o) => (o ? o.id : null))
    if (order.length < 2) return flash('No subtitles for this video')
    chooseSub(order[(order.indexOf(activeSub) + 1) % order.length])
  }

  const cycleAspect = useCallback(() => {
    const next = ASPECTS[(ASPECTS.findIndex((a) => a.id === aspect) + 1) % ASPECTS.length]
    setAspect(next.id)
    flash(`Picture: ${next.label}`)
  }, [aspect, flash])

  const toggle = useCallback(() => {
    const v = video.current
    if (!v) return
    if (v.paused) v.play().then(() => setBlocked(false), () => setBlocked(true))
    else v.pause()
  }, [])

  const toggleFullscreen = useCallback(() => {
    if (document.fullscreenElement) void document.exitFullscreen()
    else void shell.current?.requestFullscreen()
  }, [])

  useEffect(() => {
    const onChange = () => {
      const now = document.fullscreenElement === shell.current
      if (!now) leftFullscreen.current = Date.now()
      setFullscreen(now)
    }
    document.addEventListener('fullscreenchange', onChange)
    return () => document.removeEventListener('fullscreenchange', onChange)
  }, [])

  // Remember where we are, so the video continues from here next time.
  const remember = useCallback((t: number, force = false) => {
    if (!resumeKey || !duration || (!force && Math.abs(t - lastSaved.current) < 5)) return
    lastSaved.current = t
    if (t > duration - 60) markWatched(resumeKey) // finished
    else localStorage.setItem(RESUME_PREFIX + resumeKey, JSON.stringify({ t, duration, at: Date.now(), title }))
  }, [resumeKey, duration, title])

  // Keyboard: Space/K play · ←/→ 5 s · J/L 10 s · ↑/↓ volume · F full screen · M mute
  // · A picture shape · V next subtitle · C subtitles on/off · B next sound track.
  useEffect(() => {
    if (!hotkeys) return
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement
      if (e.metaKey || e.ctrlKey || e.altKey || target.closest('input, textarea, select, [contenteditable]')) return
      const key = e.key.toLowerCase()
      if (key === 'escape') {
        // One Esc leaves full screen (the browser does that itself), the next leaves the player.
        if (document.fullscreenElement || Date.now() - leftFullscreen.current < 600) return
        if (document.querySelector('.modal-backdrop')) return // a dialog takes its own Esc
        if (menu) setMenu(false)
        else onExit?.()
        e.preventDefault()
        return
      }
      if (key === ' ' || key === 'k') toggle()
      else if (key === 'arrowleft') { seek(now() - 5); flash('−5 s') }
      else if (key === 'arrowright') { seek(now() + 5); flash('+5 s') }
      else if (key === 'j') { seek(now() - 10); flash('−10 s') }
      else if (key === 'l') { seek(now() + 10); flash('+10 s') }
      else if (key === 'arrowup') setVolume((v) => { const n = Math.min(1, +(v + 0.1).toFixed(2)); flash(`Volume ${Math.round(n * 100)}%`); return n })
      else if (key === 'arrowdown') setVolume((v) => { const n = Math.max(0, +(v - 0.1).toFixed(2)); flash(`Volume ${Math.round(n * 100)}%`); return n })
      else if (key === 'f') toggleFullscreen()
      else if (key === 'm') setMuted((m) => { flash(m ? 'Sound on' : 'Muted'); return !m })
      else if (key === 'a') cycleAspect()
      else if (key === 'v') cycleSubs()
      else if (key === 'c') chooseSub(activeSub ? null : autoSub?.id ?? main[0]?.id ?? null)
      else if (key === 'b') cycleAudio()
      else return
      e.preventDefault()
      poke()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  // The ambient glow: a tiny, blurred copy of the picture, refreshed a few times a second.
  useEffect(() => {
    if (!ambient) return
    const timer = window.setInterval(() => {
      const v = video.current
      const ctx = glow.current?.getContext('2d')
      if (!v || !ctx || v.paused || v.readyState < 2) return
      try {
        ctx.drawImage(v, 0, 0, 32, 18)
      } catch {
        // Some hardware-decoded formats can't be copied; the glow just stays as it was.
      }
    }, 350)
    return () => window.clearInterval(timer)
  }, [ambient])

  useEffect(() => {
    if (!notice) return
    const timer = window.setTimeout(() => setNotice(false), 6000)
    return () => window.clearTimeout(timer)
  }, [notice, mode])

  // The frame's size, for the picture-shape modes.
  useLayoutEffect(() => {
    const el = frame.current
    if (!el) return
    const observer = new ResizeObserver(([entry]) => setBox({ w: entry.contentRect.width, h: entry.contentRect.height }))
    observer.observe(el)
    return () => observer.disconnect()
  }, [])

  function poke() {
    setChrome(true)
    window.clearTimeout(hideTimer.current)
    hideTimer.current = window.setTimeout(() => setChrome(false), 2600)
  }

  function positionFrom(e: ReactPointerEvent<HTMLDivElement>) {
    const rect = e.currentTarget.getBoundingClientRect()
    const ratio = Math.min(1, Math.max(0, (e.clientX - rect.left) / rect.width))
    return { x: e.clientX - rect.left, t: ratio * (duration ?? 0) }
  }

  function videoStyle(): CSSProperties {
    if (aspect === 'fit') return { objectFit: 'contain' }
    if (aspect === 'fill') return { objectFit: 'cover' }
    if (aspect === 'stretch') return { objectFit: 'fill' }
    const [a, b] = aspect.split(':').map(Number)
    const ratio = a / b
    const w = Math.min(box.w, box.h * ratio)
    const h = w / ratio
    return { objectFit: 'fill', position: 'absolute', width: w, height: h, left: (box.w - w) / 2, top: (box.h - h) / 2 }
  }

  const showChrome = chrome || !playing || menu || scrub !== null
  const played = duration ? Math.min(1, shown / duration) : 0
  const loaded = duration ? Math.min(1, bufferedEnd / duration) : 0
  const VolumeIcon = muted || volume === 0 ? VolumeX : volume < 0.5 ? Volume1 : Volume2
  const missingSound = info?.needs_compat && !info.ffmpeg

  const subButton = (o: SubOption) => (
    <button key={o.id} role="menuitemradio" aria-checked={activeSub === o.id} onClick={() => chooseSub(o.id)}>
      <span className="tc-check">{activeSub === o.id && <Check size={14} />}</span>
      <span>{o.label}{o.cues && <small>Your file</small>}</span>
    </button>
  )

  return (
    <div
      ref={shell}
      className={`tc-player ${compact ? 'compact' : ''} ${showChrome ? 'show' : 'idle'}`}
      onPointerMove={poke}
      onPointerLeave={() => playing && setChrome(false)}
    >
      {ambient && <canvas ref={glow} className="tc-glow" width={32} height={18} aria-hidden />}
      <div ref={frame} className="tc-frame" style={{ ['--aspect' as string]: natural, ['--frame-h' as string]: `${box.h}px` }}>
        {videoKey && (
          <video
            key={videoKey}
            ref={video}
            src={mode === 'direct' ? src : undefined}
            autoPlay
            playsInline
            style={videoStyle()}
            onClick={toggle}
            onDoubleClick={toggleFullscreen}
            onLoadedMetadata={(e) => {
              const v = e.currentTarget
              if (isFinite(v.duration)) setMediaDuration(v.duration)
              if (v.videoWidth && v.videoHeight) setNatural(v.videoWidth / v.videoHeight)
              if (mode === 'direct' && pendingSeek.current > 0) {
                v.currentTime = pendingSeek.current
                pendingSeek.current = 0
              }
            }}
            onPlay={() => { setPlaying(true); setBlocked(false); poke() }}
            onPause={() => { setPlaying(false); remember(now(), true) }}
            onEnded={() => markWatched(resumeKey)}
            onWaiting={() => setWaiting(true)}
            onPlaying={() => setWaiting(false)}
            onCanPlay={(e) => {
              setWaiting(false)
              if (e.currentTarget.paused && !blocked) e.currentTarget.play().catch(() => setBlocked(true))
            }}
            onTimeUpdate={(e) => {
              const v = e.currentTarget
              const t = v.currentTime
              setCurrent(t)
              onTime?.(t)
              remember(t)
              // Plays, but no sound comes out: the browser can't decode this sound. Convert it.
              const decoded = (v as HTMLVideoElement & { webkitAudioDecodedByteCount?: number }).webkitAudioDecodedByteCount
              const firefoxHasAudio = (v as HTMLVideoElement & { mozHasAudio?: boolean }).mozHasAudio
              const silent = decoded === 0 || firefoxHasAudio === false
              if (mode === 'direct' && canConvert && !triedCompat && v.currentTime > 3 && silent && (info?.audio.length ?? 1) > 0) {
                setTriedCompat(true)
                switchMode('compat')
                flash('Converting the sound for your browser')
              }
            }}
            onProgress={(e) => {
              const b = e.currentTarget.buffered
              if (b.length) setBufferedEnd(b.end(b.length - 1))
            }}
            onError={(e) => {
              const network = e.currentTarget.error?.code === MediaError.MEDIA_ERR_NETWORK
              if (mode === 'direct' && canConvert && !triedCompat && !network) {
                setTriedCompat(true) // the browser couldn't read it: let FFmpeg convert it
                switchMode('compat')
                return
              }
              onFatal?.(network, now())
            }}
          />
        )}

        {(!videoKey || (waiting && !blocked)) && (
          <div className="tc-center" role="status" aria-label="Loading">
            <div className="tc-spinner" />
          </div>
        )}
        {videoKey && !playing && !waiting && (
          <button className="tc-bigplay" onClick={toggle} aria-label="Play"><Play size={compact ? 26 : 38} fill="currentColor" /></button>
        )}

        {osd && (
          <div className="tc-osd" role="status">
            {osd}
            {resume && osd.startsWith('Continuing') && (
              <button onClick={() => { seek(0); setOsd(null) }}>Start over</button>
            )}
          </div>
        )}

        {missingSound && notice && (
          <div className="tc-notice warn">
            <span>{info?.reason}. To hear it here, install FFmpeg{ffmpegHint ? <>: <code>{ffmpegHint}</code></> : ''}, or play it in VLC.</span>
            <button className="tc-icon" onClick={() => setNotice(false)} aria-label="Dismiss"><X size={15} /></button>
          </div>
        )}

        {cues && caption && (
          <div className="tc-subs" aria-live="off">
            {caption.split('\n').map((line, i) => <span key={i}>{line}</span>)}
          </div>
        )}

        <input ref={fileInput} type="file" accept=".srt,.vtt,.ass,.ssa" hidden onChange={(e) => { void loadSubtitleFile(e.target.files?.[0]); e.target.value = '' }} />

        <div className="tc-controls" onPointerDown={(e) => e.stopPropagation()}>
          <div
            className="tc-seek"
            onPointerDown={(e) => {
              if (!duration) return
              e.currentTarget.setPointerCapture(e.pointerId)
              setScrub(positionFrom(e).t)
            }}
            onPointerMove={(e) => {
              if (!duration) return
              const p = positionFrom(e)
              setHover(p)
              if (scrub !== null) setScrub(p.t)
            }}
            onPointerUp={(e) => {
              if (scrub === null) return
              seek(positionFrom(e).t)
              setScrub(null)
            }}
            onPointerLeave={() => setHover(null)}
            role="slider"
            aria-label="Seek"
            aria-valuemin={0}
            aria-valuemax={duration ?? 0}
            aria-valuenow={shown}
          >
            <div className="tc-rail">
              <div className="tc-loaded" style={{ width: `${loaded * 100}%` }} />
              <div className="tc-played" style={{ width: `${played * 100}%` }} />
            </div>
            <div className="tc-thumb" style={{ left: `${played * 100}%` }} />
            {hover && <div className="tc-hovertime" style={{ left: hover.x }}>{clock(hover.t)}</div>}
          </div>

          <div className="tc-row">
            <button className="tc-icon" onClick={toggle} aria-label={playing ? 'Pause' : 'Play'} title="Play / pause (Space)">
              {playing ? <Pause size={20} fill="currentColor" /> : <Play size={20} fill="currentColor" />}
            </button>
            {!compact && (
              <>
                <button className="tc-icon" onClick={() => seek(now() - 5)} aria-label="Back 5 seconds" title="Back 5 s (←)"><RotateCcw size={18} /></button>
                <button className="tc-icon" onClick={() => seek(now() + 5)} aria-label="Forward 5 seconds" title="Forward 5 s (→)"><RotateCw size={18} /></button>
              </>
            )}
            <div className="tc-volume">
              <button className="tc-icon" onClick={() => setMuted((m) => !m)} aria-label={muted ? 'Unmute' : 'Mute'} title="Mute (M)"><VolumeIcon size={19} /></button>
              <input
                type="range" min={0} max={1} step={0.02} value={muted ? 0 : volume} aria-label="Volume"
                style={{ ['--fill' as string]: `${(muted ? 0 : volume) * 100}%` }}
                onChange={(e) => { setVolume(Number(e.target.value)); setMuted(false) }}
              />
            </div>
            <span className="tc-time">{clock(shown)} <span>/ {clock(duration)}</span></span>
            <span className="spacer" />
            {children}
            <button
              className={`tc-icon ${activeSub ? 'on' : ''}`}
              onClick={() => (options.length ? chooseSub(activeSub ? null : autoSub?.id ?? main[0]?.id ?? null) : fileInput.current?.click())}
              aria-label={activeSub ? 'Turn subtitles off' : 'Subtitles'}
              title={options.length ? 'Subtitles on/off (C) · next subtitle (V)' : 'Load a subtitle file'}
            >
              <Captions size={19} />
            </button>
            <div className="tc-menu-wrap">
              <button className={`tc-icon ${menu ? 'on' : ''}`} onClick={() => setMenu((m) => !m)} aria-label="Settings" aria-expanded={menu}>
                <Settings2 size={18} />
              </button>
              {menu && (
                <div className="tc-menu" role="menu">
                  <div className="tc-menu-title">Subtitles <span>V</span></div>
                  <button role="menuitemradio" aria-checked={!activeSub} onClick={() => chooseSub(null)}>
                    <span className="tc-check">{!activeSub && <Check size={14} />}</span>
                    <span>Off</span>
                  </button>
                  {main.map(subButton)}
                  {more.length > 0 && (
                    <>
                      <button className="tc-more" onClick={() => setMoreSubs((m) => !m)} aria-expanded={moreSubs}>
                        <span className="tc-check"><ChevronDown size={14} style={{ transform: moreSubs ? 'rotate(180deg)' : undefined }} /></span>
                        <span>More languages<small>{more.length} more</small></span>
                      </button>
                      {moreSubs && more.map(subButton)}
                    </>
                  )}
                  <button onClick={() => { setMenu(false); fileInput.current?.click() }}>
                    <span className="tc-check"><FileUp size={14} /></span>
                    <span>Load subtitle file…<small>.srt .vtt .ass, or drop one on the video</small></span>
                  </button>

                  {(info?.audio.length ?? 0) > 1 && canConvert && (
                    <>
                      <div className="tc-menu-title">Sound track <span>B</span></div>
                      {info!.audio.map((t) => {
                        const label = trackLabel(t)
                        const on = mode === 'compat' ? track === t.index : t.index === 0
                        return (
                          <button key={t.index} role="menuitemradio" aria-checked={on} onClick={() => switchMode('compat', t.index)}>
                            <span className="tc-check">{on && <Check size={14} />}</span>
                            <span>{label.name}<small>{label.detail}</small></span>
                          </button>
                        )
                      })}
                    </>
                  )}
                  {canConvert && (
                    <>
                      <div className="tc-menu-title">Sound</div>
                      <button role="menuitemradio" aria-checked={mode === 'direct'} onClick={() => mode !== 'direct' && switchMode('direct')}>
                        <span className="tc-check">{mode === 'direct' && <Check size={14} />}</span>
                        <span>Original<small>{info?.audio[0] ? info.audio[0].codec.toUpperCase() : 'As the file has it'}</small></span>
                      </button>
                      <button role="menuitemradio" aria-checked={mode === 'compat'} onClick={() => mode !== 'compat' && switchMode('compat')}>
                        <span className="tc-check">{mode === 'compat' && <Check size={14} />}</span>
                        <span>Converted for browser<small>Plays every sound format</small></span>
                      </button>
                    </>
                  )}

                  <div className="tc-menu-title">Picture <span>A</span></div>
                  <div className="tc-speeds">
                    {ASPECTS.map((a) => (
                      <button key={a.id} className={aspect === a.id ? 'on' : ''} onClick={() => setAspect(a.id)}>{a.label}</button>
                    ))}
                  </div>
                  <div className="tc-menu-title">Speed</div>
                  <div className="tc-speeds">
                    {SPEEDS.map((s) => (
                      <button key={s} className={speed === s ? 'on' : ''} onClick={() => setSpeed(s)}>{s === 1 ? 'Normal' : `${s}×`}</button>
                    ))}
                  </div>
                  {hotkeys && (
                    <p className="tc-keys">
                      <kbd>Space</kbd> play · <kbd>←</kbd><kbd>→</kbd> 5 s · <kbd>F</kbd> full screen · <kbd>A</kbd> picture · <kbd>V</kbd> subtitles · <kbd>C</kbd> subtitles on/off · <kbd>B</kbd> sound track · <kbd>M</kbd> mute · <kbd>Esc</kbd> leave full screen, then the player
                    </p>
                  )}
                </div>
              )}
            </div>
            <button className="tc-icon" onClick={toggleFullscreen} aria-label={fullscreen ? 'Exit full screen' : 'Full screen'} title="Full screen (F)">
              {fullscreen ? <Minimize size={18} /> : <Maximize size={18} />}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
