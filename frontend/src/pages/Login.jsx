import { useState, useMemo } from 'react'
import { useAuth } from '../auth'
import { Btn, ErrorBox, Field, useLoad } from '../ui'
import { api } from '../api'

// Validation helpers
const NAME_REGEX = /^[A-Za-z\s.'-]+$/
const EMAIL_REGEX = /^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$/

export default function Login() {
  const { login, register } = useAuth()
  const [mode, setMode] = useState('login')
  const [f, setF] = useState({ name: '', email: '', password: '', confirmPassword: '' })
  const [showPassword, setShowPassword] = useState(false)
  const [err, setErr] = useState(null)
  const [busy, setBusy] = useState(false)
  const demo = useLoad(() => api.get('/meta/demo'), [])

  // Validation logic
  const isNameCharOnly = (val) => val === '' || NAME_REGEX.test(val)
  const isNameValid = useMemo(() => {
    const letters = f.name.replace(/[^A-Za-z]/g, '')
    return letters.length >= 2 && NAME_REGEX.test(f.name.trim())
  }, [f.name])

  const isEmailValid = useMemo(() => {
    return EMAIL_REGEX.test(f.email.trim())
  }, [f.email])

  const passwordChecks = useMemo(() => {
    const p = f.password
    return {
      length: p.length >= 8,
      letter: /[A-Za-z]/.test(p),
      number: /\d/.test(p),
      special: /[^A-Za-z0-9]/.test(p),
      matches: mode === 'register' ? p.length > 0 && p === f.confirmPassword : true
    }
  }, [f.password, f.confirmPassword, mode])

  const isPasswordValid = mode === 'login'
    ? f.password.length > 0
    : passwordChecks.length && passwordChecks.letter && passwordChecks.number && passwordChecks.matches

  const handleNameChange = (e) => {
    const val = e.target.value
    // Strictly prevent typing digits and illegal symbols
    if (isNameCharOnly(val)) {
      setF((prev) => ({ ...prev, name: val }))
      setErr(null)
    }
  }

  const handleEmailChange = (e) => {
    setF((prev) => ({ ...prev, email: e.target.value }))
    setErr(null)
  }

  const handlePasswordChange = (key) => (e) => {
    setF((prev) => ({ ...prev, [key]: e.target.value }))
    setErr(null)
  }

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setErr(null)

    if (mode === 'register') {
      if (!isNameValid) {
        setBusy(false)
        return setErr(new Error('Please enter a valid full name (letters only, at least 2 characters)'))
      }
      if (!isEmailValid) {
        setBusy(false)
        return setErr(new Error('Please enter a valid e-mail address'))
      }
      if (!passwordChecks.length || !passwordChecks.letter || !passwordChecks.number) {
        setBusy(false)
        return setErr(new Error('Password must be at least 8 characters and include both letters and numbers'))
      }
      if (f.password !== f.confirmPassword) {
        setBusy(false)
        return setErr(new Error('Passwords do not match'))
      }
    } else {
      if (!isEmailValid) {
        setBusy(false)
        return setErr(new Error('Please enter a valid e-mail address'))
      }
    }

    try {
      if (mode === 'login') {
        await login(f.email.trim(), f.password)
      } else {
        await register(f.name.trim(), f.email.trim(), f.password)
      }
    } catch (x) {
      setErr(x)
    } finally {
      setBusy(false)
    }
  }

  const switchMode = (newMode) => {
    setMode(newMode)
    setErr(null)
    setF({ name: '', email: '', password: '', confirmPassword: '' })
  }

  const d = demo.data

  return (
    <div className="auth">
      <div className="story">
        <div className="big">24</div>
        <div className="stack">
          <h1>Your day, planned by something that learns how you work.</h1>
          <p className="muted">
            AI scheduling, productivity prediction, burnout and procrastination alerts, voice commands and automatic time tracking. All free and open source.
          </p>
        </div>
        <p className="small muted">TimeAI - Time Management System using AI</p>
      </div>

      <form className="form auth-secure-form" onSubmit={submit} noValidate>
        <div className="auth-header">
          <h2>{mode === 'login' ? 'Sign in' : 'Create your account'}</h2>
          <p className="small muted">
            {mode === 'register' 
              ? 'Complete each step to setup your secure account' 
              : 'Enter your credentials to access your dashboard'}
          </p>
        </div>

        {/* ================= REGISTER FLOW (Name -> Email -> Password) ================= */}
        {mode === 'register' && (
          <>
            {/* STEP 1: Full Name */}
            <Field label={<span>Full Name <span className="req">*</span></span>}>
              <div className="input-wrap">
                <input
                  type="text"
                  value={f.name}
                  onChange={handleNameChange}
                  placeholder="e.g. Akash Wilson"
                  required
                  autoFocus
                  autoComplete="name"
                  className={f.name.length > 0 ? (isNameValid ? 'input-valid' : 'input-invalid') : ''}
                />
                {isNameValid && <span className="valid-badge" title="Valid name">&#10003;</span>}
              </div>
              <span className="field-hint">
                {f.name.length > 0 && !isNameValid 
                  ? 'Letters and spaces only (minimum 2 characters)' 
                  : 'Characters only (no numbers allowed)'}
              </span>
            </Field>

            {/* STEP 2: Email (Unlocked only after valid Name) */}
            {isNameValid ? (
              <Field label={<span>E-mail Address <span className="req">*</span></span>}>
                <div className="input-wrap">
                  <input
                    type="email"
                    value={f.email}
                    onChange={handleEmailChange}
                    placeholder="you@example.com"
                    required
                    autoComplete="email"
                    className={f.email.length > 0 ? (isEmailValid ? 'input-valid' : 'input-invalid') : ''}
                  />
                  {isEmailValid && <span className="valid-badge" title="Valid email">&#10003;</span>}
                </div>
                <span className="field-hint">
                  {f.email.length > 0 && !isEmailValid 
                    ? 'Enter a valid e-mail (e.g. name@domain.com)' 
                    : 'We will use this to send notifications'}
                </span>
              </Field>
            ) : (
              <div className="step-locked">
                <span className="lock-icon">&#128274;</span>
                <span>Enter your name above to unlock email entry</span>
              </div>
            )}

            {/* STEP 3: Password & Confirmation (Unlocked only after valid Name AND Email) */}
            {isNameValid && isEmailValid ? (
              <>
                <Field label={<span>Create Password <span className="req">*</span></span>}>
                  <div className="input-wrap">
                    <input
                      type={showPassword ? 'text' : 'password'}
                      value={f.password}
                      onChange={handlePasswordChange('password')}
                      placeholder="Min. 8 characters"
                      required
                      autoComplete="new-password"
                      className={f.password.length > 0 ? (passwordChecks.length && passwordChecks.letter && passwordChecks.number ? 'input-valid' : 'input-invalid') : ''}
                    />
                    <button
                      type="button"
                      className="pwd-toggle"
                      onClick={() => setShowPassword(!showPassword)}
                      tabIndex="-1"
                    >
                      {showPassword ? 'Hide' : 'Show'}
                    </button>
                  </div>
                  <div className="pwd-checklist">
                    <span className={passwordChecks.length ? 'chk-pass' : 'chk-fail'}>
                      {passwordChecks.length ? '✓' : '•'} 8+ chars
                    </span>
                    <span className={passwordChecks.letter ? 'chk-pass' : 'chk-fail'}>
                      {passwordChecks.letter ? '✓' : '•'} Letters
                    </span>
                    <span className={passwordChecks.number ? 'chk-pass' : 'chk-fail'}>
                      {passwordChecks.number ? '✓' : '•'} Numbers
                    </span>
                  </div>
                </Field>

                <Field label={<span>Confirm Password <span className="req">*</span></span>}>
                  <div className="input-wrap">
                    <input
                      type={showPassword ? 'text' : 'password'}
                      value={f.confirmPassword}
                      onChange={handlePasswordChange('confirmPassword')}
                      placeholder="Re-enter password"
                      required
                      autoComplete="new-password"
                      className={f.confirmPassword.length > 0 ? (passwordChecks.matches ? 'input-valid' : 'input-invalid') : ''}
                    />
                    {f.confirmPassword.length > 0 && passwordChecks.matches && (
                      <span className="valid-badge" title="Passwords match">&#10003;</span>
                    )}
                  </div>
                  {f.confirmPassword.length > 0 && !passwordChecks.matches && (
                    <span className="field-hint err-text">Passwords do not match</span>
                  )}
                </Field>
              </>
            ) : isNameValid ? (
              <div className="step-locked">
                <span className="lock-icon">&#128274;</span>
                <span>Enter a valid email address to unlock password fields</span>
              </div>
            ) : null}
          </>
        )}

        {/* ================= SIGN IN FLOW (Email -> Password) ================= */}
        {mode === 'login' && (
          <>
            <Field label={<span>E-mail Address <span className="req">*</span></span>}>
              <div className="input-wrap">
                <input
                  type="email"
                  value={f.email}
                  onChange={handleEmailChange}
                  placeholder="you@example.com"
                  required
                  autoFocus
                  autoComplete="email"
                  className={f.email.length > 0 ? (isEmailValid ? 'input-valid' : 'input-invalid') : ''}
                />
                {isEmailValid && <span className="valid-badge" title="Valid email">&#10003;</span>}
              </div>
              {f.email.length > 0 && !isEmailValid && (
                <span className="field-hint err-text">Please enter a valid e-mail address format</span>
              )}
            </Field>

            {/* In Login: Password opens once valid email is supplied */}
            {isEmailValid ? (
              <Field label={<span>Password <span className="req">*</span></span>}>
                <div className="input-wrap">
                  <input
                    type={showPassword ? 'text' : 'password'}
                    value={f.password}
                    onChange={handlePasswordChange('password')}
                    placeholder="Enter your password"
                    required
                    autoComplete="current-password"
                  />
                  <button
                    type="button"
                    className="pwd-toggle"
                    onClick={() => setShowPassword(!showPassword)}
                    tabIndex="-1"
                  >
                    {showPassword ? 'Hide' : 'Show'}
                  </button>
                </div>
              </Field>
            ) : (
              <div className="step-locked">
                <span className="lock-icon">&#128274;</span>
                <span>Enter a valid email to unlock password field</span>
              </div>
            )}
          </>
        )}

        <ErrorBox error={err} />

        <Btn
          kind="primary"
          disabled={busy || !isPasswordValid || !isEmailValid || (mode === 'register' && !isNameValid)}
          style={{ width: '100%', marginTop: 8 }}
        >
          {busy ? 'Verifying...' : mode === 'login' ? 'Sign in securely' : 'Complete Registration'}
        </Btn>

        <button
          type="button"
          className="btn ghost"
          onClick={() => switchMode(mode === 'login' ? 'register' : 'login')}
          style={{ width: '100%' }}
        >
          {mode === 'login' ? "Don't have an account? Sign up" : 'Already have an account? Sign in'}
        </button>

        {d?.enabled && (
          <div className="demo">
            <p className="small muted">Quick demo accounts (password <b>{d.password}</b>):</p>
            {d.accounts.map((a) => (
              <button
                type="button"
                key={a.email}
                onClick={() => setF({ name: a.email.split('@')[0], email: a.email, password: d.password, confirmPassword: d.password })}
              >
                <span>{a.email}</span>
                <span className="muted small">{a.role} - {a.note}</span>
              </button>
            ))}
          </div>
        )}
      </form>
    </div>
  )
}
