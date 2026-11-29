import { useEffect, useState, useCallback } from 'react'

export type Route = 'home' | 'my-music' | 'upload' | 'midi' | 'settings'
const ROUTES: Route[] = ['home', 'my-music', 'upload', 'midi', 'settings']

function read(): Route {
  const h = window.location.hash.replace(/^#\/?/, '') as Route
  return ROUTES.includes(h) ? h : 'home'
}

/** Tiny hash router (no dependency; works the same inside a WebView / Capacitor shell). */
export function useRoute(): [Route, (r: Route) => void] {
  const [route, setRoute] = useState<Route>(read)
  useEffect(() => {
    const on = () => setRoute(read())
    window.addEventListener('hashchange', on)
    return () => window.removeEventListener('hashchange', on)
  }, [])
  const go = useCallback((r: Route) => {
    window.location.hash = `/${r}`
  }, [])
  return [route, go]
}
