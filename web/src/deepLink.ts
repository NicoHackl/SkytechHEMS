/* Adressen der Oberfläche haben die Form …/#/dynamischer-strompreis/uebersicht (HashRouter, D-036).
   Wird eine Seite dagegen als Pfad geöffnet (…/dynamischer-strompreis/uebersicht, etwa im
   Vite-Entwicklungsserver, der für jeden Pfad die index.html liefert), stünde ohne Hash die
   Status-Seite da und relative API-Aufrufe zielten auf …/dynamischer-strompreis/api/….
   Deshalb wird eine solche Adresse vor dem ersten Rendern in die Hash-Form umgeschrieben; ein
   Präfix davor (Ingress) bleibt erhalten. Unter dem Ingress kommt das nicht vor, weil aiohttp
   Unterpfade gar nicht ausliefert. */

/* Erste Pfadsegmente der Routen in App.tsx. */
const ROUTE_ROOTS = [
  'steuerung', 'steuerung-info', 'energy-pilot', 'sensoren', 'energie', 'flow-card', 'notabschaltung',
  'dynamischer-strompreis', 'konfiguration',
]

/** Hash-Adresse zu einem als Pfad geöffneten Deep-Link, sonst null. */
export function hashAddress(pathname: string, search: string, hash: string): string | null {
  if (hash && hash !== '#' && hash !== '#/') return null
  const segments = pathname.split('/')
  const index = segments.findIndex((segment) => ROUTE_ROOTS.includes(segment))
  if (index < 1) return null
  const base = `${segments.slice(0, index).join('/')}/`
  const route = `/${segments.slice(index).filter(Boolean).join('/')}`
  return `${base}${search}#${route}`
}
