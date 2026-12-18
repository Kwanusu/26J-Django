import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { api } from '../lib/api'
import { useTitle } from '../lib/hooks'
import Notice from '../components/Notice'

/** Create (/write) or edit (/write/:id) an article. The API decides who is allowed: viewers get a 403. */
export default function Write() {
  const { id } = useParams()
  const editing = Boolean(id)
  useTitle(editing ? 'Edit story' : 'Write')
  const navigate = useNavigate()

  const [form, setForm] = useState({ title: '', body: '', is_published: false })
  const [loading, setLoading] = useState(editing)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [fields, setFields] = useState({})

  useEffect(() => {
    if (!editing) return
    api.articles.get(id)
      .then((a) => setForm({ title: a.title, body: a.body, is_published: a.is_published }))
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false))
  }, [id, editing])

  const set = (name) => (e) => setForm((f) => ({ ...f, [name]: e.target.type === 'checkbox' ? e.target.checked : e.target.value }))

  const submit = async (event) => {
    event.preventDefault()
    setBusy(true); setError(''); setFields({})
    try {
      const saved = editing ? await api.articles.update(id, form) : await api.articles.create(form)
      navigate(`/articles/${saved.id}`)
    } catch (e) {
      setFields(e.fields)
      setError(e.status === 403 ? 'Your account can read but not publish. Ask an editor to give you the Author role.' : e.message)
    } finally { setBusy(false) }
  }

  if (loading) return <div className="skeleton h-80" aria-hidden="true" />

  return (
    <div className="mx-auto max-w-[46rem]">
      <p className="label text-accent">{editing ? 'Revise' : 'The desk'}</p>
      <h1 className="mb-[0.8rem] mt-2 text-[2.25rem]">{editing ? 'Edit your story' : 'Write a story'}</h1>
      <p className="max-w-[36ch] text-[1.4rem] leading-[1.45] text-soft">Separate paragraphs with a blank line.</p>

      <form className="mt-8 grid gap-[1.4rem]" onSubmit={submit}>
        <Notice>{error}</Notice>
        <div>
          <label className="field-label" htmlFor="title">Headline</label>
          <input className="field-input" id="title" value={form.title} onChange={set('title')} maxLength={200} required />
          {fields.title && <p className="field-error">{fields.title}</p>}
        </div>
        <div>
          <label className="field-label" htmlFor="body">Story</label>
          <textarea className="field-area" id="body" value={form.body} onChange={set('body')} required />
          {fields.body && <p className="field-error">{fields.body}</p>}
        </div>
        <label className="flex items-center gap-[0.7rem] font-sans text-[0.8125rem]">
          <input className="size-[1.1rem] accent-accent" type="checkbox" checked={form.is_published} onChange={set('is_published')} />
          Publish now (leave unticked to keep it as a draft)
        </label>
        {fields.author && <p className="field-error">{fields.author}</p>}
        <div className="flex gap-4">
          <button className="btn" disabled={busy || !form.title.trim() || !form.body.trim()}>{busy ? 'Saving…' : editing ? 'Save changes' : 'Save story'}</button>
          <button type="button" className="btn btn-ghost" onClick={() => navigate(-1)}>Cancel</button>
        </div>
      </form>
    </div>
  )
}
