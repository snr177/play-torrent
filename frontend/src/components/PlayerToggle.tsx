import { Globe, MonitorPlay } from 'lucide-react'
import type { Player } from '../types'

export function PlayerToggle({ value, onChange, vlcAvailable, vlcHint }: { value: Player; onChange: (p: Player) => void; vlcAvailable: boolean; vlcHint?: string }) {
  return (
    <div className={`segmented sliding ${value}`} role="radiogroup" aria-label="Play in">
      <span className="seg-pill" aria-hidden />
      <button role="radio" aria-checked={value === 'browser'} className={value === 'browser' ? 'on' : ''} onClick={() => onChange('browser')}>
        <Globe size={15} /> Browser
      </button>
      <button
        role="radio"
        aria-checked={value === 'vlc'}
        className={value === 'vlc' ? 'on' : ''}
        onClick={() => onChange('vlc')}
        disabled={!vlcAvailable}
        title={vlcAvailable ? 'Plays every format, including MKV, HEVC and AC3 audio' : `Install VLC: ${vlcHint ?? 'videolan.org'}`}
      >
        <MonitorPlay size={15} /> VLC
      </button>
    </div>
  )
}
