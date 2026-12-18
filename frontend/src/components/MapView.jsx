import { useEffect, useRef, useState } from 'react'
import { GOOGLE_MAPS_API_KEY } from '../lib/config'

const mapBox = 'aspect-[4/3] w-full border border-strong bg-sunk'

let mapsPromise
function loadMaps() {
  mapsPromise ??= new Promise((resolve, reject) => {
    window.__mapsReady = resolve
    const script = document.createElement('script')
    script.src = `https://maps.googleapis.com/maps/api/js?key=${encodeURIComponent(GOOGLE_MAPS_API_KEY)}&loading=async&callback=__mapsReady`
    script.async = true
    script.onerror = () => { mapsPromise = null; reject(new Error('Google Maps could not be loaded.')) }
    document.head.append(script)
  })
  return mapsPromise
}

/** A Google Map with one pin. Shows a plain notice if no API key is configured. */
export default function MapView({ lat, lng, title }) {
  const box = useRef(null)
  const [failed, setFailed] = useState('')

  useEffect(() => {
    if (!GOOGLE_MAPS_API_KEY) return undefined
    let cancelled = false
    loadMaps()
      .then(async () => {
        const { Map } = await window.google.maps.importLibrary('maps')
        const { AdvancedMarkerElement } = await window.google.maps.importLibrary('marker')
        if (cancelled || !box.current) return
        const position = { lat, lng }
        const map = new Map(box.current, { center: position, zoom: 15, mapId: 'DEMO_MAP_ID', disableDefaultUI: true, zoomControl: true })
        new AdvancedMarkerElement({ map, position, title })
      })
      .catch((e) => setFailed(e.message))
    return () => { cancelled = true }
  }, [lat, lng, title])

  if (!GOOGLE_MAPS_API_KEY) {
    return <div className={`${mapBox} grid place-items-center p-8 text-center font-sans text-[0.9rem] text-soft`}>The interactive map is switched off. Add VITE_GOOGLE_MAPS_API_KEY to enable it; directions still work.</div>
  }
  if (failed) return <div className={`${mapBox} grid place-items-center p-8 text-center font-sans text-[0.9rem] text-soft`}>{failed}</div>
  return <div className={mapBox} ref={box} role="img" aria-label={`Map showing ${title}`} />
}
