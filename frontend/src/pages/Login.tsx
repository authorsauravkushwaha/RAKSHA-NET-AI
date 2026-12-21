import { useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth, homeRouteFor } from '../contexts/AuthContext';
import { ApiError } from '../lib/api';
import type { RoleName } from '../lib/types';

type Mode = 'password' | 'otp';

export default function Login() {
  const { login, requestOtp, otpLogin } = useAuth();
  const navigate = useNavigate();
  const [mode, setMode] = useState<Mode>('otp');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [otpTarget, setOtpTarget] = useState('');
  const [otpCode, setOtpCode] = useState('');
  const [otpSent, setOtpSent] = useState<{ delivery: string; expires_in_seconds: number; dev_otp?: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const user = await login(email.trim().toLowerCase(), password);
      navigate(homeRouteFor(user.role as RoleName), { replace: true });
    } catch (err) {
      setError(err instanceof ApiError ? String(err.detail ?? err.message) : 'Sign-in failed — is the backend running?');
    } finally {
      setBusy(false);
    }
  };

  const sendOtp = async () => {
    setError(null);
    setBusy(true);
    try {
      const res = await requestOtp(otpTarget.trim());
      setOtpSent(res);
    } catch (err) {
      setError(err instanceof ApiError ? String(err.detail ?? err.message) : 'Could not send OTP');
    } finally {
      setBusy(false);
    }
  };

  const verifyOtpAndSignIn = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const user = await otpLogin(otpTarget.trim(), otpCode.trim());
      navigate(homeRouteFor(user.role as RoleName), { replace: true });
    } catch (err) {
      setError(err instanceof ApiError ? String(err.detail ?? err.message) : 'OTP verification failed');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-shell px-4 py-10 text-ink">
      {/* ambient grid backdrop */}
      <div aria-hidden className="pointer-events-none fixed inset-0 opacity-[0.07]" style={{ backgroundImage: 'linear-gradient(#22d3ee 1px, transparent 1px), linear-gradient(90deg, #22d3ee 1px, transparent 1px)', backgroundSize: '44px 44px' }} />
      <div className="relative w-full max-w-4xl overflow-hidden rounded-2xl border border-edge bg-panel shadow-glow">
        <div className="grid md:grid-cols-2">
          {/* Brand panel */}
          <div className="flex flex-col justify-between gap-8 border-b border-edge bg-panel2/60 p-6 md:border-b-0 md:border-r">
            <div>
              <div className="flex items-center gap-3">
                <img src="/favicon.svg" alt="RAKSHA-NET AI logo" className="h-12 w-12" />
                <div>
                  <h1 className="text-2xl font-extrabold tracking-tight">RAKSHA-NET <span className="text-accent">AI</span></h1>
                  <p className="text-[10px] uppercase tracking-[0.25em] text-inkdim">Predictive Road Intelligence</p>
                </div>
              </div>
              <p className="mt-5 text-sm leading-relaxed text-inkdim">
                “Prevent the crash before it happens. Save the life if it does.”<br />
                Integrated platform connecting <span className="text-ink">RoadSense</span> monitoring, <span className="text-ink">RiskCast</span> prediction,
                the <span className="text-ink">Near-Miss Memory Engine</span>, <span className="text-ink">ImpactGuard</span> verification and
                <span className="text-ink"> LifeBridge</span> emergency coordination.
              </p>
            </div>
            <div className="space-y-2 text-[10px] leading-relaxed text-inkdim">
              <p className="font-bold uppercase tracking-widest text-accent">Road Safety Hackathon 2027 · IIT Madras</p>
              <p>Theme 01 — Safer Speeds on Rural Roads & Highways<br />Theme 03 (integrated) — Emergency Care that Saves Crash Victims</p>
              <p className="rounded-lg border border-fuchsia-500/30 bg-fuchsia-500/5 p-2 text-fuchsia-300">
                Demonstration build. Every vehicle, hospital, ambulance and incident shown here is simulated.
                RAKSHA-NET never contacts real emergency services and never overrides speed law.
              </p>
            </div>
          </div>

          {/* Form panel */}
          <div className="p-6">
            <h2 className="text-lg font-semibold">Sign in</h2>
            <Link className="mt-1 inline-block text-sm text-cyan-300" to="/odisha-safety">Odisha safety map and public reporting</Link>
            <p className="mt-0.5 text-xs text-inkdim">Drivers can sign in or create an account with a mobile number. Staff use their assigned credentials.</p>

            <div role="tablist" aria-label="Sign-in method" className="mt-4 grid grid-cols-2 gap-1 rounded-lg border border-edge bg-panel2 p-1 text-[11px] font-bold uppercase tracking-widest">
              {(['otp', 'password'] as Mode[]).map((m) => (
                <button key={m} role="tab" aria-selected={mode === m} onClick={() => { setMode(m); setError(null); }}
                  className={`rounded-md py-2 transition-colors ${mode === m ? 'bg-cyan-400/15 text-cyan-300 ring-1 ring-cyan-400/40' : 'text-inkdim hover:text-ink'}`}>
                  {m === 'password' ? 'Staff password' : 'Driver SMS code'}
                </button>
              ))}
            </div>

            {mode === 'password' && (
            <form onSubmit={submit} className="mt-4 space-y-4" noValidate={false}>
              <div>
                <label htmlFor="email" className="mb-1 block text-[10px] font-bold uppercase tracking-widest text-inkdim">Email</label>
                <input id="email" type="email" required autoComplete="username" value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="w-full rounded-lg border border-edge bg-panel2 px-3 py-2 text-sm outline-none focus:border-accent" />
              </div>
              <div>
                <label htmlFor="password" className="mb-1 block text-[10px] font-bold uppercase tracking-widest text-inkdim">Password</label>
                <input id="password" type="password" required autoComplete="current-password" value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full rounded-lg border border-edge bg-panel2 px-3 py-2 text-sm outline-none focus:border-accent" />
              </div>
              {error && <p role="alert" className="rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-300">{error}</p>}
              <button type="submit" disabled={busy}
                className="w-full rounded-lg border border-cyan-400/40 bg-cyan-400/10 py-2.5 text-sm font-bold uppercase tracking-widest text-cyan-300 transition-colors hover:bg-cyan-400/20 disabled:opacity-50">
                {busy ? 'Authenticating…' : 'Enter Control Centre'}
              </button>
            </form>
            )}

            {mode === 'otp' && (
            <form onSubmit={verifyOtpAndSignIn} className="mt-4 space-y-4">
              <div>
                <label htmlFor="otp-target" className="mb-1 block text-[10px] font-bold uppercase tracking-widest text-inkdim">Mobile number</label>
                <input id="otp-target" type="tel" required autoComplete="tel" value={otpTarget}
                  onChange={(e) => setOtpTarget(e.target.value)}
                  className="w-full rounded-lg border border-edge bg-panel2 px-3 py-2 text-sm outline-none focus:border-accent" placeholder="10-digit number or +country code" disabled={Boolean(otpSent)} />
              </div>
              {error && !otpSent && <p role="alert" className="text-sm text-red-300">{error}</p>}
              {!otpSent ? (
                <button type="button" onClick={sendOtp} disabled={busy || !otpTarget.trim()}
                  className="w-full rounded-lg border border-emerald-400/40 bg-emerald-400/10 py-2.5 text-sm font-bold uppercase tracking-widest text-emerald-300 transition-colors hover:bg-emerald-400/20 disabled:opacity-50">
                  {busy ? 'Sending…' : 'Send one-time code'}
                </button>
              ) : (
                <>
                  <p className="rounded-lg border border-emerald-500/30 bg-emerald-500/5 px-3 py-2 text-[11px] leading-snug text-emerald-200">
                    Code sent via {otpSent.delivery}. Expires in {Math.round(otpSent.expires_in_seconds / 60)} min.
                    {otpSent.dev_otp && <span className="mt-1 block font-mono text-emerald-300">dev code: {otpSent.dev_otp} <span className="text-inkdim">(dev only — never in production)</span></span>}
                  </p>
                  <div>
                    <label htmlFor="otp-code" className="mb-1 block text-[10px] font-bold uppercase tracking-widest text-inkdim">6-digit code</label>
                    <input id="otp-code" type="text" required inputMode="numeric" autoComplete="one-time-code" pattern="\d{6}" maxLength={6} value={otpCode}
                      onChange={(e) => setOtpCode(e.target.value.replace(/\D/g, ''))}
                      className="w-full rounded-lg border border-edge bg-panel2 px-3 py-2 text-center text-lg tracking-[0.4em] outline-none focus:border-accent" placeholder="••••••" />
                  </div>
                  {error && <p role="alert" className="rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-300">{error}</p>}
                  <button type="submit" disabled={busy || otpCode.length !== 6}
                    className="w-full rounded-lg border border-emerald-400/40 bg-emerald-400/10 py-2.5 text-sm font-bold uppercase tracking-widest text-emerald-300 transition-colors hover:bg-emerald-400/20 disabled:opacity-50">
                    {busy ? 'Verifying…' : 'Verify & enter'}
                  </button>
                  <button type="button" onClick={() => { setOtpSent(null); setOtpCode(''); }} disabled={busy} className="w-full text-center text-[10px] uppercase tracking-widest text-inkdim hover:text-ink">Change number or request another code</button>
                </>
              )}
            </form>
            )}


          </div>
        </div>
      </div>
    </div>
  );
}
