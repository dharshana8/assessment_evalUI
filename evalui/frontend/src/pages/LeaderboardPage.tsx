import React, { useEffect, useState } from 'react';
import { Trophy, Medal, Award, Filter, RefreshCw, UserCheck } from 'lucide-react';
import { api } from '../services/api';
import { User } from '../types/auth';
import { Assignment } from '../types/evaluation';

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
  const [entries, setEntries] = useState<LeaderboardEntry[]>([]);
  const [selectedAssignmentId, setSelectedAssignmentId] = useState<string>('');
  const [loading, setLoading] = useState<boolean>(true);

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
    </div>
  );
};
