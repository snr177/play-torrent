import type { Video } from './types'
import { isWatched, readResume } from './resume'

/** One TV show in the library: its episodes, in order. */
export interface Show {
  group: string
  title: string
  year: number | null
  episodes: Video[]
  seasons: number[]
  newest: number
  size: number
  quality: string[]
  thumbnail: string | null
}

export const libraryKey = (v: Video) => `library:${v.id}`

const byEpisode = (a: Video, b: Video) =>
  (a.media.season ?? 0) - (b.media.season ?? 0) || (a.media.episode ?? 0) - (b.media.episode ?? 0) || a.name.localeCompare(b.name)

/** Episodes become shows; everything else is a movie. */
export function shelves(videos: Video[]): { shows: Show[]; movies: Video[] } {
  const groups = new Map<string, Video[]>()
  const movies: Video[] = []
  for (const v of videos) {
    if (v.media.kind !== 'episode') {
      movies.push(v)
      continue
    }
    groups.set(v.media.group, [...(groups.get(v.media.group) ?? []), v])
  }
  const shows = [...groups.entries()].map(([group, list]): Show => {
    const episodes = [...list].sort(byEpisode)
    return {
      group,
      title: episodes[0].media.title,
      year: episodes.find((e) => e.media.year)?.media.year ?? null,
      episodes,
      seasons: [...new Set(episodes.map((e) => e.media.season ?? 1))].sort((a, b) => a - b),
      newest: Math.max(...episodes.map((e) => e.modified)),
      size: episodes.reduce((sum, e) => sum + e.size, 0),
      quality: episodes[0].media.quality,
      thumbnail: episodes.find((e) => e.thumbnail)?.thumbnail ?? null,
    }
  })
  return { shows, movies }
}

/** The episode to play next: one in progress, else the first after the last one watched. */
export function nextEpisode(show: Show): Video {
  const inProgress = show.episodes.find((e) => readResume(libraryKey(e)))
  if (inProgress) return inProgress
  let last = -1
  show.episodes.forEach((e, i) => isWatched(libraryKey(e)) && (last = i))
  return show.episodes[Math.min(last + 1, show.episodes.length - 1)] ?? show.episodes[0]
}

/** A colour and shape for a title, the same every time. */
export function swatch(seed: string) {
  let h = 0
  for (const ch of seed) h = (h * 31 + ch.charCodeAt(0)) >>> 0
  const colors = ['pink', 'mint', 'violet', 'peach', 'yellow', 'sky']
  const shapes = ['circle', 'half', 'ring', 'star', 'pill', 'dots']
  const main = h % colors.length
  let second = (h >>> 3) % colors.length
  if (second === main) second = (main + 2) % colors.length
  return { color: colors[main], accent: colors[second], shape: shapes[(h >>> 6) % shapes.length] }
}
