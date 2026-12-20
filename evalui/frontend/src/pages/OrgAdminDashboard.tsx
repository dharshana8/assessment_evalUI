import React, { useState, useEffect } from 'react';
import { 
  Building2, 
  Users, 
  BookOpen, 
  CheckCircle2, 
  ShieldCheck, 
  Sliders, 
  Plus, 
  GraduationCap,
  UserCheck,
  Activity,
  Database,
  Cpu,
  Server,
  Eye,
  EyeOff
} from 'lucide-react';
import { User } from '../types/auth';
import { api } from '../services/api';

interface OrgAdminDashboardProps {
  user: User | null;
  onNavigate: (tab: string) => void;
}

export const OrgAdminDashboard: React.FC<OrgAdminDashboardProps> = ({ user, onNavigate }) => {
  const isSuperAdmin = user?.role === 'PLATFORM_ADMIN';
  const orgName = user?.organization_name || 'Institution Workspace';
  const orgCode = user?.organization_code || 'SECE';
  const orgDomain = user?.email ? user.email.split('@')[1] : 'sece.ac.in';
  const [myPlan, setMyPlan] = useState<any>(null);

  const [totalUsersCount, setTotalUsersCount] = useState(0);
  const [tutorsCount, setTutorsCount] = useState(0);
  const [studentsCount, setStudentsCount] = useState(0);
  const [assignmentsCount, setAssignmentsCount] = useState(0);
  const [evaluationsCount, setEvaluationsCount] = useState(0);
  const [organizations, setOrganizations] = useState<Array<{
    id: string;
    name: string;
    code: string;
    domain: string;
    staffCount: number;
    studentCount: number;
    totalCount: number;
  }>>([]);

  const [healthInfo, setHealthInfo] = useState<any>(null);
  const [plans, setPlans] = useState<Array<{
    id: string;
    name: string;
    max_students: number | null;
    badge: string;
    features: string[];
    feature_labels: string[];
  }>>([]);
  const [orgPlanMap, setOrgPlanMap] = useState<Record<string, string>>({});
  const [savingOrgId, setSavingOrgId] = useState<string | null>(null);
  const [onboardPlanId, setOnboardPlanId] = useState<string | null>(null);
  const [onboardOrgName, setOnboardOrgName] = useState('');
  const [onboardAdminName, setOnboardAdminName] = useState('');
  const [onboardAdminEmail, setOnboardAdminEmail] = useState('');
  const [onboardPassword, setOnboardPassword] = useState('');
  const [showOnboardPassword, setShowOnboardPassword] = useState(false);
  const [onboarding, setOnboarding] = useState(false);
  const [onboardError, setOnboardError] = useState<string | null>(null);

  const loadStats = async () => {
    try {
      const [usersList, asms, evals, health, plansData, myPlanRes] = await Promise.all([
        api.listUsers().catch(() => []),
        api.listAssignments().catch(() => []),
        api.listEvaluations().catch(() => []),
        api.checkHealth().catch(() => null),
        isSuperAdmin ? api.getOrgPlans().catch(() => null) : Promise.resolve(null),
        !isSuperAdmin ? api.getMyPlan().catch(() => null) : Promise.resolve(null),
      ]);

      if (plansData?.plans) setPlans(plansData.plans);
      if (plansData?.assignments) setOrgPlanMap(plansData.assignments);
      if (myPlanRes?.plan) setMyPlan(myPlanRes.plan);

      const uList = usersList || [];
      setTotalUsersCount(uList.length);

      const tutors = uList.filter((u: any) => u.role === 'STAFF' || u.role === 'TUTOR' || u.role === 'INSTRUCTOR');
      const students = uList.filter((u: any) => u.role === 'STUDENT');

      const orgMap: Record<string, {
        id: string;
        name: string;
        code: string;
        domain: string;
        staffCount: number;
        studentCount: number;
        totalCount: number;
      }> = {};

      for (const u of uList) {
        const domain = u.email && u.email.includes('@') ? u.email.split('@')[1].toLowerCase() : 'local';
        const code = (u.organization_code || domain.split('.')[0] || 'ORG').toUpperCase();
        const id = u.organization_id || `org_${code.toLowerCase()}`;
        const name = u.organization_name || `${code} Institution`;
        if (!orgMap[id]) {
          orgMap[id] = { id, name, code, domain, staffCount: 0, studentCount: 0, totalCount: 0 };
        }
        orgMap[id].totalCount += 1;
        if (u.role === 'STUDENT') orgMap[id].studentCount += 1;
        if (u.role === 'STAFF' || u.role === 'TUTOR' || u.role === 'INSTRUCTOR') orgMap[id].staffCount += 1;
      }

      setOrganizations(Object.values(orgMap));
      setTutorsCount(tutors.length);
      setStudentsCount(students.length);
      setAssignmentsCount((asms || []).length);
      setEvaluationsCount((evals || []).length);
      setHealthInfo(health);
    } catch (e) {
      console.error('Failed to load admin dashboard metrics:', e);
    }
  };

  useEffect(() => {
    loadStats();
  }, []);

  const handleAssignPlan = async (orgId: string, planId: string) => {
    setSavingOrgId(orgId);
    setOrgPlanMap((prev) => ({ ...prev, [orgId]: planId }));
    try {
      await api.setOrgPlan(orgId, planId);
    } catch (e) {
      console.error('Failed to assign organization plan:', e);
    } finally {
      setSavingOrgId(null);
    }
  };

  const backendHealthy = healthInfo?.status === 'ok' || healthInfo?.database === 'connected';
  const dbHealthy = healthInfo?.database === 'connected';
  const nlpHealthy = healthInfo?.models_loaded || healthInfo?.ai_engine === 'ready';

  return (
    <div className="p-6 md:p-8 space-y-8 bg-forest-50/40 min-h-screen font-sans">
      
      {/* Header Banner */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 bg-gradient-to-r from-forest-900 via-forest-800 to-forest-950 p-6 md:p-8 rounded-3xl text-white shadow-xl border border-forest-700/50 relative overflow-hidden">
        <div className="absolute top-0 right-0 w-96 h-96 bg-mint-500/10 rounded-full blur-3xl -mr-20 -mt-20 pointer-events-none" />
        
        <div className="space-y-2 z-10">
          <div className="flex items-center space-x-3">
            <span className="px-3 py-1 bg-mint-500/20 border border-mint-400/30 text-mint-300 rounded-full text-xs font-mono font-medium flex items-center gap-1.5">
              <Building2 className="w-3.5 h-3.5" />
              {isSuperAdmin
                ? `EvalUI SuperAdmin • ${organizations.length || 1} College${organizations.length === 1 ? '' : 's'}`
                : `Organization Admin • ${orgCode}`}
            </span>
            <span className="px-3 py-1 bg-forest-700/60 border border-forest-600 text-emerald-200 rounded-full text-xs font-mono">
              {isSuperAdmin ? `Multi-Institution Console` : `Domain: ${orgDomain}`}
            </span>
          </div>
          <h1 className="text-3xl md:text-4xl font-display font-bold tracking-tight text-white">
            {isSuperAdmin ? 'EvalUI SuperAdmin Administration' : `${orgName} Administration`}
          </h1>
          <p className="text-emerald-100/80 font-sans text-sm max-w-2xl">
            System management overview. Monitor real-time database user metrics and local NLP inference model health.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3 z-10">
          <button 
            onClick={() => onNavigate('users')}
            className="flex items-center space-x-2 bg-mint-500 hover:bg-mint-400 text-forest-950 font-display font-semibold px-4 py-2.5 rounded-xl shadow-lg transition-all hover:scale-105 text-xs"
          >
            <Plus className="w-4 h-4 stroke-[3]" />
            <span>Manage Users</span>
          </button>
          <button 
            onClick={() => onNavigate('settings')}
            className="flex items-center space-x-2 bg-forest-800/80 hover:bg-forest-700 text-white font-display font-medium px-4 py-2.5 rounded-xl border border-forest-600 shadow-md transition-all text-xs"
          >
            <Sliders className="w-4 h-4" />
            <span>System Monitoring & Rules</span>
          </button>
        </div>
      </div>

      {/* Admin 5 Stat Cards: Total Users, Tutors, Students, Assignments, Evaluations */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
        
        {/* Total Users */}
        <div className="bg-white p-5 rounded-2xl border border-forest-100 shadow-card space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-forest-600/70 font-sans">
              Total Users
            </span>
            <div className="p-2 rounded-xl bg-forest-50 text-forest-700 border border-forest-100">
              <Users className="w-4 h-4" />
            </div>
          </div>
          <div>
            <div className="text-3xl font-display font-bold text-forest-900 tracking-tight">
              {totalUsersCount}
            </div>
            <div className="text-[11px] text-forest-600 font-medium mt-1">Database users</div>
          </div>
        </div>

        {/* Tutors */}
        <div className="bg-white p-5 rounded-2xl border border-forest-100 shadow-card space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-forest-600/70 font-sans">
              Tutors
            </span>
            <div className="p-2 rounded-xl bg-purple-50 text-purple-700 border border-purple-100">
              <UserCheck className="w-4 h-4" />
            </div>
          </div>
          <div>
            <div className="text-3xl font-display font-bold text-forest-900 tracking-tight">
              {tutorsCount}
            </div>
            <div className="text-[11px] text-purple-700 font-medium mt-1">Faculty & staff</div>
          </div>
        </div>

        {/* Students */}
        <div className="bg-white p-5 rounded-2xl border border-forest-100 shadow-card space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-forest-600/70 font-sans">
              Students
            </span>
            <div className="p-2 rounded-xl bg-blue-50 text-blue-700 border border-blue-100">
              <GraduationCap className="w-4 h-4" />
            </div>
          </div>
          <div>
            <div className="text-3xl font-display font-bold text-forest-900 tracking-tight">
              {studentsCount}
            </div>
            <div className="text-[11px] text-blue-700 font-medium mt-1">Enrolled students</div>
          </div>
        </div>

        {/* Assignments */}
        <div className="bg-white p-5 rounded-2xl border border-forest-100 shadow-card space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-forest-600/70 font-sans">
              Assignments
            </span>
            <div className="p-2 rounded-xl bg-mint-50 text-mint-700 border border-mint-100">
              <BookOpen className="w-4 h-4" />
            </div>
          </div>
          <div>
            <div className="text-3xl font-display font-bold text-forest-900 tracking-tight">
              {assignmentsCount}
            </div>
            <div className="text-[11px] text-mint-700 font-medium mt-1">Created assessments</div>
          </div>
        </div>

        {/* Evaluations */}
        <div className="bg-white p-5 rounded-2xl border border-forest-100 shadow-card space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-forest-600/70 font-sans">
              Evaluations
            </span>
            <div className="p-2 rounded-xl bg-emerald-50 text-emerald-700 border border-emerald-100">
              <CheckCircle2 className="w-4 h-4" />
            </div>
          </div>
          <div>
            <div className="text-3xl font-display font-bold text-forest-900 tracking-tight">
              {evaluationsCount}
            </div>
            <div className="text-[11px] text-emerald-700 font-medium mt-1">Evaluated records</div>
          </div>
        </div>

      </div>

      {/* Organization Admin: Own Institution Plan & Capacity */}
      {!isSuperAdmin && myPlan && (
        <div className="bg-white rounded-3xl p-6 md:p-8 border border-forest-100 shadow-card space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div>
              <h2 className="text-xl font-display font-bold text-forest-900">
                Active Plan: {myPlan.name}
              </h2>
              <p className="text-xs text-forest-600 mt-0.5">
                Student capacity for {orgName} ({orgDomain}):{' '}
                <strong className="font-mono text-forest-900">
                  {studentsCount} / {myPlan.max_students ?? '∞'}
                </strong>
              </p>
            </div>
            <button
              onClick={() => onNavigate('users')}
              className="px-4 py-2 bg-forest-900 hover:bg-forest-800 text-white rounded-xl text-xs font-display font-semibold flex items-center space-x-2 transition-all self-start sm:self-auto"
            >
              <Users className="w-3.5 h-3.5" />
              <span>Manage {orgCode} Users</span>
            </button>
          </div>
          <div className="flex flex-wrap gap-2">
            {(myPlan.feature_labels || []).map((lbl: string) => (
              <span
                key={lbl}
                className="px-3 py-1 rounded-full bg-mint-50 border border-mint-200 text-xs font-medium text-forest-800 flex items-center space-x-1.5"
              >
                <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
                <span>{lbl}</span>
              </span>
            ))}
          </div>
        </div>
      )}

      {/* SuperAdmin Only: Registered Colleges & Organizations */}
      {isSuperAdmin && (
      <div className="bg-white rounded-3xl p-6 md:p-8 border border-forest-100 shadow-card space-y-5">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h2 className="text-xl font-display font-bold text-forest-900">Registered Colleges &amp; Organizations</h2>
            <p className="text-xs text-forest-600 mt-0.5">
              All institutions onboarded to EvalUI, automatically grouped by email domain
            </p>
          </div>
          <button
            onClick={() => onNavigate('users')}
            className="px-4 py-2 bg-forest-900 hover:bg-forest-800 text-white rounded-xl text-xs font-display font-semibold flex items-center space-x-2 transition-all self-start sm:self-auto"
          >
            <Users className="w-3.5 h-3.5" />
            <span>Manage Users &amp; Login Support</span>
          </button>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-forest-100 text-[11px] font-mono uppercase text-forest-500">
                <th className="py-3 px-4">Institution</th>
                <th className="py-3 px-4">Code / Domain</th>
                <th className="py-3 px-4">Faculty / Staff</th>
                <th className="py-3 px-4">Students / Limit</th>
                <th className="py-3 px-4">Educational Plan</th>
                <th className="py-3 px-4">Enabled Features</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-forest-50 text-xs">
              {organizations.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-6 text-center text-forest-500">
                    No institutions registered yet.
                  </td>
                </tr>
              ) : (
                organizations.map((org) => {
                  const activePlanId = orgPlanMap[org.id] || 'pro';
                  const activePlan = plans.find((p) => p.id === activePlanId) || plans[0];
                  const maxStudents = activePlan?.max_students;
                  return (
                    <tr key={org.id} className="hover:bg-forest-50/40 transition-colors">
                      <td className="py-3 px-4 font-semibold text-forest-900">{org.name}</td>
                      <td className="py-3 px-4 font-mono text-forest-700">
                        <span className="px-2 py-0.5 rounded bg-mint-50 border border-mint-200 text-forest-800 mr-2 font-bold">
                          {org.code}
                        </span>
                        {org.domain}
                      </td>
                      <td className="py-3 px-4 font-mono text-forest-800">{org.staffCount}</td>
                      <td className="py-3 px-4 font-mono text-forest-800">
                        {org.studentCount} / {maxStudents ?? '∞'}
                      </td>
                      <td className="py-3 px-4">
                        <select
                          value={activePlanId}
                          disabled={savingOrgId === org.id}
                          onChange={(e) => handleAssignPlan(org.id, e.target.value)}
                          className="bg-forest-50 border border-forest-200 rounded-lg px-2.5 py-1.5 text-xs font-semibold text-forest-900 focus:outline-none focus:border-mint-500"
                        >
                          {plans.map((p) => (
                            <option key={p.id} value={p.id}>
                              {p.name} ({p.badge})
                            </option>
                          ))}
                        </select>
                      </td>
                      <td className="py-3 px-4">
                        <div className="flex flex-wrap gap-1">
                          {(activePlan?.feature_labels || []).map((lbl) => (
                            <span
                              key={lbl}
                              className="px-2 py-0.5 rounded-full bg-mint-50 border border-mint-200 text-[10px] font-medium text-forest-800"
                            >
                              {lbl}
                            </span>
                          ))}
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
      )}

      {/* SuperAdmin Only: Educational Plan Tiers Overview */}
      {isSuperAdmin && plans.length > 0 && (
        <div className="bg-white rounded-3xl p-6 md:p-8 border border-forest-100 shadow-card space-y-5">
          <div>
            <h2 className="text-xl font-display font-bold text-forest-900">Educational Plans by Student Capacity</h2>
            <p className="text-xs text-forest-600 mt-0.5">
              Assign a tier per institution above to control student capacity and enabled AI features.
            </p>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4">
            {plans.map((p) => (
              <div
                key={p.id}
                onClick={() => { setOnboardError(null); setOnboardPlanId(p.id); }}
                className="p-5 rounded-2xl bg-forest-50/50 border border-forest-100 hover:border-mint-500 hover:shadow-md cursor-pointer transition-all flex flex-col justify-between space-y-4"
              >
                <div className="space-y-3">
                  <div className="flex items-center justify-between">
                    <span className="text-sm font-display font-bold text-forest-900">{p.name}</span>
                    <span className="px-2 py-0.5 rounded-full bg-mint-100 text-forest-900 text-[10px] font-mono font-bold">
                      {p.badge}
                    </span>
                  </div>
                  <ul className="space-y-1.5 text-xs text-forest-700">
                    {p.feature_labels.map((feat) => (
                      <li key={feat} className="flex items-center space-x-2">
                        <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 flex-shrink-0" />
                        <span>{feat}</span>
                      </li>
                    ))}
                  </ul>
                </div>
                <button
                  type="button"
                  className="w-full py-2 px-3 rounded-xl bg-forest-900 hover:bg-forest-800 text-white text-[11px] font-display font-semibold flex items-center justify-center space-x-1.5"
                >
                  <Plus className="w-3.5 h-3.5" />
                  <span>Add College on {p.name}</span>
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Onboard College Modal */}
      {onboardPlanId && (
        <div className="fixed inset-0 z-50 bg-black/40 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white rounded-3xl max-w-md w-full p-6 sm:p-8 shadow-2xl border border-forest-100 space-y-5">
            <div className="flex items-center justify-between">
              <div>
                <h3 className="text-lg font-display font-bold text-forest-900">Onboard College / Organization</h3>
                <p className="text-xs text-forest-600 mt-0.5">
                  Plan: <strong className="text-emerald-700">{plans.find(p => p.id === onboardPlanId)?.name}</strong>
                </p>
              </div>
              <button
                type="button"
                onClick={() => setOnboardPlanId(null)}
                className="text-slate-400 hover:text-slate-700 text-sm font-bold px-2 py-1"
              >
                ✕
              </button>
            </div>

            {onboardError && (
              <div className="bg-rose-50 border border-rose-200 text-rose-800 p-3 rounded-xl text-xs">
                {onboardError}
              </div>
            )}

            <form
              onSubmit={async (e) => {
                e.preventDefault();
                setOnboardError(null);
                setOnboarding(true);
                try {
                  await api.onboardOrganization({
                    organization_name: onboardOrgName,
                    admin_name: onboardAdminName,
                    admin_email: onboardAdminEmail,
                    password: onboardPassword,
                    plan_id: onboardPlanId,
                  });
                  setOnboardPlanId(null);
                  setOnboardOrgName('');
                  setOnboardAdminName('');
                  setOnboardAdminEmail('');
                  setOnboardPassword('');
                  await loadStats();
                } catch (err: any) {
                  setOnboardError(err?.response?.data?.detail || 'Failed to onboard organization.');
                } finally {
                  setOnboarding(false);
                }
              }}
              className="space-y-4"
            >
              <div>
                <label className="block text-xs font-semibold text-forest-900 mb-1">College / Organization Name</label>
                <input
                  type="text"
                  required
                  value={onboardOrgName}
                  onChange={(e) => setOnboardOrgName(e.target.value)}
                  placeholder="e.g. PSG College of Technology"
                  className="w-full bg-forest-50/40 border border-forest-200 rounded-xl px-3.5 py-2.5 text-xs text-forest-900 focus:outline-none focus:border-mint-500"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-forest-900 mb-1">College Admin Name</label>
                <input
                  type="text"
                  required
                  value={onboardAdminName}
                  onChange={(e) => setOnboardAdminName(e.target.value)}
                  placeholder="e.g. Dr. Karthik R"
                  className="w-full bg-forest-50/40 border border-forest-200 rounded-xl px-3.5 py-2.5 text-xs text-forest-900 focus:outline-none focus:border-mint-500"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-forest-900 mb-1">College Admin Email (sets domain)</label>
                <input
                  type="email"
                  required
                  value={onboardAdminEmail}
                  onChange={(e) => setOnboardAdminEmail(e.target.value)}
                  placeholder="e.g. admin@psgtech.ac.in"
                  className="w-full bg-forest-50/40 border border-forest-200 rounded-xl px-3.5 py-2.5 text-xs text-forest-900 font-mono focus:outline-none focus:border-mint-500"
                />
                <p className="text-[10px] text-forest-500 mt-1">
                  All staff &amp; students with this email domain will automatically use this plan.
                </p>
              </div>

              <div>
                <label className="block text-xs font-semibold text-forest-900 mb-1">Admin Password (min 6 chars)</label>
                <div className="relative">
                  <input
                    type={showOnboardPassword ? 'text' : 'password'}
                    required
                    minLength={6}
                    value={onboardPassword}
                    onChange={(e) => setOnboardPassword(e.target.value)}
                    placeholder="••••••••"
                    className="w-full bg-forest-50/40 border border-forest-200 rounded-xl pl-3.5 pr-10 py-2.5 text-xs text-forest-900 font-mono focus:outline-none focus:border-mint-500"
                  />
                  <button
                    type="button"
                    onClick={() => setShowOnboardPassword((prev) => !prev)}
                    aria-label={showOnboardPassword ? 'Hide password' : 'Show password'}
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-forest-700"
                  >
                    {showOnboardPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>
              </div>

              <div className="flex items-center justify-end space-x-3 pt-2">
                <button
                  type="button"
                  onClick={() => setOnboardPlanId(null)}
                  className="px-4 py-2 rounded-xl border border-forest-200 text-xs font-semibold text-forest-700 hover:bg-forest-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={onboarding}
                  className="px-5 py-2 rounded-xl bg-mint-500 hover:bg-mint-400 text-forest-950 text-xs font-display font-bold disabled:opacity-50"
                >
                  {onboarding ? 'Onboarding...' : 'Create College & Assign Plan'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

    </div>
  );
};
