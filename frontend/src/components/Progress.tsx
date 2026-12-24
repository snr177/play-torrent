export function ProgressBar({ value, tone = 'accent' }: { value: number | null; tone?: 'accent' | 'muted' | 'done' }) {
  const indeterminate = value == null
  return (
    <div className={`progress ${tone} ${indeterminate ? 'indeterminate' : ''}`}>
      <div className="progress-fill" style={{ width: indeterminate ? undefined : `${Math.min(1, value) * 100}%` }} />
    </div>
  )
}

export function Ring({ value, size = 120 }: { value: number; size?: number }) {
  const stroke = 8
  const radius = (size - stroke) / 2
  const circumference = 2 * Math.PI * radius
  return (
    <svg width={size} height={size} className="ring" viewBox={`0 0 ${size} ${size}`}>
      <defs>
        <linearGradient id="ring-grad" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#ff8a4c" />
          <stop offset="50%" stopColor="#ff5470" />
          <stop offset="100%" stopColor="#c04ee8" />
        </linearGradient>
      </defs>
      <circle cx={size / 2} cy={size / 2} r={radius} className="ring-track" strokeWidth={stroke} />
      <circle
        cx={size / 2}
        cy={size / 2}
        r={radius}
        className="ring-fill"
        strokeWidth={stroke}
        strokeDasharray={circumference}
        strokeDashoffset={circumference * (1 - Math.min(1, value))}
        transform={`rotate(-90 ${size / 2} ${size / 2})`}
      />
    </svg>
  )
}
