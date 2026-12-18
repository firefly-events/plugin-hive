import React, { useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import * as fx from './effects.jsx'
import './gallery.css'

const studies = [
  ['Dark-mode wipe', fx.ThemeWipe, 'Switch theme'],
  ['Number odometer', fx.Odometer, 'Roll digits'],
  ['Text decode', fx.Decode, 'Decode'],
  ['Drag lift', fx.Lift, 'Lift row'],
  ['Avatar fan-out', fx.Fan, 'Show team'],
  ['Toast stack', fx.Toasts, 'Expand'],
  ['Swipe actions', fx.Swipe, 'Reveal action'],
  ['Checkmark draw', fx.Check, 'Confirm'],
  ['Carousel depth', fx.Depth, 'Focus center'],
  ['Delete collapse', fx.Collapse, 'Remove row'],
  ['Exploded view', fx.Exploded],
  ['Liquid distortion', fx.Liquid],
  ['Particle portrait', fx.Portrait],
  ['Spiral gallery', fx.Spiral],
  ['ASCII art', fx.Ascii],
]
const preference = matchMedia('(prefers-reduced-motion: reduce)')

function Study({ study: [name, Effect, label], index, still }) {
  const box = useRef(null)
  const start = useRef(null)
  const [active, setActive] = useState(false)
  const [scroll, setScroll] = useState(0)
  const [manual, setManual] = useState(null)
  const gesture = Effect === fx.Swipe || Effect === fx.Lift
  const replay = Effect === fx.Decode || Effect === fx.Odometer
  const [run, setRun] = useState(0)
  useEffect(() => {
    if (label || still || manual !== null) return
    const update = () => {
      const { top, height } = box.current.getBoundingClientRect()
      setScroll(Math.round(Math.max(0, Math.min(1, (innerHeight - top) / (innerHeight + height))) * 100))
    }
    update()
    window.addEventListener('scroll', update, { passive: true })
    window.addEventListener('resize', update)
    return () => {
      window.removeEventListener('scroll', update)
      window.removeEventListener('resize', update)
    }
  }, [label, still, manual])
  const progress = still ? 100 : (manual ?? scroll)
  return (
    <article ref={box}>
      <header>
        <small>{String(index + 1).padStart(2, '0')}</small>
        <h3>{name}</h3>
      </header>
      <div
        aria-hidden="true"
        className={'mv' + (active ? ' on' : '')}
        style={{ touchAction: gesture ? 'pan-y' : 'auto' }}
        onPointerDown={(event) => {
          if (!gesture) return
          start.current = event.clientX
          event.currentTarget.setPointerCapture(event.pointerId)
          if (Effect === fx.Lift) setActive(true)
        }}
        onPointerUp={(event) => {
          if (Effect === fx.Lift) setActive(false)
          if (Effect === fx.Swipe && start.current !== null && Math.abs(event.clientX - start.current) > 22)
            setActive(event.clientX < start.current)
          start.current = null
        }}
        onPointerCancel={() => {
          start.current = null
          setActive(false)
        }}
      >
        <Effect key={run} active={active} progress={progress / 100} />
      </div>
      <footer>
        {label ? (
          <button
            aria-pressed={replay ? undefined : active}
            onClick={() => {
              if (replay) setRun(run + 1)
              setActive(replay || !active)
            }}
          >
            {label}
          </button>
        ) : still ? (
          <span>Still view</span>
        ) : (
          <>
            <input
              aria-label={name + ' progress'}
              type="range"
              value={progress}
              onChange={(e) => setManual(+e.target.value)}
            />
            <button disabled={manual === null} onClick={() => setManual(null)}>
              Scroll
            </button>
          </>
        )}
      </footer>
    </article>
  )
}

function Hint({ still, quiet, children }) {
  return (
    <p className="hint">
      <span style={{ visibility: still ? 'hidden' : 'visible' }}>{children}</span>
      <span style={{ visibility: still ? 'visible' : 'hidden' }}>{quiet}</span>
    </p>
  )
}

function Gallery() {
  const [still, setStill] = useState(preference.matches)
  useEffect(() => {
    const sync = () => setStill(preference.matches)
    preference.addEventListener('change', sync)
    return () => preference.removeEventListener('change', sync)
  }, [])
  return (
    <main>
      <small>FIELD GUIDE　 /　 01—15</small>
      <h1>
        Motion <em>vocabulary</em>
      </h1>
      <Hint still={still} quiet="Reduced motion is on. Controls switch between still states.">
        Try each transition. Hold the list to lift a row or swipe left to reveal an action.
      </Hint>
      {['Interface transitions', 'Scroll & spatial effects'].map((title, group) => (
        <section key={title}>
          <h2>{title}</h2>
          {group === 1 && (
            <Hint still={still} quiet="Showing the finished compositions.">
              Scroll to explore, or drag a slider. Select Scroll to follow the page again.
            </Hint>
          )}
          <div className="grid">
            {studies.map(
              (study, index) =>
                Number(index >= 10) === group && <Study key={study[0]} {...{ study, index, still }} />,
            )}
          </div>
        </section>
      ))}
    </main>
  )
}
createRoot(document.getElementById('root')).render(<Gallery />)
