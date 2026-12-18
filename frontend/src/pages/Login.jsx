import { useCallback, useState } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../lib/auth'
import { useTitle } from '../lib/hooks'
import { API_URL } from '../lib/config'
import AuthShell from '../components/AuthShell'
import Field from '../components/Field'
import GoogleButton from '../components/GoogleButton'
import Notice from '../components/Notice'
import { ArrowIcon, LockIcon, UserIcon } from '../components/icons'

export default function Login() {
  useTitle('Sign in')
  const { isAuthenticated, login, loginWithGoogle } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const destination = location.state?.from ?? '/'

  const [user, setUser] = useState('')
  const [password, setPassword] = useState('')
  const [remember, setRemember] = useState(true)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const onGoogle = useCallback(async (idToken) => {
    setError('')
    try { await loginWithGoogle(idToken); navigate(destination, { replace: true }) } catch (e) { setError(e.message) }
  }, [loginWithGoogle, navigate, destination])

  if (isAuthenticated) return <Navigate to={destination} replace />

  const submit = async (event) => {
    event.preventDefault()
    setBusy(true); setError('')
    try {
      await login(user.trim(), password, remember)
      navigate(destination, { replace: true })
    } catch (e) {
      setError(e.status === 401 ? 'That username or password is not right.' : e.message)
    } finally { setBusy(false) }
  }

  return (
    <AuthShell
      variant="login" title="Welcome back" subtitle="Sign in to write, edit and support our writers."
      footer={<>New here? <Link className="link font-medium" to="/register" state={location.state}>Create an account</Link></>}
    >
      <form className="grid gap-3.5" onSubmit={submit} noValidate>
        <Notice>{error}</Notice>
        <Field label="Username or email" icon={UserIcon} autoComplete="username" placeholder="you@example.com" value={user} onChange={(e) => setUser(e.target.value)} required />
        <Field
          label="Password" type="password" icon={LockIcon} autoComplete="current-password" placeholder="Enter your password"
          value={password} onChange={(e) => setPassword(e.target.value)} required
          aside={<a className="link font-sans text-[0.875rem] font-medium" href={`${API_URL}/accounts/password-reset/`}>Forgot password?</a>}
        />
        <label className="flex items-center gap-2 font-sans text-[0.8125rem]">
          <input className="size-[1.05rem] rounded accent-accent" type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} />
          Keep me signed in on this device
        </label>
        <button className="btn w-full !py-2.5" disabled={busy || !user || !password}>
          {busy ? 'Signing in…' : <>Sign in <ArrowIcon className="size-[1.1rem]" /></>}
        </button>
        <div className="flex items-center gap-4 font-sans text-[0.8rem] text-faint before:h-px before:flex-1 before:bg-rule after:h-px after:flex-1 after:bg-rule -my-1">or</div>
        <GoogleButton onToken={onGoogle} onError={setError} />
      </form>
      <p className="field-hint mt-3 text-center !text-[0.75rem] [@media(max-height:760px)]:hidden">Accounts with two-factor authentication must sign in on the <a className="link" href={`${API_URL}/accounts/login/`}>main site</a>.</p>
    </AuthShell>
  )
}
