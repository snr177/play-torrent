/**
 * Plays a converted (FFmpeg) stream through Media Source Extensions.
 *
 * A converted stream can only start at a key frame, and a plain <video src> can't seek in it at all.
 * Here the player feeds the stream to the browser itself: the server says where the stream really
 * starts (X-Stream-Start), so every piece lands at its true time in the video. Sound and picture come
 * from the same point (they can't drift apart), subtitles line up with the clock, jumps within what has
 * arrived are instant, and a jump further away starts a new stream and lands on the exact second asked.
 */
const AHEAD = 60 // seconds to keep loaded ahead of the playhead
const BEHIND = 20 // seconds to keep behind it (the rest is dropped: browsers cap the memory)

function mimeFor(videoCodec: string | null | undefined, sound: boolean) {
  const picture = videoCodec === 'hevc' ? 'hvc1.1.6.L153.B0' : 'avc1.640033' // HEVC is copied; everything else is H.264
  return `video/mp4; codecs="${picture}${sound ? ', mp4a.40.2' : ''}"`
}

export function compatSupported(videoCodec: string | null | undefined) {
  return typeof MediaSource !== 'undefined' && MediaSource.isTypeSupported(mimeFor(videoCodec, true))
}

export class CompatFeed {
  private source = new MediaSource()
  private buffer: SourceBuffer | null = null
  private ready: Promise<void>
  private abort: AbortController | null = null
  private target: number | null = null // where we're heading while a new stream loads
  private generation = 0
  private objectUrl: string
  private video: HTMLVideoElement
  private url: (start: number) => string
  private onFatal: (network: boolean) => void

  constructor(
    video: HTMLVideoElement,
    url: (start: number) => string,
    info: { duration: number | null; video: string | null; audio: unknown[] },
    onFatal: (network: boolean) => void,
  ) {
    this.video = video
    this.url = url
    this.onFatal = onFatal
    this.objectUrl = URL.createObjectURL(this.source)
    video.src = this.objectUrl
    this.ready = new Promise((resolve) => {
      this.source.addEventListener('sourceopen', () => {
        if (info.duration) this.source.duration = info.duration
        this.buffer = this.source.addSourceBuffer(mimeFor(info.video, info.audio.length > 0))
        this.buffer.mode = 'segments'
        resolve()
      }, { once: true })
    })
  }

  /** The position the viewer is at, or heading to while a jump loads. */
  position() {
    return this.target ?? this.video.currentTime
  }

  /** Go to t: instantly if it has arrived, otherwise by starting a new stream there. */
  seek(t: number) {
    if (this.has(t)) {
      this.target = null
      this.video.currentTime = t
      return
    }
    void this.load(t)
  }

  destroy() {
    this.generation++
    this.abort?.abort()
    URL.revokeObjectURL(this.objectUrl)
  }

  private has(t: number) {
    const ranges = this.buffer?.buffered
    if (!ranges) return false
    for (let i = 0; i < ranges.length; i++) {
      if (t >= ranges.start(i) && t <= ranges.end(i) - 0.5) return true
    }
    return false
  }

  private ahead() {
    const ranges = this.buffer?.buffered
    const now = this.video.currentTime
    if (!ranges) return 0
    for (let i = 0; i < ranges.length; i++) {
      if (now >= ranges.start(i) - 0.5 && now <= ranges.end(i)) return ranges.end(i) - now
    }
    return 0
  }

  private settle() {
    const buffer = this.buffer!
    if (!buffer.updating) return Promise.resolve()
    return new Promise<void>((resolve) => buffer.addEventListener('updateend', () => resolve(), { once: true }))
  }

  private async remove(start: number, end: number) {
    if (end <= start) return
    await this.settle()
    this.buffer!.remove(start, end)
    await this.settle()
  }

  private async append(data: Uint8Array) {
    const buffer = this.buffer!
    for (let attempt = 0; ; attempt++) {
      await this.settle()
      try {
        buffer.appendBuffer(data as Uint8Array<ArrayBuffer>)
        await this.settle()
        return
      } catch (e) {
        // Full: drop what's behind the playhead and try again.
        if ((e as DOMException).name !== 'QuotaExceededError' || attempt > 3) throw e
        await this.remove(0, Math.max(0, this.video.currentTime - 5))
        await new Promise((r) => setTimeout(r, 500))
      }
    }
  }

  async load(t: number) {
    const generation = ++this.generation
    this.target = t
    this.abort?.abort()
    const abort = (this.abort = new AbortController())
    await this.ready
    if (generation !== this.generation) return
    const buffer = this.buffer!
    try {
      await this.settle()
      if (this.source.readyState === 'open') buffer.abort() // forget the half-read piece of the old stream
      const old = buffer.buffered // the new stream has its own start; don't mix the two
      if (old.length) await this.remove(old.start(0), old.end(old.length - 1))
      if (generation !== this.generation) return

      const response = await fetch(this.url(t), { signal: abort.signal })
      if (!response.ok || !response.body) throw new TypeError(`stream failed (${response.status})`)
      buffer.timestampOffset = Number(response.headers.get('X-Stream-Start') ?? t)
      const reader = response.body.getReader()
      let placed = false
      for (;;) {
        const { done, value } = await reader.read()
        if (generation !== this.generation) return reader.cancel()
        if (done) break
        await this.append(value)
        if (!placed && this.has(t)) {
          placed = true
          this.target = null
          this.video.currentTime = t // the stream starts at the key frame before t; land on t itself
        }
        // Don't run far ahead of the viewer, and let go of what's long behind.
        const ranges = buffer.buffered
        if (ranges.length && this.video.currentTime - BEHIND > ranges.start(0) + 5) await this.remove(ranges.start(0), this.video.currentTime - BEHIND)
        while (this.ahead() > AHEAD && generation === this.generation) await new Promise((r) => setTimeout(r, 400))
      }
      if (!placed) {
        this.target = null
        this.video.currentTime = t
      }
      if (generation === this.generation && this.source.readyState === 'open') this.source.endOfStream()
    } catch (e) {
      if (generation !== this.generation || abort.signal.aborted) return
      this.onFatal(e instanceof TypeError)
    }
  }
}
