import { createContext, useContext } from 'react'
import type { AppState, Notice } from './types'

export interface Store {
  state: AppState | null
  connected: boolean
  toasts: Notice[]
  toast: (kind: Notice['kind'], text: string) => void
  dismiss: (id: number) => void
  magnetDraft: string
  setMagnetDraft: (value: string) => void
}

export const StoreContext = createContext<Store | null>(null)

export function useStore(): Store {
  const store = useContext(StoreContext)
  if (!store) throw new Error('useStore must be used inside StoreProvider')
  return store
}
