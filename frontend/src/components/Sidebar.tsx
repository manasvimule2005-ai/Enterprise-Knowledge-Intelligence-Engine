import React from 'react';
import { MessageSquare, FileText, BarChart3, TestTube2, ShieldAlert } from 'lucide-react';

interface SidebarProps {
  activeTab: string;
  setActiveTab: (tab: string) => void;
  isAdmin: boolean;
  mobileOpen?: boolean;
  onCloseMobile?: () => void;
}

export const Sidebar: React.FC<SidebarProps> = ({
  activeTab,
  setActiveTab,
  isAdmin,
  mobileOpen = false,
  onCloseMobile,
}) => {
  const navItems = [
    { id: 'chat', label: 'Agentic Ask', icon: MessageSquare },
    { id: 'documents', label: 'Documents & PII', icon: FileText },
    { id: 'eval', label: 'Evaluation & Ablation', icon: TestTube2 },
    ...(isAdmin ? [{ id: 'admin', label: 'Admin & Audit', icon: BarChart3 }] : []),
  ];

  return (
    <>
      {mobileOpen && (
        <div
          onClick={onCloseMobile}
          className="fixed inset-0 bg-black/60 z-30 md:hidden"
        />
      )}
      <aside
        className={`${
          mobileOpen ? 'fixed inset-y-0 left-0 z-40 flex' : 'hidden'
        } md:static md:flex w-64 border-r border-slate-800 bg-slate-900/95 md:bg-slate-900/40 p-4 flex-col justify-between flex-shrink-0`}
      >
      <div className="space-y-1.5">
        <div className="px-3 py-2 text-[11px] font-semibold text-slate-500 uppercase tracking-wider">
          Workspace
        </div>
        {navItems.map((item) => {
          const Icon = item.icon;
          const isActive = activeTab === item.id;
          return (
            <button
              key={item.id}
              onClick={() => setActiveTab(item.id)}
              className={`w-full flex items-center space-x-3 px-3 py-2.5 rounded-xl text-sm font-medium transition ${
                isActive
                  ? 'bg-blue-600/15 text-blue-400 border border-blue-500/30 shadow-sm'
                  : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800/60 border border-transparent'
              }`}
            >
              <Icon className={`w-4 h-4 ${isActive ? 'text-blue-400' : 'text-slate-400'}`} />
              <span>{item.label}</span>
            </button>
          );
        })}
      </div>

      <div className="p-3 bg-slate-800/60 rounded-xl border border-slate-700/60 text-xs text-slate-400 space-y-2">
        <div className="flex items-center gap-1.5 text-slate-300 font-medium">
          <ShieldAlert className="w-3.5 h-3.5 text-blue-400" />
          <span>Security Guarantee</span>
        </div>
        <p className="text-[11px] leading-relaxed text-slate-400">
          ACL applied inside dense & BM25 queries before ranking. Zero-leakage verified across confidentiality tiers.
        </p>
      </div>
    </aside>
    </>
  );
};
