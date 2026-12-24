import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ClipboardPaste, Download, FileUp, Gauge, Link2, Loader2, Play, Radio, Sparkles } from 'lucide-react'
import { api } from '../api'
import { confetti } from '../fx'
import { Headline, Shapes } from '../components/Hero'
import { FinishedDownloads } from '../components/FinishedDownloads'
import { useStore } from '../useStore'
import { clock, isMagnet } from '../format'
import { allResumePoints } from '../resume'
import type { ResumePoint } from '../resume'
import { PlayerToggle } from '../components/PlayerToggle'
import { PosterArt } from '../components/PosterArt'
import { DeleteVideos, PosterDeleteButton } from '../components/DeleteVideos'
import { shelves } from '../shelves'
import type { Player, Video } from '../types'
import { pasteKey, vlcHint } from '../platform'

const PLAYER_KEY = 'mtl.player'

export function WatchHome() {
  const { state, toast, magnetDraft, setMagnetDraft } = useStore()
  const navigate = useNavigate()
  const [player, setPlayer] = useState<Player>(() => (localStorage.getItem(PLAYER_KEY) as Player) || 'browser')
  const [busy, setBusy] = useState<'watch' | 'download' | null>(null)
  const [library, setLibrary] = useState<Video[]>([])
  const [deleting, setDeleting] = useState<{ videos: Video[]; label: string } | null>(null)
  const fileInput = useRef<HTMLInputElement>(null)
  const magnetInput = useRef<HTMLInputElement>(null)
  const vlc = !!state?.system.vlc
  const effectivePlayer: Player = player === 'vlc' && !vlc ? 'browser' : player

  useEffect(() => localStorage.setItem(PLAYER_KEY, player), [player])
  useEffect(() => {
    api.library().then((r) => {
      setLibrary(r.videos)
    }, () => {})
  }, [state?.library_version])

  const valid = isMagnet(magnetDraft)

  async function watch() {
    if (!valid) return toast('error', 'Paste a magnet link that starts with magnet:?')
    setBusy('watch')
    try {
      const session = await api.watch({ magnet: magnetDraft.trim(), player: effectivePlayer })
      setMagnetDraft('')
      navigate(`/watch/${session.id}`)
    } catch (e) {
      toast('error', (e as Error).message)
    } finally {
      setBusy(null)
    }
  }

  async function download() {
    if (!valid) return toast('error', 'Paste a magnet link that starts with magnet:?')
    setBusy('download')
    try {
      await api.addMagnet(magnetDraft.trim())
      setMagnetDraft('')
      toast('success', 'Added to Downloads')
      navigate('/downloads')
    } catch (e) {
      toast('error', (e as Error).message)
    } finally {
      setBusy(null)
    }
  }

  async function pasteFromClipboard() {
    try {
      const text = await navigator.clipboard.readText()
      if (isMagnet(text)) setMagnetDraft(text.trim())
      else toast('info', 'The clipboard has no magnet link.')
    } catch {
      toast('info', `Press ${pasteKey(state?.system)} in the box to paste.`)
    }
  }

  async function uploadTorrent(file: File | undefined) {
    if (!file) return
    try {
      const result = await api.addTorrentFile(file)
      toast('success', `Added ${result.name}`)
      navigate('/downloads')
    } catch (e) {
      toast('error', (e as Error).message)
    }
  }

  const sessions = state?.sessions.filter((s) => s.phase !== 'failed') ?? []
  // Library videos left part-way through, most recent first.
  const continuing = allResumePoints()
    .filter((p) => p.key.startsWith('library:'))
    .map((p) => ({ point: p, video: library.find((v) => `library:${v.id}` === p.key) }))
    .filter((c): c is { point: ResumePoint & { key: string }; video: Video } => !!c.video)
    .slice(0, 6)
  // Newest first, with episodes gathered into their show (as in the Library).
  const { shows, movies } = shelves(library)
  const recent = [
    ...shows.map((show) => ({ at: show.newest, show, movie: null })),
    ...movies.map((movie) => ({ at: movie.modified, show: null, movie })),
  ].sort((a, b) => b.at - a.at).slice(0, 6)

  return (
    <div className="page watch-home">
      <section className="hero">
        <div className="hero-top">
          <div className="hero-copy">
            <div className="eyebrow"><Sparkles size={14} /> Stream any torrent in seconds</div>
            <Headline />
            <p className="hero-sub">
              Paste a magnet link. It starts playing as soon as a few megabytes arrive.{' '}
              {state?.system.keep_watched
                ? 'It is also saved to your library.'
                : 'Nothing stays on your computer unless you keep it.'}{' '}
              <Link to="/settings" className="link">Change</Link>
            </p>
          </div>
          <Shapes />
        </div>
        <div className={`magnet-box ${valid ? 'valid' : ''}`} data-tour="magnet">
          <Link2 size={20} className="magnet-icon" />
          <input
            ref={magnetInput}
            autoFocus
            value={magnetDraft}
            onChange={(e) => setMagnetDraft(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && watch()}
            placeholder="magnet:?xt=urn:btih:…"
            spellCheck={false}
            aria-label="Magnet link"
          />
          <button className="icon-btn" onClick={pasteFromClipboard} title="Paste from clipboard" aria-label="Paste">
            <ClipboardPaste size={18} />
          </button>
        </div>
        <div className="hero-actions">
          <span data-tour="player" className="tour-wrap"><PlayerToggle value={effectivePlayer} onChange={setPlayer} vlcAvailable={vlc} vlcHint={state?.system.install.vlc} /></span>
          <span className="spacer" />
          <span data-tour="start" className="tour-wrap">
          <button className="btn ghost" onClick={() => fileInput.current?.click()}>
            <FileUp size={16} /> .torrent file
          </button>
          <input ref={fileInput} type="file" accept=".torrent" hidden onChange={(e) => uploadTorrent(e.target.files?.[0])} />
          <button className="btn secondary" onClick={download} disabled={!!busy}>
            {busy === 'download' ? <Loader2 className="spin" size={16} /> : <Download size={16} />} Download
          </button>
          <button className="btn primary big" onClick={(e) => { if (valid) confetti(e.currentTarget); void watch() }} disabled={!!busy}>
            {busy === 'watch' ? <Loader2 className="spin" size={18} /> : <Play size={18} fill="currentColor" />} Watch Now
          </button>
          </span>
        </div>
        {!vlc && !state?.system.ffmpeg && (
          <p className="hint hero-hint">
            Browsers play MP4 and WebM. For MKV files or AC3 sound, install FFmpeg (<code>{state?.system.install.ffmpeg}</code>) or VLC (<code>{vlcHint(state?.system)}</code>).
          </p>
        )}
      </section>

      <FinishedDownloads />

      {sessions.length === 0 && recent.length === 0 && continuing.length === 0 && (
        <section className="steps">
          <div className="step"><span className="step-icon"><Link2 size={18} /></span><div><b>Paste a magnet link</b><p>From any site, or drop a .torrent file anywhere in this window.</p></div></div>
          <div className="step"><span className="step-icon"><Gauge size={18} /></span><div><b>A few seconds of buffering</b><p>The start of the video downloads first, then whatever you skip to.</p></div></div>
          <div className="step"><span className="step-icon"><Play size={18} fill="currentColor" /></span><div><b>Press play</b><p>In your browser or VLC. Sound is converted automatically when browsers can't play it.</p></div></div>
        </section>
      )}

      {sessions.length > 0 && (
        <section>
          <h2 className="section-title"><Radio size={16} /> Now watching</h2>
          <div className="session-list">
            {sessions.map((s) => (
              <Link key={s.id} to={`/watch/${s.id}`} className="session-card">
                <div className={`session-icon ${s.phase === 'ready' ? 'live' : ''}`}><Play size={18} fill="currentColor" /></div>
                <div className="session-info">
                  <div className="session-name">{s.file_name || 'Fetching info…'}</div>
                  <div className="session-meta">
                    {(s.phase === 'metadata' || s.phase === 'buffering') && 'Loading…'}
                    {s.phase === 'ready' && (s.player === 'vlc' ? 'Playing in VLC' : 'Ready in browser')}
                    {s.phase === 'ended' && 'VLC closed: keep or delete?'}
                  </div>
                </div>
              </Link>
            ))}
          </div>
        </section>
      )}

      {continuing.length > 0 && (
        <section>
          <h2 className="section-title">Continue watching</h2>
          <div className="poster-grid home-row">
            {continuing.map(({ point, video: v }) => (
              <div key={v.id} className="poster-wrap">
                <Link to={`/play/${v.id}`} className="poster-card">
                  <PosterArt title={v.media.title} seed={v.media.group} kind={v.media.kind === 'episode' ? 'show' : 'movie'} still={v.thumbnail} badges={v.media.quality} progress={point.t / point.duration} />
                  <span className="poster-name" title={v.name}>{v.media.title}</span>
                  <span className="poster-sub">
                    {v.media.kind === 'episode' ? `S${v.media.season} E${v.media.episode} · ` : ''}{clock(point.duration - point.t)} left
                  </span>
                </Link>
                <PosterDeleteButton label={v.title} onClick={() => setDeleting({ videos: [v], label: v.title })} />
              </div>
            ))}
          </div>
        </section>
      )}

      {recent.length > 0 && (
        <section>
          <div className="section-head">
            <h2 className="section-title">Recently added</h2>
            <Link to="/library" className="link">Open library →</Link>
          </div>
          <div className="poster-grid home-row">
            {recent.map(({ show, movie }) =>
              show ? (
                <div key={show.group} className="poster-wrap">
                  <Link to={`/library/show/${encodeURIComponent(show.group)}`} className="poster-card">
                    <PosterArt title={show.title} seed={show.group} kind="show" still={show.thumbnail} badges={show.quality} />
                    <span className="poster-name">{show.title}</span>
                    <span className="poster-sub">
                      {show.episodes.length === 1
                        ? `S${show.episodes[0].media.season} E${show.episodes[0].media.episode}`
                        : `${show.episodes.length} episodes`}
                    </span>
                  </Link>
                  <PosterDeleteButton label={show.title} onClick={() => setDeleting({ videos: show.episodes, label: show.title })} />
                </div>
              ) : movie ? (
                <div key={movie.id} className="poster-wrap">
                  <Link to={`/play/${movie.id}`} className="poster-card">
                    <PosterArt title={movie.media.title} seed={movie.media.group} kind="movie" still={movie.thumbnail} badges={movie.media.quality} />
                    <span className="poster-name" title={movie.name}>{movie.media.title}</span>
                    <span className="poster-sub">{movie.media.year ?? 'Movie'}</span>
                  </Link>
                  <PosterDeleteButton label={movie.media.title} onClick={() => setDeleting({ videos: [movie], label: movie.media.title })} />
                </div>
              ) : null,
            )}
          </div>
        </section>
      )}
      {deleting && (
        <DeleteVideos
          videos={deleting.videos}
          label={deleting.label}
          onClose={() => setDeleting(null)}
          onDeleted={() => setLibrary((list) => list.filter((v) => !deleting.videos.some((d) => d.id === v.id)))}
        />
      )}
    </div>
  )
}
