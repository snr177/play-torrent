import { useEffect, useState } from 'react'
import { api } from '../api'
import type { Player, Torrent, TorrentVideo } from '../types'
import { bytes, percent } from '../format'
import { Modal } from './Modal'
import { PlayerToggle } from './PlayerToggle'
import { ProgressBar } from './Progress'
import { useStore } from '../useStore'

interface Props {
  torrent: Torrent
  onPlay: (fileIndex: number, player: Player) => void
  onClose: () => void
}

/** Lets the user pick which video in a torrent to play, and where. */
export function VideoPicker({ torrent, onPlay, onClose }: Props) {
  const { state, toast } = useStore()
  const [videos, setVideos] = useState<TorrentVideo[] | null>(null)
  const [selected, setSelected] = useState<number | null>(null)
  const [player, setPlayer] = useState<Player>('browser')

  useEffect(() => {
    api.videos(torrent.key).then(
      (list) => {
        setVideos(list)
        setSelected(list[0]?.index ?? null)
      },
      (e) => toast('error', e.message),
    )
  }, [torrent.key, toast])

  return (
    <Modal
      title={`Play from “${torrent.name}”`}
      onClose={onClose}
      actions={
        <>
          <PlayerToggle value={player} onChange={setPlayer} vlcAvailable={!!state?.system.vlc} vlcHint={state?.system.install.vlc} />
          <span className="spacer" />
          <button className="btn ghost" onClick={onClose}>Cancel</button>
          <button className="btn primary" disabled={selected == null} onClick={() => selected != null && onPlay(selected, player)}>
            Play
          </button>
        </>
      }
    >
      {videos == null ? (
        <p className="muted">Loading…</p>
      ) : videos.length === 0 ? (
        <p className="muted">This torrent has no video files.</p>
      ) : (
        <div className="file-list">
          {videos.map((v) => (
            <label key={v.index} className={`file-row ${selected === v.index ? 'selected' : ''}`}>
              <input type="radio" name="video" checked={selected === v.index} onChange={() => setSelected(v.index)} />
              <div className="file-info">
                <div className="file-name">{v.path.split('/').pop()}</div>
                <div className="file-meta">
                  {bytes(v.size)} · {v.progress >= 1 ? 'Downloaded' : `${percent(v.progress)} downloaded`}
                </div>
                <ProgressBar value={v.progress} tone={v.progress >= 1 ? 'done' : 'accent'} />
              </div>
            </label>
          ))}
        </div>
      )}
    </Modal>
  )
}
