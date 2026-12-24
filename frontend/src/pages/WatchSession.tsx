import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { AlertTriangle, ArrowLeft, Library, MonitorPlay, Square, Trash2 } from 'lucide-react'
import { api } from '../api'
import { useStore } from '../useStore'
import { Modal } from '../components/Modal'
import type { WatchSession as Session } from '../types'
import { ffmpegHint, vlcHint } from '../platform'
import { Player } from '../components/Player'

export function WatchSession() {
  const { id = '' } = useParams()
  return <SessionPage key={id} id={id} />
}

function SessionPage({ id }: { id: string }) {
  const { state, toast } = useStore()
  const navigate = useNavigate()
  const [initial, setInitial] = useState<Session | null | undefined>(undefined)
  const [seenLive, setSeenLive] = useState(false)
  const [videoError, setVideoError] = useState<'format' | 'interrupted' | null>(null)
  const [resumeAt, setResumeAt] = useState(0) // where to continue after "Try again"
  const [askStop, setAskStop] = useState(false)

  useEffect(() => {
    api.session(id).then(setInitial, () => setInitial(null))
  }, [id])

  // An open watch page counts as watching, even while the video is paused.
  useEffect(() => {
    const beat = () => void api.watchAlive(id).catch(() => {})
    beat()
    const timer = window.setInterval(beat, 30000)
    return () => window.clearInterval(timer)
  }, [id])

  // A new session reaches the live state up to a second late; until then use the fetched one.
  const live = state?.sessions.find((s) => s.id === id)
  if (live && !seenLive) setSeenLive(true)
  const session = live ?? (seenLive && state ? null : initial)
  const torrent = state?.torrents.find((t) => t.key === (session?.key ?? initial?.key))

  async function stop(keep: boolean) {
    try {
      await api.stopWatching(id, keep)
      toast('success', keep ? 'Downloading to your library' : session?.temporary ? 'Stopped. Temporary data deleted.' : 'Stopped')
      navigate(keep ? '/downloads' : '/')
    } catch (e) {
      toast('error', (e as Error).message)
    }
  }

  async function openVlc() {
    try {
      await api.openInVlc(id)
    } catch (e) {
      toast('error', (e as Error).message)
    }
  }

  if (session === undefined) return <div className="page"><p className="muted">Loading…</p></div>
  if (session === null)
    return (
      <div className="page center-page">
        <h2>This video is no longer playing</h2>
        <p className="muted">It was stopped, or it was cleaned up after 15 minutes without anyone watching.</p>
        <Link to="/" className="btn primary">Back to Watch</Link>
      </div>
    )

  const loading = session.phase === 'metadata' || session.phase === 'buffering'

  return (
    <div className="page watch-page">
      <div className="watch-bar">
        <Link to="/" className="icon-btn" aria-label="Back" title="Back (Esc)"><ArrowLeft size={18} /></Link>
        <div className="watch-title">
          <div className="title" title={session.file_name}>{session.title || torrent?.name || 'Loading…'}</div>
          <div className="sub">{session.temporary ? 'Watch Now · temporary' : 'From your downloads'}</div>
        </div>
        <span className="spacer" />
        {state?.system.vlc && (session.phase === 'ready' || session.phase === 'ended') && !session.vlc_running && (
          <button className="btn ghost" onClick={openVlc}><MonitorPlay size={16} /> Open in VLC</button>
        )}
        <button className="btn danger-ghost" onClick={() => (session.temporary ? setAskStop(true) : stop(false))}>
          <Square size={14} fill="currentColor" /> Stop watching
        </button>
      </div>

      <div className={`stage ${session.player === 'browser' && (loading || (session.phase === 'ready' && !videoError)) ? 'playing' : ''}`}>
        {loading && session.player === 'browser' && (
          <div className="tc-player">
            <div className="tc-frame tc-loading" role="status" aria-label="Loading">
              <div className="tc-spinner" />
            </div>
          </div>
        )}

        {loading && session.player === 'vlc' && (
          <div className="stage-center">
            <div className="tc-spinner" role="status" aria-label="Loading" />
            <p className="muted">VLC opens in a moment.</p>
          </div>
        )}

        {session.phase === 'ready' && session.player === 'browser' && session.stream_url && !videoError && (
          <>
            <Player
              src={session.stream_url}
              probe={() => api.probeSession(id)}
              resumeKey={`torrent:${session.key}:${session.file_index ?? 0}`}
              title={session.title}
              subtitles={() => api.sessionSubtitles(id)}
              subtitleText={(sub) => api.sessionSubtitle(id, sub)}
              startAt={resumeAt}
              hotkeys
              onExit={() => navigate('/')}
              ambient
              ffmpegHint={ffmpegHint(state?.system)}
              onFatal={(network, at) => {
                setResumeAt(at)
                setVideoError(network || at > 0 || torrent?.paused || torrent?.error ? 'interrupted' : 'format')
              }}
            />
          </>
        )}

        {session.phase === 'ready' && session.player === 'browser' && videoError === 'interrupted' && (
          <div className="stage-center">
            <AlertTriangle size={42} className="warn" />
            <h2>The video was interrupted</h2>
            <p className="muted">
              {torrent?.error || (torrent?.paused
                ? 'The download is paused. Resume it on the Downloads page, then try again.'
                : 'The next part did not arrive in time.')}
            </p>
            <button className="btn primary" onClick={() => setVideoError(null)}>Try again</button>
          </div>
        )}

        {session.phase === 'ready' && session.player === 'browser' && videoError === 'format' && (
          <div className="stage-center">
            <AlertTriangle size={42} className="warn" />
            <h2>Your browser can't play this format</h2>
            <p className="muted">
              {state?.system.ffmpeg
                ? 'Even converted, this video doesn\'t play here (often HEVC video). VLC plays everything.'
                : <>Install FFmpeg so the app can convert it for your browser (<code>{ffmpegHint(state?.system)}</code>), or use VLC.</>}
            </p>
            {state?.system.vlc ? (
              <button className="btn primary" onClick={openVlc}><MonitorPlay size={16} /> Open in VLC</button>
            ) : (
              <p className="hint">Install VLC with <code>{vlcHint(state?.system)}</code>, then try again.</p>
            )}
          </div>
        )}

        {session.phase === 'ready' && session.player === 'vlc' && (
          <div className="stage-center">
            <div className="vlc-badge"><MonitorPlay size={40} /></div>
            <h2>Playing in VLC</h2>
            <p className="muted">Skip around freely: the part you jump to downloads first. Close VLC when you're done.</p>
          </div>
        )}

        {session.phase === 'ended' && (
          <div className="stage-center">
            <h2>Finished watching?</h2>
            <p className="muted">VLC was closed. Delete the temporary data, or keep downloading it into your library.</p>
            <div className="row-gap">
              <button className="btn secondary" onClick={() => stop(true)}><Library size={16} /> Keep in Library</button>
              <button className="btn primary" onClick={() => stop(false)}><Trash2 size={16} /> Delete</button>
            </div>
          </div>
        )}

        {session.phase === 'failed' && (
          <div className="stage-center">
            <AlertTriangle size={42} className="warn" />
            <h2>Couldn't play this torrent</h2>
            <p className="muted">{session.error}</p>
            <Link to="/" className="btn primary">Back</Link>
          </div>
        )}
      </div>

      {askStop && (
        <Modal
          title="Stop watching?"
          onClose={() => setAskStop(false)}
          actions={
            <>
              <button className="btn ghost" onClick={() => setAskStop(false)}>Cancel</button>
              <span className="spacer" />
              <button className="btn secondary" onClick={() => stop(true)}><Library size={16} /> Keep in Library</button>
              <button className="btn primary" onClick={() => stop(false)}><Trash2 size={16} /> Delete</button>
            </>
          }
        >
          <p>This video was streamed into a temporary cache. Delete it, or keep downloading it into your library?</p>
        </Modal>
      )}
    </div>
  )
}
