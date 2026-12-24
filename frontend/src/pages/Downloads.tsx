import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Download, FolderOpen, Pause, Play, Radio, RotateCw, Square, Trash2 } from 'lucide-react'
import { api } from '../api'
import { useStore } from '../useStore'
import { bytes, eta, percent, speed } from '../format'
import { Modal } from '../components/Modal'
import { ProgressBar } from '../components/Progress'
import { VideoPicker } from '../components/VideoPicker'
import type { Player, Torrent } from '../types'
import { showInLabel } from '../platform'

function statusTone(t: Torrent) {
  if (t.error) return 'error'
  if (t.progress >= 1) return 'done'
  if (t.paused) return 'paused'
  return 'active'
}

export function Downloads() {
  const { state, toast } = useStore()
  const navigate = useNavigate()
  const [removing, setRemoving] = useState<Torrent | null>(null)
  // Opened with the bin button: only the delete choices, no "keep".
  const [deleteOnly, setDeleteOnly] = useState(false)
  const trashName = state?.system.trash_name ?? 'Trash'
  const canTrash = state?.system.trash ?? true
  const [picking, setPicking] = useState<Torrent | null>(null)
  const [showWatched, setShowWatched] = useState(false)

  const run = async (action: () => Promise<unknown>) => {
    try {
      await action()
    } catch (e) {
      toast('error', (e as Error).message)
    }
  }

  async function play(torrent: Torrent, fileIndex: number, player: Player) {
    setPicking(null)
    try {
      const session = await api.watch({ key: torrent.key, file_index: fileIndex, player })
      navigate(`/watch/${session.id}`)
    } catch (e) {
      toast('error', (e as Error).message)
    }
  }

  async function remove(deleteFiles: boolean, trash = false) {
    const torrent = removing
    setRemoving(null)
    if (!torrent) return
    try {
      await api.remove(torrent.key, deleteFiles, trash)
      if (trash) toast('success', `Moved “${torrent.title || torrent.name}” to the ${trashName}`)
      else if (deleteFiles && !torrent.temporary) toast('success', `Deleted “${torrent.title || torrent.name}”`)
    } catch (e) {
      toast('error', (e as Error).message)
    }
  }

  const ask = (torrent: Torrent, onlyDelete: boolean) => {
    setDeleteOnly(onlyDelete)
    setRemoving(torrent)
  }

  // Watch Now torrents aren't downloads the user asked for: hidden unless they want to see them.
  const all = state?.torrents ?? []
  const watched = all.filter((t) => t.from_watch)
  const torrents = showWatched ? all : all.filter((t) => !t.from_watch)

  return (
    <div className="page">
      <header className="page-head">
        <h1>Downloads</h1>
        <span className="muted">{torrents.length} {torrents.length === 1 ? 'torrent' : 'torrents'}</span>
        <span className="spacer" />
        {watched.length > 0 && (
          <button className="btn ghost small" onClick={() => setShowWatched((v) => !v)}>
            {showWatched ? 'Hide' : 'Show'} {watched.length} from Watch Now
          </button>
        )}
      </header>

      {torrents.length === 0 && (
        <div className="empty">
          <Download size={36} />
          <h3>No downloads yet</h3>
          <p>Paste a magnet link on the Watch page, or drop a .torrent file anywhere in this window.</p>
          <Link to="/" className="btn primary">Go to Watch</Link>
        </div>
      )}

      <div className="torrent-list">
        {torrents.map((t) => {
          const tone = statusTone(t)
          return (
            <article key={t.key} className={`torrent-card ${tone}`}>
              <div className="torrent-top">
                <div className="torrent-name" title={t.name}>
                  {t.temporary && <span className="chip live"><Radio size={12} /> Watch Now</span>}
                  {t.title || t.name}
                </div>
                <span className={`chip ${tone}`}><span className="dot" />{t.state}</span>
              </div>
              <ProgressBar value={t.has_metadata ? t.progress : null} tone={tone === 'done' ? 'done' : tone === 'paused' ? 'muted' : 'accent'} />
              <div className="torrent-bottom">
                <div className="stats">
                  <span className="strong">{percent(t.progress)}</span>
                  <span>{t.has_metadata ? (t.done >= t.total ? bytes(t.total) : `${bytes(t.done)} of ${bytes(t.total)}`) : 'Fetching info'}</span>
                  <span>↓ {speed(t.down)}</span>
                  <span>↑ {speed(t.up)}</span>
                  {!t.paused && t.progress < 1 && t.has_metadata && <span>{eta(t.eta)} left</span>}
                  <span>{t.peers} peers · {t.seeds} seeds</span>
                </div>
                <div className="actions">
                  {t.session ? (
                    <Link className="btn small primary" to={`/watch/${t.session}`}><Radio size={14} /> Watching</Link>
                  ) : (
                    !t.temporary && (
                      <button className="btn small secondary" disabled={!t.has_metadata} onClick={() => setPicking(t)} title="Play now, even while downloading">
                        <Play size={14} fill="currentColor" /> Play
                      </button>
                    )
                  )}
                  {t.paused ? (
                    <button className="btn small ctl resume" onClick={() => run(() => api.resume(t.key))} title={t.progress >= 1 ? 'Share it with other people again' : 'Carry on downloading'}>
                      {t.error ? <RotateCw size={14} /> : <Play size={14} fill="currentColor" />} {t.error ? 'Retry' : t.progress >= 1 ? 'Share again' : 'Resume'}
                    </button>
                  ) : (
                    <button className="btn small ctl pause" onClick={() => run(() => api.pause(t.key))} title={t.progress >= 1 ? 'Stop sharing for now' : 'Pause the download; resume any time'}>
                      <Pause size={14} fill="currentColor" /> Pause
                    </button>
                  )}
                  {t.progress < 1 && (
                    <button className="btn small ctl stop" onClick={() => ask(t, false)} title="Stop and remove this download">
                      <Square size={13} fill="currentColor" /> Stop
                    </button>
                  )}
                  {/* A finished download has no Stop: the bin also offers to remove it and keep the video. */}
                  <button className="icon-btn danger" title={t.progress >= 1 ? 'Remove or delete' : 'Delete from your computer'} aria-label={t.progress >= 1 ? 'Remove or delete' : 'Delete from your computer'} onClick={() => ask(t, t.progress < 1)}>
                    <Trash2 size={17} />
                  </button>
                  {!t.temporary && (
                    <button className="icon-btn" title={showInLabel(state?.system)} aria-label={showInLabel(state?.system)} onClick={() => run(() => api.reveal(t.key))}>
                      <FolderOpen size={17} />
                    </button>
                  )}
                </div>
              </div>
            </article>
          )
        })}
      </div>

      {removing && (
        <Modal
          title={removing.temporary ? `Stop “${removing.title || removing.name}”?` : deleteOnly ? `Delete “${removing.title || removing.name}”?` : removing.progress >= 1 ? `Remove “${removing.title || removing.name}” from Downloads?` : `Stop downloading “${removing.title || removing.name}”?`}
          onClose={() => setRemoving(null)}
          actions={
            removing.temporary ? (
              <>
                <button className="btn ghost" onClick={() => setRemoving(null)}>Cancel</button>
                <button className="btn danger" onClick={() => remove(true)}>Stop and delete</button>
              </>
            ) : (
              <>
                <button className="btn ghost" onClick={() => setRemoving(null)}>Cancel</button>
                <span className="spacer" />
                {!deleteOnly && (
                  <button className="btn ghost" onClick={() => remove(false)}>{removing.progress >= 1 ? 'Remove, keep the video' : 'Stop, keep what downloaded'}</button>
                )}
                {canTrash && (
                  <button className="btn secondary" onClick={() => remove(false, true)}><Trash2 size={16} /> Move to {trashName}</button>
                )}
                <button className="btn danger" onClick={() => remove(true)}>Delete permanently</button>
              </>
            )
          }
        >
          <p>
            {removing.temporary
              ? 'This Watch Now stream will stop and its temporary data will be deleted.'
              : deleteOnly
                ? `It leaves this list and its files leave your computer. ${canTrash ? `Move them to the ${trashName} (you can put them back), or delete them for good.` : ''}`
              : removing.progress >= 1
                ? `It stops sharing and leaves this list. Keep the video in your library, move it to the ${trashName}, or delete it for good.`
                : `${percent(removing.progress)} has downloaded. Keep that part, move it to the ${trashName}, or delete it for good. To carry on later, use Pause instead.`}
          </p>
        </Modal>
      )}

      {picking && <VideoPicker torrent={picking} onClose={() => setPicking(null)} onPlay={(i, p) => play(picking, i, p)} />}
    </div>
  )
}
