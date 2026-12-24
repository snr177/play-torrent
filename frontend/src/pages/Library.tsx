import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { Clapperboard, Film, FolderOpen, MonitorPlay, Play, RefreshCw, Search, Trash2, Tv, Wand2, X } from 'lucide-react'
import { api } from '../api'
import { useStore } from '../useStore'
import { bytes, clock, date, percent } from '../format'
import { ProgressBar } from '../components/Progress'
import type { Video } from '../types'
import { ffmpegHint, showInLabel } from '../platform'
import { readResume } from '../resume'
import { libraryKey, nextEpisode, shelves } from '../shelves'
import { PosterArt } from '../components/PosterArt'
import { DeleteVideos, PosterDeleteButton } from '../components/DeleteVideos'

type Sort = 'newest' | 'name' | 'size'
type Shelf = 'all' | 'movies' | 'shows'

export function Library() {
  const { state, toast } = useStore()
  const [videos, setVideos] = useState<Video[] | null>(null)
  const [query, setQuery] = useState('')
  const [sort, setSort] = useState<Sort>('newest')
  const [deleting, setDeleting] = useState<{ videos: Video[]; label: string } | null>(null)
  const [params, setParams] = useSearchParams()
  const navigate = useNavigate()
  const selectedId = params.get('video')
  const shelf = (params.get('shelf') as Shelf | null) ?? 'all'

  const load = (refresh = false) =>
    api.library(refresh).then((r) => setVideos(r.videos), (e) => toast('error', e.message))

  useEffect(() => {
    load()
    // Thumbnails are made in the background; fetch again shortly to pick them up.
    const later = window.setTimeout(() => load(), 4000)
    return () => window.clearTimeout(later)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [state?.library_version])

  const { shows, movies } = useMemo(() => {
    const q = query.trim().toLowerCase()
    const match = (v: Video) => !q || [v.title, v.name, v.folder, v.media.name].some((s) => s.toLowerCase().includes(q))
    const found = shelves((videos ?? []).filter(match))
    const order = <T,>(list: T[], newest: (x: T) => number, name: (x: T) => string, size: (x: T) => number) =>
      [...list].sort((a, b) => (sort === 'newest' ? newest(b) - newest(a) : sort === 'name' ? name(a).localeCompare(name(b)) : size(b) - size(a)))
    return {
      shows: order(found.shows, (s) => s.newest, (s) => s.title, (s) => s.size),
      movies: order(found.movies, (m) => m.modified, (m) => m.media.title, (m) => m.size),
    }
  }, [videos, query, sort])

  const selected = videos?.find((v) => v.id === selectedId) ?? null
  const setParam = (key: string, value: string | null) => {
    const next = new URLSearchParams(params)
    if (value) next.set(key, value)
    else next.delete(key)
    setParams(next)
  }
  const showShows = shelf !== 'movies' && shows.length > 0
  const showMovies = shelf !== 'shows' && movies.length > 0

  return (
    <div className={`page library ${selected ? 'with-drawer' : ''}`}>
      <header className="page-head">
        <h1>Library</h1>
        <span className="muted">{videos ? `${videos.length} ${videos.length === 1 ? 'video' : 'videos'}` : ''}</span>
        <div className={`segmented sliding three ${shelf}`} role="tablist" aria-label="Show">
          <span className="seg-pill" aria-hidden />
          {(['all', 'movies', 'shows'] as Shelf[]).map((s) => (
            <button key={s} role="tab" aria-selected={shelf === s} className={shelf === s ? 'on' : ''} onClick={() => setParam('shelf', s === 'all' ? null : s)}>
              {s === 'all' ? 'All' : s === 'movies' ? <><Clapperboard size={15} /> Movies</> : <><Tv size={15} /> TV Shows</>}
            </button>
          ))}
        </div>
        <span className="spacer" />
        <div className="search">
          <Search size={16} />
          <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search titles" aria-label="Search titles" />
        </div>
        <select value={sort} onChange={(e) => setSort(e.target.value as Sort)} aria-label="Sort">
          <option value="newest">Newest</option>
          <option value="name">Name</option>
          <option value="size">Largest</option>
        </select>
        <button className="icon-btn" onClick={() => load(true)} title="Rescan folder" aria-label="Rescan"><RefreshCw size={17} /></button>
      </header>

      {videos && videos.length === 0 && (
        <div className="empty">
          <Film size={36} />
          <h3>Your library is empty</h3>
          <p>Finished downloads appear here. The library folder is <code>{state?.system.library_dir}</code>.</p>
        </div>
      )}
      {videos && videos.length > 0 && !showShows && !showMovies && (
        <div className="empty"><Search size={32} /><h3>Nothing here</h3><p>{query ? 'No titles match your search.' : 'No videos of this kind yet.'}</p></div>
      )}

      <div className="library-body">
        <div className="shelves">
          {showShows && (
            <section>
              {shelf === 'all' && <h2 className="section-title">TV Shows <span className="count">{shows.length}</span></h2>}
              <div className="poster-grid">
                {shows.map((s) => {
                  const next = nextEpisode(s)
                  const resume = readResume(libraryKey(next))
                  return (
                    <div key={s.group} className="poster-wrap">
                      <Link to={`/library/show/${encodeURIComponent(s.group)}`} className="poster-card">
                        <PosterArt title={s.title} seed={s.group} kind="show" still={s.thumbnail} badges={s.quality} progress={resume ? resume.t / resume.duration : null} />
                        <span className="poster-name">{s.title}</span>
                        <span className="poster-sub">
                          {s.seasons.length === 1 ? `Season ${s.seasons[0]}` : `${s.seasons.length} seasons`} · {s.episodes.length} {s.episodes.length === 1 ? 'episode' : 'episodes'}
                        </span>
                      </Link>
                      <PosterDeleteButton label={s.title} onClick={() => setDeleting({ videos: s.episodes, label: s.title })} />
                    </div>
                  )
                })}
              </div>
            </section>
          )}
          {showMovies && (
            <section>
              {shelf === 'all' && <h2 className="section-title">Movies <span className="count">{movies.length}</span></h2>}
              <div className="poster-grid">
                {movies.map((v) => {
                  const resume = readResume(libraryKey(v))
                  return (
                    <div key={v.id} className="poster-wrap">
                      <button className={`poster-card ${v.id === selectedId ? 'selected' : ''}`} onClick={() => setParam('video', v.id)} onDoubleClick={() => navigate(`/play/${v.id}`)}>
                        <PosterArt title={v.media.title} seed={v.media.group} kind="movie" still={v.thumbnail} badges={v.media.quality} progress={resume ? resume.t / resume.duration : null} />
                        <span className="poster-name" title={v.name}>{v.media.title}</span>
                        <span className="poster-sub">{[v.media.year, bytes(v.size)].filter(Boolean).join(' · ')}</span>
                      </button>
                      <PosterDeleteButton label={v.media.title} onClick={() => setDeleting({ videos: [v], label: v.media.title })} />
                    </div>
                  )
                })}
              </div>
            </section>
          )}
        </div>
        {selected && <Details key={selected.id} video={selected} onClose={() => setParam('video', null)} onDelete={() => setDeleting({ videos: [selected], label: selected.title })} />}
      </div>
      {deleting && (
        <DeleteVideos
          videos={deleting.videos}
          label={deleting.label}
          onClose={() => setDeleting(null)}
          onDeleted={() => {
            if (selected && deleting.videos.some((v) => v.id === selected.id)) setParam('video', null)
            setVideos((list) => list?.filter((v) => !deleting.videos.some((d) => d.id === v.id)) ?? null)
          }}
        />
      )}
    </div>
  )
}

function Details({ video, onClose, onDelete }: { video: Video; onClose: () => void; onDelete: () => void }) {
  const { state, toast } = useStore()
  const resume = readResume(`library:${video.id}`)
  const [format, setFormat] = useState<'mp4' | 'mkv'>('mp4')
  const [hq, setHq] = useState(true)
  const job = state?.convert
  const running = job?.state === 'running'
  // With FFmpeg, MKV and AC3/DTS sound play here too (converted on the fly).
  const playable = video.browser_playable || !!state?.system.ffmpeg

  const run = async (action: () => Promise<unknown>) => {
    try {
      await action()
    } catch (e) {
      toast('error', (e as Error).message)
    }
  }

  return (
    <aside className="drawer">
      <button className="icon-btn drawer-close" onClick={onClose} aria-label="Close"><X size={18} /></button>
      <Link to={`/play/${video.id}`} className="drawer-media" aria-label={`Play ${video.title}`}>
        {video.thumbnail ? <img src={video.thumbnail} alt="" /> : <div className="poster-blank"><Film size={40} /></div>}
        {playable && <span className="drawer-play"><Play size={26} fill="currentColor" /></span>}
        {resume && <span className="resume-bar"><span style={{ width: `${(resume.t / resume.duration) * 100}%` }} /></span>}
      </Link>
      <h2 className="drawer-title">{video.title}</h2>
      <p className="muted small" title={video.name}>{bytes(video.size)} · added {date(video.modified)} · {video.name}</p>
      <div className="drawer-actions">
        {playable && (
          <Link className="btn primary" to={`/play/${video.id}`}>
            <Play size={16} fill="currentColor" /> {resume ? `Continue from ${clock(resume.t)}` : 'Play'}
          </Link>
        )}
        <button className={`btn ${playable ? 'secondary' : 'primary'}`} disabled={!state?.system.vlc} onClick={() => run(() => api.libraryVlc(video.id))}>
          <MonitorPlay size={16} /> Play in VLC
        </button>
        <button className="btn ghost" onClick={() => run(() => api.libraryReveal(video.id))}><FolderOpen size={16} /> {showInLabel(state?.system)}</button>
        <button className="btn danger-ghost drawer-delete" onClick={onDelete}><Trash2 size={16} /> Delete…</button>
      </div>

      <section className="convert">
        <h3><Wand2 size={16} /> Convert</h3>
        <p className="muted small">Makes a new H.264/AAC copy that plays anywhere. The original isn't changed.</p>
        <div className="row-gap">
          <select value={format} onChange={(e) => setFormat(e.target.value as 'mp4' | 'mkv')} disabled={running}>
            <option value="mp4">MP4</option>
            <option value="mkv">MKV</option>
          </select>
          <label className="check"><input type="checkbox" checked={hq} onChange={(e) => setHq(e.target.checked)} disabled={running} /> High quality</label>
        </div>
        {running ? (
          <div className="convert-progress">
            <div className="small">Converting {job.source} · {job.progress != null ? percent(job.progress) : 'working…'}</div>
            <ProgressBar value={job.progress} />
            <button className="btn small ghost" onClick={() => run(() => api.cancelConvert())}>Cancel</button>
          </div>
        ) : (
          <button className="btn secondary" disabled={!state?.system.ffmpeg} onClick={() => run(() => api.convert(video.id, format, hq))}>
            Convert to {format.toUpperCase()}
          </button>
        )}
        {!state?.system.ffmpeg && <p className="hint">Install FFmpeg to convert: <code>{ffmpegHint(state?.system)}</code></p>}
      </section>
    </aside>
  )
}
