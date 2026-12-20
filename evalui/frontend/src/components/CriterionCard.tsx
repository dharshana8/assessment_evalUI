import React, { useState } from 'react';
import { ChevronDown, ChevronUp, CheckCircle2, AlertTriangle, XCircle, Edit3, ShieldAlert, FileText } from 'lucide-react';
import { CriterionEvaluation } from '../types/evaluation';

interface CriterionCardProps {
  criterion: CriterionEvaluation;
  onOpenOverride: (criterion: CriterionEvaluation) => void;
  isFocused?: boolean;
  isStudentView?: boolean;
}

export const CriterionCard: React.FC<CriterionCardProps> = ({
  criterion,
  onOpenOverride,
  isFocused,
  isStudentView = false
}) => {
  const [isOpen, setIsOpen] = useState(false);

  const status = criterion.status || 'UNKNOWN';
  const evaluatorType = (criterion.evaluator_type || '').toUpperCase();
  const isMathematical =
    evaluatorType === 'MATHEMATICAL' ||
    status.startsWith('MATHEMATICAL_');
  const isNonDescriptive =
    isMathematical ||
    evaluatorType === 'WORKFLOW' ||
    evaluatorType === 'STRUCTURED' ||
    status === 'NOT_IMPLEMENTED' ||
    status === 'OCR_REVIEW_REQUIRED';
  const isReviewStatus =
    Boolean(criterion.review_required) ||
    status === 'MATHEMATICAL_REVIEW_REQUIRED' ||
    status === 'MATHEMATICAL_UNAPPROVED_REF' ||
    status === 'OCR_REVIEW_REQUIRED' ||
    status === 'NOT_IMPLEMENTED' ||
    status === 'REFERENCE_REVIEW_REQUIRED';

  const isOverridden = criterion.override_score !== undefined && criterion.override_score !== null;
  const displayScore = isOverridden ? criterion.override_score : criterion.awarded_marks;

  let badgeStyle = 'bg-neutral-bg text-slate-800 border-neutral';
  let cardBg = 'glass-panel';
  let Icon = CheckCircle2;

  if (status === 'ENTAILED') {
    badgeStyle = 'bg-brand text-white border-brand-light/40';
    cardBg = 'bg-brand-navy/90 border-brand-light/30';
    Icon = CheckCircle2;
  } else if (status === 'PARTIAL') {
    badgeStyle = 'bg-partial text-slate-950 font-semibold border-partial/40';
    cardBg = 'bg-brand-navy/90 border-partial/40';
    Icon = AlertTriangle;
  } else if (status === 'CONTRADICTED') {
    badgeStyle = 'bg-danger text-white border-danger/40';
    cardBg = 'bg-brand-navy/90 border-danger/40';
    Icon = XCircle;
  } else if (status === 'MATHEMATICAL_EVALUATED') {
    if (criterion.awarded_marks >= criterion.max_marks && criterion.max_marks > 0) {
      badgeStyle = 'bg-brand text-white border-brand-light/40';
      cardBg = 'bg-brand-navy/90 border-brand-light/30';
      Icon = CheckCircle2;
    } else if (criterion.awarded_marks > 0) {
      badgeStyle = 'bg-partial text-slate-950 font-semibold border-partial/40';
      cardBg = 'bg-brand-navy/90 border-partial/40';
      Icon = AlertTriangle;
    } else {
      badgeStyle = 'bg-danger text-white border-danger/40';
      cardBg = 'bg-brand-navy/90 border-danger/40';
      Icon = XCircle;
    }
  } else if (isReviewStatus) {
    badgeStyle = 'bg-partial text-slate-950 font-semibold border-partial/40';
    cardBg = 'bg-brand-navy/90 border-partial/40';
    Icon = AlertTriangle;
  }

  const evidenceText = criterion.evidence?.text || criterion.supporting_evidence || '';
  const hasUnitFeedbackInText = isMathematical && /\bunit\b/i.test(criterion.feedback || '');
  const showMissingConcepts =
    criterion.missing_concepts.length > 0 &&
    status !== 'ENTAILED' &&
    !(isMathematical && (isReviewStatus || (criterion.awarded_marks >= criterion.max_marks && criterion.max_marks > 0)));

  return (
    <div
      id={`criterion-card-${criterion.criterion_id}`}
      className={`${cardBg} rounded-2xl border transition-all duration-300 ${
        isFocused || isOpen ? 'ring-2 ring-brand-light border-brand-light' : 'hover:border-brand-light/50'
      }`}
    >
      {/* Header Bar */}
      <div
        className="p-4 flex items-center justify-between cursor-pointer select-none"
        onClick={() => setIsOpen(!isOpen)}
      >
        <div className="flex items-center space-x-3 flex-1 min-w-0 pr-4">
          <div className={`p-1.5 rounded-lg border ${badgeStyle}`}>
            <Icon className="w-5 h-5" />
          </div>
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-body font-sans font-semibold text-white truncate">
                {criterion.description}
              </span>
              {evaluatorType && evaluatorType !== 'DESCRIPTIVE' && (
                <span className="text-[11px] font-mono font-semibold px-2 py-0.5 rounded-md border bg-brand/30 text-brand-lighter border-brand-light/30">
                  {evaluatorType}
                </span>
              )}
              <span className={`text-caption font-sans font-semibold px-2 py-0.5 rounded-md border ${badgeStyle}`}>
                {status}
              </span>
            </div>
            {criterion.keyword_stuffing_detected && (
              <div className="text-caption font-sans text-partial-text flex items-center space-x-1 mt-1 font-semibold">
                <ShieldAlert className="w-3.5 h-3.5" />
                <span>Possible Keyword Stuffing Detected</span>
              </div>
            )}
          </div>
        </div>

        <div className="flex items-center space-x-3">
          <div className="text-right">
            <span className="text-display-md font-display font-semibold text-white">
              {displayScore} <span className="text-body font-sans text-neutral font-normal">/ {criterion.max_marks}</span>
            </span>
            {isOverridden && (
              <div className="text-caption font-sans text-partial-text font-medium">
                Overridden (AI: {criterion.awarded_marks})
              </div>
            )}
          </div>

          {!isStudentView && (
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                onOpenOverride(criterion);
              }}
              className="px-2.5 py-1.5 rounded-xl bg-brand/40 hover:bg-brand text-brand-lighter hover:text-white border border-brand-light/30 text-label font-sans font-medium flex items-center space-x-1 transition-colors"
            >
              <Edit3 className="w-3.5 h-3.5" />
              <span>Override</span>
            </button>
          )}

          <button type="button" className="text-neutral hover:text-white">
            {isOpen ? <ChevronUp className="w-5 h-5" /> : <ChevronDown className="w-5 h-5" />}
          </button>
        </div>
      </div>

      {/* Accordion Body */}
      {isOpen && (
        <div className="px-4 pb-4 pt-2 border-t border-brand-light/20 space-y-4 animate-fadeIn">
          
          {/* Review Required Notice */}
          {isReviewStatus && (
            <div className="bg-amber-950/50 border border-partial/50 rounded-xl p-3 text-xs text-amber-100 flex items-start space-x-2">
              <AlertTriangle className="w-4 h-4 text-partial flex-shrink-0 mt-0.5" />
              <div>
                <span className="font-semibold text-partial">Human Review Required: </span>
                <span>{criterion.review_reason || criterion.feedback}</span>
              </div>
            </div>
          )}

          {/* Sentence / Step Evidence */}
          {isNonDescriptive ? (
            evidenceText ? (
              <div className="bg-brand-navy border border-brand-light/30 rounded-xl p-3">
                <div className="text-caption font-sans font-semibold text-brand-lighter flex items-center space-x-1.5 mb-1">
                  <FileText className="w-3.5 h-3.5 text-brand-light" />
                  <span>Step / Answer Evidence:</span>
                </div>
                <p className="text-body text-slate-200 font-mono pl-5 break-words">
                  {evidenceText}
                </p>
              </div>
            ) : (
              <div className="bg-brand-navy/40 border border-brand-light/20 rounded-xl p-3 text-caption text-neutral italic">
                No step or final-answer evidence recorded for this criterion.
              </div>
            )
          ) : criterion.evidence ? (
            <div className="bg-brand-navy border border-brand-light/30 rounded-xl p-3">
              <div className="text-caption font-sans font-semibold text-brand-lighter flex items-center space-x-1.5 mb-1">
                <FileText className="w-3.5 h-3.5 text-brand-light" />
                <span>Supporting Sentence Evidence (Sentence #{criterion.evidence.sentence_id + 1}):</span>
              </div>
              <p className="text-body text-slate-200 italic font-sans pl-5">
                "{criterion.evidence.text}"
              </p>
            </div>
          ) : (
            <div className="bg-brand-navy/40 border border-brand-light/20 rounded-xl p-3 text-caption text-neutral italic">
              No matching evidence sentence identified in submission.
            </div>
          )}

          {/* Mathematical Evaluation Details (when mathematical; never show NLP similarity/entailment bars) */}
          {isMathematical && (
            <div className="space-y-2 bg-brand-navy/80 p-4 rounded-xl border border-brand-light/30 text-xs">
              <div className="text-label font-sans font-semibold text-brand-lighter uppercase tracking-wider">
                Mathematical Evaluation Details
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-slate-200">
                <div>
                  <span className="text-slate-400">Awarded Marks: </span>
                  <span className="font-mono font-semibold text-white">
                    {displayScore} / {criterion.max_marks}
                  </span>
                </div>
                <div>
                  <span className="text-slate-400">Status: </span>
                  <span className="font-mono font-semibold text-brand-lighter">{status}</span>
                </div>
                {criterion.final_answer_match !== undefined && criterion.final_answer_match !== null && (
                  <div>
                    <span className="text-slate-400">Final Answer Match: </span>
                    <span className="font-mono font-semibold text-white">
                      {criterion.final_answer_match ? 'Matched' : 'Not Matched'}
                    </span>
                  </div>
                )}
                {(criterion.expected_unit ||
                  (criterion.unit_check_passed !== undefined && criterion.unit_check_passed !== null)) && (
                  <div>
                    <span className="text-slate-400">Unit Check: </span>
                    <span className="font-mono font-semibold text-white">
                      {criterion.unit_check_passed
                        ? `Passed (${criterion.expected_unit || 'unit verified'})`
                        : `Missing or incorrect unit${criterion.expected_unit ? ` (expected '${criterion.expected_unit}')` : ''}`}
                    </span>
                  </div>
                )}
              </div>
              {hasUnitFeedbackInText &&
                criterion.unit_check_passed === undefined && (
                  <div className="pt-1 text-amber-200 font-medium">
                    Unit check notice included in feedback below.
                  </div>
                )}
            </div>
          )}

          {/* AI Component Metrics (Descriptive Tutor/Admin view only) */}
          {!isStudentView && !isNonDescriptive && (
            <div className="space-y-3 bg-brand-navy/80 p-4 rounded-xl border border-brand-light/30">
              <div className="text-label font-sans font-semibold text-brand-lighter uppercase tracking-wider">
                NLP Engine Component Scores
              </div>

              {/* Semantic Similarity Bar */}
              <div className="space-y-1">
                <div className="flex justify-between text-body font-sans font-medium">
                  <span className="text-slate-300">Semantic Similarity</span>
                  <span className="text-brand-light font-mono font-medium">{(criterion.semantic_score * 100).toFixed(1)}%</span>
                </div>
                <div className="w-full bg-brand-navy h-2 rounded-full overflow-hidden border border-brand-light/20">
                  <div
                    className="bg-brand-light h-full rounded-full transition-all duration-500"
                    style={{ width: `${Math.min(100, Math.max(0, criterion.semantic_score * 100))}%` }}
                  />
                </div>
              </div>

              {/* Entailment Score Bar */}
              <div className="space-y-1">
                <div className="flex justify-between text-body font-sans font-medium">
                  <span className="text-slate-300">Entailment Probability</span>
                  <span className="text-brand-lighter font-mono font-medium">{(criterion.entailment_score * 100).toFixed(1)}%</span>
                </div>
                <div className="w-full bg-brand-navy h-2 rounded-full overflow-hidden border border-brand-light/20">
                  <div
                    className="bg-brand-lighter h-full rounded-full transition-all duration-500"
                    style={{ width: `${Math.min(100, Math.max(0, criterion.entailment_score * 100))}%` }}
                  />
                </div>
              </div>
            </div>
          )}

          {/* Feedback Text */}
          <div className="text-body font-sans text-slate-200 leading-relaxed bg-brand-navy/60 p-3.5 rounded-xl border border-brand-light/20">
            <strong className="text-brand-light font-semibold">
              {isMathematical ? 'Mathematical Feedback: ' : 'AI Diagnostic Feedback: '}
            </strong>
            {criterion.feedback}
          </div>

          {/* Missing Concepts Panel (insight purple: bg-insight-bg, text-insight-text) */}
          {showMissingConcepts && (
            <div className="bg-insight-bg border border-insight/30 rounded-xl p-3 flex flex-wrap items-center gap-2">
              <span className="text-caption font-sans font-semibold text-insight-text">Missing Concepts:</span>
              {criterion.missing_concepts.map((kw, idx) => (
                <span key={idx} className="px-2 py-0.5 rounded bg-insight/20 text-insight-text border border-insight/40 font-mono text-caption">
                  {kw}
                </span>
              ))}
            </div>
          )}

        </div>
      )}
    </div>
  );
};
