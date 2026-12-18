import React, { useEffect, useState } from 'react';
import { Trophy, Medal, Award, Filter, RefreshCw, UserCheck, BarChart3, AlertTriangle, BookOpen } from 'lucide-react';
import { api } from '../services/api';
import { User } from '../types/auth';
import { Assignment } from '../types/evaluation';

interface LearningGapData {
  total_students_evaluated: number;
  criterion_gaps: {
    criterion_id: string;
    description: string;
    topic: string;
    max_marks: number;
    avg_awarded: number;
    students_evaluated: number;
    struggle_count: number;
    struggle_percentage: number;
    contradiction_count: number;
  }[];
  misconception_groups: {
    label: string;
    topic: string;
    student_count: number;
    percentage: number;
    sample_evidence: string;
    contradiction_rate: number;
  }[];
  topic_heatmap: {
    topic: string;
    avg_percentage: number;
    students_struggling: number;
  }[];
  suggested_revision_topics: string[];
}

interface LeaderboardEntry {
  rank: number;
  student_id: string;
  student_name: string;
  student_email: string;
  department: string;
  batch?: string | null;
  organization_code?: string;
  assignments_completed: number;
  total_awarded: number;
  total_max: number;
  average_percentage: number;
}

interface LeaderboardPageProps {
  currentUser: User;
  assignments: Assignment[];
}

export const LeaderboardPage: React.FC<LeaderboardPageProps> = ({ currentUser, assignments }) => {
  const isFaculty = ['TUTOR', 'ADMIN', 'STAFF', 'INSTRUCTOR', 'ORG_ADMIN', 'PLATFORM_ADMIN'].includes(currentUser.role);
  const [activeTab, setActiveTab] = useState<'leaderboard' | 'analytics'>('leaderboard');
  const [entries, setEntries] = useState<LeaderboardEntry[]>([]);
  const [selectedAssignmentId, setSelectedAssignmentId] = useState<string>('');
  const [loading, setLoading] = useState<boolean>(true);
  const [gapData, setGapData] = useState<LearningGapData | null>(null);
  const [gapLoading, setGapLoading] = useState<boolean>(false);
  const [gapError, setGapError] = useState<string | null>(null);

  const fetchLeaderboard = async (assignmentId?: string) => {
    setLoading(true);
    try {
      const data = await api.getLeaderboard(assignmentId || undefined);
      setEntries(Array.isArray(data) ? data : []);
    } catch (err) {
      console.error('Failed to load leaderboard:', err);
      setEntries([]);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchLeaderboard(selectedAssignmentId);
  }, [selectedAssignmentId]);

  useEffect(() => {
    if (!isFaculty || activeTab !== 'analytics') return;
    let cancelled = false;
    setGapLoading(true);
    setGapError(null);
    api.getLearningGapAnalytics(selectedAssignmentId || undefined)
      .then((data) => { if (!cancelled) setGapData(data); })
      .catch((err) => { if (!cancelled) setGapError(err?.response?.data?.detail || 'Failed to load learning gap analytics.'); })
      .finally(() => { if (!cancelled) setGapLoading(false); });
    return () => { cancelled = true; };
  }, [isFaculty, activeTab, selectedAssignmentId]);

  const topThree = entries.slice(0, 3);
  const myEntry = entries.find((e) => e.student_id === currentUser.id);

  return (
    <div className="p-6 md:p-8 space-y-6 bg-forest-50/40 min-h-screen font-sans">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 bg-gradient-to-r from-forest-900 via-forest-800 to-forest-950 p-6 md:p-8 rounded-3xl text-white shadow-xl border border-forest-700/50">
        <div className="space-y-1.5">
          <div className="inline-flex items-center space-x-2 px-3 py-1 rounded-full bg-mint-500/20 border border-mint-400/30 text-mint-300 text-xs font-mono">
            <Trophy className="w-3.5 h-3.5" />
            <span>Assignment Performance Rankings</span>
          </div>
          <h1 className="text-2xl md:text-3xl font-display font-bold tracking-tight">
            Student Leaderboard
          </h1>
          <p className="text-xs md:text-sm text-emerald-100/80">
            Ranked by evaluated assignment marks and overall percentage across submissions.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center space-x-2 bg-white/10 border border-white/20 rounded-xl px-3 py-2">
            <Filter className="w-4 h-4 text-mint-300" />
            <select
              value={selectedAssignmentId}
              onChange={(e) => setSelectedAssignmentId(e.target.value)}
              className="bg-transparent text-xs text-white focus:outline-none font-sans"
            >
              <option value="" className="text-forest-950">All Assignments (Overall)</option>
              {assignments.map((a) => (
                <option key={a.id} value={a.id} className="text-forest-950">
                  {a.title}
                </option>
              ))}
            </select>
          </div>

          <button
            onClick={() => fetchLeaderboard(selectedAssignmentId)}
            className="flex items-center space-x-1.5 px-4 py-2 bg-mint-500 hover:bg-mint-400 text-forest-950 rounded-xl text-xs font-display font-semibold shadow-md transition-all"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>Refresh</span>
          </button>
        </div>
      </div>

      {/* Faculty-only Tab Switcher */}
      {isFaculty && (
        <div className="flex items-center space-x-2 bg-white p-1.5 rounded-2xl border border-forest-200 shadow-sm w-fit">
          <button
            onClick={() => setActiveTab('leaderboard')}
            className={`flex items-center space-x-2 px-4 py-2 rounded-xl text-xs font-semibold transition-all ${
              activeTab === 'leaderboard'
                ? 'bg-forest-900 text-white shadow'
                : 'text-forest-700 hover:bg-forest-50'
            }`}
          >
            <Trophy className="w-3.5 h-3.5" />
            <span>Student Leaderboard</span>
          </button>
          <button
            onClick={() => setActiveTab('analytics')}
            className={`flex items-center space-x-2 px-4 py-2 rounded-xl text-xs font-semibold transition-all ${
              activeTab === 'analytics'
                ? 'bg-forest-900 text-white shadow'
                : 'text-forest-700 hover:bg-forest-50'
            }`}
          >
            <BarChart3 className="w-3.5 h-3.5" />
            <span>Learning Gap Analytics</span>
          </button>
        </div>
      )}

      {/* Faculty-only Learning Gap Analytics */}
      {isFaculty && activeTab === 'analytics' && (
        <div className="space-y-6">
          {gapLoading && (
            <div className="bg-white rounded-2xl p-8 text-center text-sm text-forest-700 border border-forest-200">
              Loading learning gap analytics...
            </div>
          )}
          {gapError && (
            <div className="bg-red-50 border border-red-200 text-red-700 rounded-2xl p-4 text-sm">
              {gapError}
            </div>
          )}
          {!gapLoading && !gapError && gapData && gapData.total_students_evaluated === 0 && (
            <div className="bg-white rounded-2xl p-8 text-center text-sm text-forest-600 border border-forest-200">
              No evaluated submissions available yet for Learning Gap Analytics.
            </div>
          )}
          {!gapLoading && !gapError && gapData && gapData.total_students_evaluated > 0 && (
            <>
              {/* Summary Cards */}
              <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
                <div className="bg-white rounded-2xl p-5 border border-forest-200 shadow-sm">
                  <div className="text-xs text-forest-500 font-medium">Students Evaluated</div>
                  <div className="text-2xl font-display font-bold text-forest-950 mt-1">{gapData.total_students_evaluated}</div>
                </div>
                <div className="bg-white rounded-2xl p-5 border border-forest-200 shadow-sm">
                  <div className="text-xs text-forest-500 font-medium">Criteria Analyzed</div>
                  <div className="text-2xl font-display font-bold text-forest-950 mt-1">{gapData.criterion_gaps.length}</div>
                </div>
                <div className="bg-white rounded-2xl p-5 border border-forest-200 shadow-sm">
                  <div className="text-xs text-forest-500 font-medium">Misconception Groups</div>
                  <div className="text-2xl font-display font-bold text-amber-700 mt-1">{gapData.misconception_groups.length}</div>
                </div>
                <div className="bg-white rounded-2xl p-5 border border-forest-200 shadow-sm">
                  <div className="text-xs text-forest-500 font-medium">Topics Needing Revision</div>
                  <div className="text-2xl font-display font-bold text-rose-700 mt-1">{gapData.suggested_revision_topics.length}</div>
                </div>
              </div>

              {/* Struggling Criteria Horizontal Bars */}
              <div className="bg-white rounded-2xl p-6 border border-forest-200 shadow-sm space-y-4">
                <h2 className="text-base font-display font-bold text-forest-950 flex items-center space-x-2">
                  <BarChart3 className="w-4 h-4 text-forest-700" />
                  <span>Criterion-Wise Learning Gaps</span>
                </h2>
                <div className="space-y-3">
                  {gapData.criterion_gaps.map((cg) => (
                    <div key={cg.criterion_id} className="space-y-1">
                      <div className="flex justify-between text-xs">
                        <span className="font-medium text-forest-900">{cg.description}</span>
                        <span className="text-forest-600">
                          {cg.struggle_count}/{cg.students_evaluated} struggling ({cg.struggle_percentage}%) · Avg {cg.avg_awarded}/{cg.max_marks}
                        </span>
                      </div>
                      <div className="w-full h-2.5 bg-forest-100 rounded-full overflow-hidden">
                        <div
                          className="h-full bg-amber-500 rounded-full"
                          style={{ width: `${Math.min(100, cg.struggle_percentage)}%` }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              {/* Topic Heatmap & Suggested Revision */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="bg-white rounded-2xl p-6 border border-forest-200 shadow-sm space-y-3">
                  <h2 className="text-base font-display font-bold text-forest-950 flex items-center space-x-2">
                    <BookOpen className="w-4 h-4 text-forest-700" />
                    <span>Topic Performance Heatmap</span>
                  </h2>
                  <div className="space-y-2">
                    {gapData.topic_heatmap.map((t) => (
                      <div key={t.topic} className="flex items-center justify-between p-3 rounded-xl bg-forest-50 border border-forest-100 text-xs">
                        <span className="font-semibold text-forest-900">{t.topic}</span>
                        <span className={`px-2.5 py-1 rounded-full font-bold ${
                          t.avg_percentage >= 70 ? 'bg-emerald-100 text-emerald-800' :
                          t.avg_percentage >= 45 ? 'bg-amber-100 text-amber-800' : 'bg-rose-100 text-rose-800'
                        }`}>
                          {t.avg_percentage}% avg · {t.students_struggling} struggling
                        </span>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="bg-white rounded-2xl p-6 border border-forest-200 shadow-sm space-y-3">
                  <h2 className="text-base font-display font-bold text-forest-950 flex items-center space-x-2">
                    <AlertTriangle className="w-4 h-4 text-amber-600" />
                    <span>Misconception Groups</span>
                  </h2>
                  {gapData.misconception_groups.length === 0 ? (
                    <p className="text-xs text-forest-600">Insufficient repeated misconceptions to form semantic clusters.</p>
                  ) : (
                    <div className="space-y-3">
                      {gapData.misconception_groups.map((mg, idx) => (
                        <div key={idx} className="p-3 rounded-xl bg-amber-50/70 border border-amber-200 text-xs space-y-1">
                          <div className="flex justify-between font-semibold text-amber-950">
                            <span>{mg.label}</span>
                            <span>{mg.student_count} students ({mg.percentage}%)</span>
                          </div>
                          <p className="text-amber-900/80 italic">"{mg.sample_evidence}"</p>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </>
          )}
        </div>
      )}

      {activeTab === 'leaderboard' && (
        <>
      {/* Logged-in Student Highlight */}
      {currentUser.role === 'STUDENT' && myEntry && (
        <div className="bg-white border-2 border-mint-400 rounded-2xl p-4 shadow-sm flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center space-x-3">
            <div className="w-10 h-10 rounded-xl bg-mint-500 text-forest-950 flex items-center justify-center font-display font-bold text-sm">
              #{myEntry.rank}
            </div>
            <div>
              <p className="text-xs font-semibold text-forest-900 flex items-center space-x-1.5">
                <UserCheck className="w-3.5 h-3.5 text-emerald-600" />
                <span>Your Current Standing</span>
              </p>
              <p className="text-[11px] text-forest-600">
                {myEntry.assignments_completed} assignment{myEntry.assignments_completed === 1 ? '' : 's'} evaluated
              </p>
            </div>
          </div>
          <div className="text-right">
            <p className="text-lg font-display font-bold text-forest-900">{myEntry.average_percentage}%</p>
            <p className="text-[11px] font-mono text-forest-600">
              {myEntry.total_awarded} / {myEntry.total_max} marks
            </p>
          </div>
        </div>
      )}

      {/* Top 3 Podium */}
      {!loading && topThree.length > 0 && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {topThree.map((entry, i) => {
            const badgeStyles = [
              'bg-amber-100 text-amber-800 border-amber-300',
              'bg-slate-100 text-slate-700 border-slate-300',
              'bg-orange-100 text-orange-800 border-orange-300',
            ];
            const Icon = i === 0 ? Trophy : i === 1 ? Medal : Award;
            return (
              <div
                key={entry.student_id}
                className="bg-white rounded-2xl p-5 border border-forest-100 shadow-card flex items-center justify-between"
              >
                <div className="flex items-center space-x-3.5 min-w-0">
                  <div className={`w-11 h-11 rounded-2xl border flex items-center justify-center flex-shrink-0 ${badgeStyles[i]}`}>
                    <Icon className="w-5 h-5" />
                  </div>
                  <div className="min-w-0">
                    <div className="text-[11px] font-mono font-bold text-forest-500">RANK #{entry.rank}</div>
                    <div className="text-sm font-display font-bold text-forest-900 truncate">{entry.student_name}</div>
                    <div className="text-[11px] text-forest-600 truncate">
                      {entry.department}{entry.batch ? ` • ${entry.batch}` : ''}
                    </div>
                  </div>
                </div>
                <div className="text-right flex-shrink-0 ml-3">
                  <div className="text-xl font-display font-bold text-emerald-700">{entry.average_percentage}%</div>
                  <div className="text-[11px] font-mono text-forest-500">
                    {entry.total_awarded}/{entry.total_max}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Full Leaderboard Table */}
      <div className="bg-white rounded-3xl border border-forest-100 shadow-card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="bg-forest-50/70 border-b border-forest-100 text-[11px] font-mono uppercase text-forest-600">
                <th className="py-3.5 px-5">Rank</th>
                <th className="py-3.5 px-5">Student</th>
                <th className="py-3.5 px-5">Department &amp; Batch</th>
                <th className="py-3.5 px-5">Assignments</th>
                <th className="py-3.5 px-5">Total Marks</th>
                <th className="py-3.5 px-5">Score %</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-forest-50 text-xs">
              {loading ? (
                <tr>
                  <td colSpan={6} className="py-12 text-center text-forest-500">
                    Loading leaderboard...
                  </td>
                </tr>
              ) : entries.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-12 text-center text-forest-500">
                    No evaluated submissions yet. Once assignments are evaluated, rankings will appear here.
                  </td>
                </tr>
              ) : (
                entries.map((row) => {
                  const isMe = row.student_id === currentUser.id;
                  return (
                    <tr
                      key={row.student_id}
                      className={`transition-colors ${
                        isMe ? 'bg-mint-50/70 font-semibold' : 'hover:bg-forest-50/40'
                      }`}
                    >
                      <td className="py-3.5 px-5 font-mono font-bold text-forest-900">#{row.rank}</td>
                      <td className="py-3.5 px-5">
                        <div className="flex items-center space-x-2">
                          <span className="font-semibold text-forest-900">{row.student_name}</span>
                          {isMe && (
                            <span className="px-2 py-0.5 rounded-full bg-mint-500 text-forest-950 text-[10px] font-bold">
                              You
                            </span>
                          )}
                        </div>
                        <div className="text-[11px] font-mono text-forest-500">{row.student_email}</div>
                      </td>
                      <td className="py-3.5 px-5 text-forest-700">
                        {row.department}{row.batch ? ` • Batch ${row.batch}` : ''}
                      </td>
                      <td className="py-3.5 px-5 font-mono text-forest-800">{row.assignments_completed}</td>
                      <td className="py-3.5 px-5 font-mono text-forest-900">
                        {row.total_awarded} / {row.total_max}
                      </td>
                      <td className="py-3.5 px-5">
                        <div className="flex items-center space-x-2.5">
                          <div className="w-24 h-2 bg-forest-100 rounded-full overflow-hidden">
                            <div
                              className="h-full bg-emerald-600 rounded-full"
                              style={{ width: `${Math.min(100, row.average_percentage)}%` }}
                            />
                          </div>
                          <span className="font-mono font-bold text-forest-900">{row.average_percentage}%</span>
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
        </>
      )}
    </div>
  );
};
