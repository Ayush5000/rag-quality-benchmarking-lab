import { useState } from 'react';
import { Activity, LockKeyhole, Moon, Sun } from 'lucide-react';
import { login, register } from '../services/api';
import { useTheme } from '../context/themeState';
import { useToast } from '../context/toastState';
import { Banner } from '../components/UI';

export default function AuthPage({ onAuthenticated }) {
  const { theme, toggleTheme } = useTheme();
  const { pushToast } = useToast();
  const [mode, setMode] = useState('login');
  const [username, setUsername] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      if (mode === 'login') {
        const res = await login({ email: email.trim(), password });
        const userObj = res.user || res;
        const notif = res.notification;
        setPassword('');
        if (notif?.email_sent) {
          pushToast(`You are logged in! Confirmation email sent to ${userObj.email}.`, 'success');
        } else {
          pushToast(
            `You are logged in as ${userObj.username ? `@${userObj.username}` : userObj.email}! (${notif?.email_status || 'Configure SMTP in Settings for email alerts'})`,
            'success',
            6000
          );
        }
        onAuthenticated(userObj);
      } else {
        const user = await register({ username: username.trim(), email: email.trim(), password });
        setPassword('');
        pushToast(`Account created! You are logged in as @${user.username || user.email}.`, 'success');
        onAuthenticated(user);
      }
    } catch (err) {
      setPassword('');
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-screen">
      <button
        type="button"
        className="icon-button auth-theme-btn"
        onClick={toggleTheme}
        aria-label="Toggle theme"
      >
        {theme === 'light' ? <Moon size={17} /> : <Sun size={17} />}
      </button>

      <section className="auth-card">
        <div className="brand-row" style={{ padding: 0, marginBottom: 22 }}>
          <div className="brand-logo">
            <Activity size={19} strokeWidth={2.3} />
          </div>
          <div className="brand-text">
            <strong>
              RAG<span>LAB</span>
            </strong>
            <small>Quality &amp; Benchmarking Platform</small>
          </div>
        </div>

        <div className="eyebrow">ISOLATED EVALUATION WORKSPACE</div>
        <h1>{mode === 'login' ? 'Sign in to RAGLAB' : 'Create your account'}</h1>
        <p className="page-subtitle" style={{ marginBottom: 18 }}>
          Connect external RAG APIs, run repeatable benchmarks, and inspect failure telemetry. Session expires when you close the app.
        </p>

        <Banner message={error} onClose={() => setError('')} />

        <form className="form-grid" onSubmit={submit} autoComplete="off">
          {mode === 'register' && (
            <label className="field">
              <span>Username *</span>
              <input
                type="text"
                name="raglab_username"
                autoComplete="username"
                required
                minLength={3}
                maxLength={60}
                pattern="[A-Za-z0-9_.\-]+"
                title="3-60 characters: letters, numbers, _, ., -"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="e.g. ayush_rag"
              />
            </label>
          )}
          <label className="field">
            <span>{mode === 'login' ? 'Username or Email' : 'Email Address *'}</span>
            <input
              type={mode === 'login' ? 'text' : 'email'}
              autoComplete={mode === 'login' ? 'username' : 'email'}
              required
              minLength={3}
              maxLength={254}
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder={mode === 'login' ? 'Username or engineer@company.com' : 'engineer@company.com'}
            />
          </label>
          <label className="field">
            <span>Password</span>
            <input
              type="password"
              autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
              required
              minLength={mode === 'register' ? 10 : 1}
              maxLength={128}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={mode === 'register' ? 'At least 10 characters' : 'Enter your password'}
            />
          </label>
          <button type="submit" className="btn btn-primary btn-full" disabled={busy}>
            {busy ? 'Authenticating…' : mode === 'login' ? 'Sign In' : 'Create Account'}
          </button>
        </form>

        <div className="auth-switch">
          {mode === 'login' ? "Don't have an account?" : 'Already have an account?'}{' '}
          <button
            type="button"
            onClick={() => {
              setMode(mode === 'login' ? 'register' : 'login');
              setPassword('');
              setError('');
            }}
          >
            {mode === 'login' ? 'Create account' : 'Sign in'}
          </button>
        </div>

        <div className="auth-foot">
          <LockKeyhole size={14} />
          <span>PBKDF2-SHA256 hashed credentials · Optional SMTP login email alert via .env</span>
        </div>
      </section>
    </main>
  );
}
