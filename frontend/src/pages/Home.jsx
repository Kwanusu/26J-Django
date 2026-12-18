import { Link } from 'react-router-dom'
import { api, fetchAll } from '../lib/api'
import { useAsync, useTitle } from '../lib/hooks'
import { useAuth } from '../lib/auth'
import { authorName } from '../lib/format'
import { SITE_NAME } from '../lib/config'
import { wrap } from '../components/Layout'
import { CardsSkeleton, FeaturedCard, StoryCard } from '../components/StoryCard'
import Avatar from '../components/Avatar'
import Notice from '../components/Notice'
import { ArrowIcon, BookIcon, PenIcon, PhoneIcon } from '../components/icons'

const section = `${wrap} py-14 sm:py-16`
const eyebrow = 'label text-accent'

const reasons = [
  { icon: BookIcon, title: 'Unhurried reading', text: 'Long-form pieces from East Africa’s developers and storytellers, set in type made for reading.' },
  { icon: PenIcon, title: 'Publish from your browser', text: 'Draft, revise and publish with a clean, distraction-free editor. No setup, no fees.' },
  { icon: PhoneIcon, title: 'Back writers with M-Pesa', text: 'Send a contribution straight from your phone in seconds, and keep the good work coming.' },
]

function Hero({ stories, writers, signedIn }) {
  return (
    <section className="border-b border-rule bg-[linear-gradient(180deg,var(--paper),var(--paper-sunk))]">
      <div className={`${wrap} grid items-center gap-10 py-14 sm:py-20 lg:grid-cols-[1.15fr_0.85fr]`}>
        <div>
          <p className={eyebrow}>The {SITE_NAME} blog</p>
          <h1 className="mt-3 max-w-[16ch] text-[clamp(2.6rem,6vw,4.5rem)] font-semibold leading-[1.04] tracking-tight">Community stories &amp; updates</h1>
          <p className="mt-5 max-w-[34rem] text-[1.2rem] leading-relaxed text-soft">Explore voices, ideas and perspectives shared by the community, written to be read slowly and kept.</p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link to="/stories" className="btn no-underline">Start reading <ArrowIcon className="size-4" /></Link>
            {!signedIn && <Link to="/register" className="btn btn-ghost no-underline">Join for free</Link>}
          </div>
          <dl className="mt-10 flex gap-10 border-t border-rule pt-6">
            <div><dd className="m-0 font-serif text-[2rem] font-medium leading-none tabular-nums">{stories}</dd><dt className="mt-1.5 font-sans text-[0.85rem] text-faint">Stories</dt></div>
            <div><dd className="m-0 font-serif text-[2rem] font-medium leading-none tabular-nums">{writers}</dd><dt className="mt-1.5 font-sans text-[0.85rem] text-faint">Writers</dt></div>
          </dl>
        </div>
        <div className="hidden lg:block" aria-hidden="true">
          <div className="relative mx-auto aspect-[4/5] max-w-sm">
            <div className="absolute inset-0 rotate-3 rounded-3xl bg-accent/15" />
            <div className="absolute inset-0 -rotate-2 rounded-3xl bg-[linear-gradient(145deg,#3b1a05,#8a3d09_55%,#dd6a12)] p-8 text-white shadow-xl">
              <p className="font-sans text-[0.72rem] font-medium uppercase tracking-[0.14em] text-white/70">This week</p>
              <p className="mt-3 font-serif text-[1.9rem] font-medium leading-tight">Good writing takes time. We keep a place for it.</p>
              <p className="absolute bottom-8 left-8 font-serif text-[5rem] leading-none text-white/20">&ldquo;</p>
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}

export default function Home() {
  useTitle('')
  const { isAuthenticated } = useAuth()
  const { data, error, loading, reload } = useAsync(async () => {
    const [articles, authorList] = await Promise.all([api.articles.list(1), fetchAll(api.authors.list)])
    return { articles, authorList, authors: Object.fromEntries(authorList.map((a) => [a.id, a])) }
  }, [])

  const items = data?.articles.results ?? []
  const [feature, ...rest] = items
  const latest = rest.slice(0, 6)
  const writers = (data?.authorList ?? []).slice(0, 6)

  return (
    <>
      <Hero stories={data ? data.articles.count : '—'} writers={data ? data.authorList.length : '—'} signedIn={isAuthenticated} />

      <section className={section} aria-labelledby="featured-h">
        <h2 id="featured-h" className="sr-only">Featured story</h2>
        {loading && <CardsSkeleton count={3} />}
        {error && (
          <div className="py-8 text-center">
            <Notice className="text-left">{error.message}</Notice>
            <p className="mt-4"><button className="btn btn-ghost" onClick={reload}>Try again</button></p>
          </div>
        )}
        {data && !feature && <p className="text-center text-soft">Nothing published yet. <Link className="link" to="/write">Write the first piece.</Link></p>}
        {feature && <FeaturedCard article={feature} author={data.authors[feature.author]} />}
      </section>

      {latest.length > 0 && (
        <section className={`${wrap} pb-14 sm:pb-16`} aria-labelledby="latest-h">
          <div className="mb-6 flex items-end justify-between gap-4">
            <div><p className={eyebrow}>Fresh off the press</p><h2 id="latest-h" className="mt-1 text-[1.9rem]">Latest stories</h2></div>
            <Link to="/stories" className="link font-sans text-[0.9rem] font-medium">View all &rarr;</Link>
          </div>
          <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
            {latest.map((a) => <StoryCard key={a.id} article={a} author={data.authors[a.author]} />)}
          </div>
        </section>
      )}

      <section className="border-y border-rule bg-card" aria-labelledby="why-h">
        <div className={section}>
          <div className="mx-auto max-w-xl text-center">
            <p className={eyebrow}>Why {SITE_NAME}</p>
            <h2 id="why-h" className="mt-1 text-[clamp(1.8rem,3.4vw,2.4rem)]">A publication that respects its readers</h2>
          </div>
          <ul className="mt-10 grid gap-6 md:grid-cols-3">
            {reasons.map(({ icon: Icon, title, text }) => (
              <li key={title} className="rounded-2xl border border-rule bg-paper p-6">
                <span className="grid size-11 place-items-center rounded-xl bg-accent/10 text-accent"><Icon className="size-5" /></span>
                <h3 className="mt-4 text-[1.2rem]">{title}</h3>
                <p className="mt-2 text-[0.95rem] leading-relaxed text-soft">{text}</p>
              </li>
            ))}
          </ul>
        </div>
      </section>

      {writers.length > 0 && (
        <section className={section} aria-labelledby="writers-h">
          <div className="mb-6 flex items-end justify-between gap-4">
            <div><p className={eyebrow}>The people behind it</p><h2 id="writers-h" className="mt-1 text-[1.9rem]">Meet the writers</h2></div>
            <Link to="/writers" className="link font-sans text-[0.9rem] font-medium">All writers &rarr;</Link>
          </div>
          <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {writers.map((w) => (
              <li key={w.id} className="flex items-center gap-4 rounded-2xl border border-rule bg-card p-4">
                <Avatar name={authorName(w)} size="lg" />
                <div className="min-w-0">
                  <p className="truncate font-serif text-[1.1rem] font-medium">{authorName(w)}</p>
                  <p className="font-sans text-[0.8125rem] text-faint">Writer</p>
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className={`${wrap} pb-16`} aria-labelledby="cta-h">
        <div className="overflow-hidden rounded-3xl bg-[linear-gradient(135deg,#3b1a05,#8a3d09_55%,#dd6a12)] px-6 py-12 text-center text-white shadow-lg sm:px-12 sm:py-16">
          <h2 id="cta-h" className="mx-auto max-w-[22ch] text-[clamp(1.8rem,3.6vw,2.6rem)] font-medium leading-tight text-white">Have something worth saying?</h2>
          <p className="mx-auto mt-3 max-w-md font-sans text-[1rem] text-white/85">Create a free account, follow the writers you like and publish your own work.</p>
          <div className="mt-7 flex flex-wrap justify-center gap-3">
            <Link to={isAuthenticated ? '/write' : '/register'} className="inline-flex items-center rounded-xl bg-white px-6 py-3 font-sans text-[0.95rem] font-semibold text-[#3b1a05] no-underline transition hover:bg-white/90">
              {isAuthenticated ? 'Write a story' : 'Create your account'}
            </Link>
            <Link to="/support" className="inline-flex items-center rounded-xl border border-white/40 px-6 py-3 font-sans text-[0.95rem] font-semibold text-white no-underline transition hover:bg-white/10">Support writers</Link>
          </div>
        </div>
      </section>
    </>
  )
}
