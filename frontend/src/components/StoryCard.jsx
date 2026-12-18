import { Link } from 'react-router-dom'
import { authorName, excerpt, formatDate, plural, readingMinutes, thumb } from '../lib/format'
import Avatar from './Avatar'
import { ChatIcon, HeartIcon, StarIcon } from './icons'

function Meta({ article, author }) {
  const name = authorName(author)
  return (
    <div className="flex items-center gap-2 font-sans text-[0.8125rem] text-faint">
      <Avatar name={name} />
      <span className="font-medium text-soft">{name}</span>
      <span aria-hidden="true">&middot;</span>
      <time dateTime={article.published_on}>{formatDate(article.published_on)}</time>
    </div>
  )
}

function Counts({ article }) {
  return (
    <span className="flex items-center gap-3.5">
      <span className="inline-flex items-center gap-1" title="Likes"><HeartIcon className="size-4" /><span className="sr-only">Likes: </span>{article.like_count}</span>
      <span className="inline-flex items-center gap-1" title="Comments"><ChatIcon className="size-4" /><span className="sr-only">Comments: </span>{article.comment_count}</span>
      {article.rating_count > 0 && (
        <span className="inline-flex items-center gap-1 text-accent" title="Average rating"><StarIcon className="size-4 fill-current" />{article.average_rating.toFixed(1)}</span>
      )}
    </span>
  )
}

/** One story as a card: cover, author, title, a short excerpt and the reader numbers. */
export function StoryCard({ article, author }) {
  const to = `/articles/${article.id}`
  return (
    <article className="group flex flex-col overflow-hidden rounded-2xl border border-rule bg-card shadow-sm transition duration-300 hover:-translate-y-0.5 hover:shadow-lg">
      <Link to={to} tabIndex={-1} aria-hidden="true" className="block aspect-video overflow-hidden bg-sunk">
        <img src={thumb(article.cover_url)} alt="" loading="lazy" width="400" height="225" className="size-full object-cover transition duration-500 group-hover:scale-[1.04]" />
      </Link>
      <div className="flex flex-1 flex-col p-5">
        <Meta article={article} author={author} />
        <h3 className="mt-3 text-[1.3rem] leading-snug">
          <Link to={to} className="text-ink no-underline hover:text-accent">{article.title}</Link>
          {!article.is_published && <span className="ml-2 rounded border border-current px-1.5 py-px align-[0.15em] font-sans text-[0.68rem] uppercase tracking-[0.1em] text-danger">Draft</span>}
        </h3>
        <p className="mt-2 line-clamp-3 flex-1 text-[0.95rem] leading-relaxed text-soft">{excerpt(article.body, 170)}</p>
        <div className="mt-4 flex items-center justify-between border-t border-rule pt-3 font-sans text-[0.8125rem] text-faint">
          <span>{readingMinutes(article.body)} min read</span>
          <Counts article={article} />
        </div>
      </div>
    </article>
  )
}

/** The big feature story at the top of the home page. */
export function FeaturedCard({ article, author }) {
  const to = `/articles/${article.id}`
  return (
    <article className="group grid overflow-hidden rounded-3xl border border-rule bg-card shadow-sm transition duration-300 hover:shadow-lg md:grid-cols-2">
      <Link to={to} tabIndex={-1} aria-hidden="true" className="block aspect-video overflow-hidden bg-sunk md:aspect-auto md:min-h-[19rem]">
        <img src={article.cover_url} alt="" width="800" height="450" fetchPriority="high" className="size-full object-cover transition duration-500 group-hover:scale-[1.03]" />
      </Link>
      <div className="flex flex-col justify-center p-6 sm:p-9">
        <p className="label text-accent">Featured story</p>
        <h2 className="mb-3 mt-2 text-[clamp(1.7rem,3vw,2.35rem)] leading-[1.15]">
          <Link to={to} className="text-ink no-underline hover:text-accent">{article.title}</Link>
        </h2>
        <p className="mb-5 line-clamp-4 text-[1.05rem] leading-relaxed text-soft">{excerpt(article.body, 230)}</p>
        <Meta article={article} author={author} />
        <div className="mt-6 flex flex-wrap items-center justify-between gap-4 font-sans text-[0.8125rem] text-faint">
          <Link to={to} className="btn !py-2.5 no-underline">Read the story</Link>
          <span className="flex items-center gap-4"><span>{readingMinutes(article.body)} min read</span><Counts article={article} /></span>
        </div>
      </div>
    </article>
  )
}

export function CardsSkeleton({ count = 6 }) {
  return (
    <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3" aria-hidden="true">
      {Array.from({ length: count }, (_, i) => (
        <div key={i} className="overflow-hidden rounded-2xl border border-rule bg-card">
          <div className="skeleton aspect-video" />
          <div className="space-y-3 p-5"><div className="skeleton h-3 w-1/2" /><div className="skeleton h-6 w-4/5" /><div className="skeleton h-12" /></div>
        </div>
      ))}
    </div>
  )
}

export { plural }
