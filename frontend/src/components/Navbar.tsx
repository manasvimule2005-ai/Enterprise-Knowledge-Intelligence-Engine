import React from 'react';
import { ShieldCheck, Cpu, Sun, Moon, LogIn, LogOut, Menu } from 'lucide-react';

interface NavbarProps {
  currentRole: string;
  department: string;
  userEmail: string;
  isAuthenticated: boolean;
  switchingRole?: string | null;
  onSwitchUser: (role: string, department: string) => void;
  onOpenLogin: () => void;
  onSignOut: () => void;
  onToggleMobileMenu: () => void;
  systemHealth: string;
  theme: 'dark' | 'light';
  onToggleTheme: () => void;
}

export const Navbar: React.FC<NavbarProps> = ({
  currentRole,
  department,
  userEmail,
  isAuthenticated,
  switchingRole,
  onSwitchUser,
  onOpenLogin,
  onSignOut,
  onToggleMobileMenu,
  systemHealth,
  theme,
  onToggleTheme,
}) => {
  return (
    <header className="min-h-16 border-b border-slate-800 bg-slate-900/80 backdrop-blur px-4 md:px-6 py-2 flex flex-wrap items-center justify-between gap-3 z-20 sticky top-0">
      <div className="flex items-center space-x-3">
        <button
          type="button"
          onClick={onToggleMobileMenu}
          aria-label="Toggle navigation menu"
          className="md:hidden p-2 rounded-lg bg-slate-800 border border-slate-700 text-slate-300 hover:text-white"
        >
          <Menu className="w-4 h-4" />
        </button>
        <div className="w-9 h-9 rounded-lg bg-gradient-to-tr from-blue-600 to-indigo-500 flex items-center justify-center shadow-lg shadow-blue-500/20 flex-shrink-0">
          <Cpu className="w-5 h-5 text-white" />
        </div>
        <div>
          <h1 className="text-sm md:text-base font-semibold text-slate-100 flex items-center gap-2">
            <span>Enterprise Knowledge Engine</span>
            <span className="hidden sm:inline-block text-xs font-mono font-normal bg-blue-500/10 text-blue-400 border border-blue-500/20 px-2 py-0.5 rounded-full">
              v1.0.0
            </span>
          </h1>
          <p className="hidden sm:block text-xs text-slate-400">Permission-Aware Agentic RAG Platform</p>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2 md:gap-3">
        {/* System Health */}
        <div
          className={`hidden sm:flex items-center space-x-1.5 px-2.5 py-1 rounded-full border text-xs ${
            systemHealth === 'Offline'
              ? 'bg-rose-500/10 border-rose-500/20 text-rose-400'
              : 'bg-emerald-500/10 border-emerald-500/20 text-emerald-400'
          }`}
        >
          <span
            className={`w-1.5 h-1.5 rounded-full ${
              systemHealth === 'Offline' ? 'bg-rose-400' : 'bg-emerald-400 animate-pulse'
            }`}
          ></span>
          <span>System {systemHealth}</span>
        </div>

        {/* User Role Switcher */}
        <div className="flex items-center bg-slate-800 border border-slate-700/80 rounded-lg p-1 text-xs">
          <span className="hidden lg:inline text-slate-400 px-2 font-medium">Role:</span>
          <button
            type="button"
            disabled={Boolean(switchingRole)}
            onClick={() => onSwitchUser('employee', 'engineering')}
            className={`px-2 md:px-2.5 py-1 rounded-md transition font-medium disabled:opacity-50 ${
              currentRole === 'employee'
                ? 'bg-blue-600 text-white shadow-sm'
                : 'text-slate-300 hover:text-white hover:bg-slate-700/50'
            }`}
          >
            {switchingRole === 'employee' ? '...' : 'Employee'}
          </button>
          <button
            type="button"
            disabled={Boolean(switchingRole)}
            onClick={() => onSwitchUser('manager', 'engineering')}
            className={`px-2 md:px-2.5 py-1 rounded-md transition font-medium disabled:opacity-50 ${
              currentRole === 'manager'
                ? 'bg-purple-600 text-white shadow-sm'
                : 'text-slate-300 hover:text-white hover:bg-slate-700/50'
            }`}
          >
            {switchingRole === 'manager' ? '...' : 'Manager'}
          </button>
          <button
            type="button"
            disabled={Boolean(switchingRole)}
            onClick={() => onSwitchUser('admin', 'it')}
            className={`px-2 md:px-2.5 py-1 rounded-md transition font-medium disabled:opacity-50 ${
              currentRole === 'admin'
                ? 'bg-amber-600 text-white shadow-sm'
                : 'text-slate-300 hover:text-white hover:bg-slate-700/50'
            }`}
          >
            {switchingRole === 'admin' ? '...' : 'Admin'}
          </button>
        </div>

        {/* Current ACL Status Badge */}
        {isAuthenticated ? (
          <div className="flex items-center gap-1.5 px-3 py-1 rounded-lg bg-slate-800 border border-slate-700 text-xs font-mono" title={userEmail}>
            <ShieldCheck className="w-3.5 h-3.5 text-blue-400" />
            <span className="text-slate-300 capitalize">{currentRole}</span>
            <span className="text-slate-600">•</span>
            <span className="text-blue-400 uppercase tracking-wider">{department}</span>
          </div>
        ) : (
          <span className="px-2.5 py-1 rounded-lg bg-slate-800 border border-slate-700 text-xs text-slate-400">
            Signed out
          </span>
        )}

        {/* Sign In / Sign Out */}
        <button
          onClick={onOpenLogin}
          title="Sign in with email and password"
          className="flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-slate-800 border border-slate-700 text-xs text-slate-300 hover:text-white hover:bg-slate-700 transition"
        >
          <LogIn className="w-3.5 h-3.5" />
          <span>Sign In</span>
        </button>
        {isAuthenticated && (
          <button
            onClick={onSignOut}
            title="Sign out"
            className="flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-slate-800 border border-slate-700 text-xs text-slate-300 hover:text-red-300 hover:bg-slate-700 transition"
          >
            <LogOut className="w-3.5 h-3.5" />
          </button>
        )}

        {/* Theme Toggle */}
        <button
          onClick={onToggleTheme}
          aria-label="Toggle dark or light mode"
          title={`Switch to ${theme === 'dark' ? 'light' : 'dark'} mode`}
          className="p-2 rounded-lg bg-slate-800 border border-slate-700 text-slate-300 hover:text-white hover:bg-slate-700 transition"
        >
          {theme === 'dark' ? <Sun className="w-4 h-4 text-amber-400" /> : <Moon className="w-4 h-4 text-blue-400" />}
        </button>
      </div>
    </header>
  );
};
