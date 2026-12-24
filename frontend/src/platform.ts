import type { AppState } from './types'

type System = AppState['system'] | undefined

const guessMac = typeof navigator !== 'undefined' && /Mac/i.test(navigator.platform || navigator.userAgent)

/** Labels that depend on the computer the server runs on. */
export const pasteKey = (system: System) => ((system ? system.platform === 'macos' : guessMac) ? '⌘V' : 'Ctrl+V')
export const showInLabel = (system: System) => `Show in ${system?.file_manager ?? 'folder'}`
export const vlcHint = (system: System) => system?.install.vlc ?? 'install VLC from videolan.org'
export const ffmpegHint = (system: System) => system?.install.ffmpeg ?? 'install FFmpeg from ffmpeg.org'
