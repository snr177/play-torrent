import { useState, type MouseEvent } from 'react'
import { Loader2, Trash2 } from 'lucide-react'
import { api } from '../api'
import { useStore } from '../useStore'
import { bytes } from '../format'
import { Modal } from './Modal'
import type { Video } from '../types'

interface Props {
  /** The videos to delete: one movie or episode, or every episode of a show. */
  videos: Video[]
  /** What to call them in the dialog: “Night Harbor”, “S2 E4”… */
  label: string
  onClose: () => void
  onDeleted?: () => void
}

/** Asks whether to move library videos to the Trash or delete them for good. */
export function DeleteVideos({ videos, label, onClose, onDeleted }: Props) {
  const { state, toast } = useStore()
  const [wholeFolder, setWholeFolder] = useState(false)
  const [busy, setBusy] = useState<'trash' | 'delete' | null>(null)
  const trashName = state?.system.trash_name ?? 'Trash'
  const canTrash = state?.system.trash ?? true
  const folders = [...new Set(videos.map((v) => v.top_folder).filter(Boolean))]
  const size = videos.reduce((sum, v) => sum + v.size, 0)
  const what = videos.length === 1 ? 'this video' : `these ${videos.length} videos`

  async function go(trash: boolean) {
    setBusy(trash ? 'trash' : 'delete')
    try {
      await api.deleteVideos(videos.map((v) => v.id), trash, wholeFolder && folders.length > 0)
      toast('success', trash ? `Moved “${label}” to the ${trashName}` : `Deleted “${label}”`)
      onDeleted?.()
      onClose()
    } catch (e) {
      toast('error', (e as Error).message)
      setBusy(null)
    }
  }

  return (
    <Modal
      title={`Delete “${label}”?`}
      onClose={() => !busy && onClose()}
      actions={
        <>
          <button className="btn ghost" onClick={onClose} disabled={!!busy}>Cancel</button>
          <span className="spacer" />
          {canTrash && (
            <button className="btn secondary" onClick={() => go(true)} disabled={!!busy}>
              {busy === 'trash' ? <Loader2 className="spin" size={16} /> : <Trash2 size={16} />} Move to {trashName}
            </button>
          )}
          <button className="btn danger" onClick={() => go(false)} disabled={!!busy}>
            {busy === 'delete' && <Loader2 className="spin" size={16} />} Delete permanently
          </button>
        </>
      }
    >
      <p>
        {canTrash ? `Move ${what} (${bytes(size)}) to the ${trashName}, where you can put it back, or delete it from your computer for good.` : `Delete ${what} (${bytes(size)}) from your computer for good.`}{' '}
        A download using it is removed from Downloads.
      </p>
      {folders.length > 0 && (
        <label className="check delete-folder">
          <input type="checkbox" checked={wholeFolder} onChange={(e) => setWholeFolder(e.target.checked)} disabled={!!busy} />
          {folders.length === 1 ? (
            <span>Also delete the whole folder <b>{folders[0]}</b>, with everything else in it</span>
          ) : (
            <span>Also delete their {folders.length} folders, with everything else in them</span>
          )}
        </label>
      )}
    </Modal>
  )
}

/** A small bin button that sits on a poster, for opening DeleteVideos. */
export function PosterDeleteButton({ label, onClick }: { label: string; onClick: () => void }) {
  const open = (e: MouseEvent) => {
    e.preventDefault()
    e.stopPropagation()
    onClick()
  }
  return (
    <button className="poster-delete" title={`Delete ${label}`} aria-label={`Delete ${label}`} onClick={open}>
      <Trash2 size={15} />
    </button>
  )
}
