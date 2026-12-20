import React from 'react';
import { 
  LayoutDashboard, 
  BookOpen, 
  PlusCircle, 
  FileText, 
  Send, 
  CheckSquare, 
  BarChart3, 
  Users, 
  Building2, 
  Settings, 
  HelpCircle, 
  LogOut, 
  User as UserIcon,
  ShieldCheck,
  Zap,
  GraduationCap,
  Trophy
} from 'lucide-react';
import { User, UserRole } from '../types/auth';

interface AppSidebarProps {
  user: User | null;
  activeTab: string;
  setActiveTab: (tab: string) => void;
  onLogout: () => void;
  planFeatures?: string[];
}

export const AppSidebar: React.FC<AppSidebarProps> = ({
  user,
  activeTab,
  setActiveTab,
  onLogout,
  planFeatures
}) => {

  const role: UserRole = user?.role || 'STAFF';

  // Navigation Items per Role
  const getNavItems = () => {
    if (role === 'PLATFORM_ADMIN') {
      return [
        { id: 'dashboard', label: 'SuperAdmin Overview', icon: LayoutDashboard },
        { id: 'users', label: 'All Colleges & Users', icon: Users },
        { id: 'reports', label: 'Platform Analytics', icon: BarChart3 },
        { id: 'settings', label: 'Platform AI Rules', icon: Settings },
      ];
    }

    if (role === 'ORG_ADMIN') {
      return [
        { id: 'dashboard', label: 'Institution Overview', icon: LayoutDashboard },
        { id: 'users', label: 'Institution Users', icon: Users },
        { id: 'reports', label: 'Institution Analytics', icon: BarChart3 },
        { id: 'settings', label: 'Institution Settings', icon: Settings },
      ];
    }

    if (role === 'STUDENT') {
      return [
        { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
        { id: 'my-assignments', label: 'Assignments', icon: BookOpen },
        { id: 'submissions', label: 'My Submissions', icon: Send },
        { id: 'results', label: 'Results', icon: CheckSquare },
        { id: 'leaderboard', label: 'Leaderboard', icon: Trophy },
        { id: 'profile', label: 'Profile', icon: UserIcon },
      ];
    }

    // FACULTY / TUTOR Navigation Workflow
    const facultyItems = [
      { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
      { id: 'assignments', label: 'Assignments', icon: BookOpen },
      { id: 'create-assignment', label: 'Create Assignment', icon: PlusCircle },
      { id: 'faculty-workspace', label: 'Faculty Workspace', icon: FileText },
      { id: 'evaluations', label: 'Submissions & Evaluations', icon: Send },
      { id: 'leaderboard', label: 'Leaderboard', icon: Trophy },
      { id: 'reliability-inspector', label: 'Evidence Gap Lab', icon: ShieldCheck },
      { id: 'reports', label: 'Reports', icon: BarChart3 },
      { id: 'profile', label: 'Profile', icon: UserIcon },
    ];
    if (planFeatures && !planFeatures.includes('rag_ps2')) {
      return facultyItems.filter((item) => item.id !== 'reliability-inspector');
    }
    return facultyItems;
  };

  const navItems = getNavItems();
  const roleBadge =
    role === 'PLATFORM_ADMIN'
      ? 'EvalUI SuperAdmin'
      : role === 'ORG_ADMIN'
      ? 'Organization Admin'
      : role === 'STUDENT'
      ? 'Student Portal'
      : 'Faculty / Staff';

  return (
    <aside className="fixed inset-y-0 left-0 z-40 w-72 -translate-x-full bg-gradient-to-b from-[#062c24] via-forest-900 to-[#05231d] text-white flex flex-col justify-between overflow-y-auto shadow-2xl flex-shrink-0 select-none transition-transform duration-200 peer-checked:translate-x-0 lg:sticky lg:top-0 lg:h-screen lg:translate-x-0">
      
      {/* Top Header & Brand */}
      <div className="p-5 space-y-5">
        <div className="flex items-center space-x-3 cursor-pointer" onClick={() => setActiveTab('dashboard')}>
          <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-mint-400 to-emerald-600 flex items-center justify-center shadow-lg text-forest-950">
            <GraduationCap className="w-6 h-6 stroke-[2.2]" />
          </div>
          <div>
            <h1 className="text-display-md font-display font-bold text-white tracking-tight leading-none">
              EvalUI
            </h1>
            <p className="text-[10px] text-mint-300 font-sans tracking-wide mt-1 opacity-90">
              Evaluate. Verify. Trust.
            </p>
          </div>
        </div>

        <div className="px-3 py-1.5 rounded-xl bg-white/5 border border-white/10 text-[11px] font-mono text-mint-300 flex items-center justify-between">
          <span>{roleBadge}</span>
          <span className="w-2 h-2 rounded-full bg-mint-400" />
        </div>

        {/* Navigation List */}
        <nav className="space-y-1.5 pt-1">
          {navItems.map((item) => {
            const Icon = item.icon;
            const isActive = activeTab === item.id;

            return (
              <button
                key={item.id}
                onClick={() => { setActiveTab(item.id); const toggle = document.getElementById('mobile-nav-toggle') as HTMLInputElement | null; if (toggle) toggle.checked = false; }}
                className={`w-full flex items-center space-x-3 px-3.5 py-2.5 rounded-xl text-label font-sans font-medium transition-all ${
                  isActive
                    ? 'bg-mint-500 text-forest-950 font-bold shadow-md'
                    : 'text-emerald-100/85 hover:bg-white/10 hover:text-white'
                }`}
              >
                <Icon className={`w-5 h-5 ${isActive ? 'text-forest-950' : 'text-mint-300/80'}`} />
                <span className="truncate">{item.label}</span>
              </button>
            );
          })}
        </nav>
      </div>

      {/* Bottom Section: Organization Badge & Account Actions */}
      <div className="p-4 space-y-4 border-t border-white/10 bg-black/20">


        {/* Organization Card */}
        <div className="bg-white/5 p-3 rounded-2xl border border-white/10 flex items-center space-x-3">
          <div className="p-2 rounded-xl bg-mint-500/15 border border-mint-400/20 text-mint-300">
            <Building2 className="w-5 h-5" />
          </div>
          <div className="min-w-0 flex-1">
            <h4 className="text-xs font-semibold text-white truncate font-sans">
              {role === 'PLATFORM_ADMIN' ? 'EvalUI Platform' : (user?.organization_name || 'Institution Workspace')}
            </h4>
            <span className="text-[10px] font-mono text-mint-300 block">
              {role === 'PLATFORM_ADMIN' ? 'All Registered Colleges' : `${user?.organization_code || 'ORG'} Workspace`}
            </span>
          </div>
        </div>

        {/* Account Controls */}
        <div className="space-y-1 pt-1">
          <button
            onClick={() => setActiveTab('profile')}
            className="w-full flex items-center space-x-3 px-3 py-1.5 rounded-lg text-caption text-emerald-200/80 hover:text-white hover:bg-forest-800/40 transition-colors"
          >
            <UserIcon className="w-4 h-4" />
            <span>Profile</span>
          </button>

          <button
            onClick={() => setActiveTab('settings')}
            className="w-full flex items-center space-x-3 px-3 py-1.5 rounded-lg text-caption text-emerald-200/80 hover:text-white hover:bg-forest-800/40 transition-colors"
          >
            <Settings className="w-4 h-4" />
            <span>Settings</span>
          </button>

          <button
            onClick={onLogout}
            className="w-full flex items-center space-x-3 px-3 py-1.5 rounded-lg text-caption text-rose-300 hover:text-white hover:bg-rose-950/40 transition-colors"
          >
            <LogOut className="w-4 h-4" />
            <span>Logout</span>
          </button>
        </div>

        {/* App Version Tag */}
        <div className="text-[10px] text-emerald-300/60 font-mono text-center pt-1 border-t border-forest-800/40">
          EvalUI v1.0 • Offline AI Engine
        </div>

      </div>

    </aside>
  );
};
