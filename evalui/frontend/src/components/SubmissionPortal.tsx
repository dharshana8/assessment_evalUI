import React, { useState } from 'react';
import { Upload, FileText, Send, AlertTriangle, Clock, Image as ImageIcon, CheckCircle2, Loader2, Mic, Video, Sparkles } from 'lucide-react';
import { Assignment, EvaluationResultData } from '../types/evaluation';
import { api } from '../services/api';
import { LoadingSkeleton } from './LoadingSkeleton';

interface SubmissionPortalProps {
  assignment: Assignment;
  onEvaluationComplete: (result: EvaluationResultData) => void;
  healthStatus?: any;
  planFeatures?: string[];
}

const SUPPORTED_IMAGE_EXTS = ['.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.tif', '.webp'];
const SUPPORTED_AUDIO_EXTS = ['.wav', '.mp3', '.m4a', '.ogg', '.flac', '.webm'];
const SUPPORTED_VIDEO_EXTS = ['.mp4', '.mov', '.avi', '.mkv', '.webm'];

export const SubmissionPortal: React.FC<SubmissionPortalProps> = ({
  assignment,
  onEvaluationComplete,
  healthStatus,
  planFeatures
}) => {
  const hasOcrPdf = !planFeatures || planFeatures.includes('ocr_pdf');
  const hasMultimodalAv = !planFeatures || planFeatures.includes('multimodal_av');
  const [activeTab, setActiveTab] = useState<'text' | 'pdf' | 'image' | 'audio' | 'video'>('text');

  const [studentText, setStudentText] = useState('');
  const [pdfFile, setPdfFile] = useState<File | null>(null);
  const [imageFile, setImageFile] = useState<File | null>(null);
  const [audioFile, setAudioFile] = useState<File | null>(null);
  const [videoFile, setVideoFile] = useState<File | null>(null);
  const [extractedText, setExtractedText] = useState<string | null>(null);
  const [transcriptSegments, setTranscriptSegments] = useState<{ start: number; end: number; text: string }[]>([]);
  const [ocrStatus, setOcrStatus] = useState<{
    status: string;
    confidence: number;
    warnings: string[];
  } | null>(null);
  const [isExtracting, setIsExtracting] = useState(false);
  const [isHandwritten, setIsHandwritten] = useState(false);

  const [studentId, setStudentId] = useState('');
  const [isEvaluating, setIsEvaluating] = useState(false);
  const [isSelfChecking, setIsSelfChecking] = useState(false);
  const [selfCheckResult, setSelfCheckResult] = useState<any>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [warmingNotice, setWarmingNotice] = useState<string | null>(null);

  const handleSelfCheck = async () => {
    const contentToCheck = (activeTab === 'text' ? studentText : extractedText || '').trim();
    if (!contentToCheck) {
      setErrorMsg('Please write or extract your answer first before running Self-Check.');
      return;
    }
    setErrorMsg(null);
    setIsSelfChecking(true);
    try {
      const res = await api.selfCheckSubmission({
        assignment_id: assignment.id,
        content: contentToCheck,
      });
      setSelfCheckResult(res);
    } catch (err: any) {
      setErrorMsg(err?.response?.data?.detail || 'Self-Check failed.');
    } finally {
      setIsSelfChecking(false);
    }
  };

  const isModelReady = healthStatus?.models_loaded || healthStatus?.ai_engine === 'ready';

  const runOcrPreview = async (file: File) => {
    setIsExtracting(true);
    setErrorMsg(null);
    setOcrStatus(null);
    try {
      const formData = new FormData();
      formData.append('file', file);
      formData.append('handwritten', String(isHandwritten));
      const res = await api.previewOcr(formData);
      setExtractedText(res.text);
      setTranscriptSegments(res.segments || []);
      setOcrStatus({
        status: res.status,
        confidence: res.confidence,
        warnings: res.warnings || []
      });
    } catch (err: any) {
      const detail = err.response?.data?.detail || err.message || 'Extraction failed.';
      setErrorMsg(detail);
      setExtractedText(null);
      setTranscriptSegments([]);
    } finally {
      setIsExtracting(false);
    }
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      const file = e.target.files[0];
      const lower = file.name.toLowerCase();
      if (activeTab === 'pdf') {
        if (!lower.endsWith('.pdf')) {
          setErrorMsg('Only PDF files are supported.');
          return;
        }
        setPdfFile(file);
      } else if (activeTab === 'image') {
        if (!SUPPORTED_IMAGE_EXTS.some(ext => lower.endsWith(ext))) {
          setErrorMsg(`Unsupported image format. Supported: ${SUPPORTED_IMAGE_EXTS.join(', ')}`);
          return;
        }
        setImageFile(file);
      } else if (activeTab === 'audio') {
        if (!SUPPORTED_AUDIO_EXTS.some(ext => lower.endsWith(ext))) {
          setErrorMsg(`Unsupported audio format. Supported: ${SUPPORTED_AUDIO_EXTS.join(', ')}`);
          return;
        }
        setAudioFile(file);
      } else if (activeTab === 'video') {
        if (!SUPPORTED_VIDEO_EXTS.some(ext => lower.endsWith(ext))) {
          setErrorMsg(`Unsupported video format. Supported: ${SUPPORTED_VIDEO_EXTS.join(', ')}`);
          return;
        }
        setVideoFile(file);
      }
      setExtractedText(null);
      setTranscriptSegments([]);
      setOcrStatus(null);
      setErrorMsg(null);
      setWarmingNotice(null);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setWarmingNotice(null);

    if (!isModelReady) {
      setWarmingNotice("AI evaluation engine is still warming up. Please wait a moment.");
      return;
    }

    setIsEvaluating(true);

    try {
      let submission: any;
      if (activeTab === 'text') {
        if (!studentText.trim()) {
          throw new Error('Please enter a student answer before evaluating.');
        }
        submission = await api.submitText({
          assignment_id: assignment.id,
          student_id: studentId.trim() || 'STUDENT_001',
          content: studentText
        });
      } else if (extractedText !== null) {
        if (!extractedText.trim()) {
          throw new Error('Extracted text is empty. Please review or enter your answer.');
        }
        submission = await api.submitText({
          assignment_id: assignment.id,
          student_id: studentId.trim() || 'STUDENT_001',
          content: extractedText
        });
      } else if (activeTab === 'pdf') {
        if (!pdfFile) {
          throw new Error('Please select a PDF file to upload.');
        }
        const formData = new FormData();
        formData.append('assignment_id', assignment.id);
        formData.append('student_id', studentId.trim() || 'STUDENT_001');
        formData.append('handwritten', String(isHandwritten));
        formData.append('file', pdfFile);

        submission = await api.submitPdf(formData);
      } else if (activeTab === 'image') {
        if (!imageFile) {
          throw new Error('Please select an image file to upload.');
        }
        const formData = new FormData();
        formData.append('assignment_id', assignment.id);
        formData.append('student_id', studentId.trim() || 'STUDENT_001');
        formData.append('handwritten', String(isHandwritten));
        formData.append('file', imageFile);

        submission = await api.submitImage(formData);
      } else if (activeTab === 'audio') {
        if (!audioFile) {
          throw new Error('Please select an audio file to upload.');
        }
        const formData = new FormData();
        formData.append('assignment_id', assignment.id);
        formData.append('student_id', studentId.trim() || 'STUDENT_001');
        formData.append('file', audioFile);

        submission = await api.submitAudio(formData);
      } else {
        if (!videoFile) {
          throw new Error('Please select a video file to upload.');
        }
        const formData = new FormData();
        formData.append('assignment_id', assignment.id);
        formData.append('student_id', studentId.trim() || 'STUDENT_001');
        formData.append('file', videoFile);

        submission = await api.submitVideo(formData);
      }

      const result = await api.triggerEvaluation(submission.id);
      onEvaluationComplete(result);
    } catch (err: any) {
      const detail = err.response?.data?.detail || err.message || 'Evaluation failed.';
      if (detail.includes('warming up')) {
        setWarmingNotice("AI evaluation engine is still warming up. Please wait a moment.");
      } else {
        setErrorMsg(detail);
      }
    } finally {
      setIsEvaluating(false);
    }
  };

  if (isEvaluating) {
    return <LoadingSkeleton />;
  }

  return (
    <div className="bg-white rounded-3xl p-6 shadow-card border border-forest-100 space-y-6 animate-fadeIn">
      
      {/* Assignment Header Summary */}
      <div className="bg-forest-900 text-white border border-forest-800 rounded-2xl p-5 space-y-3 shadow-md">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-xs font-mono font-semibold px-3 py-1 rounded-lg bg-forest-800 text-mint-300 border border-forest-700">
            {assignment.subject}
          </span>
          <span className="text-xs font-mono font-bold text-emerald-200">
            Max Marks: {assignment.total_marks}
          </span>
        </div>
        <h3 className="text-xl font-display font-bold text-white tracking-tight">{assignment.title}</h3>
        <div className="text-xs font-sans text-emerald-100/90 bg-forest-950/60 p-3.5 rounded-xl border border-forest-800 leading-relaxed">
          <strong className="text-mint-300 font-semibold">Question: </strong>{assignment.question}
        </div>
      </div>

      {/* Tab Switcher */}
      <div className="flex border-b border-forest-100 space-x-6">
        <button
          type="button"
          onClick={() => setActiveTab('text')}
          className={`pb-3 text-xs font-display font-bold flex items-center space-x-2 transition-colors border-b-2 ${
            activeTab === 'text'
              ? 'border-mint-500 text-forest-900 font-bold'
              : 'border-transparent text-forest-500 hover:text-forest-900'
          }`}
        >
          <FileText className="w-4 h-4" />
          <span>Text Answer Input</span>
        </button>

        {hasOcrPdf && (
          <button
            type="button"
            onClick={() => { setActiveTab('pdf'); setExtractedText(null); setOcrStatus(null); setErrorMsg(null); }}
            className={`pb-3 text-xs font-display font-bold flex items-center space-x-2 transition-colors border-b-2 ${
              activeTab === 'pdf'
                ? 'border-mint-500 text-forest-900 font-bold'
                : 'border-transparent text-forest-500 hover:text-forest-900'
            }`}
          >
            <Upload className="w-4 h-4" />
            <span>Upload PDF Document</span>
          </button>
        )}

        {hasOcrPdf && (
          <button
            type="button"
            onClick={() => { setActiveTab('image'); setExtractedText(null); setOcrStatus(null); setErrorMsg(null); }}
            className={`pb-3 text-xs font-display font-bold flex items-center space-x-2 transition-colors border-b-2 ${
              activeTab === 'image'
                ? 'border-mint-500 text-forest-900 font-bold'
                : 'border-transparent text-forest-500 hover:text-forest-900'
            }`}
          >
            <ImageIcon className="w-4 h-4" />
            <span>Upload Image (OCR)</span>
          </button>
        )}

        {hasMultimodalAv && (
          <button
            type="button"
            onClick={() => { setActiveTab('audio'); setExtractedText(null); setTranscriptSegments([]); setOcrStatus(null); setErrorMsg(null); }}
            className={`pb-3 text-xs font-display font-bold flex items-center space-x-2 transition-colors border-b-2 ${
              activeTab === 'audio'
                ? 'border-mint-500 text-forest-900 font-bold'
                : 'border-transparent text-forest-500 hover:text-forest-900'
            }`}
          >
            <Mic className="w-4 h-4" />
            <span>Upload Audio</span>
          </button>
        )}

        {hasMultimodalAv && (
          <button
            type="button"
            onClick={() => { setActiveTab('video'); setExtractedText(null); setTranscriptSegments([]); setOcrStatus(null); setErrorMsg(null); }}
            className={`pb-3 text-xs font-display font-bold flex items-center space-x-2 transition-colors border-b-2 ${
              activeTab === 'video'
                ? 'border-mint-500 text-forest-900 font-bold'
                : 'border-transparent text-forest-500 hover:text-forest-900'
            }`}
          >
            <Video className="w-4 h-4" />
            <span>Upload Video</span>
          </button>
        )}
      </div>

      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="flex items-center space-x-4">
          <div className="w-56">
            <label className="block text-xs font-semibold text-forest-900 font-sans mb-1">
              Student ID / Roll Number
            </label>
            <input
              type="text"
              value={studentId}
              onChange={(e) => setStudentId(e.target.value)}
              placeholder="e.g. STUDENT_101"
              className="w-full bg-forest-50/50 border border-forest-200 rounded-xl px-3.5 py-2 text-xs font-mono text-forest-900 focus:outline-none focus:border-mint-500"
            />
          </div>
        </div>

        {activeTab === 'text' ? (
          <div>
            <label className="block text-xs font-semibold text-forest-900 font-sans mb-2">
              Descriptive Answer Text
            </label>
            <textarea
              rows={6}
              value={studentText}
              onChange={(e) => setStudentText(e.target.value)}
              placeholder="Type or paste student descriptive answer text here..."
              className="w-full bg-forest-50/30 border border-forest-200 rounded-2xl p-4 text-xs font-sans text-forest-900 focus:outline-none focus:border-mint-500 leading-relaxed"
            />
          </div>
        ) : (
          <div className="space-y-4">
            <div>
              <label className="block text-xs font-semibold text-forest-900 font-sans mb-2">
                {activeTab === 'pdf'
                  ? 'PDF Answer Sheet Upload (Digital & Scanned)'
                  : activeTab === 'image'
                    ? 'Image Answer Sheet Upload (JPG, PNG, Handwritten / Printed)'
                    : activeTab === 'audio'
                      ? 'Audio Answer Upload (WAV, MP3, M4A, OGG, FLAC, WEBM)'
                      : 'Video Answer Upload (MP4, MOV, AVI, MKV, WEBM)'}
              </label>
              <div className="border-2 border-dashed border-forest-200 hover:border-mint-500 rounded-2xl p-8 text-center bg-forest-50/40 transition-colors">
                <input
                  type="file"
                  accept={
                    activeTab === 'pdf'
                      ? '.pdf'
                      : activeTab === 'image'
                        ? SUPPORTED_IMAGE_EXTS.join(',')
                        : activeTab === 'audio'
                          ? SUPPORTED_AUDIO_EXTS.join(',')
                          : SUPPORTED_VIDEO_EXTS.join(',')
                  }
                  onChange={handleFileChange}
                  className="hidden"
                  id="file-upload-input"
                />
                <label htmlFor="file-upload-input" className="cursor-pointer space-y-3 block">
                  <div className="w-12 h-12 rounded-2xl bg-mint-50 text-mint-700 border border-mint-100 flex items-center justify-center mx-auto">
                    {activeTab === 'pdf' ? <Upload className="w-6 h-6" /> : activeTab === 'image' ? <ImageIcon className="w-6 h-6" /> : activeTab === 'audio' ? <Mic className="w-6 h-6" /> : <Video className="w-6 h-6" />}
                  </div>
                  <div className="text-sm font-display font-bold text-forest-900">
                    {activeTab === 'pdf'
                      ? (pdfFile ? pdfFile.name : 'Click to select or Drag & Drop PDF')
                      : activeTab === 'image'
                        ? (imageFile ? imageFile.name : 'Click to select or Drag & Drop Image (JPG, PNG)')
                        : activeTab === 'audio'
                          ? (audioFile ? audioFile.name : 'Click to select or Drag & Drop Audio (WAV, MP3, M4A)')
                          : (videoFile ? videoFile.name : 'Click to select or Drag & Drop Video (MP4, MOV)')}
                  </div>
                  <div className="text-xs font-mono text-forest-500">
                    {activeTab === 'pdf'
                      ? (pdfFile ? `${(pdfFile.size / 1024).toFixed(1)} KB` : 'PyMuPDF + Local Tesseract OCR fallback for scanned PDFs')
                      : activeTab === 'image'
                        ? (imageFile ? `${(imageFile.size / 1024).toFixed(1)} KB` : 'OpenCV preprocessing + Local Tesseract / TrOCR')
                        : activeTab === 'audio'
                          ? (audioFile ? `${(audioFile.size / 1024).toFixed(1)} KB` : 'Local Faster-Whisper (INT8 CPU) speech-to-text')
                          : (videoFile ? `${(videoFile.size / 1024).toFixed(1)} KB` : 'FFmpeg audio extraction + Local Faster-Whisper (INT8 CPU)')}
                  </div>
                </label>
              </div>
            </div>

            {activeTab !== 'audio' && activeTab !== 'video' && (
              <div className="flex items-center justify-between bg-forest-50/40 border border-forest-200 rounded-xl px-4 py-2.5">
                <label className="flex items-center space-x-2.5 cursor-pointer text-xs font-sans text-forest-900">
                  <input
                    type="checkbox"
                    checked={isHandwritten}
                    onChange={(e) => {
                      setIsHandwritten(e.target.checked);
                      setExtractedText(null);
                      setOcrStatus(null);
                    }}
                    className="rounded border-forest-300 text-mint-600 focus:ring-mint-500"
                  />
                  <span>
                    <strong>Handwritten Answer Mode</strong> (uses local TrOCR handwriting model instead of printed-text Tesseract)
                  </span>
                </label>
              </div>
            )}

            {((activeTab === 'pdf' && pdfFile) || (activeTab === 'image' && imageFile) || (activeTab === 'audio' && audioFile) || (activeTab === 'video' && videoFile)) && (
              <div className="flex items-center justify-between bg-forest-50/60 border border-forest-200 rounded-xl p-3">
                <span className="text-xs font-sans text-forest-700">
                  {activeTab === 'audio' || activeTab === 'video' ? 'Transcribe & review spoken answer before evaluation (optional)' : 'Preview & correct extracted text before evaluation (optional)'}
                </span>
                <button
                  type="button"
                  disabled={isExtracting}
                  onClick={() => {
                    const target = activeTab === 'pdf' ? pdfFile : activeTab === 'image' ? imageFile : activeTab === 'audio' ? audioFile : videoFile;
                    if (target) runOcrPreview(target);
                  }}
                  className="px-4 py-2 rounded-lg bg-forest-900 hover:bg-forest-800 text-white font-display font-semibold text-xs flex items-center space-x-2 disabled:opacity-50"
                >
                  {isExtracting ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <CheckCircle2 className="w-3.5 h-3.5" />}
                  <span>{isExtracting ? 'Processing...' : (activeTab === 'audio' || activeTab === 'video') ? 'Transcribe & Review' : 'Extract & Review Text'}</span>
                </button>
              </div>
            )}

            {transcriptSegments.length > 0 && (
              <div className="bg-forest-50/50 border border-forest-200 rounded-2xl p-4 space-y-2 max-h-40 overflow-y-auto">
                <div className="text-xs font-display font-bold text-forest-900">Timestamped Transcript Segments</div>
                {transcriptSegments.map((seg, idx) => (
                  <div key={idx} className="text-xs font-mono text-forest-700 flex space-x-2">
                    <span className="text-mint-700 font-semibold">[{seg.start.toFixed(1)}s - {seg.end.toFixed(1)}s]</span>
                    <span className="font-sans text-forest-900">{seg.text}</span>
                  </div>
                ))}
              </div>
            )}

            {ocrStatus && (
              <div className={`rounded-2xl p-4 text-xs border space-y-1 ${
                ocrStatus.status === 'LOW_CONFIDENCE'
                  ? 'bg-amber-50 border-amber-300 text-amber-900'
                  : 'bg-emerald-50 border-emerald-200 text-emerald-900'
              }`}>
                <div className="flex items-center justify-between font-display font-bold">
                  <span>Extraction Status: {ocrStatus.status}</span>
                  <span>OCR Confidence: {ocrStatus.confidence.toFixed(1)}%</span>
                </div>
                {ocrStatus.warnings.map((w, idx) => (
                  <p key={idx} className="text-xs font-sans">{w}</p>
                ))}
              </div>
            )}

            {extractedText !== null && (
              <div>
                <label className="block text-xs font-semibold text-forest-900 font-sans mb-2">
                  Extracted Text (Editable — fix any OCR mistakes before submitting)
                </label>
                <textarea
                  rows={6}
                  value={extractedText}
                  onChange={(e) => setExtractedText(e.target.value)}
                  className="w-full bg-white border border-mint-400 rounded-2xl p-4 text-xs font-sans text-forest-900 focus:outline-none focus:border-mint-600 leading-relaxed"
                />
              </div>
            )}
          </div>
        )}

        {/* Model Warming Notice Banner */}
        {warmingNotice && (
          <div className="bg-amber-50 border border-amber-300 text-amber-900 rounded-2xl p-4 text-xs flex items-center space-x-3 shadow-sm animate-fadeIn">
            <Clock className="w-5 h-5 text-amber-600 flex-shrink-0 animate-spin" />
            <div className="flex-1">
              <strong className="font-bold block text-amber-950 font-display">AI Model Initializing</strong>
              <span>{warmingNotice}</span>
            </div>
          </div>
        )}

        {/* Error Message Banner */}
        {errorMsg && (
          <div className="bg-rose-50 border border-rose-200 text-rose-900 rounded-2xl p-4 text-xs flex items-center space-x-3">
            <AlertTriangle className="w-5 h-5 text-rose-600 flex-shrink-0" />
            <div className="flex-1">
              <strong className="font-bold block text-rose-950 font-display">Evaluation Notice</strong>
              <span>{errorMsg}</span>
            </div>
          </div>
        )}

        {/* Formative Self-Check Readiness Panel */}
        {selfCheckResult && (
          <div className="bg-forest-50/70 border border-forest-200 rounded-2xl p-4 space-y-3">
            <div className="flex items-center justify-between">
              <div className="flex items-center space-x-2">
                <Sparkles className="w-4 h-4 text-emerald-600" />
                <span className="text-xs font-display font-bold text-forest-900">
                  Self-Check Readiness: {selfCheckResult.readiness_percentage}%
                </span>
              </div>
              <span className="text-[11px] text-forest-600">{selfCheckResult.summary}</span>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              {(selfCheckResult.concepts || []).map((c: any, idx: number) => {
                const badgeClass =
                  c.readiness === 'COVERED'
                    ? 'bg-emerald-100 text-emerald-800 border-emerald-200'
                    : c.readiness === 'PARTIAL'
                    ? 'bg-amber-100 text-amber-800 border-amber-200'
                    : 'bg-rose-100 text-rose-800 border-rose-200';
                return (
                  <div key={c.criterion_id || idx} className="bg-white rounded-xl p-3 border border-forest-100 space-y-1">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-forest-900 truncate">{c.concept}</span>
                      <span className={`px-2 py-0.5 rounded-full border text-[10px] font-bold flex-shrink-0 ${badgeClass}`}>
                        {c.readiness}
                      </span>
                    </div>
                    <p className="text-[11px] text-forest-600">{c.hint}</p>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        <div className="flex flex-wrap justify-end gap-3 pt-2">
          <button
            type="button"
            onClick={handleSelfCheck}
            disabled={isSelfChecking || isEvaluating}
            className="px-5 py-3 rounded-xl bg-white border border-forest-200 hover:bg-forest-50 text-forest-900 font-display font-semibold text-xs shadow-sm flex items-center space-x-2 transition-all disabled:opacity-50"
          >
            <Sparkles className={`w-4 h-4 text-emerald-600 ${isSelfChecking ? 'animate-spin' : ''}`} />
            <span>{isSelfChecking ? 'Checking...' : 'Self-Check Before Submit'}</span>
          </button>

          <button
            type="submit"
            disabled={isEvaluating}
            className="px-6 py-3 rounded-xl bg-mint-500 hover:bg-mint-400 text-forest-950 font-display font-bold text-xs shadow-md flex items-center space-x-2 transition-all hover:scale-105 disabled:opacity-50"
          >
            <Send className="w-4 h-4 stroke-[2.5]" />
            <span>Evaluate Submission</span>
          </button>
        </div>
      </form>

    </div>
  );
};

