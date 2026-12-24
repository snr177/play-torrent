import { Play } from 'lucide-react'
import { swatch } from '../shelves'

/**
 * A designed poster for a movie or show (until real posters are added): its own colour and shape,
 * the title in Chewy, and a window onto a frame of the video.
 */
export function PosterArt({ title, seed, kind, still, badges = [], progress }: {
  title: string
  seed: string
  kind: 'movie' | 'show'
  still?: string | null
  badges?: string[]
  progress?: number | null
}) {
  const { color, accent, shape } = swatch(seed)
  return (
    <div className={`poster-art2 c-${color}`} style={{ ['--accent-c' as string]: `var(--${accent})` }}>
      <span className={`pa-shape pa-${shape}`} aria-hidden>
        {shape === 'star' && <svg viewBox="0 0 100 100"><path d="M50 4 L61 37 L96 37 L68 58 L78 92 L50 72 L22 92 L32 58 L4 37 L39 37 Z" /></svg>}
      </span>
      <span className="pa-kind">{kind === 'show' ? 'TV' : 'Movie'}</span>
      {badges.length > 0 && <span className="pa-badges">{badges.slice(0, 2).map((b) => <b key={b}>{b}</b>)}</span>}
      <span className="pa-title">{title}</span>
      <span className="pa-still">
        {still ? <img src={still} alt="" loading="lazy" /> : null}
        <span className="pa-play"><Play size={20} fill="currentColor" /></span>
      </span>
      {progress != null && progress > 0 && <span className="resume-bar"><span style={{ width: `${progress * 100}%` }} /></span>}
    </div>
  )
}
