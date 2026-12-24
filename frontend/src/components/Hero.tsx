import { useEffect, useRef } from 'react'
import type { MouseEvent } from 'react'

/** Restart a CSS animation on an element (the class is removed, then added on the next frame). */
function replay(el: Element, className: string) {
  el.classList.remove(className)
  void (el as HTMLElement).offsetWidth
  el.classList.add(className)
}

function Word({ text, start }: { text: string; start: number }) {
  return (
    <span className="hl-word">
      {[...text].map((ch, i) => (
        <span key={i} className="hl-ch" style={{ ['--d' as string]: start + i }}>{ch}</span>
      ))}
    </span>
  )
}

/** "What are we watching tonight?" in Chewy: letters hop and change colour under the pointer, and flip when clicked. */
export function Headline() {
  const onClick = (e: MouseEvent) => {
    const letter = (e.target as HTMLElement).closest('.hl-ch')
    if (letter) replay(letter, 'flip')
  }
  return (
    <h1 className="headline" aria-label="What are we watching tonight?" onClick={onClick}>
      <span aria-hidden>
        <Word text="What" start={0} /> <Word text="are" start={4} /> <Word text="we" start={7} />{' '}
        <span className="hl-accent">
          <Word text="watching" start={9} />
          <svg className="squiggle" viewBox="0 0 300 24" preserveAspectRatio="none">
            <path d="M4 15 C 30 3, 52 3, 76 13 S 126 23, 150 12 S 200 2, 226 12 S 276 22, 296 8" />
          </svg>
        </span>
        <br />
        <Word text="tonight?" start={17} />
      </span>
    </h1>
  )
}

const COLORS = ['var(--pink)', 'var(--mint)', 'var(--violet)', 'var(--peach)', 'var(--yellow)', 'var(--sky)']

/** Flat, solid shapes beside the headline: they drift with the pointer, and pop and change colour when clicked. */
export function Shapes() {
  const box = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const el = box.current
    if (!el || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    let frame = 0
    const onMove = (e: PointerEvent) => {
      cancelAnimationFrame(frame)
      frame = requestAnimationFrame(() => {
        const rect = el.getBoundingClientRect()
        const x = (e.clientX - (rect.left + rect.width / 2)) / window.innerWidth
        const y = (e.clientY - (rect.top + rect.height / 2)) / window.innerHeight
        el.style.setProperty('--px', x.toFixed(3))
        el.style.setProperty('--py', y.toFixed(3))
      })
    }
    window.addEventListener('pointermove', onMove, { passive: true })
    return () => {
      cancelAnimationFrame(frame)
      window.removeEventListener('pointermove', onMove)
    }
  }, [])

  const poke = (e: MouseEvent<HTMLSpanElement>) => {
    const shape = e.currentTarget
    const next = (Number(shape.dataset.c ?? 0) + 1) % COLORS.length
    shape.dataset.c = String(next)
    shape.style.setProperty('--fill', COLORS[next])
    replay(shape, 'pop')
  }

  return (
    <div ref={box} className="shapes" aria-hidden>
      <span className="shape s-circle" style={{ ['--depth' as string]: 40 }} onClick={poke} />
      <span className="shape s-pill" style={{ ['--depth' as string]: -30 }} onClick={poke} />
      <span className="shape s-half" style={{ ['--depth' as string]: 24 }} onClick={poke} />
      <span className="shape s-ring" style={{ ['--depth' as string]: -46 }} onClick={poke} />
      <span className="shape s-star" style={{ ['--depth' as string]: 60 }} onClick={poke}>
        <svg viewBox="0 0 100 100"><path d="M50 4 L61 37 L96 37 L68 58 L78 92 L50 72 L22 92 L32 58 L4 37 L39 37 Z" /></svg>
      </span>
      <span className="shape s-dots" style={{ ['--depth' as string]: 18 }} onClick={poke} />
      <span className="shape s-play" style={{ ['--depth' as string]: 10 }} onClick={poke}>
        <svg viewBox="0 0 100 100"><path d="M34 22 Q 28 18 28 26 L 28 74 Q 28 82 34 78 L 76 54 Q 82 50 76 46 Z" /></svg>
      </span>
    </div>
  )
}
