import { useCallback, useEffect, useRef, useState } from 'react'
import { publicApi, getErrorMessage } from '../services/api.js'

const PULSE_MS = 4000
const FULL_REFRESH_MS = 45000

// Vercel functions cannot hold a WebSocket open, so clients watch a cheap version counter
// and fetch the real data only when it moves. Polling pauses while the tab is hidden.
export default function useLive(loader) {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [offline, setOffline] = useState(false)
  const loaderRef = useRef(loader)
  const version = useRef(null)
  const lastLoad = useRef(0)
  loaderRef.current = loader

  const reload = useCallback(async () => {
    try {
      const next = await loaderRef.current()
      lastLoad.current = Date.now()
      setData(next)
      setError('')
      return next
    } catch (requestError) {
      setError(getErrorMessage(requestError))
      return null
    }
  }, [])

  useEffect(() => {
    let active = true
    reload()
    async function beat() {
      if (document.hidden) return
      try {
        const pulse = await publicApi.pulse()
        if (!active) return
        setOffline(false)
        const moved = version.current !== null && pulse.version !== version.current
        version.current = pulse.version
        if (moved || Date.now() - lastLoad.current > FULL_REFRESH_MS) reload()
      } catch {
        if (active) setOffline(true)
      }
    }
    const timer = window.setInterval(beat, PULSE_MS)
    document.addEventListener('visibilitychange', beat)
    return () => {
      active = false
      window.clearInterval(timer)
      document.removeEventListener('visibilitychange', beat)
    }
  }, [reload])

  return { data, error, offline, reload }
}
