import { Link } from 'react-router-dom'
import { api } from '../lib/api'
import { SITE_NAME } from '../lib/config'
import { useAsync } from '../lib/hooks'
import { ArrowIcon, BookIcon, PenIcon, PenNibMark, PhoneIcon } from './icons'

const features = [
  { icon: BookIcon, title: 'Unhurried reading', text: 'Long-form pieces from East Africa’s developers and storytellers.' },
  { icon: PenIcon, title: 'Publish from your browser', text: 'Draft, revise and publish with a clean, distraction-free editor.' },
  { icon: PhoneIcon, title: 'Back writers with M-Pesa', text: 'Send a contribution straight from your phone in seconds.' },
]

const pitch = {
  login: { title: 'Good reading is one sign-in away.', text: 'Pick up where you left off, write something new, or support the people behind the stories.' },
  register: { title: 'Join a publication that respects its readers.', text: 'Create a free account to follow writers, publish your own work and support independent writing.' },
}

/** Live numbers from the public API, shown only if they load (no invented figures). */
function Stats() {
  const { data } = useAsync(async () => {
    const [stories, writers] = await Promise.all([api.articles.list(1), api.authors.list(1)])
    return [[stories.count, 'Stories'], [writers.count, 'Writers']]
  }, [])
  if (!data) return null
  return (
    <dl className="mt-6 flex gap-12 border-t border-white/20 pt-5 [@media(max-height:620px)]:hidden">
      {data.map(([n, label]) => (
        <div key={label}>
          <dd className="m-0 font-serif text-[2rem] font-medium leading-none tabular-nums">{n}</dd>
          <dt className="mt-1.5 font-sans text-[0.85rem] text-white/75">{label}</dt>
        </div>
      ))}
    </dl>
  )
}

/** Split-screen layout for sign in and sign up: form on the left, brand panel on the right. */
export default function AuthShell({ variant, title, subtitle, children, footer, wide }) {
  const copy = pitch[variant]
  return (
    <div className="grid min-h-screen grid-cols-[minmax(0,1fr)] lg:h-screen lg:grid-cols-2">
      <div className="flex flex-col lg:overflow-y-auto bg-[linear-gradient(180deg,var(--paper-sunk),var(--paper))] px-[clamp(1.1rem,4vw,2.5rem)] py-3">
        <Link to="/" className="inline-flex items-center gap-2 self-start font-sans text-[0.8125rem] text-soft no-underline hover:text-ink">
          <ArrowIcon className="size-4 rotate-180" /> Back to {SITE_NAME}
        </Link>

        <main className={`mx-auto flex w-full ${wide ? 'max-w-[31rem]' : 'max-w-[26rem]'} flex-1 flex-col justify-center py-1`}>
          <div className="mx-auto mb-3 grid size-11 place-items-center rounded-xl [@media(max-height:760px)]:hidden bg-accent text-on-accent shadow-md">
            <PenNibMark className="size-6" />
          </div>
          <h1 className="text-center text-[1.65rem] font-medium">{title}</h1>
          <p className="mb-4 mt-1 text-center font-sans text-[0.875rem] text-soft">{subtitle}</p>

          <div className="rounded-2xl border border-rule/70 bg-card p-5 shadow-[0_18px_50px_-18px_rgba(60,30,5,0.28)] sm:px-6 [@media(max-height:760px)]:py-4">{children}</div>
          <p className="mt-4 text-center font-sans text-[0.85rem] text-soft">{footer}</p>
        </main>
      </div>

      <aside className="auth-panel hidden flex-col justify-center overflow-hidden px-[clamp(2rem,5vw,5rem)] py-8 text-white lg:flex" aria-label={`About ${SITE_NAME}`}>
        <div className="max-w-[34rem]">
          <p className="font-sans text-[0.72rem] font-medium uppercase tracking-[0.16em] text-white/70">{SITE_NAME}</p>
          <h2 className="mt-2 text-[clamp(1.8rem,2.8vw,2.5rem)] font-medium leading-[1.12] text-white">{copy.title}</h2>
          <p className="mt-3 max-w-[30rem] font-sans text-[0.95rem] leading-relaxed text-white/85">{copy.text}</p>

          <ul className="mt-6 space-y-3">
            {features.map(({ icon: Icon, title: t, text }) => (
              <li key={t} className="flex items-center gap-4 rounded-2xl border border-white/20 bg-white/10 p-3.5">
                <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-white/15"><Icon className="size-5" /></span>
                <div className="font-sans">
                  <p className="text-[0.95rem] font-medium">{t}</p>
                  <p className="text-[0.85rem] text-white/80 [@media(max-height:700px)]:hidden">{text}</p>
                </div>
              </li>
            ))}
          </ul>
          <Stats />
        </div>
      </aside>
    </div>
  )
}
