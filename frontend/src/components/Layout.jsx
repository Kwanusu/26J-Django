import { useEffect, useRef, useState } from 'react'
import { Link, NavLink, Outlet, useLocation, useMatch, useNavigate } from 'react-router-dom'
import { API_URL, SITE_NAME } from '../lib/config'
import { useAuth } from '../lib/auth'
import Avatar from './Avatar'
import { ChevronIcon, CloseIcon, MenuIcon } from './icons'

export const wrap = 'mx-auto w-full max-w-page px-[clamp(1.1rem,4vw,2rem)]'

const navLink = ({ isActive }) =>
  `rounded-md px-3 py-2 font-sans text-[0.9rem] font-medium no-underline transition-colors ${isActive ? 'text-accent' : 'text-soft hover:text-ink'}`
const mobileLink = ({ isActive }) =>
  `block rounded-lg px-3 py-2.5 font-sans text-[0.95rem] font-medium no-underline ${isActive ? 'bg-sunk text-accent' : 'text-ink hover:bg-sunk'}`

function UserMenu({ username, canWrite, isAdmin, onLogout }) {
  const [open, setOpen] = useState(false)
  const box = useRef(null)
  const { pathname } = useLocation()

  useEffect(() => setOpen(false), [pathname])
  useEffect(() => {
    if (!open) return undefined
    const away = (e) => { if (!box.current?.contains(e.target)) setOpen(false) }
    const esc = (e) => { if (e.key === 'Escape') setOpen(false) }
    document.addEventListener('mousedown', away); document.addEventListener('keydown', esc)
    return () => { document.removeEventListener('mousedown', away); document.removeEventListener('keydown', esc) }
  }, [open])

  const item = 'block w-full px-4 py-2 text-left font-sans text-[0.875rem] text-ink no-underline hover:bg-sunk'
  return (
    <div className="relative" ref={box}>
      <button
        type="button" aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen((o) => !o)}
        className="flex items-center gap-2 rounded-full border border-rule bg-card py-1 pl-1 pr-3 font-sans text-[0.875rem] font-medium hover:border-faint"
      >
        <Avatar name={username} size="md" />{username}<ChevronIcon className="size-4 text-faint" />
      </button>
      {open && (
        <div role="menu" className="absolute right-0 mt-2 w-52 overflow-hidden rounded-xl border border-rule bg-card py-1 shadow-lg">
          {canWrite && <Link role="menuitem" className={item} to="/write">Write a story</Link>}
          {isAdmin && <Link role="menuitem" className={item} to="/admin">Admin dashboard</Link>}
          <Link role="menuitem" className={item} to="/profile">My profile</Link>
          <button role="menuitem" className={`${item} border-t border-rule`} onClick={onLogout}>Sign out</button>
        </div>
      )}
    </div>
  )
}

function Navbar() {
  const { username, isAuthenticated, isAdmin, me, logout } = useAuth()
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const [mobile, setMobile] = useState(false)
  useEffect(() => setMobile(false), [pathname])

  const canWrite = ['admin', 'editor', 'author'].includes(me?.role)
  const signOut = async () => { await logout(); navigate('/') }

  return (
    <header className="sticky top-0 z-30 border-b border-rule/80 bg-paper/90 backdrop-blur">
      <nav className={`${wrap} flex h-16 items-center justify-between`} aria-label="Main">
        <Link to="/" className="flex items-center gap-2 text-ink no-underline" aria-label={`${SITE_NAME}, home`}>
          <span className="grid size-8 place-items-center rounded-lg bg-accent font-serif text-lg font-semibold text-on-accent">{SITE_NAME.charAt(0)}</span>
          <span className="font-serif text-xl font-semibold tracking-tight">{SITE_NAME}</span>
        </Link>

        <ul className="hidden items-center gap-1 md:flex">
          <li><NavLink to="/" end className={navLink}>Home</NavLink></li>
          <li><NavLink to="/stories" className={navLink}>Stories</NavLink></li>
          <li><NavLink to="/writers" className={navLink}>Writers</NavLink></li>
          <li><NavLink to="/support" className={navLink}>Support</NavLink></li>
          <li><NavLink to="/visit" className={navLink}>Visit</NavLink></li>
          {isAdmin && <li><NavLink to="/admin" className={navLink}>Admin</NavLink></li>}
        </ul>

        <div className="hidden items-center gap-3 md:flex">
          {canWrite && <Link to="/write" className="btn !rounded-lg !px-3.5 !py-2 !text-[0.875rem] no-underline">Write</Link>}
          {isAuthenticated ? (
            <UserMenu username={username} canWrite={canWrite} isAdmin={isAdmin} onLogout={signOut} />
          ) : (
            <>
              <Link to="/login" className="px-3 py-2 font-sans text-[0.9rem] font-medium text-soft no-underline hover:text-ink">Log in</Link>
              <Link to="/register" className="rounded-lg bg-ink px-3.5 py-2 font-sans text-[0.875rem] font-semibold text-paper no-underline shadow-sm transition hover:opacity-85">Sign up</Link>
            </>
          )}
        </div>

        <button type="button" className="rounded-md p-2 text-soft hover:bg-sunk md:hidden" aria-label="Toggle menu" aria-expanded={mobile} onClick={() => setMobile((m) => !m)}>
          {mobile ? <CloseIcon className="size-6" /> : <MenuIcon className="size-6" />}
        </button>
      </nav>

      {mobile && (
        <div className="border-t border-rule bg-paper md:hidden">
          <ul className={`${wrap} space-y-1 py-3`}>
            <li><NavLink to="/" end className={mobileLink}>Home</NavLink></li>
            <li><NavLink to="/stories" className={mobileLink}>Stories</NavLink></li>
            <li><NavLink to="/writers" className={mobileLink}>Writers</NavLink></li>
            <li><NavLink to="/support" className={mobileLink}>Support</NavLink></li>
            <li><NavLink to="/visit" className={mobileLink}>Visit</NavLink></li>
            {isAuthenticated && <li><NavLink to="/profile" className={mobileLink}>My profile</NavLink></li>}
            {canWrite && <li><NavLink to="/write" className={mobileLink}>Write a story</NavLink></li>}
            {isAdmin && <li><NavLink to="/admin" className={mobileLink}>Admin dashboard</NavLink></li>}
            {isAuthenticated ? (
              <li><button className={`${mobileLink({ isActive: false })} w-full text-left`} onClick={signOut}>Sign out ({username})</button></li>
            ) : (
              <>
                <li><NavLink to="/login" className={mobileLink}>Log in</NavLink></li>
                <li><NavLink to="/register" className={mobileLink}>Sign up</NavLink></li>
              </>
            )}
          </ul>
        </div>
      )}
    </header>
  )
}

const footHead = 'mb-3 font-sans text-[0.72rem] font-medium uppercase tracking-[0.12em] text-faint'
const footLink = 'font-sans text-[0.9rem] text-soft no-underline hover:text-accent'

function Footer() {
  return (
    <footer className="mt-auto border-t border-rule bg-card">
      <div className={`${wrap} py-12`}>
        <div className="grid gap-10 sm:grid-cols-2 lg:grid-cols-[1.6fr_1fr_1fr_1fr]">
          <div className="max-w-xs">
            <Link to="/" className="font-serif text-xl font-semibold text-ink no-underline">{SITE_NAME}</Link>
            <p className="mt-2 font-sans text-[0.9rem] leading-relaxed text-faint">A community publishing platform for writers, readers and local voices.</p>
          </div>
          <div>
            <h2 className={footHead}>Read</h2>
            <ul className="space-y-2">
              <li><Link className={footLink} to="/stories">All stories</Link></li>
              <li><Link className={footLink} to="/writers">Writers</Link></li>
              <li><Link className={footLink} to="/visit">Find us</Link></li>
            </ul>
          </div>
          <div>
            <h2 className={footHead}>Take part</h2>
            <ul className="space-y-2">
              <li><Link className={footLink} to="/write">Write a story</Link></li>
              <li><Link className={footLink} to="/support">Support writers</Link></li>
              <li><a className={footLink} href={`${API_URL}/subscribe/`}>Newsletter</a></li>
            </ul>
          </div>
          <div>
            <h2 className={footHead}>Developers</h2>
            <ul className="space-y-2">
              <li><a className={footLink} href={`${API_URL}/api/docs/`}>API: Swagger UI</a></li>
              <li><a className={footLink} href={`${API_URL}/api/redoc/`}>API: ReDoc</a></li>
              <li><a className={footLink} href={API_URL}>Classic site</a></li>
            </ul>
          </div>
        </div>
      </div>
      <div className="border-t border-rule py-4 text-center font-sans text-xs text-faint">&copy; {new Date().getFullYear()} {SITE_NAME}. All rights reserved.</div>
    </footer>
  )
}

export default function Layout() {
  const isHome = useMatch({ path: '/', end: true })
  return (
    <div className="flex min-h-screen flex-col">
      <a className="sr-only bg-ink px-4 py-[0.6rem] font-sans text-[0.8125rem] text-paper focus:not-sr-only focus:absolute focus:left-4 focus:top-3 focus:z-40" href="#content">
        Skip to content
      </a>
      <Navbar />
      {/* The home page lays out its own full-width sections; every other page gets the standard column. */}
      <main id="content" className={isHome ? 'flex-1' : `${wrap} flex-1 pb-20 pt-10`} tabIndex={-1}>
        <Outlet />
      </main>
      <Footer />
    </div>
  )
}
