import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ArrowLeft, FolderOpen, MonitorPlay } from 'lucide-react'
import { api } from '../api'
import { useStore } from '../useStore'
import { bytes } from '../format'
import { Player } from '../components/Player'
import type { Video } from '../types'
import { ffmpegHint, showInLabel } from '../platform'

/** A video from the library, full size. */
export function PlayVideo() {
  const { id = '' } = useParams()
  return <VideoPage key={id} id={id} />
}

function VideoPage({ id }: { id: string }) {
  const { state, toast } = useStore()
  const [video, setVideo] = useState<Video | null | undefined>(undefined)
  const navigate = useNavigate()

  useEffect(() => {
    api.library().then((r) => setVideo(r.videos.find((v) => v.id === id) ?? null), () => setVideo(null))
  }, [id])

  const run = async (action: () => Promise<unknown>) => {
    try {
      await action()
    } catch (e) {
      toast('error', (e as Error).message)
    }
  }

  if (video === undefined) return <div className="page"><p className="muted">Loading…</p></div>
  if (video === null)
    return (
      <div className="page center-page">
        <h2>This video isn't in your library any more</h2>
        <Link to="/library" className="btn primary">Back to Library</Link>
      </div>
    )

  return (
    <div className="page watch-page">
      <div className="watch-bar">
        <Link to="/library" className="icon-btn" aria-label="Back" title="Back (Esc)"><ArrowLeft size={18} /></Link>
        <div className="watch-title">
          <div className="title" title={video.name}>{video.title}</div>
          <div className="sub">{bytes(video.size)} · {video.name.split('.').pop()?.toUpperCase()}</div>
        </div>
        <span className="spacer" />
        {state?.system.vlc && (
          <button className="btn ghost" onClick={() => run(() => api.libraryVlc(video.id))}><MonitorPlay size={16} /> Open in VLC</button>
        )}
        <button className="btn ghost" onClick={() => run(() => api.libraryReveal(video.id))}><FolderOpen size={16} /> {showInLabel(state?.system)}</button>
      </div>
      <div className="stage playing">
        <Player
          src={video.url}
          probe={() => api.probeLibrary(video.id)}
          subtitles={() => api.librarySubtitles(video.id)}
          subtitleText={(sub) => api.librarySubtitle(video.id, sub)}
          resumeKey={`library:${video.id}`}
          title={video.title}
          hotkeys
          onExit={() => navigate('/library')}
          ambient
          ffmpegHint={ffmpegHint(state?.system)}
        />
      </div>
    </div>
  )
}
