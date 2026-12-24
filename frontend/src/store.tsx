import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import type { AppState, Notice } from './types'
import { StoreContext } from './useStore'

let localToastId = -1

export function StoreProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AppState | null>(null)
  const [connected, setConnected] = useState(false)
  const [toasts, setToasts] = useState<Notice[]>([])
  const [magnetDraft, setMagnetDraft] = useState('')
  const seenNotice = useRef<number | null>(null)

  const dismiss = useCallback((id: number) => setToasts((list) => list.filter((t) => t.id !== id)), [])
  const toast = useCallback(
    (kind: Notice['kind'], text: string) => {
      const id = localToastId--
      setToasts((list) => [...list.slice(-3), { id, kind, text, at: Date.now() / 1000 }])
      window.setTimeout(() => dismiss(id), kind === 'error' ? 8000 : 5000)
    },
    [dismiss],
  )

  useEffect(() => {
    let socket: WebSocket | null = null
    let retry: number | undefined
    let stopped = false
    let delay = 500

    const connect = () => {
      const scheme = location.protocol === 'https:' ? 'wss' : 'ws'
      socket = new WebSocket(`${scheme}://${location.host}/api/ws`)
      socket.onopen = () => {
        setConnected(true)
        delay = 500
      }
      socket.onmessage = (event) => {
        const next: AppState = JSON.parse(event.data)
        setState(next)
        // Show notices the server raised since we last looked (not old ones on first load).
        const newest = next.notices.at(-1)?.id ?? 0
        if (seenNotice.current === null) {
          seenNotice.current = newest
        } else if (newest > seenNotice.current) {
          const fresh = next.notices.filter((n) => n.id > (seenNotice.current ?? 0))
          seenNotice.current = newest
          fresh.forEach((n) => toast(n.kind, n.text))
        }
      }
      socket.onclose = () => {
        setConnected(false)
        if (!stopped) {
          retry = window.setTimeout(connect, delay)
          delay = Math.min(delay * 2, 5000)
        }
      }
    }
    connect()
    const ping = window.setInterval(() => socket?.readyState === WebSocket.OPEN && socket.send('ping'), 20000)
    return () => {
      stopped = true
      window.clearTimeout(retry)
      window.clearInterval(ping)
      socket?.close()
    }
  }, [toast])

  return (
    <StoreContext.Provider value={{ state, connected, toasts, toast, dismiss, magnetDraft, setMagnetDraft }}>
      {children}
    </StoreContext.Provider>
  )
}
