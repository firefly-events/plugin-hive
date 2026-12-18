import React, { useId } from 'react'
import './effects.css'

const items = (n, render) => Array.from({ length: n }, (_, i) => render(i))

export function ThemeWipe({ active }) {
  return (
    <div className="mv-theme">
      <b>Daylight</b>
      <b>Midnight</b>
      <i>{active ? '☾' : '☀'}</i>
    </div>
  )
}

export function Odometer({ value = 482 }) {
  return (
    <strong className="mv-number">
      {[...String(value)].map((c, i) =>
        /\d/.test(c) ? (
          <span key={i} style={{ '--travel': Number(c) * 100 + '%' }}>
            <i aria-hidden="true">
              {items(+c, (n) => (
                <b key={n}>{n}</b>
              ))}
            </i>
            {c}
          </span>
        ) : (
          c
        ),
      )}
    </strong>
  )
}

export function Decode({ text = 'SIGNAL' }) {
  return (
    <strong className="mv-decode">
      {[...text].map((c, i) => (
        <span key={i} style={{ animationDelay: i * 55 + 'ms' }}>
          {c}
          <i aria-hidden="true" style={{ animationDelay: i * 55 + 'ms' }}>
            {'#X7%Q3'[i % 6]}
          </i>
        </span>
      ))}
    </strong>
  )
}

export function Lift() {
  return (
    <div className="mv-list mv-lift">
      <b>01　Canvas</b>
      <b>02　Texture　⠿</b>
      <b>03　Light</b>
    </div>
  )
}

export function Fan({ names = ['AL', 'IO', 'QU', 'TE'] }) {
  return (
    <div className="mv-fan">
      {names.map((name, i) => (
        <b key={name} style={{ '--x': i - (names.length - 1) / 2 }}>
          {name}
        </b>
      ))}
    </div>
  )
}

export function Toasts() {
  return (
    <div className="mv-list mv-toasts">
      <b>Upload complete</b>
      <b>Draft saved</b>
      <b>Invite sent</b>
    </div>
  )
}

export function Swipe() {
  return (
    <div className="mv-swipe">
      <b>Archive</b>
      <span>Sketch 04　←</span>
    </div>
  )
}

export function Check() {
  return (
    <svg className="mv-check" viewBox="0 0 100 100">
      <circle cx="50" cy="50" r="48" fill="currentColor" />
      <path d="M24 52 L43 70 L76 32" fill="none" stroke="white" strokeWidth="8" pathLength="1" />
    </svg>
  )
}

export function Depth() {
  return (
    <div className="mv-depth">
      {['A', 'B', 'C'].map((letter) => (
        <b key={letter}>{letter}</b>
      ))}
    </div>
  )
}

export function Collapse() {
  return (
    <div className="mv-list mv-delete">
      <b>01　Canvas</b>
      <b>02　Texture　×</b>
      <b>03　Light</b>
    </div>
  )
}

export function Exploded({ progress }) {
  return (
    <div className="mv-layers">
      {items(3, (i) => (
        <b
          key={i}
          style={{
            transform: 'translateY(' + (1 - i) * (7 + progress * 37) + 'px) rotateX(60deg) rotateZ(45deg)',
          }}
        />
      ))}
    </div>
  )
}

export function Liquid({ progress }) {
  const id = useId()
  return (
    <svg viewBox="0 0 240 160" width="240">
      <filter id={id} x="-50%" y="-50%" width="200%" height="200%">
        <feTurbulence baseFrequency=".017" numOctaves="2" result="noise" />
        <feDisplacementMap
          in="SourceGraphic"
          in2="noise"
          scale={90 * Math.sin(progress * Math.PI)}
          xChannelSelector="R"
          yChannelSelector="G"
        />
      </filter>
      <g filter={'url(#' + id + ')'} fill="none" stroke="currentColor" strokeWidth="8">
        {items(3, (i) => (
          <circle key={i} cx="120" cy="80" r={24 + 15 * i} />
        ))}
      </g>
    </svg>
  )
}

// A small procedural portrait. Sample the silhouette, leaving holes for the features.
function ink(x, y) {
  const eye = Math.hypot(Math.abs(x) - 0.31, y + 0.1) < 0.12
  const smile = Math.abs(y - 0.46 + 1.3 * x * x) < 0.055 && Math.abs(x) < 0.38
  return x * x * 1.6 + y * y < 0.94 && !eye && !smile ? 0.65 + 0.25 * x - 0.1 * y : 0
}

export function Portrait({ progress }) {
  return (
    <svg width="164" viewBox="-85 -85 170 170">
      {items(41 * 41, (i) => {
        const x = (i % 41) - 20,
          y = Math.floor(i / 41) - 20
        const shade = ink(x / 20, y / 20)
        const drift = (1 - progress) * 78
        return shade ? (
          <circle
            key={i}
            fill="currentColor"
            r={shade * 2}
            cx={x * 3.8 + drift * Math.cos(i)}
            cy={y * 3.8 + drift * Math.sin(i)}
          />
        ) : null
      })}
    </svg>
  )
}

export function Spiral({ progress }) {
  return (
    <div className="mv-spiral">
      {items(8, (i) => {
        const angle = i * 0.99 + progress * Math.PI
        const radius = 22 + i * 10
        return (
          <b
            key={i}
            style={{
              transform:
                'translate3d(' +
                radius * Math.cos(angle) +
                'px,' +
                radius * 0.65 * Math.sin(angle) +
                'px,' +
                (i - 4) * 40 +
                'px) rotate(' +
                angle +
                'rad)',
            }}
          >
            {i + 1}
          </b>
        )
      })}
    </div>
  )
}

export function Ascii({ progress }) {
  return (
    <pre className="mv-ascii">
      {items(19, (y) =>
        items(37, (x) => {
          const shade = ink(x / 18 - 1, y / 9 - 1)
          return ' .:+=#@'[Math.round(6 * shade * progress)]
        }).join(''),
      ).join('\n')}
    </pre>
  )
}
