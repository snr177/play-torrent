import { useState } from 'react'
import { CheckCircle2, Coffee, Compass, FolderOpen, Star, XCircle } from 'lucide-react'
import { startTour } from '../tour'
import { REPO_URL, SUPPORT_URL, isConfigured } from '../config'
import { ffmpegHint, vlcHint } from '../platform'
import { api } from '../api'
import { Switch } from '../components/Switch'
import { useStore } from '../useStore'

export function Settings() {
  const { state, toast } = useStore()
  const [draft, setDraft] = useState<string | null>(null)
  const folder = draft ?? state?.system.library_dir ?? ''

  async function save() {
    try {
      await api.updateSettings({ library_dir: folder })
      setDraft(null)
      toast('success', 'Library folder saved')
    } catch (e) {
      toast('error', (e as Error).message)
    }
  }

  async function choose() {
    try {
      const result = await api.chooseLibrary()
      if (!result.available) {
        toast('info', 'No folder dialog is available here. Type the folder path and press Save.')
      } else if (result.library_dir) {
        setDraft(null)
        toast('success', 'Library folder saved')
      }
    } catch (e) {
      toast('error', (e as Error).message)
    }
  }

  async function setKeepWatched(value: boolean) {
    try {
      await api.updateSettings({ keep_watched: value })
      toast('success', value ? 'Videos you watch will be saved to your library' : 'Watch Now videos will be temporary')
    } catch (e) {
      toast('error', (e as Error).message)
    }
  }

  async function setStopSharing(value: boolean) {
    try {
      await api.updateSettings({ stop_sharing: value })
      toast('success', value ? 'Downloads will stop sharing as soon as they finish' : 'Finished downloads will keep sharing')
    } catch (e) {
      toast('error', (e as Error).message)
    }
  }

  const system = state?.system
  return (
    <div className="page settings">
      <header className="page-head"><h1>Settings</h1></header>

      <section className="panel">
        <h3>Library folder</h3>
        <p className="muted small">Downloads are saved here, each torrent in its own folder. The Library shows every video inside it.</p>
        <div className="row-gap">
          <input className="text" value={folder} onChange={(e) => setDraft(e.target.value)} spellCheck={false} aria-label="Library folder" />
          <button className="btn secondary" onClick={choose}><FolderOpen size={16} /> Choose…</button>
          <button className="btn primary" onClick={save} disabled={!folder || folder === system?.library_dir}>Save</button>
        </div>
      </section>

      <section className="panel">
        <div className="switch-row">
          <div>
            <h3>Keep videos I watch in my library</h3>
            <p className="muted small">
              {system?.keep_watched
                ? 'On: Watch Now saves into your library folder. The video you watch downloads first, then the rest of the torrent.'
                : 'Off: Watch Now uses a temporary cache that is deleted when you stop watching (you can still choose Keep).'}
            </p>
          </div>
          <Switch checked={!!system?.keep_watched} onChange={setKeepWatched} label="Keep videos I watch in my library" />
        </div>
      </section>

      <section className="panel">
        <div className="switch-row">
          <div>
            <h3>Stop sharing when a download finishes</h3>
            <p className="muted small">
              {system?.stop_sharing
                ? 'On: as soon as a download is complete it stops uploading to other people. Nothing moves in the background.'
                : 'Off: finished downloads keep sharing (seeding) with other people, as torrents usually do. You can stop each one from the home screen.'}
            </p>
          </div>
          <Switch checked={!!system?.stop_sharing} onChange={setStopSharing} label="Stop sharing when a download finishes" />
        </div>
      </section>

      <section className="panel">
        <h3>Players and tools</h3>
        <Check ok={!!system?.vlc} label="VLC" detail={system?.vlc ? 'Plays every format, including MKV, HEVC and AC3' : `Install with: ${vlcHint(system)}`} />
        <Check ok={!!system?.ffmpeg} label="FFmpeg" detail={system?.ffmpeg ? 'Thumbnails and conversion are available' : `Install with: ${ffmpegHint(system)}`} />
        <Check ok label="Browser player" detail="Plays MP4, M4V, MOV and WebM (H.264/AAC) directly in this window" />
      </section>

      <section className="panel">
        <h3>Guided tour</h3>
        <p className="muted small">A one-minute walk through the app: pasting a link, choosing a player, downloads, the library and the player's keys. See also the <a className="link" href={`${REPO_URL}/blob/main/NAVIGATION.md`} target="_blank" rel="noreferrer">user guide</a>.</p>
        <button className="btn secondary" onClick={startTour}><Compass size={16} /> Show the tour</button>
      </section>

      <section className="panel">
        <h3>How Watch Now works</h3>
        <ul className="muted small list">
          <li>The video you watch downloads first: its start and end, then the parts just ahead of where you are.</li>
          <li>With "Keep videos I watch" on, it is saved in your library like any download.</li>
          <li>With it off, it goes to a temporary cache that is deleted when you stop, or 15 minutes after nobody is watching.</li>
          <li>The server only accepts connections from this computer.</li>
        </ul>
        <p className="muted small">Version {system?.version}</p>
      </section>

      {(isConfigured(SUPPORT_URL) || isConfigured(REPO_URL)) && (
        <section className="panel">
          <h3>Support the project</h3>
          <p className="muted small">Play Torrent is free and open source. If it saves you time, you can buy the developer a coffee or star it on GitHub.</p>
          <div className="row-gap">
            {isConfigured(SUPPORT_URL) && (
              <a className="btn coffee-btn" href={SUPPORT_URL} target="_blank" rel="noreferrer"><Coffee size={16} /> Buy me a coffee</a>
            )}
            {isConfigured(REPO_URL) && (
              <a className="btn secondary" href={REPO_URL} target="_blank" rel="noreferrer"><Star size={16} /> Star on GitHub</a>
            )}
          </div>
        </section>
      )}
    </div>
  )
}

function Check({ ok, label, detail }: { ok: boolean; label: string; detail: string }) {
  return (
    <div className="check-row">
      {ok ? <CheckCircle2 size={18} className="ok" /> : <XCircle size={18} className="bad" />}
      <div>
        <div className="strong">{label}</div>
        <div className="muted small">{detail}</div>
      </div>
    </div>
  )
}
