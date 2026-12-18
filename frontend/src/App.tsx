import React, { useState, useEffect } from 'react';
import { Navbar } from './components/Navbar';
import { Sidebar } from './components/Sidebar';
import { ChatView } from './components/ChatView';
import { DocumentManager } from './components/DocumentManager';
import { AdminDashboard } from './components/AdminDashboard';
import { EvalView } from './components/EvalView';
import { loginApi, getHealthApi } from './api/client';

export const App: React.FC = () => {
  const [token, setToken] = useState<string>('');
  const [role, setRole] = useState<string>('employee');
  const [department, setDepartment] = useState<string>('engineering');
  const [userEmail, setUserEmail] = useState<string>('employee@acme.com');
  const [activeTab, setActiveTab] = useState<string>('chat');
  const [systemHealth, setSystemHealth] = useState<string>('Checking...');
  const [theme, setTheme] = useState<'dark' | 'light'>('dark');
  const [showLoginModal, setShowLoginModal] = useState<boolean>(false);
  const [loginEmail, setLoginEmail] = useState<string>('');
  const [loginPassword, setLoginPassword] = useState<string>('');
  const [loginError, setLoginError] = useState<string>('');
  const [isLoggingIn, setIsLoggingIn] = useState<boolean>(false);
  const [switchingRole, setSwitchingRole] = useState<string | null>(null);
  const [mobileMenuOpen, setMobileMenuOpen] = useState<boolean>(false);

  const toggleTheme = () => {
    setTheme((prev) => (prev === 'dark' ? 'light' : 'dark'));
  };

  // Authenticate via real POST /auth/login JWT endpoint
  const switchUser = async (newRole: string, _newDept: string) => {
    setSwitchingRole(newRole);
    setLoginError('');
    try {
      let email = 'employee@acme.com';
      let pass = 'employee123';
      if (newRole === 'manager') {
        email = 'manager@acme.com';
        pass = 'manager123';
      } else if (newRole === 'admin') {
        email = 'admin@acme.com';
        pass = 'admin123';
      }
      const data = await loginApi(email, pass);
      setToken(data.access_token);
      setRole(data.role);
      setDepartment(data.department);
      setUserEmail(email);
      if (data.role !== 'admin' && activeTab === 'admin') {
        setActiveTab('chat');
      }
    } catch (err: any) {
      setLoginError(err?.message || 'Role authentication failed');
      setShowLoginModal(true);
    } finally {
      setSwitchingRole(null);
    }
  };

  const handleManualLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoginError('');
    setIsLoggingIn(true);
    try {
      const data = await loginApi(loginEmail.trim(), loginPassword);
      setToken(data.access_token);
      setRole(data.role);
      setDepartment(data.department);
      setUserEmail(loginEmail.trim());
      setShowLoginModal(false);
      setLoginPassword('');
      if (data.role !== 'admin' && activeTab === 'admin') {
        setActiveTab('chat');
      }
    } catch (err: any) {
      setLoginError(err?.message || 'Invalid credentials');
    } finally {
      setIsLoggingIn(false);
    }
  };

  const handleSignOut = () => {
    setToken('');
    setRole('');
    setDepartment('');
    setUserEmail('');
    setActiveTab('chat');
    setShowLoginModal(true);
  };

  useEffect(() => {
    switchUser('employee', 'engineering');
    const checkHealth = async () => {
      try {
        const res = await getHealthApi();
        setSystemHealth(res.status === 'healthy' ? 'Healthy' : res.status);
      } catch {
        setSystemHealth('Offline');
      }
    };
    checkHealth();
    const timer = setInterval(checkHealth, 30000);
    return () => clearInterval(timer);
  }, []);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && showLoginModal && token) {
        setShowLoginModal(false);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [showLoginModal, token]);

  return (
    <div
      data-theme={theme}
      className="flex flex-col h-screen w-screen bg-slate-950 text-slate-100 font-sans overflow-hidden transition-colors duration-200"
    >
      <Navbar
        currentRole={role}
        department={department}
        userEmail={userEmail}
        isAuthenticated={Boolean(token)}
        switchingRole={switchingRole}
        onSwitchUser={switchUser}
        onOpenLogin={() => {
          setLoginError('');
          setShowLoginModal(true);
        }}
        onSignOut={handleSignOut}
        onToggleMobileMenu={() => setMobileMenuOpen((v) => !v)}
        systemHealth={systemHealth}
        theme={theme}
        onToggleTheme={toggleTheme}
      />
      <div className="flex flex-1 overflow-hidden relative">
        <Sidebar
          activeTab={activeTab}
          setActiveTab={(tab) => {
            setActiveTab(tab);
            setMobileMenuOpen(false);
          }}
          isAdmin={role === 'admin'}
          mobileOpen={mobileMenuOpen}
          onCloseMobile={() => setMobileMenuOpen(false)}
        />
        <main className="flex-1 flex overflow-hidden">
          {!token ? (
            <div className="flex-1 flex items-center justify-center p-6">
              <div className="max-w-md w-full bg-slate-900 border border-slate-800 rounded-2xl p-6 text-center space-y-4">
                <h2 className="text-lg font-semibold text-slate-100">Authentication Required</h2>
                <p className="text-sm text-slate-400">
                  Sign in with your enterprise credentials to access permission-filtered knowledge and documents.
                </p>
                <button
                  onClick={() => setShowLoginModal(true)}
                  className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-sm font-medium transition"
                >
                  Sign In
                </button>
              </div>
            </div>
          ) : (
            <>
              {activeTab === 'chat' && <ChatView token={token} />}
              {activeTab === 'documents' && <DocumentManager token={token} role={role} />}
              {activeTab === 'eval' && <EvalView token={token} role={role} />}
              {activeTab === 'admin' && role === 'admin' && <AdminDashboard token={token} />}
            </>
          )}
        </main>
      </div>

      {showLoginModal && (
        <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-slate-700 rounded-2xl w-full max-w-md p-6 shadow-2xl space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-semibold text-slate-100">Enterprise Sign In</h2>
              {token && (
                <button
                  onClick={() => setShowLoginModal(false)}
                  className="text-slate-400 hover:text-slate-200 text-sm"
                >
                  Close
                </button>
              )}
            </div>
            <form onSubmit={handleManualLogin} className="space-y-3">
              <div>
                <label className="block text-xs font-medium text-slate-400 mb-1">Email</label>
                <input
                  type="email"
                  required
                  value={loginEmail}
                  onChange={(e) => setLoginEmail(e.target.value)}
                  placeholder="user@acme.com"
                  className="w-full px-3 py-2 rounded-lg bg-slate-800 border border-slate-700 text-sm text-slate-100 focus:outline-none focus:border-blue-500"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-400 mb-1">Password</label>
                <input
                  type="password"
                  required
                  value={loginPassword}
                  onChange={(e) => setLoginPassword(e.target.value)}
                  placeholder="••••••••"
                  className="w-full px-3 py-2 rounded-lg bg-slate-800 border border-slate-700 text-sm text-slate-100 focus:outline-none focus:border-blue-500"
                />
              </div>
              {loginError && (
                <div className="text-xs text-red-400 bg-red-500/10 border border-red-500/20 rounded-lg px-3 py-2">
                  {loginError}
                </div>
              )}
              <div className="flex items-center justify-end gap-2 pt-2">
                {token && (
                  <button
                    type="button"
                    onClick={() => setShowLoginModal(false)}
                    className="px-3 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-medium"
                  >
                    Cancel
                  </button>
                )}
                <button
                  type="submit"
                  disabled={isLoggingIn}
                  className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white text-xs font-medium"
                >
                  {isLoggingIn ? 'Signing in...' : 'Sign In'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
