// Mapa dos pontos de `tool.display`. Carregado sob demanda (React.lazy) para o MapLibre ficar fora
// do pacote principal. Segue o tema claro ou escuro da página.
import { useEffect, useRef } from 'react'
import maplibregl from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import type { MapPoint } from '../api/events'
import { MAPTILER_API_KEY } from '../config'

// Centro usado quando não há pontos: Rio de Janeiro (longitude, latitude).
const DEFAULT_CENTER: [number, number] = [-43.1729, -22.9068]

/** Diz se a página está no tema escuro (`data-theme="dark"` no elemento raiz). */
function isDark() {
  return document.documentElement.dataset.theme === 'dark'
}

/**
 * Devolve a URL do estilo do mapa: MapTiler quando há chave; senão OpenFreeMap (gratuito, sem chave).
 * @param dark Usa a variante escura; por padrão, segue o tema atual da página.
 */
export function mapStyleUrl(dark = isDark()): string {
  if (MAPTILER_API_KEY) {
    const id = dark ? 'streets-v2-dark' : 'streets-v2'
    return `https://api.maptiler.com/maps/${id}/style.json?key=${encodeURIComponent(MAPTILER_API_KEY)}`
  }
  return `https://tiles.openfreemap.org/styles/${dark ? 'dark' : 'liberty'}`
}

/** Devolve o ponto como `[longitude, latitude]`, a ordem que o MapLibre espera. */
function lngLat(p: MapPoint): [number, number] {
  return [(p.lon ?? p.lng) as number, p.lat]
}

/**
 * Mapa com um marcador por ponto e, abaixo, um botão por ponto com rótulo que voa até ele.
 * Com mais de um ponto, enquadra todos (zoom máximo 15). Se o navegador não abrir o mapa, mostra um aviso em texto.
 * @param points Pontos já validados (ver validPoints em ToolDisplay.tsx).
 * @param height Altura do mapa em pixels.
 */
export default function MapView({ points, height = 280 }: { points: MapPoint[]; height?: number }) {
  const containerRef = useRef<HTMLDivElement>(null)
  const mapRef = useRef<maplibregl.Map | null>(null)

  useEffect(() => {
    const container = containerRef.current
    if (!container) return
    let map: maplibregl.Map
    try {
      map = new maplibregl.Map({
        container,
        style: mapStyleUrl(),
        center: points.length ? lngLat(points[0]) : DEFAULT_CENTER,
        zoom: 12,
        attributionControl: { compact: true },
        cooperativeGestures: true, // page scroll on mobile does not hijack the map
      })
    } catch {
      container.textContent = 'Não foi possível abrir o mapa neste navegador.'
      return
    }
    mapRef.current = map
    map.addControl(new maplibregl.NavigationControl(), 'top-right')

    const markers = points.map((p) => {
      const marker = new maplibregl.Marker({ color: getComputedStyle(container).getPropertyValue('--accent').trim() || undefined })
        .setLngLat(lngLat(p))
      if (p.label || p.description) {
        // Monta o balão com nós de texto do DOM (nunca HTML vindo dos dados da ferramenta).
        const el = document.createElement('div')
        el.style.color = '#1c1c1a'
        if (p.label) {
          const b = document.createElement('strong')
          b.textContent = p.label
          el.appendChild(b)
        }
        if (p.description) {
          const d = document.createElement('div')
          d.textContent = p.description
          el.appendChild(d)
        }
        marker.setPopup(new maplibregl.Popup({ offset: 24, maxWidth: '260px' }).setDOMContent(el))
      }
      return marker.addTo(map)
    })

    if (points.length > 1) {
      const bounds = new maplibregl.LngLatBounds()
      points.forEach((p) => bounds.extend(lngLat(p)))
      map.fitBounds(bounds, { padding: 40, maxZoom: 15, duration: 0 })
    }

    // Troca o estilo do mapa quando o tema da página muda.
    const observer = new MutationObserver(() => map.setStyle(mapStyleUrl()))
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] })

    return () => {
      observer.disconnect()
      markers.forEach((m) => m.remove())
      map.remove()
      mapRef.current = null
    }
  }, [points])

  return (
    <div className="overflow-hidden rounded-xl border border-border">
      <div ref={containerRef} style={{ height }} className="w-full bg-surface-2" role="region" aria-label="Mapa" />
      {points.some((p) => p.label) && (
        <ul className="flex flex-wrap gap-1.5 border-t border-border bg-surface p-2 text-xs">
          {points.map((p, i) =>
            p.label ? (
              <li key={i}>
                <button
                  type="button"
                  className="rounded-full bg-surface-2 px-2 py-0.5 hover:bg-accent-soft hover:text-accent"
                  onClick={() => mapRef.current?.flyTo({ center: lngLat(p), zoom: 15 })}
                >
                  {p.label}
                </button>
              </li>
            ) : null,
          )}
        </ul>
      )}
    </div>
  )
}
