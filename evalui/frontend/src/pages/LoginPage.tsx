import React, { useState, useEffect } from 'react';
import { ShieldCheck, Building2, ArrowRight, CheckCircle2, Sparkles, UserPlus, LogIn, AlertCircle, GraduationCap, Briefcase, ShieldAlert, Eye, EyeOff } from 'lucide-react';
import { parseInstitutionalEmail } from '../services/identityParser';
import { User, UserRole } from '../types/auth';
import { api } from '../services/api';

interface LoginPageProps {
  onLoginSuccess: (user: User) => void;
}

export const LoginPage: React.FC<LoginPageProps> = ({ onLoginSuccess }) => {

  const [authMode, setAuthMode] = useState<'login' | 'register' | 'setup-password' | 'bootstrap-admin'>('login');
  const [adminExists, setAdminExists] = useState<boolean>(true);
  
  // Registration / Login Form Fields
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [activationToken, setActivationToken] = useState('');
  
  const [isLoading, setIsLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    api.bootstrapStatus()
      .then((res) => setAdminExists(Boolean(res?.admin_exists)))
      .catch(() => setAdminExists(true));
  }, []);


  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);

    if (!email || !email.includes('@')) {
      setErrorMsg('Please enter a valid institutional email address.');
      return;
    }

    if (!password || password.length < (authMode === 'login' ? 1 : 6)) {
      setErrorMsg(authMode === 'login' ? 'Please enter your password.' : 'Password must be at least 6 characters.');
      return;
    }

    setIsLoading(true);

    try {
      let userRes: any;
      if (authMode === 'register') {
        userRes = await api.register({
          name: name || email.split('@')[0],
          email,
          password,
        });
      } else if (authMode === 'bootstrap-admin') {
        userRes = await api.bootstrapAdmin({
          name: name || email.split('@')[0],
          email,
          password,
        });
      } else if (authMode === 'setup-password') {
        if (!activationToken.trim()) {
          setErrorMsg('Please enter the admin-issued activation token.');
          setIsLoading(false);
          return;
        }
        userRes = await api.setupPassword(email, activationToken.trim(), password);
      } else {
        userRes = await api.login(email, password);
      }
      onLoginSuccess(userRes);
    } catch (err: any) {
      const status = err?.response?.status;
      const detail = err?.response?.data?.detail || 'Authentication failed. Please check your credentials.';
      if (status === 403 && typeof detail === 'string' && detail.toLowerCase().includes('activation required')) {
        setAuthMode('setup-password');
        setErrorMsg('Account activation required. Enter your admin-issued activation token and a new password.');
      } else {
        setErrorMsg(typeof detail === 'string' ? detail : 'Authentication failed.');
      }
    } finally {
      setIsLoading(false);
    }
  };


  return (
    <div className="min-h-screen w-full bg-white grid grid-cols-1 lg:grid-cols-12 font-sans">
      
      {/* Left Panel: Full-Height Forest & Mint Brand Identity */}
      <div className="lg:col-span-5 bg-gradient-to-br from-[#062c24] via-forest-900 to-[#0d2b38] text-white p-8 sm:p-12 lg:p-14 flex flex-col justify-between relative overflow-hidden">
        
        <div className="absolute -top-24 -right-24 w-80 h-80 bg-mint-500/15 rounded-full blur-3xl pointer-events-none" />
        <div className="absolute -bottom-24 -left-24 w-80 h-80 bg-emerald-400/10 rounded-full blur-3xl pointer-events-none" />

        {/* Brand Header */}
        <div className="relative z-10 space-y-6">
          <div className="flex items-center space-x-3.5">
            <div className="w-12 h-12 rounded-2xl bg-gradient-to-br from-mint-400 to-emerald-600 text-forest-950 flex items-center justify-center shadow-lg shadow-emerald-950/40">
              <GraduationCap className="w-7 h-7 stroke-[2.2]" />
            </div>
            <div>
              <h1 className="text-2xl font-display font-bold text-white tracking-tight leading-none">
                EvalUI
              </h1>
              <p className="text-xs text-mint-300 font-sans tracking-wide mt-1">
                Evaluate. Verify. Trust.
              </p>
            </div>
          </div>

          <div className="pt-2 space-y-3">
            <div className="inline-flex items-center space-x-1.5 px-3 py-1 rounded-full bg-mint-500/15 border border-mint-400/30 text-[11px] font-medium text-mint-200">
              <Sparkles className="w-3.5 h-3.5 text-mint-300" />
              <span>Learn • Verify • Excel</span>
            </div>
            <h2 className="text-2xl font-display font-bold text-white leading-snug">
              Automated Assessment &amp; AI Reliability Platform
            </h2>
            <p className="text-xs text-emerald-100/80 leading-relaxed font-sans max-w-md">
              Sign in with your institutional email to enter your Admin, Staff, or Student workspace.
            </p>
          </div>
        </div>

        {/* Role & Feature Highlights */}
        <div className="relative z-10 py-8 space-y-3">
          <div className="flex items-start space-x-3.5 bg-white/5 border border-white/10 rounded-2xl p-3.5 backdrop-blur-sm">
            <div className="w-9 h-9 rounded-xl bg-mint-500/20 text-mint-300 flex items-center justify-center flex-shrink-0">
              <ShieldCheck className="w-4 h-4" />
            </div>
            <div>
              <p className="text-xs font-semibold text-white">Automated Evaluation</p>
              <p className="text-[11px] text-emerald-100/75 mt-0.5">PDF, image, audio &amp; video rubric scoring</p>
            </div>
          </div>

          <div className="flex items-start space-x-3.5 bg-white/5 border border-white/10 rounded-2xl p-3.5 backdrop-blur-sm">
            <div className="w-9 h-9 rounded-xl bg-emerald-500/20 text-emerald-300 flex items-center justify-center flex-shrink-0">
              <CheckCircle2 className="w-4 h-4" />
            </div>
            <div>
              <p className="text-xs font-semibold text-white">AI Content Verification</p>
              <p className="text-[11px] text-emerald-100/75 mt-0.5">Evidence grounding &amp; NLI contradiction checks</p>
            </div>
          </div>

          <div className="flex items-start space-x-3.5 bg-white/5 border border-white/10 rounded-2xl p-3.5 backdrop-blur-sm">
            <div className="w-9 h-9 rounded-xl bg-teal-500/20 text-teal-300 flex items-center justify-center flex-shrink-0">
              <Building2 className="w-4 h-4" />
            </div>
            <div>
              <p className="text-xs font-semibold text-white">Local CPU NLP Engine</p>
              <p className="text-[11px] text-emerald-100/75 mt-0.5">100% offline-ready, no external API keys</p>
            </div>
          </div>
        </div>

        {/* Bottom Status */}
        <div className="relative z-10 pt-4 border-t border-white/10 flex items-center justify-between text-[11px] text-emerald-100/80">
          <div className="flex items-center space-x-2">
            <span className="w-2 h-2 rounded-full bg-mint-400 animate-pulse" />
            <span>System Online</span>
          </div>
          <span className="text-emerald-200/60 font-mono">v1.0.0</span>
        </div>
      </div>


      {/* Right Panel: Full-Height Clean White Form */}
      <div className="lg:col-span-7 p-8 sm:p-12 lg:p-16 flex flex-col justify-between bg-white">
        <div className="max-w-md w-full mx-auto my-auto space-y-6">
          {/* Tabs: Sign In vs Registration */}
          <div className="flex border-b border-forest-100 space-x-6">
            <button
              type="button"
              onClick={() => { setAuthMode('login'); setErrorMsg(null); }}
              className={`pb-3 text-sm font-display font-bold flex items-center space-x-2 border-b-2 transition-colors ${
                authMode === 'login'
                  ? 'border-mint-500 text-forest-900 font-bold'
                  : 'border-transparent text-slate-400 hover:text-forest-700'
              }`}
            >
              <LogIn className="w-4 h-4" />
              <span>Sign In</span>
            </button>

            <button
              type="button"
              onClick={() => { setAuthMode('register'); setErrorMsg(null); }}
              className={`pb-3 text-sm font-display font-bold flex items-center space-x-2 border-b-2 transition-colors ${
                authMode === 'register'
                  ? 'border-mint-500 text-forest-900 font-bold'
                  : 'border-transparent text-slate-400 hover:text-forest-700'
              }`}
            >
              <UserPlus className="w-4 h-4" />
              <span>Register Student</span>
            </button>

            {!adminExists && (
              <button
                type="button"
                onClick={() => { setAuthMode('bootstrap-admin'); setErrorMsg(null); }}
                className={`pb-3 text-sm font-display font-bold flex items-center space-x-2 border-b-2 transition-colors ${
                  authMode === 'bootstrap-admin'
                    ? 'border-mint-500 text-forest-900 font-bold'
                    : 'border-transparent text-slate-400 hover:text-forest-700'
                }`}
              >
                <ShieldCheck className="w-4 h-4" />
                <span>Create Admin</span>
              </button>
            )}
          </div>

          <div>
            <h3 className="text-2xl font-display font-bold text-forest-950">
              {authMode === 'login'
                ? 'Welcome back!'
                : authMode === 'setup-password'
                ? 'Activate Existing Account'
                : authMode === 'bootstrap-admin'
                ? 'Create First Admin Account'
                : 'Create Student Account'}
            </h3>
            <p className="text-xs text-slate-500 mt-1 font-sans">
              {authMode === 'login' 
                ? 'Sign in with your Admin, Staff, or Student credentials to access your dashboard.'
                : authMode === 'bootstrap-admin'
                ? 'One-time setup: create the Platform Admin account. Once created, you can add Staff from Users & Roles.'
                : 'Students can self-register here. Admin and Staff accounts are created by an administrator.'}
            </p>
          </div>

          {errorMsg && (
            <div className="bg-rose-50 border border-rose-200 text-rose-800 p-3 rounded-xl text-xs flex items-center space-x-2">
              <AlertCircle className="w-4 h-4 text-rose-600 flex-shrink-0" />
              <span>{errorMsg}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            
            {/* Full Name */}
            {(authMode === 'register' || authMode === 'bootstrap-admin') && (
              <div>
                <label className="block text-xs font-semibold text-forest-900 font-sans mb-1.5">
                  Full Name
                </label>
                <input
                  type="text"
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="e.g. Arun K or Keerthana M"
                  className="w-full bg-mint-50/40 border border-slate-200 rounded-xl px-3.5 py-2.5 text-xs text-forest-950 focus:outline-none focus:border-mint-500 focus:ring-2 focus:ring-mint-100 transition-all font-sans"
                />
              </div>
            )}

            {/* Email Address */}
            <div>
              <label className="block text-xs font-semibold text-forest-900 font-sans mb-1.5">
                Institutional Email Address
              </label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="e.g. admin@evalui.local or student@sece.ac.in"
                className="w-full bg-mint-50/40 border border-slate-200 rounded-xl px-3.5 py-2.5 text-xs text-forest-950 focus:outline-none focus:border-mint-500 focus:ring-2 focus:ring-mint-100 transition-all font-mono"
              />
            </div>

            {authMode === 'setup-password' && (
              <div>
                <label className="block text-xs font-semibold text-forest-900 font-sans mb-1.5">
                  Admin-Issued Activation Token
                </label>
                <input
                  type="text"
                  required
                  value={activationToken}
                  onChange={(e) => setActivationToken(e.target.value)}
                  placeholder="Paste your activation token from an administrator"
                  className="w-full bg-mint-50/40 border border-slate-200 rounded-xl px-3.5 py-2.5 text-xs text-forest-950 focus:outline-none focus:border-mint-500 focus:ring-2 focus:ring-mint-100 transition-all font-mono"
                />
              </div>
            )}

            {/* Password */}
            <div>
              <label className="block text-xs font-semibold text-forest-900 font-sans mb-1.5">
                Password
              </label>
              <div className="relative">
                <input
                  type={showPassword ? 'text' : 'password'}
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  className="w-full bg-mint-50/40 border border-slate-200 rounded-xl pl-3.5 pr-10 py-2.5 text-xs text-forest-950 focus:outline-none focus:border-mint-500 focus:ring-2 focus:ring-mint-100 transition-all font-mono"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((prev) => !prev)}
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-forest-700"
                >
                  {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>

            <button
              type="submit"
              disabled={isLoading}
              className="w-full py-3 px-4 rounded-xl bg-gradient-to-r from-forest-800 to-emerald-700 hover:from-forest-900 hover:to-emerald-800 text-white font-display font-semibold text-xs shadow-md shadow-emerald-900/15 flex items-center justify-center space-x-2 transition-all disabled:opacity-50"
            >
              <span>
                {isLoading
                  ? 'Authenticating...'
                  : authMode === 'login'
                  ? 'Sign In'
                  : authMode === 'setup-password'
                  ? 'Activate & Set Password'
                  : authMode === 'bootstrap-admin'
                  ? 'Create Admin & Sign In'
                  : 'Register Student Account'}
              </span>
              <ArrowRight className="w-4 h-4 stroke-[2.5]" />
            </button>
          </form>

          <div className="pt-4 border-t border-slate-100 space-y-2">
            <p className="text-[11px] font-display font-semibold uppercase tracking-wider text-slate-500 text-center">
              Quick Login (Default Accounts)
            </p>
            <div className="grid grid-cols-3 gap-2">
              {[
                { label: 'SuperAdmin', email: 'admin@evalui.in', pw: 'Admin@123', cls: 'bg-slate-100 hover:bg-slate-200 text-forest-900' },
                { label: 'Faculty', email: 'faculty@sece.ac.in', pw: 'Faculty@123', cls: 'bg-forest-900 hover:bg-forest-800 text-white' },
                { label: 'Student', email: 'student@sece.ac.in', pw: 'Student@123', cls: 'bg-mint-500 hover:bg-mint-400 text-forest-950' },
              ].map((btn) => (
                <button
                  key={btn.label}
                  type="button"
                  disabled={isLoading}
                  onClick={async () => {
                    setErrorMsg(null);
                    setIsLoading(true);
                    try {
                      const userRes = await api.login(btn.email, btn.pw);
                      onLoginSuccess(userRes);
                    } catch (err: any) {
                      const detail = err?.response?.data?.detail || 'Quick login failed.';
                      setErrorMsg(typeof detail === 'string' ? detail : 'Quick login failed.');
                    } finally {
                      setIsLoading(false);
                    }
                  }}
                  className={`py-2 px-3 rounded-xl text-xs font-display font-semibold transition-colors disabled:opacity-50 ${btn.cls}`}
                >
                  {btn.label}
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* Footer Banner */}
        <div className="max-w-md w-full mx-auto pt-6 border-t border-slate-100 flex items-center justify-between text-[11px] text-slate-500">
          <span className="font-medium text-forest-700">Building trust in education with AI</span>
          <span>EvalUI – Academic Evaluation</span>
        </div>
      </div>

    </div>
  );
};
