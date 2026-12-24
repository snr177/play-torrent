/**
 * Small touches for the whole page, set up once:
 * buttons ripple where they're pressed, and big buttons lean towards the pointer.
 */
const still = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches

export function installEffects() {
  let magnet: HTMLElement | null = null

  window.addEventListener('pointerdown', (e) => {
    const button = (e.target as HTMLElement).closest?.('.btn, .nav-item, .segmented button, .icon-btn') as HTMLElement | null
    if (!button || still()) return
    const rect = button.getBoundingClientRect()
    const ripple = document.createElement('span')
    ripple.className = 'ripple'
    const size = Math.max(rect.width, rect.height) * 2.2
    ripple.style.cssText = `width:${size}px;height:${size}px;left:${e.clientX - rect.left - size / 2}px;top:${e.clientY - rect.top - size / 2}px`
    button.appendChild(ripple)
    ripple.addEventListener('animationend', () => ripple.remove())
  })

  // Magnetic: big buttons follow the pointer a little, then spring back.
  window.addEventListener(
    'pointermove',
    (e) => {
      if (still()) return
      const el = (e.target as HTMLElement).closest?.('.btn.big, .magnetic') as HTMLElement | null
      if (magnet && magnet !== el) {
        magnet.style.removeProperty('--mx')
        magnet.style.removeProperty('--my')
      }
      magnet = el
      if (!el) return
      const rect = el.getBoundingClientRect()
      el.style.setProperty('--mx', `${((e.clientX - rect.left - rect.width / 2) * 0.25).toFixed(1)}px`)
      el.style.setProperty('--my', `${((e.clientY - rect.top - rect.height / 2) * 0.35).toFixed(1)}px`)
    },
    { passive: true },
  )
}

const CONFETTI = ['#ff5c9d', '#41d6a8', '#8b6cff', '#ff9b54', '#ffd23f', '#4cb7ff']

/** A burst of solid confetti from an element (e.g. the Watch Now button). */
export function confetti(from: HTMLElement) {
  if (still()) return
  const rect = from.getBoundingClientRect()
  const layer = document.createElement('div')
  layer.className = 'confetti'
  document.body.appendChild(layer)
  for (let i = 0; i < 28; i++) {
    const bit = document.createElement('i')
    const angle = (Math.PI * 2 * i) / 28 + Math.random() * 0.4
    const distance = 70 + Math.random() * 90
    bit.style.cssText = [
      `left:${rect.left + rect.width / 2}px`,
      `top:${rect.top + rect.height / 2}px`,
      `background:${CONFETTI[i % CONFETTI.length]}`,
      `--x:${Math.cos(angle) * distance}px`,
      `--y:${Math.sin(angle) * distance - 40}px`,
      `--r:${Math.round(Math.random() * 540 - 270)}deg`,
      `border-radius:${i % 3 === 0 ? '50%' : '3px'}`,
      `width:${i % 2 ? 8 : 6}px`,
      `height:${i % 2 ? 8 : 12}px`,
    ].join(';')
    layer.appendChild(bit)
  }
  window.setTimeout(() => layer.remove(), 1100)
}
