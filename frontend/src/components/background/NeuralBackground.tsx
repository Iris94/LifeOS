import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import Particles, { ParticlesProvider } from '@tsparticles/react'
import { loadLinksPreset } from '@tsparticles/preset-links'
import type { Container, Engine, ISourceOptions } from '@tsparticles/engine'
import { useDayPhase } from '@/hooks/useDayPhase'
import { useReducedMotion } from '@/hooks/useReducedMotion'

interface NeuralBackgroundProps {
  density?: number
  paused?: boolean
}

interface ParticleColors {
  line: string
  node: string
}

const LINK_DISTANCE = 160

function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value))
}

function readCssColor(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim()
}

function readColors(): ParticleColors {
  return {
    line: readCssColor('--net-line'),
    node: readCssColor('--net-node'),
  }
}

/** Stable registrar: ParticlesProvider requires the init callback identity to never change. */
async function initParticles(engine: Engine): Promise<void> {
  await loadLinksPreset(engine)
}

/**
 * Neural network background powered by the tsParticles links preset.
 * Colours come from the design tokens (--net-line / --net-node); the tokens
 * carry their own alpha, so link/paint opacity stays at 1 and the rendered
 * colour matches the palette exactly. Colours are reloaded when the phase
 * flips. Reduced-motion renders a static frame (speed 0, no interaction).
 */
export function NeuralBackground({ density = 1, paused = false }: NeuralBackgroundProps) {
  const reducedMotion = useReducedMotion()
  const { phase } = useDayPhase()
  const containerRef = useRef<Container | null>(null)
  const pausedRef = useRef(paused)
  const [colors, setColors] = useState<ParticleColors>(() => readColors())

  useEffect(() => {
    pausedRef.current = paused
    const container = containerRef.current
    if (!container || container.destroyed) return
    if (paused) container.pause()
    else container.play()
  }, [paused])

  // Re-read token colours when the phase flips. The CSS palette crossfades
  // over 2s (unless reduced-motion disables it), so read after the
  // transition settles instead of catching the still-old starting values.
  useEffect(() => {
    const timer = window.setTimeout(
      () => {
        setColors((prev) => {
          const next = readColors()
          return prev.line === next.line && prev.node === next.node ? prev : next
        })
      },
      reducedMotion ? 0 : 2100,
    )
    return () => window.clearTimeout(timer)
  }, [phase, reducedMotion])

  const initial = useMemo(() => {
    const width = window.innerWidth
    const height = window.innerHeight
    const isMobile = width < 768
    const lowCore = (navigator.hardwareConcurrency ?? 8) <= 4
    // 25 % fewer than the first network: same look, less work per frame.
    let count = Math.round(clamp((width * height) / 13333, 38, 128) * density)
    if (isMobile) count = Math.min(count, 60)
    if (lowCore) count = Math.round(count * 0.7)
    return { count, fpsLimit: isMobile || lowCore ? 30 : 60 }
    // Window size is sampled once at mount; resizing is handled by the engine.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [density])

  const options: ISourceOptions = useMemo(
    () => ({
      preset: 'links',
      fullScreen: { enable: false },
      background: { color: { value: 'transparent' }, opacity: 0 },
      fpsLimit: initial.fpsLimit,
      detectRetina: true,
      particles: {
        number: {
          value: initial.count,
          density: { enable: false, width: 0, height: 0 },
        },
        shape: { type: 'circle' },
        size: { value: { min: 1.1, max: 2.3 } },
        paint: {
          fill: { color: { value: colors.node }, opacity: 1 },
        },
        links: {
          enable: true,
          distance: LINK_DISTANCE,
          opacity: 1,
          width: 1,
          color: colors.line,
          triangles: { enable: false },
        },
        move: {
          enable: true,
          speed: reducedMotion ? 0 : { min: 0.1, max: 0.3 },
          random: true,
          straight: false,
          outModes: { default: 'bounce' },
        },
      },
      interactivity: {
        detectsOn: 'window',
        events: {
          onHover: { enable: !reducedMotion, mode: 'grab' },
          onClick: { enable: false },
          resize: true,
        },
        modes: {
          grab: { distance: LINK_DISTANCE, links: { opacity: 1 } },
        },
      },
    }),
    [colors, initial, reducedMotion],
  )

  const particlesLoaded = useCallback((container?: Container) => {
    containerRef.current = container ?? null
    if (container && pausedRef.current) container.pause()
  }, [])

  return (
    <div aria-hidden="true" className="pointer-events-none fixed inset-0">
      <ParticlesProvider init={initParticles}>
        <Particles
          id="lifeos-neural"
          className="h-full w-full"
          options={options}
          particlesLoaded={particlesLoaded}
        />
      </ParticlesProvider>
    </div>
  )
}
