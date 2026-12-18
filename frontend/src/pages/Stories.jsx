import { Link, useSearchParams } from 'react-router-dom'
import { api, fetchAll } from '../lib/api'
import { useAsync, useTitle } from '../lib/hooks'
import { StoryCard, CardsSkeleton } from '../components/StoryCard'
import Notice from '../components/Notice'

/** The full archive: every published story, newest first, a page at a time. */
export default function Stories() {
  useTitle('Stories')
  const [params, setParams] = useSearchParams()
  const page = Math.max(1, Number(params.get('page')) || 1)

  const { data, error, loading, reload } = useAsync(async () => {
    const [articles, authorList] = await Promise.all([api.articles.list(page), fetchAll(api.authors.list)])
    return { articles, authors: Object.fromEntries(authorList.map((a) => [a.id, a])) }
  }, [page])

  const go = (next) => { setParams(next > 1 ? { page: next } : {}); window.scrollTo({ top: 0 }) }

  return (
    <div>
      <header className="mb-8">
        <p className="label text-accent">Archive</p>
        <h1 className="mt-1 text-[clamp(2rem,4vw,2.8rem)]">All stories</h1>
        <p className="mt-2 text-soft">{data ? `${data.articles.count} stories and counting, newest first.` : 'Newest first.'}</p>
      </header>

      {loading && <CardsSkeleton />}
      {error && (
        <div className="py-12 text-center">
          <Notice className="text-left">{error.message}</Notice>
          <p className="mt-4"><button className="btn btn-ghost" onClick={reload}>Try again</button></p>
        </div>
      )}
      {data && data.articles.results.length === 0 && (
        <p className="py-12 text-center text-soft">Nothing published yet. <Link className="link" to="/write">Write the first piece.</Link></p>
      )}
      {data && data.articles.results.length > 0 && (
        <>
          <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
            {data.articles.results.map((a) => <StoryCard key={a.id} article={a} author={data.authors[a.author]} />)}
          </div>
          <nav className="mt-10 flex items-center justify-between border-t border-rule pt-5 font-sans text-[0.875rem]" aria-label="Pagination">
            {data.articles.previous ? <button className="btn btn-ghost !py-2" onClick={() => go(page - 1)}>&larr; Newer</button> : <span />}
            <span className="text-faint">Page {page}</span>
            {data.articles.next ? <button className="btn btn-ghost !py-2" onClick={() => go(page + 1)}>Older &rarr;</button> : <span />}
          </nav>
        </>
      )}
    </div>
  )
}
