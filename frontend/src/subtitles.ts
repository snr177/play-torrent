/** WebVTT reading for the player's own subtitle display. */
export interface Cue {
  start: number
  end: number
  text: string
}

function seconds(stamp: string): number {
  const parts = stamp.trim().replace(',', '.').split(':').map(Number)
  if (parts.some((n) => Number.isNaN(n))) return NaN
  return parts.reduce((total, n) => total * 60 + n, 0)
}

const ENTITIES: Record<string, string> = { '&amp;': '&', '&lt;': '<', '&gt;': '>', '&nbsp;': ' ', '&quot;': '"', '&#39;': "'" }

function clean(line: string): string {
  return line
    .replace(/<[^>]+>/g, '') // <i>, <b>, <c.color>, timestamps
    .replace(/\{\\[^}]*\}/g, '') // leftover ASS styling like {\an8}
    .replace(/&(amp|lt|gt|nbsp|quot|#39);/g, (m) => ENTITIES[m] ?? m)
    .trim()
}

export function parseVtt(text: string): Cue[] {
  const cues: Cue[] = []
  for (const block of text.replace(/\r\n?/g, '\n').split(/\n{2,}/)) {
    const lines = block.split('\n')
    const timing = lines.findIndex((l) => l.includes('-->'))
    if (timing < 0) continue
    const [from, rest] = lines[timing].split('-->')
    const start = seconds(from)
    const end = seconds(rest.trim().split(/\s+/)[0])
    const body = lines.slice(timing + 1).map(clean).filter(Boolean).join('\n')
    if (!Number.isNaN(start) && !Number.isNaN(end) && body) cues.push({ start, end, text: body })
  }
  return cues.sort((a, b) => a.start - b.start)
}

/** The text on screen at time t (overlapping cues are stacked). */
export function cueAt(cues: Cue[], t: number): string {
  let lo = 0
  let hi = cues.length
  while (lo < hi) {
    const mid = (lo + hi) >> 1
    if (cues[mid].start <= t) lo = mid + 1
    else hi = mid
  }
  const shown: string[] = []
  for (let i = lo - 1; i >= 0 && i >= lo - 8; i--) {
    if (cues[i].end > t) shown.unshift(cues[i].text)
  }
  return shown.join('\n')
}
