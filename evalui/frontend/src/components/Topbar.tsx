import React, { useState } from 'react';
import { Menu, Cpu, LogOut } from 'lucide-react';
import { User } from '../types/auth';
import { AiEngineStatusModal } from './AiEngineStatusModal';

interface TopbarProps {
  user: User | null;
  activeTab?: string;
  setActiveTab?: (tab: string) => void;
  healthStatus?: any;
  onLogout?: () => void;
}

export const Topbar: React.FC<TopbarProps> = ({ user, healthStatus, onLogout }) => {

  const [isStatusModalOpen, setIsStatusModalOpen] = useState(false);

  const isReady = healthStatus?.models_loaded || healthStatus?.ai_engine === 'ready';

  const roleLabel = user?.role === 'STUDENT'
    ? `Student • ${user.department || 'CSBS'}`
    : user?.role === 'ORG_ADMIN'
    ? 'Organization Admin'
    : `Faculty • ${user?.department || 'CSBS'}`;

  return (
    <>
      <header className="min-h-20 bg-white border-b border-[#dbe7e4] px-4 md:px-8 flex items-center justify-between gap-4 sticky top-0 z-20">
        
        <label htmlFor="mobile-nav-toggle" className="lg:hidden inline-flex h-11 w-11 cursor-pointer items-center justify-center rounded-xl border border-[#c8d9d5] text-[#173e45]" aria-label="Open menu"><Menu className="w-5 h-5" /></label>
        <div className="min-w-0 flex-1"><p className="text-[11px] font-bold uppercase tracking-[.18em] text-[#087d82]">EvalUI workspace</p><p className="truncate font-display text-lg font-bold text-[#10283d]">{user?.role === 'STUDENT' ? 'Your learning dashboard' : 'Faculty workspace'}</p></div>
        {/* Search Bar */}
        {/* Right Controls */}
        <div className="flex items-center space-x-4">
          
          {/* Local AI Engine Health Badge (Clickable for status panel) */}
          <button
            onClick={() => setIsStatusModalOpen(true)}
            className={`flex items-center space-x-2 px-3 py-1.5 rounded-full text-xs font-mono transition-all border cursor-pointer ${
              isReady
                ? 'bg-mint-50 border-mint-200 text-forest-900 hover:bg-mint-100'
                : 'bg-amber-50 border-amber-200 text-amber-900 hover:bg-amber-100'
            }`}
          >
            <span className={`w-2 h-2 rounded-full ${isReady ? 'bg-mint-500 animate-pulse' : 'bg-amber-500 animate-ping'}`}></span>
            <Cpu className="w-3.5 h-3.5 text-forest-700" />
            <span className="font-semibold">
              {isReady ? '🟢 Local AI Engine Ready' : '🟡 AI Engine Initializing'}
            </span>
          </button>

          {/* User Profile & Logout Pill */}
          <div className="flex items-center space-x-3 pl-2 border-l border-forest-100">
            <div className="w-9 h-9 rounded-full bg-forest-900 text-mint-300 font-display font-semibold text-xs flex items-center justify-center border border-forest-700 shadow-sm">
              {user?.name?.charAt(0) || 'U'}
            </div>
            <div className="hidden sm:block text-left">
              <div className="text-xs font-sans font-bold text-forest-900 leading-tight">
                {user?.name || 'User'}
              </div>
              <div className="text-[10px] font-sans text-forest-500 leading-tight">
                {roleLabel}
              </div>
            </div>
            <button
              onClick={onLogout}
              title="Log Out"
              className="flex items-center space-x-1 text-xs text-rose-600 hover:text-rose-700 bg-rose-50 hover:bg-rose-100 border border-rose-200 px-2.5 py-1.5 rounded-lg font-medium transition-colors ml-2"
            >
              <LogOut className="w-3.5 h-3.5" />
              <span className="hidden md:inline">Logout</span>
            </button>
          </div>

        </div>

      </header>

      {/* AI Engine Detailed Status Modal */}
      <AiEngineStatusModal
        isOpen={isStatusModalOpen}
        onClose={() => setIsStatusModalOpen(false)}
        healthStatus={healthStatus}
      />
    </>
  );
};
