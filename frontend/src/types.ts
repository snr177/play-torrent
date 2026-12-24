export type Player = 'browser' | 'vlc'

export interface Torrent {
  key: string
  name: string
  progress: number
  done: number
  total: number
  down: number
  up: number
  eta: number | null
  peers: number
  seeds: number
  leechers: number
  state: string
  paused: boolean
  has_metadata: boolean
  error: string
  temporary: boolean
  save_path: string
  added_at: number
  session: string | null
  /** Started with Watch Now: not shown under Downloads unless asked for. */
  /** A readable title: "Night Harbor · S2 E4" */
  title: string
  from_watch: boolean
}

export type Phase = 'metadata' | 'buffering' | 'ready' | 'ended' | 'failed'

export interface WatchSession {
  id: string
  key: string
  player: Player
  phase: Phase
  buffered: number
  error: string
  file_name: string
  /** A readable title: "Night Harbor · S2 E4" */
  title: string
  file_index: number | null
  size: number | null
  temporary: boolean
  vlc_running: boolean
  stream_url: string | null
  browser_playable: boolean
}

export interface ConvertJob {
  id: string
  source: string
  output: string
  state: 'running' | 'done' | 'failed' | 'cancelled'
  progress: number | null
  error: string
}

export interface Notice {
  id: number
  kind: 'success' | 'error' | 'info'
  text: string
  at: number
}

export interface AppState {
  torrents: Torrent[]
  sessions: WatchSession[]
  convert: ConvertJob | null
  notices: Notice[]
  library_version: number
  system: {
    version: string
    library_dir: string
    library_missing: boolean
    keep_watched: boolean
    stop_sharing: boolean
    vlc: boolean
    ffmpeg: boolean
    platform: 'macos' | 'windows' | 'linux'
    file_manager: string
    folder_picker: boolean
    /** Files can be moved to the Trash (Recycle Bin on Windows). */
    trash: boolean
    trash_name: string
    install: { vlc: string; ffmpeg: string }
    down: number
    up: number
  }
}

/** What a video is, worked out from its file name and folders. */
export interface Media {
  kind: 'movie' | 'episode'
  title: string
  year: number | null
  season: number | null
  episode: number | null
  episode_end: number | null
  quality: string[]
  /** An episode's own name, when the file has it. */
  name: string
  /** The same for every episode of one show. */
  group: string
  label: string
}

export interface Video {
  id: string
  name: string
  title: string
  media: Media
  folder: string
  /** The folder directly inside the library holding this video ("" at the top). */
  top_folder: string
  size: number
  modified: number
  thumbnail: string | null
  url: string
  browser_playable: boolean
}

export interface TorrentVideo {
  index: number
  path: string
  size: number
  progress: number
}

export interface SoundTrack {
  index: number
  codec: string
  channels: number | null
  language: string | null
  title: string | null
}

/** What's inside a video, and whether the browser needs it converted. */
export interface ProbeInfo {
  known: boolean
  duration: number | null
  video: string | null
  audio: SoundTrack[]
  needs_compat: boolean
  reason: string
  ffmpeg: boolean
  compat_url: string
}

export interface SubtitleTrack {
  id: string
  label: string
  language: string | null
}
