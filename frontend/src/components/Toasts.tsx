import { AlertTriangle, CheckCircle2, Info, X } from 'lucide-react'
import { useStore } from '../useStore'

const ICONS = { success: CheckCircle2, error: AlertTriangle, info: Info }

export function Toasts() {
  const { toasts, dismiss } = useStore()
  return (
    <div className="toasts" role="status" aria-live="polite">
      {toasts.map((t) => {
        const Icon = ICONS[t.kind]
        return (
          <div key={t.id} className={`toast ${t.kind}`}>
            <Icon size={18} />
            <span>{t.text}</span>
            <button className="icon-btn" onClick={() => dismiss(t.id)} aria-label="Dismiss">
              <X size={14} />
            </button>
          </div>
        )
      })}
    </div>
  )
}
