import { useEffect, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, Check, FolderOpen, Info, MonitorPlay, Play, Trash2 } from 'lucide-react'
import { api } from '../api'
import { useStore } from '../useStore'
import { bytes, clock } from '../format'
import { PosterArt } from '../components/PosterArt'
import { DeleteVideos } from '../components/DeleteVideos'
import { libraryKey, nextEpisode, shelves, swatch } from '../shelves'
import { isWatched, readResume } from '../resume'
import type { Video } from '../types'
import { showInLabel } from '../platform'

/** One TV show: its seasons and episodes, and what to play next. */
export function ShowPage() {
  const { group = '' } = useParams()
  const { state, toast } = useStore()
  const [videos, setVideos] = useState<Video[] | null>(null)
  const [season, setSeason] = useState<number | null>(null)
  const [deleting, setDeleting] = useState<{ videos: Video[]; label: string } | null>(null)

  useEffect(() => {
    api.library().then((r) => setVideos(r.videos), (e) => toast('error', e.message))
  }, [group, state?.library_version, toast])

  const show = useMemo(() => (videos ? shelves(videos).shows.find((s) => s.group === group) ?? null : undefined), [videos, group])
  if (show === undefined) return <div className="page"><p className="muted">Loading…</p></div>
  if (show === null)
    return (
      <div className="page center-page">
        <h2>This show isn't in your library any more</h2>
        <Link to="/library?shelf=shows" className="btn primary">Back to Library</Link>
      </div>
    )

  const next = nextEpisode(show)
  const nextResume = readResume(libraryKey(next))
  const current = season ?? next.media.season ?? show.seasons[0]
  const episodes = show.episodes.filter((e) => (e.media.season ?? 1) === current)
  const { color, accent } = swatch(show.group)
  const run = async (action: () => Promise<unknown>) => {
    try {
      await action()
    } catch (e) {
      toast('error', (e as Error).message)
    }
  }

  return (
    <div className="page show-page">
      <Link to="/library?shelf=shows" className="back-link"><ArrowLeft size={16} /> Library</Link>
      <header className={`show-hero c-${color}`} style={{ ['--accent-c' as string]: `var(--${accent})` }}>
        <div className="show-poster">
          <PosterArt title={show.title} seed={show.group} kind="show" still={show.thumbnail} badges={show.quality} />
        </div>
        <div className="show-info">
          <span className="show-kind">TV show{show.year ? ` · ${show.year}` : ''}</span>
          <h1>{show.title}</h1>
          <p>
            {show.seasons.length === 1 ? `Season ${show.seasons[0]}` : `${show.seasons.length} seasons`} · {show.episodes.length}{' '}
            {show.episodes.length === 1 ? 'episode' : 'episodes'} · {bytes(show.size)}
            {show.quality.length > 0 && <> · {show.quality.join(' · ')}</>}
          </p>
          <div className="show-actions">
            <Link className="btn primary big" to={`/play/${next.id}`}>
              <Play size={18} fill="currentColor" />
              {nextResume ? `Continue S${next.media.season} E${next.media.episode} · ${clock(nextResume.t)}` : `Play S${next.media.season} E${next.media.episode}`}
            </Link>
            <button className="btn danger-ghost" onClick={() => setDeleting({ videos: show.episodes, label: show.title })}>
              <Trash2 size={16} /> Delete show…
            </button>
            {show.seasons.length > 1 && (
              <button className="btn danger-ghost" onClick={() => setDeleting({ videos: episodes, label: `${show.title} · Season ${current}` })}>
                <Trash2 size={16} /> Delete season {current}…
              </button>
            )}
          </div>
        </div>
      </header>

      {show.seasons.length > 1 && (
        <div className="season-tabs" role="tablist" aria-label="Season">
          {show.seasons.map((s) => (
            <button key={s} role="tab" aria-selected={s === current} className={s === current ? 'on' : ''} onClick={() => setSeason(s)}>
              Season {s}
            </button>
          ))}
        </div>
      )}

      <ol className="episodes">
        {episodes.map((e, i) => {
          const resume = readResume(libraryKey(e))
          const watched = isWatched(libraryKey(e))
          const up = e.id === next.id
          return (
            <li key={e.id} className={`episode ${up ? 'up-next' : ''} ${watched ? 'watched' : ''}`} style={{ ['--i' as string]: i }}>
              <Link to={`/play/${e.id}`} className="ep-still" aria-label={`Play ${e.title}`}>
                {e.thumbnail ? <img src={e.thumbnail} alt="" loading="lazy" /> : <span className="ep-blank" />}
                <span className="ep-play"><Play size={20} fill="currentColor" /></span>
                {resume && <span className="resume-bar"><span style={{ width: `${(resume.t / resume.duration) * 100}%` }} /></span>}
              </Link>
              <span className="ep-number">{e.media.episode}{e.media.episode_end ? `–${e.media.episode_end}` : ''}</span>
              <div className="ep-body">
                <div className="ep-title">
                  {e.media.name || `Episode ${e.media.episode}`}
                  {up && <span className="ep-tag">{resume ? 'Continue' : 'Up next'}</span>}
                  {watched && <span className="ep-done" title="Watched"><Check size={13} strokeWidth={3} /></span>}
                </div>
                <div className="ep-meta" title={e.name}>
                  {resume ? `${clock(resume.duration - resume.t)} left · ` : ''}{bytes(e.size)}{e.media.quality.length ? ` · ${e.media.quality.join(' · ')}` : ''}
                </div>
              </div>
              <div className="ep-actions">
                <button className="icon-btn" title="Play in VLC" aria-label="Play in VLC" disabled={!state?.system.vlc} onClick={() => run(() => api.libraryVlc(e.id))}><MonitorPlay size={17} /></button>
                <button className="icon-btn" title={showInLabel(state?.system)} aria-label={showInLabel(state?.system)} onClick={() => run(() => api.libraryReveal(e.id))}><FolderOpen size={17} /></button>
                <Link className="icon-btn" title="Details and convert" aria-label="Details" to={`/library?video=${e.id}`}><Info size={17} /></Link>
                <button className="icon-btn danger" title="Delete this episode" aria-label="Delete this episode" onClick={() => setDeleting({ videos: [e], label: e.title })}><Trash2 size={17} /></button>
              </div>
            </li>
          )
        })}
      </ol>
      {deleting && (
        <DeleteVideos
          videos={deleting.videos}
          label={deleting.label}
          onClose={() => setDeleting(null)}
          onDeleted={() => setVideos((list) => list?.filter((v) => !deleting.videos.some((d) => d.id === v.id)) ?? null)}
        />
      )}
    </div>
  )
}
