import { Link } from 'react-router-dom'
import { useTitle } from '../lib/hooks'

export default function NotFound() {
  useTitle('Page not found')
  return (
    <div className="py-16 text-center text-soft">
      <p className="label text-accent">Error 404</p>
      <h2 className="mb-[0.6rem] mt-2 text-[1.75rem] text-ink">This page has gone missing</h2>
      <p>The address may be mistyped, or the story may have been taken down.</p>
      <p className="mt-5"><Link className="link" to="/">Return to the front page</Link></p>
    </div>
  )
}
