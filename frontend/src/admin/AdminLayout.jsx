import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from '../lib/auth'
import { useTitle } from '../lib/hooks'

const sections = [
  ['/admin', 'Overview', true],
  ['/admin/users', 'Users'],
  ['/admin/articles', 'Articles'],
  ['/admin/comments', 'Comments'],
  ['/admin/subscribers', 'Subscribers'],
  ['/admin/payments', 'Payments'],
  ['/admin/activity', 'Activity'],
]

const link = ({ isActive }) =>
  `block whitespace-nowrap border-b-2 py-2 font-sans text-[0.8rem] font-medium uppercase tracking-[0.12em] no-underline lg:border-b-0 lg:border-l-2 lg:py-[0.45rem] lg:pl-3 ${
    isActive ? 'border-accent text-accent' : 'border-transparent text-ink hover:text-accent'
  }`

/** Gate for everything under /admin: signed in, and holding the admin role. */
export default function AdminLayout() {
  const { isAuthenticated, isAdmin, roleReady, me } = useAuth()
  const location = useLocation()
  useTitle('Admin')

  if (!isAuthenticated) {
    return (
      <div className="mx-auto max-w-md py-16 text-center">
        <h1 className="mb-3 text-[1.75rem]">Admin sign-in required</h1>
        <p className="mb-5 text-soft">Sign in with an administrator account to manage the platform.</p>
        <Link className="btn" to="/login" state={{ from: location.pathname }}>Sign in</Link>
      </div>
    )
  }
  if (!roleReady) return <div className="skeleton h-64" aria-hidden="true" />
  if (!isAdmin) {
    return (
      <div className="mx-auto max-w-md py-16 text-center">
        <p className="label text-danger">Error 403</p>
        <h1 className="mb-3 mt-2 text-[1.75rem]">Administrators only</h1>
        <p className="mb-5 text-soft">
          Your account has the {me?.role ?? 'viewer'} role. Ask an administrator if you need access.
        </p>
        <Link className="link" to="/">Back to the front page</Link>
      </div>
    )
  }

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-x-12 gap-y-6 lg:grid-cols-[11rem_minmax(0,1fr)]">
      <nav aria-label="Admin sections" className="lg:sticky lg:top-6 lg:self-start">
        <p className="label mb-2 text-accent max-lg:hidden">Control room</p>
        <ul className="flex gap-x-6 overflow-x-auto border-b border-rule lg:flex-col lg:gap-x-0 lg:border-b-0 lg:border-l lg:border-rule">
          {sections.map(([to, label, end]) => (
            <li key={to}><NavLink to={to} end={end} className={link}>{label}</NavLink></li>
          ))}
        </ul>
      </nav>
      <section aria-label="Admin content" className="min-w-0"><Outlet /></section>
    </div>
  )
}
