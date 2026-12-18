import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from '../lib/api'
import { useAsync, useTitle } from '../lib/hooks'
import { plural } from '../lib/format'
import Notice from '../components/Notice'
import { PageHead, selectClass, Table, Td, Th } from './ui'

/**
 * One searchable, filterable, paginated table. Each admin section is just a config:
 *   resource   the /api/console/<resource>/ endpoint
 *   filters    [{ name, label, options: [[value, label], ...] }]
 *   columns    [{ label, right, render(row, { act }) }]
 * Search, filters and page live in the URL, so a filtered view can be bookmarked or shared.
 */
export default function ListPage({ resource, kicker, title, noun, searchHint, filters = [], columns, actions }) {
  useTitle(`${title} (admin)`)
  const [params, setParams] = useSearchParams()
  const page = Math.max(1, Number(params.get('page')) || 1)
  const q = params.get('q') ?? ''
  const active = Object.fromEntries(filters.map((f) => [f.name, params.get(f.name) ?? '']))
  const [draft, setDraft] = useState(q)
  const [busy, setBusy] = useState(false)
  const [actionError, setActionError] = useState('')

  const { data, error, loading, reload } = useAsync(
    () => api.admin.list(resource, { page, q, ...active }),
    [resource, page, q, ...Object.values(active)],
  )

  const update = (changes) => {
    const next = new URLSearchParams(params)
    Object.entries({ page: '', ...changes }).forEach(([k, v]) => (v ? next.set(k, v) : next.delete(k)))
    setParams(next)
  }

  /** Run a row action, then refresh. Errors from the API (e.g. "cannot change yourself") show above the table. */
  const act = async (fn) => {
    setBusy(true); setActionError('')
    try { await fn(); reload() } catch (e) { setActionError(e.message) } finally { setBusy(false) }
  }

  return (
    <>
      <PageHead kicker={kicker} title={title}>{actions}</PageHead>

      <form className="mb-5 flex flex-wrap items-center gap-3" role="search" onSubmit={(e) => { e.preventDefault(); update({ q: draft.trim() }) }}>
        <input
          className="min-w-[14rem] flex-1 rounded-lg border border-rule bg-sunk px-3 py-[0.55rem] font-sans text-[0.875rem] focus:border-accent focus:outline-none"
          type="search" aria-label={`Search ${noun}`} placeholder={searchHint} value={draft} onChange={(e) => setDraft(e.target.value)}
        />
        {filters.map((f) => (
          <select key={f.name} className={selectClass} aria-label={f.label} value={active[f.name]} onChange={(e) => update({ q, ...active, [f.name]: e.target.value })}>
            <option value="">{f.label}: all</option>
            {f.options.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        ))}
        <button className="btn !px-4 !py-[0.55rem]">Search</button>
        {(q || Object.values(active).some(Boolean)) && (
          <button type="button" className="linkish" onClick={() => { setDraft(''); setParams({}) }}>Clear</button>
        )}
      </form>

      <Notice className="mb-4">{actionError || error?.message}</Notice>

      {loading && !data ? (
        <div className="skeleton h-64" aria-hidden="true" />
      ) : data && (
        <div className={loading ? 'opacity-60 transition-opacity' : ''}>
          <p className="mb-2 font-sans text-[0.8125rem] text-faint" role="status">{plural(data.count, noun)}</p>
          {data.results.length === 0 ? (
            <p className="border-y border-rule py-12 text-center text-soft">Nothing matches.</p>
          ) : (
            <Table>
              <thead><tr>{columns.map((c) => <Th key={c.label} right={c.right}>{c.label}</Th>)}</tr></thead>
              <tbody>
                {data.results.map((row) => (
                  <tr key={row.id} className="hover:bg-sunk">
                    {columns.map((c) => <Td key={c.label} right={c.right}>{c.render(row, { act, busy })}</Td>)}
                  </tr>
                ))}
              </tbody>
            </Table>
          )}
          <nav className="mt-5 flex justify-between font-sans text-[0.8125rem]" aria-label="Pagination">
            {data.previous ? <button className="linkish" onClick={() => update({ q, ...active, page: page > 2 ? String(page - 1) : '' })}>&larr; Previous</button> : <span />}
            <span className="text-faint">Page {page}</span>
            {data.next ? <button className="linkish" onClick={() => update({ q, ...active, page: String(page + 1) })}>Next &rarr;</button> : <span />}
          </nav>
        </div>
      )}
    </>
  )
}

export const confirmThen = (message, fn) => () => { if (window.confirm(message)) fn() }
