import type { Player, ProbeInfo, SubtitleTrack, Torrent, TorrentVideo, Video, WatchSession } from './types'

export class ApiError extends Error {}

async function request<T>(method: string, path: string, body?: unknown, raw?: BodyInit): Promise<T> {
  const headers: Record<string, string> = { 'X-MTL-Client': '1' }
  let payload: BodyInit | undefined = raw
  if (body !== undefined) {
    headers['Content-Type'] = 'application/json'
    payload = JSON.stringify(body)
  } else if (raw !== undefined) {
    headers['Content-Type'] = 'application/x-bittorrent'
  }
  const response = await fetch(path, { method, headers, body: payload })
  const text = await response.text()
  let data = null
  try {
    data = text ? JSON.parse(text) : null
  } catch {
    // Not JSON (e.g. a plain "Internal Server Error"): handled below.
  }
  if (!response.ok) {
    const detail = data?.detail
    throw new ApiError(typeof detail === 'string' ? detail : 'Something went wrong. Please try again.')
  }
  return data as T
}

async function text(path: string): Promise<string> {
  const response = await fetch(path, { headers: { 'X-MTL-Client': '1' } })
  if (!response.ok) throw new ApiError(`HTTP ${response.status}`)
  return response.text()
}

export const api = {
  watch: (body: { magnet?: string; key?: string; file_index?: number; player: Player }) =>
    request<WatchSession>('POST', '/api/watch', body),
  session: (id: string) => request<WatchSession>('GET', `/api/watch/${id}`),
  probeSession: (id: string) => request<ProbeInfo>('GET', `/api/watch/${id}/probe`),
  sessionSubtitles: (id: string) => request<SubtitleTrack[]>('GET', `/api/watch/${id}/subtitles`),
  sessionSubtitle: (id: string, sub: string) => text(`/api/watch/${id}/subtitles/${sub}`),
  watchAlive: (id: string) => request('POST', `/api/watch/${id}/alive`),
  openInVlc: (id: string) => request('POST', `/api/watch/${id}/vlc`),
  stopWatching: (id: string, keep = false) => request('DELETE', `/api/watch/${id}?keep=${keep}`),

  addMagnet: (magnet: string) => request<{ key: string }>('POST', '/api/torrents/magnet', { magnet }),
  addTorrentFile: (file: File) => request<{ key: string; name: string }>('POST', '/api/torrents/file', undefined, file),
  pause: (key: string) => request('POST', `/api/torrents/${key}/pause`),
  resume: (key: string) => request('POST', `/api/torrents/${key}/resume`),
  remove: (key: string, deleteFiles: boolean, trash = false) =>
    request('DELETE', `/api/torrents/${key}?delete_files=${deleteFiles}&trash=${trash}`),
  reveal: (key: string) => request('POST', `/api/torrents/${key}/reveal`),
  videos: (key: string) => request<TorrentVideo[]>('GET', `/api/torrents/${key}/videos`),

  library: (refresh = false) => request<{ version: number; videos: Video[] }>('GET', `/api/library?refresh=${refresh}`),
  probeLibrary: (id: string) => request<ProbeInfo>('GET', `/api/library/${id}/probe`),
  librarySubtitles: (id: string) => request<SubtitleTrack[]>('GET', `/api/library/${id}/subtitles`),
  librarySubtitle: (id: string, sub: string) => text(`/api/library/${id}/subtitles/${sub}`),
  libraryVlc: (id: string) => request('POST', `/api/library/${id}/vlc`),
  libraryReveal: (id: string) => request('POST', `/api/library/${id}/reveal`),
  deleteVideos: (ids: string[], trash: boolean, wholeFolder: boolean) =>
    request<{ removed: number }>('POST', '/api/library/delete', { ids, trash, whole_folder: wholeFolder }),
  convert: (id: string, format: 'mp4' | 'mkv', highQuality: boolean) =>
    request('POST', '/api/convert', { id, format, high_quality: highQuality }),
  cancelConvert: () => request('DELETE', '/api/convert'),
  convertSubtitle: async (file: File, ext: string) => {
    const response = await fetch(`/api/subtitles/convert?ext=${ext}`, { method: 'POST', headers: { 'X-MTL-Client': '1', 'Content-Type': 'application/octet-stream' }, body: file })
    if (!response.ok) {
      const detail = await response.json().then((d) => d.detail, () => null)
      throw new ApiError(typeof detail === 'string' ? detail : "Couldn't read that subtitle file.")
    }
    return response.text()
  },

  updateSettings: (changes: { library_dir?: string; keep_watched?: boolean; stop_sharing?: boolean }) =>
    request<{ library_dir: string; keep_watched: boolean; stop_sharing: boolean }>('PUT', '/api/settings', changes),
  chooseLibrary: () => request<{ library_dir: string | null; available: boolean }>('POST', '/api/settings/choose-library'),
}

export type { Torrent }
