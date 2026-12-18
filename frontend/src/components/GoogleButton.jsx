import { useEffect, useRef, useState } from 'react'
import { GOOGLE_CLIENT_ID } from '../lib/config'

let scriptPromise
function loadGoogleScript() {
  scriptPromise ??= new Promise((resolve, reject) => {
    const script = document.createElement('script')
    script.src = 'https://accounts.google.com/gsi/client'
    script.async = true
    script.onload = resolve
    script.onerror = () => { scriptPromise = null; reject(new Error('Google sign-in could not be loaded.')) }
    document.head.append(script)
  })
  return scriptPromise
}

/**
 * Google's own "Sign in with Google" button. Google hands us an ID token, which the
 * parent sends to POST /api/auth/google/ in exchange for our JWTs.
 */
export default function GoogleButton({ onToken, onError }) {
  const holder = useRef(null)
  const [ready, setReady] = useState(false)

  useEffect(() => {
    if (!GOOGLE_CLIENT_ID) return undefined
    let cancelled = false
    loadGoogleScript().then(() => {
      if (cancelled || !holder.current) return
      window.google.accounts.id.initialize({
        client_id: GOOGLE_CLIENT_ID,
        callback: (response) => onToken(response.credential),
      })
      window.google.accounts.id.renderButton(holder.current, {
        theme: 'outline', size: 'medium', shape: 'rectangular', text: 'continue_with', width: 320, logo_alignment: 'left',
      })
      setReady(true)
    }).catch((e) => onError?.(e.message))
    return () => { cancelled = true }
  }, [onToken, onError])

  if (!GOOGLE_CLIENT_ID) return null
  return <div ref={holder} className={`flex justify-center ${ready ? '' : 'min-h-8'}`} />
}
