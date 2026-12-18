import { useCallback, useState } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../lib/auth'
import { useTitle } from '../lib/hooks'
import AuthShell from '../components/AuthShell'
import Field from '../components/Field'
import GoogleButton from '../components/GoogleButton'
import Notice from '../components/Notice'
import { ArrowIcon, LockIcon, MailIcon, UserIcon } from '../components/icons'

export default function Register() {
  useTitle('Create account')
  const { isAuthenticated, register, loginWithGoogle } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const destination = location.state?.from ?? '/'

  const [form, setForm] = useState({ username: '', email: '', password: '', confirm: '' })
  const [fields, setFields] = useState({})
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const set = (name) => (e) => setForm((f) => ({ ...f, [name]: e.target.value }))

  const onGoogle = useCallback(async (idToken) => {
    setError('')
    try { await loginWithGoogle(idToken); navigate(destination, { replace: true }) } catch (e) { setError(e.message) }
  }, [loginWithGoogle, navigate, destination])

  if (isAuthenticated) return <Navigate to={destination} replace />

  const submit = async (event) => {
    event.preventDefault()
    setError(''); setFields({})
    if (form.password !== form.confirm) { setFields({ confirm: 'The two passwords do not match.' }); return }
    setBusy(true)
    try {
      await register({ username: form.username.trim(), email: form.email.trim(), password: form.password })
      navigate(destination, { replace: true })
    } catch (e) {
      if (Object.keys(e.fields).length) setFields(e.fields)
      else setError(e.status === 429 ? 'Too many sign-ups from this connection. Please try again later.' : e.message)
    } finally { setBusy(false) }
  }

  const ready = form.username && form.email && form.password && form.confirm

  return (
    <AuthShell
      wide variant="register" title="Create your account" subtitle="It takes a minute, and it is free."
      footer={<>Already have an account? <Link className="link font-medium" to="/login" state={location.state}>Sign in</Link></>}
    >
      <form className="grid gap-3.5" onSubmit={submit} noValidate>
        <Notice>{error}</Notice>
        <Field label="Username" icon={UserIcon} autoComplete="username" placeholder="Choose a username" value={form.username} onChange={set('username')} error={fields.username} required />
        <Field label="Email address" type="email" icon={MailIcon} autoComplete="email" placeholder="you@example.com" value={form.email} onChange={set('email')} error={fields.email} required />
        <div className="grid gap-3.5 sm:grid-cols-2">
          <Field
            label="Password" type="password" icon={LockIcon} autoComplete="new-password" placeholder="8+ characters"
            value={form.password} onChange={set('password')} error={fields.password} required
          />
          <Field label="Confirm password" type="password" icon={LockIcon} autoComplete="new-password" placeholder="Repeat it" value={form.confirm} onChange={set('confirm')} error={fields.confirm} required />
        </div>
        <button className="btn w-full !py-2.5" disabled={busy || !ready}>
          {busy ? 'Creating account…' : <>Create account <ArrowIcon className="size-[1.1rem]" /></>}
        </button>
        <div className="flex items-center gap-4 font-sans text-[0.8rem] text-faint before:h-px before:flex-1 before:bg-rule after:h-px after:flex-1 after:bg-rule -my-1">or</div>
        <GoogleButton onToken={onGoogle} onError={setError} />
      </form>
    </AuthShell>
  )
}
