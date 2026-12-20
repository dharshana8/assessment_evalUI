import React, { useEffect, useState } from 'react';
import {
  BookOpen,
  CheckCircle2,
  FileText,
  History,
  LayoutDashboard,
  Loader2,
  Plus,
  Send,
  ShieldCheck,
  Trash2,
  Upload,
  AlertTriangle,
  XCircle,
  Edit3,
} from 'lucide-react';
import { api } from '../services/api';
import { QuestionType } from '../types/evaluation';

type SectionTab = 'overview' | 'references' | 'create' | 'assessments' | 'history';

const mapVerdictLabel = (verdict: string): { label: string; badge: string } => {
  if (verdict === 'trustworthy') {
    return { label: 'Reliable', badge: 'bg-emerald-100 text-emerald-800 border-emerald-200' };
  }
  if (verdict === 'partially_reliable') {
    return { label: 'Partially Reliable', badge: 'bg-amber-100 text-amber-800 border-amber-200' };
  }
  if (verdict === 'misleading' || verdict === 'fabricated') {
    return { label: 'Unreliable', badge: 'bg-red-100 text-red-800 border-red-200' };
  }
  return { label: 'Unverifiable', badge: 'bg-slate-100 text-slate-700 border-slate-200' };
};

export const FacultyWorkspacePage: React.FC<{ initialTab?: SectionTab }> = ({ initialTab = 'overview' }) => {
  const [tab, setTab] = useState<SectionTab>(initialTab);
  useEffect(() => {
    setTab(initialTab);
  }, [initialTab]);
  const [summary, setSummary] = useState<any>(null);
  const [docs, setDocs] = useState<any[]>([]);
  const [assessments, setAssessments] = useState<any[]>([]);
  const [history, setHistory] = useState<any[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [verifyingQId, setVerifyingQId] = useState<string | null>(null);

  // Reference upload state
  const [uploadSubject, setUploadSubject] = useState('DBMS');
  const [uploadFile, setUploadFile] = useState<File | null>(null);

  // Create Assessment state
  const [title, setTitle] = useState('');
  const [subject, setSubject] = useState('DBMS');
  const [instructions, setInstructions] = useState('');
  const [questions, setQuestions] = useState<
    {
      question_text: string;
      reference_answer: string;
      max_marks: number;
      topic: string;
      question_type: QuestionType;
      rubric_criteria: { description: string; max_marks: number }[];
    }[]
  >([
    {
      question_text: '',
      reference_answer: '',
      max_marks: 10,
      topic: '',
      question_type: 'DESCRIPTIVE',
      rubric_criteria: [],
    },
  ]);

  // Editing question state
  const [editingQId, setEditingQId] = useState<string | null>(null);
  const [editingAnswer, setEditingAnswer] = useState('');

  // Pre-Publish PS2 Verification Modal state
  const [publishModalAsmId, setPublishModalAsmId] = useState<string | null>(null);
  const [verifyingAll, setVerifyingAll] = useState(false);
  const [publishModalError, setPublishModalError] = useState<string | null>(null);

  const loadAll = async () => {
    setLoading(true);
    try {
      const [s, d, a, h] = await Promise.all([
        api.getFacultyDashboardSummary(),
        api.listReferenceDocuments(),
        api.listFacultyAssessments(),
        api.getFacultyVerificationHistory(),
      ]);
      setSummary(s);
      setDocs(d);
      setAssessments(a);
      setHistory(h);
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Failed to load faculty workspace data.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleUploadPdf = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setStatusMsg(null);
    if (!uploadFile) {
      setError('Please select a PDF file to upload.');
      return;
    }
    setLoading(true);
    try {
      const res = await api.uploadReferencePdf(uploadSubject, uploadFile);
      setStatusMsg(`Uploaded '${res.filename}' (${res.page_count} pages, ${res.chunk_count} chunks indexed).`);
      setUploadFile(null);
      await loadAll();
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'PDF upload failed.');
    } finally {
      setLoading(false);
    }
  };

  const handleDeleteDoc = async (docId: string) => {
    setError(null);
    try {
      await api.deleteReferenceDocument(docId);
      await loadAll();
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Failed to delete document.');
    }
  };

  const handleCreateAssessment = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setStatusMsg(null);
    if (!title.trim() || questions.some((q) => !q.question_text.trim() || !q.reference_answer.trim())) {
      setError('Please fill in the assessment title, questions, and reference answers.');
      return;
    }
    for (let i = 0; i < questions.length; i++) {
      const q = questions[i];
      if (q.rubric_criteria.length > 0) {
        const sum = q.rubric_criteria.reduce((acc, r) => acc + (Number(r.max_marks) || 0), 0);
        if (Math.abs(sum - q.max_marks) > 0.01) {
          setError(`Question ${i + 1}: Rubric criterion marks (${sum}) must equal question max marks (${q.max_marks}).`);
          return;
        }
        if (q.rubric_criteria.some((r) => !r.description.trim())) {
          setError(`Question ${i + 1}: Every rubric criterion must have a description.`);
          return;
        }
      }
    }
    setLoading(true);
    try {
      await api.createFacultyAssessment({
        title,
        subject,
        instructions,
        questions: questions.map((q) => ({
          ...q,
          question_type: q.question_type || 'DESCRIPTIVE',
          rubric_criteria: q.rubric_criteria.length > 0 ? q.rubric_criteria : undefined,
        })),
      });
      setStatusMsg('Draft assessment created. Verify each question with PS2 before approving and publishing.');
      setTitle('');
      setInstructions('');
      setQuestions([
        {
          question_text: '',
          reference_answer: '',
          max_marks: 10,
          topic: '',
          question_type: 'DESCRIPTIVE',
          rubric_criteria: [],
        },
      ]);
      await loadAll();
      setTab('assessments');
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Failed to create assessment.');
    } finally {
      setLoading(false);
    }
  };

  const handleVerifyQuestion = async (questionId: string) => {
    if (verifyingQId === questionId) return;
    setError(null);
    setVerifyingQId(questionId);
    try {
      await api.verifyFacultyQuestion(questionId);
      const a = await api.listFacultyAssessments();
      setAssessments(a);
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'PS2 verification failed.');
    } finally {
      setVerifyingQId(null);
    }
  };

  const handleSaveEdit = async (questionId: string) => {
    setError(null);
    setLoading(true);
    try {
      await api.editFacultyQuestion(questionId, editingAnswer);
      setEditingQId(null);
      setEditingAnswer('');
      await loadAll();
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Failed to update reference answer.');
    } finally {
      setLoading(false);
    }
  };

  const handleReview = async (questionId: string, action: 'APPROVE' | 'REJECT') => {
    setError(null);
    setLoading(true);
    try {
      await api.reviewFacultyQuestion(questionId, action);
      await loadAll();
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Review action failed.');
    } finally {
      setLoading(false);
    }
  };

  const handleStartPublishFlow = async (asm: any) => {
    setPublishModalAsmId(asm.id);
    setPublishModalError(null);
    const toVerify = (asm.questions || []).filter((q: any) => q.verification_status !== 'VERIFIED');
    if (toVerify.length === 0) return;

    setVerifyingAll(true);
    try {
      for (const q of toVerify) {
        await api.verifyFacultyQuestion(q.id);
      }
      await loadAll();
    } catch (err: any) {
      setPublishModalError(err?.response?.data?.detail || 'PS2 verification failed. Please retry.');
    } finally {
      setVerifyingAll(false);
    }
  };

  const handlePublish = async (assignmentId: string) => {
    setError(null);
    setPublishModalError(null);
    setStatusMsg(null);
    setLoading(true);
    try {
      await api.publishFacultyAssessment(assignmentId);
      setStatusMsg('Assessment published to students.');
      setPublishModalAsmId(null);
      await loadAll();
    } catch (err: any) {
      const msg = err?.response?.data?.detail || 'Cannot publish assessment.';
      setPublishModalError(msg);
      setError(msg);
    } finally {
      setLoading(false);
    }
  };

  const handleDeleteAssessment = async (assignmentId: string, asmTitle: string) => {
    if (!window.confirm(`Permanently delete "${asmTitle}" and all its submissions & evaluation history?`)) {
      return;
    }
    setError(null);
    setStatusMsg(null);
    setLoading(true);
    try {
      await api.deleteFacultyAssessment(assignmentId);
      setStatusMsg(`Deleted assessment "${asmTitle}" and all associated records.`);
      await loadAll();
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Failed to delete assessment.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="w-full mx-auto space-y-6 font-sans p-4 md:p-8">
      <section className="rounded-3xl bg-gradient-to-r from-[#dbf5ed] via-[#eaf8f4] to-[#d5f0ed] border border-[#bfe7dd] p-6 md:p-9 shadow-card">
        <p className="text-xs font-bold uppercase tracking-[.2em] text-[#007e82]">Faculty workspace</p>
        <h2 className="mt-2 max-w-3xl text-3xl md:text-4xl font-display font-bold tracking-tight text-[#10303c]">Make every mark <span className="text-[#dc6b5d]">explainable.</span></h2>
        <p className="mt-3 max-w-2xl text-sm md:text-base leading-7 text-[#3f5b61]">Create assessments, verify reference answers with evidence, and give students feedback they can understand.</p>
        <button type="button" onClick={() => setTab('create')} className="mt-6 rounded-xl bg-[#087d82] px-5 py-3 font-semibold text-white shadow-sm hover:bg-[#06666b]">Create assessment +</button>
      </section>
      {/* Header & Section Tabs */}
      <div className="bg-white rounded-3xl p-6 border border-forest-100 shadow-card space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div>
            <h1 className="text-xl font-display font-bold text-forest-900">
              Faculty Reference & Verification Workspace
            </h1>
            <p className="text-xs text-forest-500 mt-0.5">
              Upload reference PDFs, verify assessment reference answers with PS2, approve, and publish to students.
            </p>
          </div>
          {loading && <Loader2 className="w-5 h-5 animate-spin text-forest-700" />}
        </div>

        <div className="flex flex-wrap gap-2">
          {[
            { id: 'overview', label: 'Dashboard Overview', icon: LayoutDashboard },
            { id: 'references', label: 'Reference Library', icon: BookOpen },
            { id: 'create', label: 'Create Assessment', icon: Plus },
            { id: 'assessments', label: 'My Assessments', icon: FileText },
            { id: 'history', label: 'Verification History', icon: History },
          ].map((t) => {
            const Icon = t.icon;
            const active = tab === t.id;
            return (
              <button
                key={t.id}
                onClick={() => setTab(t.id as SectionTab)}
                className={`inline-flex items-center space-x-2 px-4 py-2 rounded-xl text-xs font-display font-semibold transition-colors ${
                  active
                    ? 'bg-forest-900 text-white'
                    : 'bg-forest-50 text-forest-700 hover:bg-forest-100'
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                <span>{t.label}</span>
              </button>
            );
          })}
        </div>
      </div>

      {error && (
        <div className="flex items-center space-x-2 rounded-2xl bg-red-50 border border-red-200 px-4 py-3 text-xs text-red-700">
          <AlertTriangle className="w-4 h-4 flex-shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {statusMsg && (
        <div className="flex items-center space-x-2 rounded-2xl bg-emerald-50 border border-emerald-200 px-4 py-3 text-xs text-emerald-800">
          <CheckCircle2 className="w-4 h-4 flex-shrink-0" />
          <span>{statusMsg}</span>
        </div>
      )}

      {/* 1. Dashboard Overview */}
      {tab === 'overview' && summary && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {[
            { label: 'Reference PDFs', value: summary.total_reference_documents },
            { label: 'Total Assessments', value: summary.total_assessments },
            { label: 'Awaiting Verification', value: summary.awaiting_verification },
            { label: 'Awaiting Approval', value: summary.awaiting_approval },
            { label: 'Published', value: summary.published_assessments },
            { label: 'Submissions', value: summary.total_submissions },
            { label: 'Evaluated', value: summary.completed_evaluations },
            { label: 'Pending evaluation', value: summary.pending_evaluations },
            { label: 'Average AI mark', value: summary.average_ai_percent == null ? '—' : summary.average_ai_percent + '%' },
            { label: 'Possible duplicates', value: summary.duplicate_flags },
            { label: 'Reference answer checks', value: summary.verification_runs },
          ].map((card) => (
            <div key={card.label} className="bg-white rounded-2xl p-5 border border-forest-100 shadow-card">
              <p className="text-[11px] font-display font-semibold uppercase tracking-wider text-forest-500">
                {card.label}
              </p>
              <p className="text-2xl font-display font-bold text-forest-900 mt-1">{card.value}</p>
            </div>
          ))}
        </div>
      )}

      {/* 2. Reference Library */}
      {tab === 'references' && (
        <div className="space-y-6">
          <form onSubmit={handleUploadPdf} className="bg-white rounded-3xl p-6 border border-forest-100 shadow-card space-y-4">
            <h2 className="text-base font-display font-bold text-forest-900">Upload Reference PDF</h2>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <input
                type="text"
                value={uploadSubject}
                onChange={(e) => setUploadSubject(e.target.value)}
                placeholder="Subject (e.g. DBMS)"
                className="rounded-xl border border-forest-200 px-3 py-2 text-sm"
              />
              <input
                type="file"
                accept=".pdf"
                onChange={(e) => setUploadFile(e.target.files?.[0] || null)}
                className="rounded-xl border border-forest-200 px-3 py-2 text-sm"
              />
              <button
                type="submit"
                disabled={loading}
                className="inline-flex items-center justify-center space-x-2 px-4 py-2 rounded-xl bg-forest-900 text-white text-sm font-display font-semibold hover:bg-forest-800"
              >
                <Upload className="w-4 h-4" />
                <span>Upload & Index PDF</span>
              </button>
            </div>
          </form>

          <div className="bg-white rounded-3xl p-6 border border-forest-100 shadow-card space-y-3">
            <h2 className="text-base font-display font-bold text-forest-900">Uploaded Reference Documents ({docs.length})</h2>
            {docs.length === 0 ? (
              <p className="text-sm text-forest-500">No reference PDFs uploaded yet.</p>
            ) : (
              <div className="space-y-2">
                {docs.map((d) => (
                  <div key={d.id} className="flex items-center justify-between rounded-2xl border border-forest-100 p-3.5 text-sm">
                    <div>
                      <p className="font-semibold text-forest-900">{d.filename}</p>
                      <p className="text-xs text-forest-500">
                        Subject: {d.subject} · Pages: {d.page_count} · Status: {d.status}
                      </p>
                    </div>
                    <button
                      onClick={() => handleDeleteDoc(d.id)}
                      className="p-2 text-red-600 hover:bg-red-50 rounded-xl"
                      title="Delete document"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* 3. Create Assessment */}
      {tab === 'create' && (
        <form onSubmit={handleCreateAssessment} className="bg-white rounded-3xl p-6 border border-forest-100 shadow-card space-y-5">
          <h2 className="text-base font-display font-bold text-forest-900">Create Multi-Question Assessment</h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Assessment Title"
              className="rounded-xl border border-forest-200 px-3.5 py-2.5 text-sm"
            />
            <input
              type="text"
              value={subject}
              onChange={(e) => setSubject(e.target.value)}
              placeholder="Subject"
              className="rounded-xl border border-forest-200 px-3.5 py-2.5 text-sm"
            />
          </div>
          <textarea
            rows={2}
            value={instructions}
            onChange={(e) => setInstructions(e.target.value)}
            placeholder="Instructions (optional)"
            className="w-full rounded-xl border border-forest-200 px-3.5 py-2.5 text-sm"
          />

          <div className="space-y-4">
            {questions.map((q, idx) => (
              <div key={idx} className="rounded-2xl border border-forest-100 bg-forest-50/30 p-4 space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-display font-bold text-forest-800">Question {idx + 1}</span>
                  <div className="flex flex-wrap items-center gap-2">
                    <select
                      aria-label={`Question ${idx + 1} type`}
                      value={q.question_type}
                      onChange={(e) => {
                        const next = [...questions];
                        next[idx].question_type = e.target.value as QuestionType;
                        setQuestions(next);
                      }}
                      className="rounded-lg border border-forest-200 bg-white px-2.5 py-1 text-xs font-semibold text-forest-800"
                    >
                      <option value="DESCRIPTIVE">Descriptive (Default)</option>
                      <option value="MATHEMATICAL">Mathematical</option>
                      <option value="WORKFLOW">Workflow (Manual Review)</option>
                      <option value="STRUCTURED">Structured (Manual Review)</option>
                    </select>
                    <input
                      type="text"
                      value={q.topic}
                      onChange={(e) => {
                        const next = [...questions];
                        next[idx].topic = e.target.value;
                        setQuestions(next);
                      }}
                      placeholder="Topic (optional)"
                      className="rounded-lg border border-forest-200 px-2.5 py-1 text-xs"
                    />
                    <input
                      type="number"
                      min={1}
                      value={q.max_marks}
                      onChange={(e) => {
                        const next = [...questions];
                        next[idx].max_marks = Number(e.target.value) || 1;
                        setQuestions(next);
                      }}
                      className="w-20 rounded-lg border border-forest-200 px-2.5 py-1 text-xs"
                    />
                  </div>
                </div>
                <textarea
                  rows={2}
                  value={q.question_text}
                  onChange={(e) => {
                    const next = [...questions];
                    next[idx].question_text = e.target.value;
                    setQuestions(next);
                  }}
                  placeholder="Enter question..."
                  className="w-full rounded-xl border border-forest-200 px-3 py-2 text-sm bg-white"
                />
                <textarea
                  rows={3}
                  value={q.reference_answer}
                  onChange={(e) => {
                    const next = [...questions];
                    next[idx].reference_answer = e.target.value;
                    setQuestions(next);
                  }}
                  placeholder="Enter reference answer to verify with PS2..."
                  className="w-full rounded-xl border border-forest-200 px-3 py-2 text-sm bg-white"
                />

                <div className="space-y-2 pt-2 border-t border-forest-100">
                  <div className="flex items-center justify-between">
                    <span className="text-[11px] font-display font-semibold text-forest-700 uppercase tracking-wider">
                      Rubric Criteria ({q.rubric_criteria.length})
                    </span>
                    <button
                      type="button"
                      onClick={() => {
                        const next = [...questions];
                        next[idx].rubric_criteria.push({ description: '', max_marks: 2 });
                        setQuestions(next);
                      }}
                      className="inline-flex items-center space-x-1 px-2.5 py-1 rounded-lg bg-white border border-forest-200 text-forest-800 text-[11px] font-semibold hover:bg-forest-50"
                    >
                      <Plus className="w-3 h-3" />
                      <span>Add Rubric Criterion</span>
                    </button>
                  </div>
                  {q.rubric_criteria.map((rc, rIdx) => (
                    <div key={rIdx} className="flex items-center gap-2">
                      <input
                        type="text"
                        value={rc.description}
                        onChange={(e) => {
                          const next = [...questions];
                          next[idx].rubric_criteria[rIdx].description = e.target.value;
                          setQuestions(next);
                        }}
                        placeholder={`Criterion ${rIdx + 1} (e.g. Explanation of 1NF)`}
                        className="flex-1 rounded-lg border border-forest-200 px-2.5 py-1.5 text-xs bg-white"
                      />
                      <input
                        type="number"
                        min={0.5}
                        step={0.5}
                        value={rc.max_marks}
                        onChange={(e) => {
                          const next = [...questions];
                          next[idx].rubric_criteria[rIdx].max_marks = Number(e.target.value) || 0;
                          setQuestions(next);
                        }}
                        className="w-20 rounded-lg border border-forest-200 px-2 py-1.5 text-xs bg-white"
                      />
                      <button
                        type="button"
                        onClick={() => {
                          const next = [...questions];
                          next[idx].rubric_criteria.splice(rIdx, 1);
                          setQuestions(next);
                        }}
                        className="p-1.5 text-red-600 hover:bg-red-50 rounded-lg"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>

          <div className="flex items-center justify-between">
            <button
              type="button"
              onClick={() =>
                setQuestions([
                  ...questions,
                  {
                    question_text: '',
                    reference_answer: '',
                    max_marks: 10,
                    topic: '',
                    question_type: 'DESCRIPTIVE',
                    rubric_criteria: [],
                  },
                ])
              }
              className="inline-flex items-center space-x-1.5 px-3.5 py-2 rounded-xl bg-forest-100 text-forest-800 text-xs font-display font-semibold"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>Add Question</span>
            </button>
            <button
              type="submit"
              disabled={loading}
              className="inline-flex items-center space-x-2 px-5 py-2.5 rounded-xl bg-forest-900 text-white text-sm font-display font-semibold hover:bg-forest-800"
            >
              <Send className="w-4 h-4" />
              <span>Save Draft Assessment</span>
            </button>
          </div>
        </form>
      )}

      {/* 4. My Assessments (Verify, Review/Approve, Publish) */}
      {tab === 'assessments' && (
        <div className="space-y-4">
          {assessments.length === 0 ? (
            <div className="bg-white rounded-3xl p-8 border border-forest-100 text-center text-sm text-forest-500">
              No assessments created yet.
            </div>
          ) : (
            assessments.map((asm) => (
              <div key={asm.id} className="bg-white rounded-3xl p-6 border border-forest-100 shadow-card space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <h3 className="text-base font-display font-bold text-forest-900">{asm.title}</h3>
                    <p className="text-xs text-forest-500">
                      Subject: {asm.subject} · Total Marks: {asm.total_marks} ·{' '}
                      <span className={asm.is_published ? 'text-emerald-700 font-semibold' : 'text-amber-700 font-semibold'}>
                        {asm.is_published ? 'Published' : 'Draft'}
                      </span>
                    </p>
                  </div>
                  <div className="flex items-center space-x-2">
                    {!asm.is_published && (
                      <button
                        onClick={() => handleStartPublishFlow(asm)}
                        className="px-4 py-2 rounded-xl bg-forest-900 text-white text-xs font-display font-semibold hover:bg-forest-800"
                      >
                        Publish Assessment
                      </button>
                    )}
                    <button
                      onClick={() => handleDeleteAssessment(asm.id, asm.title)}
                      className="inline-flex items-center space-x-1 px-3 py-2 rounded-xl bg-red-50 hover:bg-red-100 text-red-700 text-xs font-display font-semibold border border-red-200"
                      title="Permanently delete assessment, submissions, and evaluation history"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                      <span>Delete</span>
                    </button>
                  </div>
                </div>

                <div className="space-y-3">
                  {asm.questions.map((q: any, idx: number) => {
                    const report = q.latest_verification;
                    const verdictUi = report ? mapVerdictLabel(report.verdict) : null;
                    return (
                      <div key={q.id} className="rounded-2xl border border-forest-100 p-4 space-y-3">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="text-xs font-display font-bold text-forest-800">
                            Q{idx + 1}: {q.question_text} ({q.max_marks} marks)
                          </span>
                          <div className="flex items-center space-x-2 text-[11px] font-semibold">
                            <span className="px-2.5 py-0.5 rounded-full bg-teal-50 text-teal-800 border border-teal-200">
                              {q.question_type || 'DESCRIPTIVE'}
                            </span>
                            <span className="px-2.5 py-0.5 rounded-full bg-forest-50 text-forest-700 border border-forest-200">
                              {q.verification_status}
                            </span>
                            <span className="px-2.5 py-0.5 rounded-full bg-slate-100 text-slate-700 border border-slate-200">
                              {q.review_status}
                            </span>
                          </div>
                        </div>

                        {editingQId === q.id ? (
                          <div className="space-y-2">
                            <textarea
                              rows={3}
                              value={editingAnswer}
                              onChange={(e) => setEditingAnswer(e.target.value)}
                              className="w-full rounded-xl border border-forest-200 p-2.5 text-sm"
                            />
                            <div className="flex space-x-2">
                              <button
                                onClick={() => handleSaveEdit(q.id)}
                                className="px-3 py-1.5 rounded-lg bg-forest-900 text-white text-xs font-semibold"
                              >
                                Save Answer (Invalidates Verification)
                              </button>
                              <button
                                onClick={() => setEditingQId(null)}
                                className="px-3 py-1.5 rounded-lg bg-slate-100 text-slate-700 text-xs font-semibold"
                              >
                                Cancel
                              </button>
                            </div>
                          </div>
                        ) : (
                          <p className="text-sm text-forest-800 bg-forest-50/40 rounded-xl p-3">{q.reference_answer}</p>
                        )}

                        <div className="flex flex-wrap gap-2">
                          <button
                            onClick={() => handleVerifyQuestion(q.id)}
                            disabled={verifyingQId === q.id}
                            className="inline-flex items-center space-x-1.5 px-3 py-1.5 rounded-lg bg-forest-900 disabled:opacity-50 text-white text-xs font-semibold"
                          >
                            {verifyingQId === q.id ? (
                              <Loader2 className="w-3.5 h-3.5 animate-spin" />
                            ) : (
                              <ShieldCheck className="w-3.5 h-3.5" />
                            )}
                            <span>
                              {verifyingQId === q.id ? 'Verifying...' : report ? 'Verify Again' : 'Verify with PS2'}
                            </span>
                          </button>
                          <button
                            onClick={() => {
                              setEditingQId(q.id);
                              setEditingAnswer(q.reference_answer);
                            }}
                            className="inline-flex items-center space-x-1.5 px-3 py-1.5 rounded-lg bg-slate-100 text-slate-800 text-xs font-semibold"
                          >
                            <Edit3 className="w-3.5 h-3.5" />
                            <span>Edit Answer</span>
                          </button>
                          <button
                            onClick={() => handleReview(q.id, 'APPROVE')}
                            disabled={q.verification_status !== 'VERIFIED'}
                            className="inline-flex items-center space-x-1.5 px-3 py-1.5 rounded-lg bg-emerald-600 disabled:opacity-40 text-white text-xs font-semibold"
                          >
                            <CheckCircle2 className="w-3.5 h-3.5" />
                            <span>Approve</span>
                          </button>
                          <button
                            onClick={() => handleReview(q.id, 'REJECT')}
                            className="inline-flex items-center space-x-1.5 px-3 py-1.5 rounded-lg bg-red-600 text-white text-xs font-semibold"
                          >
                            <XCircle className="w-3.5 h-3.5" />
                            <span>Reject</span>
                          </button>
                        </div>

                        {report && (
                          <div className="rounded-2xl border border-forest-100 bg-forest-50/30 p-4 space-y-2 text-xs">
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <span className={`px-2.5 py-0.5 rounded-full border font-semibold ${verdictUi?.badge}`}>
                                {verdictUi?.label}
                              </span>
                              <span className="text-forest-700">
                                Reliability: {report.reliability_score} · Hallucination Risk: {report.hallucination_probability} ·
                                Factual Consistency: {report.factual_consistency !== null ? `${report.factual_consistency}%` : 'N/A'} ·
                                Confidence: {report.confidence_score}
                              </span>
                            </div>
                            {report.source_chunks_found === 0 && (
                              <p className="text-amber-700 font-semibold">
                                Warning: No suitable source content was found in your Reference Library; verification is inconclusive.
                              </p>
                            )}
                            {report.source_citations?.length > 0 && (
                              <div className="space-y-1">
                                <p className="font-semibold text-forest-800">Source Citations:</p>
                                {report.source_citations.map((c: any, cIdx: number) => (
                                  <p key={cIdx} className="text-forest-600">
                                    • {c.document_name} (Page {c.page_number}) {c.matched_claim_ids?.length ? `· Claims ${c.matched_claim_ids.map((id: number) => id + 1).join(", ")}` : "· Retrieved context"} — “{c.snippet}...”
                                  </p>
                                ))}
                              </div>
                            )}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>
            ))
          )}
        </div>
      )}

      {/* 5. Verification History */}
      {tab === 'history' && (
        <div className="bg-white rounded-3xl p-6 border border-forest-100 shadow-card space-y-3">
          <h2 className="text-base font-display font-bold text-forest-900">Verification History ({history.length})</h2>
          {history.length === 0 ? (
            <p className="text-sm text-forest-500">No verification runs recorded yet.</p>
          ) : (
            <div className="space-y-2">
              {history.map((h) => (
                <div key={h.id} className="rounded-2xl border border-forest-100 p-3.5 text-xs space-y-1">
                  <div className="flex items-center justify-between font-semibold text-forest-900">
                    <span>Verdict: {mapVerdictLabel(h.verdict).label}</span>
                    <span>Reliability: {h.reliability_score}</span>
                  </div>
                  <p className="text-forest-600 truncate">{h.reference_answer_snapshot}</p>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Pre-Publish PS2 Verification & Review Modal */}
      {publishModalAsmId && (() => {
        const modalAsm = assessments.find((a) => a.id === publishModalAsmId);
        if (!modalAsm) return null;
        const allReady =
          modalAsm.questions?.length > 0 &&
          modalAsm.questions.every((q: any) => q.verification_status === 'VERIFIED' && q.review_status === 'APPROVED');

        return (
          <div className="fixed inset-0 z-50 bg-forest-950/60 flex items-center justify-center p-4">
            <div className="bg-white rounded-3xl max-w-4xl w-full max-h-[90vh] overflow-y-auto p-6 space-y-5 shadow-2xl border border-forest-100">
              <div className="flex items-center justify-between border-b border-forest-100 pb-4">
                <div>
                  <h2 className="text-lg font-display font-bold text-forest-900">
                    Pre-Publish PS2 Verification & Review — {modalAsm.title}
                  </h2>
                  <p className="text-xs text-forest-500 mt-0.5">
                    Every question must have a current PS2 verification result and explicit faculty approval before publishing.
                  </p>
                </div>
                <button
                  onClick={() => setPublishModalAsmId(null)}
                  className="px-3 py-1.5 rounded-xl bg-slate-100 text-slate-700 text-xs font-semibold"
                >
                  Close
                </button>
              </div>

              {verifyingAll && (
                <div className="flex items-center space-x-2 rounded-2xl bg-forest-50 border border-forest-200 px-4 py-3 text-xs text-forest-800">
                  <Loader2 className="w-4 h-4 animate-spin" />
                  <span>Running PS2 verification against your Reference Library PDFs...</span>
                </div>
              )}

              {publishModalError && (
                <div className="flex items-center justify-between rounded-2xl bg-red-50 border border-red-200 px-4 py-3 text-xs text-red-700">
                  <div className="flex items-center space-x-2">
                    <AlertTriangle className="w-4 h-4 flex-shrink-0" />
                    <span>{publishModalError}</span>
                  </div>
                  <button
                    onClick={() => handleStartPublishFlow(modalAsm)}
                    className="px-3 py-1 rounded-lg bg-red-600 text-white font-semibold"
                  >
                    Retry Verification
                  </button>
                </div>
              )}

              <div className="space-y-4">
                {modalAsm.questions.map((q: any, idx: number) => {
                  const rep = q.latest_verification;
                  const verdictUi = rep ? mapVerdictLabel(rep.verdict) : null;
                  const supported = rep?.claims?.filter((c: any) => c.status === 'supported') || [];
                  const contradicted = rep?.claims?.filter((c: any) => c.status === 'contradicted') || [];
                  const unsupported = rep?.claims?.filter((c: any) => c.status === 'unsupported') || [];

                  return (
                    <div key={q.id} className="rounded-2xl border border-forest-100 p-4 space-y-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="text-xs font-display font-bold text-forest-900">
                          Q{idx + 1}: {q.question_text}
                        </span>
                        <div className="flex items-center space-x-2 text-[11px] font-semibold">
                          <span className="px-2.5 py-0.5 rounded-full bg-forest-50 text-forest-700 border border-forest-200">
                            PS2: {q.verification_status === 'VERIFIED' ? 'Verified' : q.verification_status === 'INVALIDATED' ? 'Needs Re-verification' : 'Unverified'}
                          </span>
                          <span className="px-2.5 py-0.5 rounded-full bg-slate-100 text-slate-700 border border-slate-200">
                            Review: {q.review_status === 'APPROVED' ? 'Approved' : q.review_status === 'REJECTED' ? 'Rejected' : 'Approval Required'}
                          </span>
                        </div>
                      </div>

                      {editingQId === q.id ? (
                        <div className="space-y-2">
                          <textarea
                            rows={3}
                            value={editingAnswer}
                            onChange={(e) => setEditingAnswer(e.target.value)}
                            className="w-full rounded-xl border border-forest-200 p-2.5 text-sm"
                          />
                          <div className="flex space-x-2">
                            <button
                              onClick={() => handleSaveEdit(q.id)}
                              className="px-3 py-1.5 rounded-lg bg-forest-900 text-white text-xs font-semibold"
                            >
                              Save Answer (Invalidates Verification)
                            </button>
                            <button
                              onClick={() => setEditingQId(null)}
                              className="px-3 py-1.5 rounded-lg bg-slate-100 text-slate-700 text-xs font-semibold"
                            >
                              Cancel
                            </button>
                          </div>
                        </div>
                      ) : (
                        <p className="text-sm text-forest-800 bg-forest-50/40 rounded-xl p-3">{q.reference_answer}</p>
                      )}

                      {rep && (
                        <div className="rounded-2xl border border-forest-100 bg-forest-50/30 p-3.5 space-y-2 text-xs">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className={`px-2.5 py-0.5 rounded-full border font-semibold ${verdictUi?.badge}`}>
                              {verdictUi?.label}
                            </span>
                            <span className="text-forest-700">
                              Reliability: {rep.reliability_score} · Hallucination Risk: {rep.hallucination_probability} ·
                              Factual Consistency: {rep.factual_consistency !== null ? `${rep.factual_consistency}%` : 'N/A'}
                            </span>
                          </div>
                          <div className="flex flex-wrap gap-3 text-[11px] font-semibold">
                            <span className="text-emerald-700">Supported: {supported.length}</span>
                            <span className="text-red-700">Contradicted: {contradicted.length}</span>
                            <span className="text-amber-700">Unsupported: {unsupported.length}</span>
                          </div>
                          {rep.source_chunks_found === 0 && (
                            <p className="text-amber-700 font-semibold">
                              Warning: No Reference Library PDF content matched this question. Verification is inconclusive.
                            </p>
                          )}
                          {rep.source_citations?.length > 0 && (
                            <div className="space-y-1">
                              <p className="font-semibold text-forest-800">Supporting Evidence:</p>
                              {rep.source_citations.map((c: any, cIdx: number) => (
                                <p key={cIdx} className="text-forest-600">
                                  • {c.document_name} (Page {c.page_number}) {c.matched_claim_ids?.length ? `· Claims ${c.matched_claim_ids.map((id: number) => id + 1).join(", ")}` : "· Retrieved context"} — “{c.snippet}...”
                                </p>
                              ))}
                            </div>
                          )}
                        </div>
                      )}

                      <div className="flex flex-wrap gap-2">
                        <button
                          onClick={() => handleVerifyQuestion(q.id)}
                          disabled={verifyingQId === q.id}
                          className="inline-flex items-center space-x-1.5 px-3 py-1.5 rounded-lg bg-forest-900 disabled:opacity-50 text-white text-xs font-semibold"
                        >
                          {verifyingQId === q.id ? (
                            <Loader2 className="w-3.5 h-3.5 animate-spin" />
                          ) : (
                            <ShieldCheck className="w-3.5 h-3.5" />
                          )}
                          <span>{verifyingQId === q.id ? 'Verifying...' : 'Verify Again'}</span>
                        </button>
                        <button
                          onClick={() => {
                            setEditingQId(q.id);
                            setEditingAnswer(q.reference_answer);
                          }}
                          className="inline-flex items-center space-x-1.5 px-3 py-1.5 rounded-lg bg-slate-100 text-slate-800 text-xs font-semibold"
                        >
                          <Edit3 className="w-3.5 h-3.5" />
                          <span>Edit Answer</span>
                        </button>
                        <button
                          onClick={() => handleReview(q.id, 'APPROVE')}
                          disabled={q.verification_status !== 'VERIFIED'}
                          className="inline-flex items-center space-x-1.5 px-3 py-1.5 rounded-lg bg-emerald-600 disabled:opacity-40 text-white text-xs font-semibold"
                        >
                          <CheckCircle2 className="w-3.5 h-3.5" />
                          <span>Approve</span>
                        </button>
                        <button
                          onClick={() => handleReview(q.id, 'REJECT')}
                          className="inline-flex items-center space-x-1.5 px-3 py-1.5 rounded-lg bg-red-600 text-white text-xs font-semibold"
                        >
                          <XCircle className="w-3.5 h-3.5" />
                          <span>Reject</span>
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>

              <div className="flex items-center justify-end space-x-3 border-t border-forest-100 pt-4">
                <button
                  onClick={() => setPublishModalAsmId(null)}
                  className="px-4 py-2 rounded-xl bg-slate-100 text-slate-700 text-xs font-display font-semibold"
                >
                  Cancel
                </button>
                <button
                  onClick={() => handlePublish(modalAsm.id)}
                  disabled={!allReady || loading || verifyingAll}
                  className="px-5 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 disabled:opacity-40 text-white text-xs font-display font-semibold"
                >
                  Confirm & Publish
                </button>
              </div>
            </div>
          </div>
        );
      })()}
    </div>
  );
};
