import { useState } from 'react'
import type { FormEvent } from 'react'
import { Activity, ArrowRight, Eye, EyeOff, LockKeyhole } from 'lucide-react'
import { ApiError } from './api'
import { useAuth } from './AuthContext'

export default function LoginPage() {
  const { login } = useAuth()
  const [showPassword, setShowPassword] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    setLoading(true)
    setError('')
    try {
      await login(String(fields.get('username')), String(fields.get('password')))
    } catch (failure) {
      if (failure instanceof DOMException && failure.name === 'AbortError') return
      setError(failure instanceof ApiError && [401, 403, 422].includes(failure.status)
        ? 'Unable to sign in. Check your credentials and try again.'
        : 'Unable to connect. Please try again.')
    } finally {
      setLoading(false)
    }
  }

  return <main className="login-page">
    <header className="login-brand"><span className="login-brand-icon"><Activity size={21} /></span><span>NetPulse</span></header>
    <section className="login-content" aria-labelledby="login-title">
      <div className="login-overline"><span /> NETWORK OPERATIONS</div>
      <h1 id="login-title">Welcome back.</h1>
      <p className="login-subtitle">Sign in to your NetPulse account.</p>
      <form className="login-form" onSubmit={handleSubmit}>
        <label htmlFor="username">Username</label>
        <input id="username" name="username" autoComplete="username" required maxLength={255} />
        <label htmlFor="password">Password</label>
        <div className="password-field"><input id="password" name="password" type={showPassword ? 'text' : 'password'} autoComplete="current-password" required maxLength={1024} /><button type="button" className="password-toggle" aria-label={showPassword ? 'Hide password' : 'Show password'} title={showPassword ? 'Hide password' : 'Show password'} onClick={() => setShowPassword(!showPassword)}>{showPassword ? <EyeOff size={18} /> : <Eye size={18} />}</button></div>
        {error && <p className="login-error" role="alert">{error}</p>}
        <button className="login-submit" disabled={loading} type="submit">{loading ? 'Signing in...' : 'Sign in'}<ArrowRight size={17} aria-hidden="true" /></button>
      </form>
      <div className="login-secure"><LockKeyhole size={14} aria-hidden="true" /> SECURE ACCESS</div>
    </section>
    <footer className="login-footer">NETPULSE <span>/</span> NETWORK OPERATIONS</footer>
  </main>
}