/** Where each video was left, so it continues from there (kept in this browser). */
export const RESUME_PREFIX = 'tc.resume.'

export interface ResumePoint {
  t: number
  duration: number
  at: number
  title?: string
}

export function readResume(key: string | undefined): ResumePoint | null {
  if (!key) return null
  try {
    const saved = JSON.parse(localStorage.getItem(RESUME_PREFIX + key) ?? 'null') as ResumePoint | null
    return saved && saved.t > 20 && saved.t < saved.duration - 60 ? saved : null
  } catch {
    return null
  }
}

/** Everything remembered, newest first (for "Continue watching"). */
export function allResumePoints(): Array<ResumePoint & { key: string }> {
  const found: Array<ResumePoint & { key: string }> = []
  for (let i = 0; i < localStorage.length; i++) {
    const key = localStorage.key(i)
    if (!key?.startsWith(RESUME_PREFIX)) continue
    const point = readResume(key.slice(RESUME_PREFIX.length))
    if (point) found.push({ ...point, key: key.slice(RESUME_PREFIX.length) })
  }
  return found.sort((a, b) => b.at - a.at)
}

/** Videos watched to the end (so a show knows which episode comes next). */
const WATCHED_PREFIX = 'tc.watched.'

export function markWatched(key: string | undefined) {
  if (!key) return
  localStorage.removeItem(RESUME_PREFIX + key)
  localStorage.setItem(WATCHED_PREFIX + key, String(Date.now()))
}

export function isWatched(key: string) {
  return localStorage.getItem(WATCHED_PREFIX + key) !== null
}
