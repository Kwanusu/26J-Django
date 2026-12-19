import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, fetchAll } from '../lib/api'
import { useAuth } from '../lib/auth'
import { useAsync, useTitle } from '../lib/hooks'
import { authorName, canModifyArticle, excerpt, formatDate, paragraphs, readingMinutes } from '../lib/format'
import { API_URL } from '../lib/config'
import Stars from '../components/Stars'
import Notice from '../components/Notice'

export default function Article() {
  const { id } = useParams()
  const { me } = useAuth()
  const navigate = useNavigate()
  const [actionError, setActionError] = useState('')

  const { data, error, loading } = useAsync(async () => {
    const article = await api.articles.get(id)
    const authors = await fetchAll(api.authors.list)
    return { article, author: authors.find((a) => a.id === article.author) }
  }, [id])

  useTitle(data?.article.title)

  if (loading) return <div className="mx-auto max-w-[46rem]" aria-hidden="true"><div className="skeleton mb-4 h-16" /><div className="skeleton h-72" /></div>
  if (error) {
    return (
      <div className="py-16 text-center text-soft">
        <h2 className="mb-[0.6rem] text-[1.75rem] text-ink">{error.status === 404 ? 'We could not find that story' : 'Something went wrong'}</h2>
        <p>{error.status === 404 ? 'It may have been moved, unpublished or never existed.' : error.message}</p>
        <p className="mt-4"><Link className="link" to="/">Back to the latest stories</Link></p>
      </div>
    )
  }

  const { article, author } = data
  const canModify = canModifyArticle(me, author)
  const remove = async () => {
    if (!window.confirm('Delete this article permanently?')) return
    try { await api.articles.remove(article.id); navigate('/') } catch (e) { setActionError(e.message) }
  }

  return (
    <article className="mx-auto max-w-[46rem]">
      <header className="pb-[1.6rem]">
        <p className="label text-accent">{article.is_published ? 'Feature' : 'Draft, not yet published'}</p>
        <h1 className="mb-4 mt-[0.8rem] text-[clamp(2.4rem,5.2vw,3.6rem)]">{article.title}</h1>
        <p className="text-[1.4rem] italic leading-[1.45] text-soft">{excerpt(article.body, 160)}</p>
        <p className="byline">
          <strong>By {authorName(author)}</strong>
          <time dateTime={article.published_on}>{formatDate(article.published_on)}</time>
          <span>{readingMinutes(article.body)} min read</span>
        </p>
      </header>

      <figure className="mb-[2.2rem] mt-[1.6rem] overflow-hidden rounded-2xl bg-sunk shadow-sm lg:-mx-24"><img src={article.cover_url} alt="" width="800" height="450" className="aspect-video w-full object-cover" /></figure>

      <div className="dropcap max-w-[66ch] [&>p]:mb-[1.3em] [&>p]:hyphens-auto">
        {paragraphs(article.body).map((p, i) => <p key={i}>{p}</p>)}
      </div>

      <dl className="mt-12 flex flex-wrap items-baseline gap-x-10 gap-y-5 border-t border-strong pt-5 [&_dd]:m-0 [&_dd]:mt-[0.1rem] [&_dd]:text-[1.75rem] [&_dd]:font-semibold [&_dd]:tabular-nums [&_dt]:font-sans [&_dt]:text-[0.7rem] [&_dt]:uppercase [&_dt]:tracking-[0.12em] [&_dt]:text-faint" aria-label="Reader response">
        <div>
          <dt>Readers rate it</dt>
          <dd>
            {article.rating_count > 0 ? <><Stars value={article.average_rating} />{article.average_rating.toFixed(1)}</> : 'Not yet rated'}
          </dd>
        </div>
        <div><dt>Ratings</dt><dd>{article.rating_count}</dd></div>
        <div><dt>Likes</dt><dd>{article.like_count}</dd></div>
        <div><dt>Comments</dt><dd>{article.comment_count}</dd></div>
      </dl>

      <Notice className="mt-8">{actionError}</Notice>
      <div className="mt-8 flex flex-wrap gap-6 font-sans text-[0.8125rem]">
        <Link className="link" to="/support">Support {authorName(author)} and the writers &rarr;</Link>
        {canModify && <Link className="link" to={`/write/${article.id}`}>Edit this piece</Link>}
        {canModify && <button className="linkish text-danger" onClick={remove}>Delete</button>}
        <Link className="link" to="/">All stories</Link>
      </div>
      <p className="field-hint mt-6">
        To comment, like or rate this story, <a className="link" href={`${API_URL}/blogs/${article.id}/`}>read it on the main site</a>.
      </p>
    </article>
  )
}
