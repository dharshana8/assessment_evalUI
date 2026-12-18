import React, { useState } from 'react';
import {
  ShieldCheck,
  ShieldAlert,
  AlertTriangle,
  CheckCircle2,
  HelpCircle,
  Loader2,
  FileSearch,
  Info,
} from 'lucide-react';
import { api } from '../services/api';

interface PS2ClaimResult {
  claim_id: number;
  text: string;
  claim_type: string;
  status: 'supported' | 'contradicted' | 'unsupported' | 'unverifiable' | string;
  confidence: number;
  explanation: string;
  supporting_source?: string | null;
}

interface PS2FlaggedSpan {
  text: string;
  start_char: number;
  end_char: number;
  explanation: string;
}

interface PS2SupportingEvidence {
  claim_id: number;
  source_text: string;
  relation: string;
}

interface PS2VerifyResponse {
  reliability_score: number;
  hallucination_probability: number;
  factual_consistency: number | null;
  confidence_score: number;
  verdict: string;
  claims: PS2ClaimResult[];
  flagged_spans: PS2FlaggedSpan[];
  supporting_evidence: PS2SupportingEvidence[];
  recommendations: string[];
}

const VERDICT_STYLES: Record<string, { label: string; badge: string }> = {
  trustworthy: {
    label: 'Trustworthy',
    badge: 'bg-emerald-100 text-emerald-800 border-emerald-200',
  },
  partially_reliable: {
    label: 'Partially Reliable',
    badge: 'bg-amber-100 text-amber-800 border-amber-200',
  },
  misleading: {
    label: 'Misleading',
    badge: 'bg-orange-100 text-orange-800 border-orange-200',
  },
  fabricated: {
    label: 'Fabricated',
    badge: 'bg-red-100 text-red-800 border-red-200',
  },
  unverifiable: {
    label: 'Unverifiable',
    badge: 'bg-slate-100 text-slate-700 border-slate-200',
  },
};

const CLAIM_STATUS_STYLES: Record<string, { label: string; badge: string; card: string }> = {
  supported: {
    label: 'Supported',
    badge: 'bg-emerald-100 text-emerald-800 border-emerald-200',
    card: 'border-emerald-200 bg-emerald-50/30',
  },
  contradicted: {
    label: 'Contradicted',
    badge: 'bg-red-100 text-red-800 border-red-200',
    card: 'border-red-300 bg-red-50/50',
  },
  unsupported: {
    label: 'Unsupported',
    badge: 'bg-amber-100 text-amber-800 border-amber-200',
    card: 'border-amber-300 bg-amber-50/40',
  },
  unverifiable: {
    label: 'Unverifiable',
    badge: 'bg-slate-100 text-slate-700 border-slate-200',
    card: 'border-slate-200 bg-slate-50/40',
  },
};

export const ReliabilityInspectorPage: React.FC = () => {
  const [baseline, setBaseline] = useState<PS2VerifyResponse | null>(null);
  const [checkedText, setCheckedText] = useState('');
  const [compareMode, setCompareMode] = useState(false);
  const [responseText, setResponseText] = useState('');
  const [sourceContext, setSourceContext] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<PS2VerifyResponse | null>(null);

  const handleVerify = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (!responseText.trim()) {
      setError('Please enter an AI-generated response to verify.');
      return;
    }

    setIsLoading(true);
    try {
      const payload: { response_text: string; source_context?: string[] } = {
        response_text: responseText,
      };
      if (sourceContext.trim()) {
        payload.source_context = [sourceContext.trim()];
      }
      const data = await api.verifyReliability(payload);
      if (compareMode && payload.source_context) {
        const withoutEvidence = await api.verifyReliability({ response_text: payload.response_text });
        setBaseline(withoutEvidence);
      } else {
        setBaseline(null);
      }
      setCheckedText(payload.response_text);
      setResult(data);
    } catch (err: any) {
      const detail = err?.response?.data?.detail || err?.message || 'Verification request failed.';
      setError(typeof detail === 'string' ? detail : 'Verification request failed.');
    } finally {
      setIsLoading(false);
    }
  };

  const contradictedClaims = result?.claims.filter((c) => c.status === 'contradicted') || [];
  const unsupportedClaims = result?.claims.filter((c) => c.status === 'unsupported') || [];
  const unverifiableClaims = result?.claims.filter((c) => c.status === 'unverifiable') || [];

  const verdictStyle = result
    ? VERDICT_STYLES[result.verdict] || VERDICT_STYLES.unverifiable
    : null;

  return (
    <div className="max-w-6xl mx-auto space-y-6 font-sans">
      {/* Header */}
      <div className="bg-white rounded-3xl p-6 border border-forest-100 shadow-card flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div className="flex items-center space-x-3">
          <div className="w-11 h-11 rounded-2xl bg-forest-900 text-mint-400 flex items-center justify-center shadow-sm">
            <ShieldCheck className="w-6 h-6" />
          </div>
          <div>
            <h1 className="text-xl font-display font-bold text-forest-900">
              AI Reliability Inspector
            </h1>
            <p className="text-xs text-forest-500 mt-0.5">
              Detect hallucinations, verify factual claims against trusted sources, and inspect claim-level evidence.
            </p>
          </div>
        </div>
      </div>

      <section className="rounded-3xl bg-[#112f3a] p-6 text-white shadow-panel md:p-8">
        <p className="text-xs font-bold uppercase tracking-[.2em] text-[#8ddbd0]">EvalUI original feature</p>
        <h2 className="mt-2 text-2xl font-display font-bold">Evidence gap lab</h2>
        <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-200">See how a verdict changes when trusted evidence is present. Run both checks to reveal which claims depend on the source and which remain unresolved.</p>
        <button type="button" onClick={() => setCompareMode(!compareMode)} aria-pressed={compareMode} className="mt-5 rounded-xl bg-[#a8e7ce] px-4 py-2 text-sm font-bold text-[#123b39] hover:bg-white focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white">{compareMode ? 'Evidence comparison on' : 'Turn on evidence comparison'}</button>
      </section>

      {/* Input Section */}
      <form
        onSubmit={handleVerify}
        className="bg-white rounded-3xl p-6 border border-forest-100 shadow-card space-y-5"
      >
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <div className="space-y-2">
            <label className="block text-xs font-display font-semibold text-forest-800 uppercase tracking-wider">
              AI-Generated Response <span className="text-red-500">*</span>
            </label>
            <textarea
              rows={8}
              value={responseText}
              onChange={(e) => setResponseText(e.target.value)}
              placeholder="Paste the AI-generated response you want to verify for hallucinations and factual consistency..."
              className="w-full rounded-2xl border border-forest-200 bg-forest-50/30 p-3.5 text-sm text-forest-900 placeholder:text-forest-400 focus:outline-none focus:ring-2 focus:ring-mint-500 focus:border-transparent"
            />
          </div>

          <div className="space-y-2">
            <label className="block text-xs font-display font-semibold text-forest-800 uppercase tracking-wider">
              Trusted Source Context <span className="text-forest-400 font-normal">(Optional)</span>
            </label>
            <textarea
              rows={8}
              value={sourceContext}
              onChange={(e) => setSourceContext(e.target.value)}
              placeholder="Paste trusted reference text or source documents here. If omitted, external factual verification will not be performed."
              className="w-full rounded-2xl border border-forest-200 bg-forest-50/30 p-3.5 text-sm text-forest-900 placeholder:text-forest-400 focus:outline-none focus:ring-2 focus:ring-mint-500 focus:border-transparent"
            />
          </div>
        </div>

        {error && (
          <div className="flex items-center space-x-2 rounded-2xl bg-red-50 border border-red-200 px-4 py-3 text-xs text-red-700">
            <AlertTriangle className="w-4 h-4 flex-shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <div className="flex items-center justify-between pt-1">
          <p className="text-xs text-forest-500 flex items-center space-x-1.5">
            <Info className="w-3.5 h-3.5 text-forest-400" />
            <span>Scores are heuristic estimates derived from NLI and semantic similarity signals.</span>
          </p>
          <button
            type="submit"
            disabled={isLoading}
            className="inline-flex items-center space-x-2 px-5 py-2.5 rounded-xl bg-forest-900 hover:bg-forest-800 disabled:opacity-60 text-white text-sm font-display font-semibold transition-colors shadow-sm"
          >
            {isLoading ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" />
                <span>Verifying...</span>
              </>
            ) : (
              <>
                <FileSearch className="w-4 h-4" />
                <span>Verify Response</span>
              </>
            )}
          </button>
        </div>
      </form>

      {/* Results Section */}
      {result && (
        <div className="space-y-6">
          {baseline && (
            <section className="rounded-3xl border border-[#bddbd4] bg-[#f2faf7] p-5 md:p-6" aria-label="Evidence comparison">
              <h2 className="font-display text-lg font-bold text-[#173c42]">What did the source change?</h2>
              <p className="mt-1 text-sm text-[#49666b]">The scores below are model estimates. Review each claim before using a verdict.</p>
              <div className="mt-4 grid gap-3 sm:grid-cols-2">
                <div className="rounded-2xl bg-white p-4 shadow-card"><p className="text-xs font-bold uppercase tracking-wide text-[#617a7e]">Without evidence</p><p className="mt-2 text-xl font-bold text-[#173c42]">{baseline.verdict.replace(/_/g, ' ')}</p></div>
                <div className="rounded-2xl bg-white p-4 shadow-card"><p className="text-xs font-bold uppercase tracking-wide text-[#617a7e]">With evidence</p><p className="mt-2 text-xl font-bold text-[#173c42]">{result.verdict.replace(/_/g, ' ')}</p></div>
              </div>
              <ul className="mt-4 space-y-2 text-sm text-[#173c42]">{result.claims.filter(claim => claim.status !== baseline.claims.find(item => item.text === claim.text)?.status).map(claim => <li key={claim.claim_id} className="rounded-xl border border-[#d3e9e2] bg-white px-3 py-2"><strong>{claim.status.replace(/_/g, ' ')}</strong> · {claim.text}</li>)}</ul>
            </section>
          )}
          {/* Score Cards */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
            <div className="bg-white rounded-2xl p-4 border border-forest-100 shadow-card">
              <p className="text-[11px] font-display font-semibold uppercase tracking-wider text-forest-500">
                Reliability Score
              </p>
              <p className="text-2xl font-display font-bold text-forest-900 mt-1">
                {result.reliability_score.toFixed(1)}
                <span className="text-xs font-normal text-forest-400"> / 100</span>
              </p>
            </div>

            <div className="bg-white rounded-2xl p-4 border border-forest-100 shadow-card">
              <p className="text-[11px] font-display font-semibold uppercase tracking-wider text-forest-500">
                Estimated Hallucination Risk
              </p>
              <p className="text-2xl font-display font-bold text-forest-900 mt-1">
                {result.hallucination_probability.toFixed(1)}
                <span className="text-xs font-normal text-forest-400"> / 100</span>
              </p>
            </div>

            <div className="bg-white rounded-2xl p-4 border border-forest-100 shadow-card">
              <p className="text-[11px] font-display font-semibold uppercase tracking-wider text-forest-500">
                Factual Consistency
              </p>
              <p className="text-2xl font-display font-bold text-forest-900 mt-1">
                {result.factual_consistency !== null
                  ? `${result.factual_consistency.toFixed(1)}%`
                  : 'N/A'}
              </p>
              {result.factual_consistency === null && (
                <p className="text-[10px] text-forest-400 mt-0.5">No source provided</p>
              )}
            </div>

            <div className="bg-white rounded-2xl p-4 border border-forest-100 shadow-card">
              <p className="text-[11px] font-display font-semibold uppercase tracking-wider text-forest-500">
                Analysis Confidence
              </p>
              <p className="text-2xl font-display font-bold text-forest-900 mt-1">
                {result.confidence_score.toFixed(1)}
                <span className="text-xs font-normal text-forest-400"> / 100</span>
              </p>
            </div>

            <div className="bg-white rounded-2xl p-4 border border-forest-100 shadow-card flex flex-col justify-between">
              <p className="text-[11px] font-display font-semibold uppercase tracking-wider text-forest-500">
                Overall Verdict
              </p>
              <div className="mt-2">
                <span
                  className={`inline-flex items-center px-3 py-1 rounded-full text-xs font-display font-semibold border ${
                    verdictStyle?.badge
                  }`}
                >
                  {verdictStyle?.label || result.verdict}
                </span>
              </div>
            </div>
          </div>

          {/* Claim-Level Analysis */}
          <div className="bg-white rounded-3xl p-6 border border-forest-100 shadow-card space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-display font-bold text-forest-900">
                Claim-Level Analysis ({result.claims.length})
              </h2>
              {result.flagged_spans.length > 0 && (
                <span className="inline-flex items-center space-x-1.5 text-xs font-semibold text-red-700 bg-red-50 border border-red-200 px-3 py-1 rounded-full">
                  <ShieldAlert className="w-3.5 h-3.5" />
                  <span>{result.flagged_spans.length} Flagged Claim(s)</span>
                </span>
              )}
            </div>

            {result.flagged_spans.length > 0 && (
              <blockquote className="whitespace-pre-wrap break-words rounded-xl bg-forest-50 p-4 leading-relaxed">
                {renderEvidence(checkedText, result.flagged_spans)}
              </blockquote>
            )}
            {result.claims.length === 0 ? (
              <p className="text-sm text-forest-500">No claims extracted.</p>
            ) : (
              <div className="space-y-3">
                {result.claims.map((claim) => {
                  const style =
                    CLAIM_STATUS_STYLES[claim.status] || CLAIM_STATUS_STYLES.unverifiable;
                  return (
                    <div
                      key={claim.claim_id}
                      className={`rounded-2xl border p-4 space-y-2 ${style.card}`}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center space-x-2">
                          <span
                            className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-[11px] font-display font-semibold border ${style.badge}`}
                          >
                            {style.label}
                          </span>
                          <span className="text-[11px] text-forest-500 uppercase tracking-wide font-semibold">
                            {claim.claim_type.replace(/_/g, ' ')}
                          </span>
                        </div>
                        <span className="text-xs text-forest-500">
                          Confidence: {claim.confidence.toFixed(1)}%
                        </span>
                      </div>

                      <p className="text-sm font-medium text-forest-900">{claim.text}</p>
                      <p className="text-xs text-forest-600">{claim.explanation}</p>

                      {claim.supporting_source && (
                        <div className="mt-2 rounded-xl bg-white/80 border border-forest-100 p-2.5 text-xs text-forest-700">
                          <span className="font-semibold text-forest-800">Source Evidence: </span>
                          {claim.supporting_source}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          {/* Recommendations & Breakdown */}
          <div className="bg-white rounded-3xl p-6 border border-forest-100 shadow-card space-y-4">
            <h2 className="text-base font-display font-bold text-forest-900">
              Recommendations & Issue Breakdown
            </h2>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
              <div className="rounded-2xl border border-red-200 bg-red-50/40 p-3.5">
                <p className="font-display font-semibold text-red-800">
                  Contradicted by Source ({contradictedClaims.length})
                </p>
                <p className="text-red-700 mt-1">
                  Claims that directly conflict with the provided source context.
                </p>
              </div>
              <div className="rounded-2xl border border-amber-200 bg-amber-50/40 p-3.5">
                <p className="font-display font-semibold text-amber-800">
                  Insufficient Evidence ({unsupportedClaims.length})
                </p>
                <p className="text-amber-700 mt-1">
                  Claims not mentioned in the source; require additional verification.
                </p>
              </div>
              <div className="rounded-2xl border border-slate-200 bg-slate-50/60 p-3.5">
                <p className="font-display font-semibold text-slate-800">
                  Unverifiable ({unverifiableClaims.length})
                </p>
                <p className="text-slate-600 mt-1">
                  Opinions, hedged statements, or claims without source context.
                </p>
              </div>
            </div>

            <ul className="space-y-2 pt-1">
              {result.recommendations.map((rec, idx) => (
                <li
                  key={idx}
                  className="flex items-start space-x-2 text-sm text-forest-800"
                >
                  <CheckCircle2 className="w-4 h-4 text-mint-600 mt-0.5 flex-shrink-0" />
                  <span>{rec}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}
    </div>
  );
};


function renderEvidence(text: string, spans: PS2FlaggedSpan[]) {
  // Python offsets count Unicode code points, including astral characters.
  const chars = Array.from(text);
  let cursor = 0;
  const parts: React.ReactNode[] = [];
  for (const span of spans) {
    parts.push(chars.slice(cursor, span.start_char).join(''));
    parts.push(<mark key={span.start_char} title={span.explanation} className="bg-amber-200">
      {chars.slice(span.start_char, span.end_char).join('')}
    </mark>);
    cursor = span.end_char;
  }
  parts.push(chars.slice(cursor).join(''));
  return parts;
}
