import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowUp, Check, Film, Hand, Share2, Users } from 'lucide-react'
import { api } from '../api'
import { useStore } from '../useStore'
import { speed } from '../format'
import { Switch } from './Switch'

const DISMISSED = 'tc.keep-sharing'

function readDismissed(): string[] {
  try {
    return JSON.parse(localStorage.getItem(DISMISSED) ?? '[]') as string[]
  } catch {
    return []
  }
}

/**
 * Downloads that are complete but still sharing (seeding): say so on the home screen,
 * and let people stop it, keep it, or always stop after a download.
 */
export function FinishedDownloads() {
  const { state, toast } = useStore()
  const [dismissed, setDismissed] = useState(readDismissed)
  const [stopping, setStopping] = useState<string | null>(null)

  const sharing = (state?.torrents ?? []).filter(
    (t) => !t.from_watch && !t.paused && t.progress >= 1 && t.has_metadata && !dismissed.includes(t.key),
  )
  if (!sharing.length) return null

  const keep = (key: string) => {
    const next = [...dismissed, key]
    localStorage.setItem(DISMISSED, JSON.stringify(next))
    setDismissed(next)
  }

  const stop = async (key: string, title: string) => {
    setStopping(key)
    try {
      await api.pause(key)
      toast('success', `Stopped sharing ${title}. The video stays in your library.`)
    } catch (e) {
      toast('error', (e as Error).message)
    } finally {
      setStopping(null)
    }
  }

  const always = async (value: boolean) => {
    try {
      await api.updateSettings({ stop_sharing: value })
      toast('success', value ? 'Downloads will stop sharing as soon as they finish' : 'Finished downloads will keep sharing')
    } catch (e) {
      toast('error', (e as Error).message)
    }
  }

  return (
    <section className="finished">
      <h2 className="section-title">Download finished</h2>
      <div className="finished-list">
        {sharing.map((t) => {
          const title = t.title || t.name
          return (
            <article key={t.key} className="finished-card">
              <span className="finished-badge" aria-hidden><Check size={22} strokeWidth={3} /></span>
              <div className="finished-body">
                <div className="finished-title" title={t.name}>{title}</div>
                <p>
                  Downloaded and ready to watch. Your computer is now <b>sharing</b> it with other people, which is why
                  the speed still moves.
                </p>
                <div className="finished-meta">
                  <span><Users size={14} /> {t.peers} {t.peers === 1 ? 'person' : 'people'}</span>
                  <span><ArrowUp size={14} /> {speed(t.up)}</span>
                </div>
              </div>
              <div className="finished-actions">
                <button className="btn primary stop" onClick={() => stop(t.key, title)} disabled={stopping === t.key}>
                  <Hand size={16} /> Stop sharing
                </button>
                <button className="btn secondary" onClick={() => keep(t.key)}>
                  <Share2 size={16} /> Keep sharing
                </button>
                <Link className="btn ghost" to="/library"><Film size={16} /> Library</Link>
              </div>
            </article>
          )
        })}
      </div>
      <label className="finished-always">
        <Switch checked={!!state?.system.stop_sharing} onChange={always} label="Always stop sharing when a download finishes" />
        <span>Always stop sharing when a download finishes</span>
      </label>
    </section>
  )
}
