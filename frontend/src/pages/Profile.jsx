import { useEffect, useState } from 'react'
import { api } from '../lib/api'
import { useTitle } from '../lib/hooks'
import { formatDate } from '../lib/format'
import Avatar from '../components/Avatar'
import Notice from '../components/Notice'
import Field from '../components/Field'
import { MailIcon, PhoneIcon, UserIcon } from '../components/icons'

const roleNames = { admin: 'Administrator', editor: 'Editor', author: 'Author', viewer: 'Reader' }

/** "My profile": edit your own details without leaving the React app (GET/PATCH /api/profile/). */
export default function Profile() {
  useTitle('My profile')
  const [profile, setProfile] = useState(null)
  const [form, setForm] = useState({ first_name: '', last_name: '', email: '', bio: '', phone: '' })
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [saved, setSaved] = useState(false)
  const [fields, setFields] = useState({})

  const load = (data) => {
    setProfile(data)
    setForm({ first_name: data.first_name, last_name: data.last_name, email: data.email, bio: data.bio, phone: data.phone })
  }

  useEffect(() => {
    api.profile.get().then(load).catch((e) => setError(e.message)).finally(() => setLoading(false))
  }, [])

  const set = (name) => (e) => { setSaved(false); setForm((f) => ({ ...f, [name]: e.target.value })) }

  const submit = async (event) => {
    event.preventDefault()
    setBusy(true); setError(''); setFields({}); setSaved(false)
    try { load(await api.profile.update(form)); setSaved(true) } catch (e) { const f = e.fields ?? {}; setFields(f); setError(Object.keys(f).length ? '' : e.message) } finally { setBusy(false) }
  }

  if (loading) return <div className="mx-auto max-w-[40rem]" aria-hidden="true"><div className="skeleton mb-6 h-20" /><div className="skeleton h-96" /></div>
  if (!profile) return <div className="mx-auto max-w-[40rem]"><Notice>{error || 'Your profile could not be loaded.'}</Notice></div>

  const name = `${profile.first_name} ${profile.last_name}`.trim() || profile.username
  return (
    <div className="mx-auto max-w-[40rem]">
      <header className="mb-8 flex items-center gap-5">
        {profile.avatar_url
          ? <img src={profile.avatar_url} alt="" className="size-16 rounded-full object-cover" />
          : <Avatar name={name} size="lg" />}
        <div>
          <p className="label text-accent">My profile</p>
          <h1 className="mt-0.5 text-[1.9rem]">{name}</h1>
          <p className="font-sans text-[0.85rem] text-faint">
            @{profile.username} &middot; {roleNames[profile.role] ?? profile.role} &middot; member since {formatDate(profile.date_joined.slice(0, 10))}
          </p>
        </div>
      </header>

      <form className="grid gap-4 rounded-2xl border border-rule bg-card p-5 shadow-sm sm:p-7" onSubmit={submit} noValidate>
        <Notice>{error}</Notice>
        {saved && <p role="status" className="rounded-lg bg-accent/10 px-3 py-2 font-sans text-[0.875rem] text-accent">Profile updated.</p>}
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="First name" icon={UserIcon} autoComplete="given-name" value={form.first_name} onChange={set('first_name')} error={fields.first_name} />
          <Field label="Last name" icon={UserIcon} autoComplete="family-name" value={form.last_name} onChange={set('last_name')} error={fields.last_name} />
        </div>
        <Field label="Email address" type="email" icon={MailIcon} autoComplete="email" value={form.email} onChange={set('email')} error={fields.email} required />
        <Field label="Phone" type="tel" icon={PhoneIcon} autoComplete="tel" placeholder="0712 345 678" value={form.phone} onChange={set('phone')} error={fields.phone} />
        <div>
          <label className="field-label !text-[0.8125rem]" htmlFor="bio">About you</label>
          <textarea className="field-area !min-h-28 !text-base" id="bio" value={form.bio} onChange={set('bio')} placeholder="A line or two for your readers." />
          {fields.bio && <p className="field-error">{fields.bio}</p>}
        </div>
        <div className="flex items-center justify-between gap-4">
          <p className="font-sans text-[0.78rem] text-faint">
            Two-factor sign-in: {profile.two_factor_enabled ? 'on' : 'off'}. Your role is set by an administrator.
          </p>
          <button className="btn" disabled={busy || !form.email.trim()}>{busy ? 'Saving…' : 'Save changes'}</button>
        </div>
      </form>
    </div>
  )
}
