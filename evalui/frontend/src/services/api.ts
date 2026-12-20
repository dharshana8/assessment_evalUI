import axios from 'axios';
import { Assignment, EvaluationResultData, QuestionType } from '../types/evaluation';

const API_BASE = '/api/v1';

axios.defaults.withCredentials = true;

const getCookie = (name: string): string | null => {
  const match = document.cookie.match(new RegExp(`(^| )${name}=([^;]+)`));
  return match ? decodeURIComponent(match[2]) : null;
};

axios.interceptors.request.use((config) => {
  const method = (config.method || 'get').toLowerCase();
  if (['post', 'put', 'patch', 'delete'].includes(method)) {
    const csrfToken = getCookie('evalui_csrf_token');
    if (csrfToken && config.headers) {
      config.headers['X-CSRF-Token'] = csrfToken;
    }
  }
  return config;
});

axios.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error?.response?.status === 401 && !error?.config?.url?.includes('/auth/login')) {
      localStorage.removeItem('evalui_user');
      window.dispatchEvent(new Event('evalui:unauthorized'));
    }
    return Promise.reject(error);
  }
);

export const api = {
  login: async (email: string, password: string) => {
    const res = await axios.post(`${API_BASE}/auth/login`, { email, password });
    return res.data;
  },

  getMe: async () => {
    const res = await axios.get(`${API_BASE}/auth/me`);
    return res.data;
  },

  setupPassword: async (email: string, activation_token: string, password: string) => {
    const res = await axios.post(`${API_BASE}/auth/setup-password`, {
      email,
      activation_token,
      password,
    });
    return res.data;
  },

  logout: async () => {
    try {
      await axios.post(`${API_BASE}/auth/logout`);
    } catch {
      // Ignore network errors on logout
    }
  },

  bootstrapStatus: async (): Promise<{ admin_exists: boolean }> => {
    const res = await axios.get(`${API_BASE}/auth/bootstrap-status`);
    return res.data;
  },

  bootstrapAdmin: async (payload: {
    name: string;
    email: string;
    password: string;
  }) => {
    const res = await axios.post(`${API_BASE}/auth/bootstrap-admin`, payload);
    return res.data;
  },

  register: async (payload: {
    name: string;
    email: string;
    password: string;
    department?: string;
    batch?: string;
    organization_name?: string;
  }) => {
    const res = await axios.post(`${API_BASE}/auth/register`, payload);
    return res.data;
  },

  listUsers: async () => {
    const res = await axios.get(`${API_BASE}/auth/users`);
    return res.data;
  },

  adminCreateUser: async (payload: {
    name: string;
    email: string;
    password: string;
    role: 'STAFF' | 'INSTRUCTOR' | 'STUDENT' | 'ORG_ADMIN';
  }) => {
    const res = await axios.post(`${API_BASE}/auth/admin/create-user`, payload);
    return res.data;
  },

  getOrgSettings: async () => {
    const res = await axios.get(`${API_BASE}/auth/org-settings`);
    return res.data;
  },

  saveOrgSettings: async (payload: any) => {
    const res = await axios.put(`${API_BASE}/auth/org-settings`, payload);
    return res.data;
  },

  getOrgPlans: async () => {
    const res = await axios.get(`${API_BASE}/auth/org-plans`);
    return res.data;
  },

  setOrgPlan: async (orgId: string, planId: string) => {
    const res = await axios.put(`${API_BASE}/auth/org-plans/${encodeURIComponent(orgId)}`, { plan_id: planId });
    return res.data;
  },

  getMyPlan: async () => {
    const res = await axios.get(`${API_BASE}/auth/my-plan`);
    return res.data;
  },

  onboardOrganization: async (payload: {
    organization_name: string;
    admin_name: string;
    admin_email: string;
    password: string;
    plan_id: string;
  }) => {
    const res = await axios.post(`${API_BASE}/auth/org-onboard`, payload);
    return res.data;
  },

  getLearningGapAnalytics: async (assignmentId?: string) => {
    const params = assignmentId ? { assignment_id: assignmentId } : {};
    const res = await axios.get(`${API_BASE}/evaluations/learning-gaps`, { params });
    return res.data;
  },

  getLeaderboard: async (assignmentId?: string) => {
    const params: any = {};
    if (assignmentId) params.assignment_id = assignmentId;
    const res = await axios.get(`${API_BASE}/evaluations/leaderboard`, { params });
    return res.data;
  },

  selfCheckSubmission: async (payload: { assignment_id: string; content: string }) => {
    const res = await axios.post(`${API_BASE}/evaluations/self-check`, payload);
    return res.data;
  },

  getMisconceptionHeatmap: async (assignmentId: string) => {
    const res = await axios.get(`${API_BASE}/evaluations/misconception-heatmap/${assignmentId}`);
    return res.data;
  },


  checkHealth: async () => {

    const res = await axios.get(`${API_BASE}/health`);
    return res.data;
  },

  createAssignment: async (payload: {
    title: string;
    subject: string;
    question: string;
    reference_answer?: string;
    total_marks: number;
    rubric_criteria: { description: string; max_marks: number; keywords: string[] }[];
  }): Promise<Assignment> => {
    const res = await axios.post(`${API_BASE}/assignments`, payload);
    return res.data;
  },

  listAssignments: async (role: string = 'STUDENT'): Promise<Assignment[]> => {
    const res = await axios.get(`${API_BASE}/assignments`, { params: { role } });
    return res.data;
  },

  getAssignment: async (id: string, role: string = 'STUDENT'): Promise<Assignment> => {
    const res = await axios.get(`${API_BASE}/assignments/${id}`, { params: { role } });
    return res.data;
  },

  submitText: async (payload: { assignment_id: string; student_id?: string; content: string }) => {
    const res = await axios.post(`${API_BASE}/submissions/text`, payload);
    return res.data;
  },

  submitPdf: async (formData: FormData) => {
    const res = await axios.post(`${API_BASE}/submissions/pdf`, formData, {
      headers: { 'Content-Type': 'multipart/form-data' }
    });
    return res.data;
  },

  submitImage: async (formData: FormData) => {
    const res = await axios.post(`${API_BASE}/submissions/image`, formData, {
      headers: { 'Content-Type': 'multipart/form-data' }
    });
    return res.data;
  },

  submitAudio: async (formData: FormData) => {
    const res = await axios.post(`${API_BASE}/submissions/audio`, formData, {
      headers: { 'Content-Type': 'multipart/form-data' }
    });
    return res.data;
  },

  submitVideo: async (formData: FormData) => {
    const res = await axios.post(`${API_BASE}/submissions/video`, formData, {
      headers: { 'Content-Type': 'multipart/form-data' }
    });
    return res.data;
  },

  previewOcr: async (formData: FormData): Promise<{
    text: string;
    confidence: number;
    status: string;
    warnings: string[];
    input_type: string;
    segments?: { start: number; end: number; text: string }[];
  }> => {
    const res = await axios.post(`${API_BASE}/submissions/ocr/preview`, formData, {
      headers: { 'Content-Type': 'multipart/form-data' }
    });
    return res.data;
  },

  triggerEvaluation: async (submission_id: string): Promise<EvaluationResultData> => {
    const res = await axios.post(`${API_BASE}/evaluations`, { submission_id });
    return res.data;
  },

  listSubmissions: async (params?: { assignment_id?: string; student_id?: string }) => {
    const res = await axios.get(`${API_BASE}/submissions`, { params });
    return res.data;
  },

  listEvaluations: async (params?: { assignment_id?: string; student_id?: string }): Promise<EvaluationResultData[]> => {
    const res = await axios.get(`${API_BASE}/evaluations`, { params });
    return res.data;
  },

  getEvaluation: async (id: string): Promise<EvaluationResultData> => {
    const res = await axios.get(`${API_BASE}/evaluations/${id}`);
    return res.data;
  },


  overrideScore: async (
    evaluation_id: string,
    criterion_evaluation_id: string,
    new_score: number,
    reason: string
  ): Promise<EvaluationResultData> => {
    const res = await axios.post(
      `${API_BASE}/evaluations/${evaluation_id}/override?criterion_evaluation_id=${criterion_evaluation_id}`,
      { new_score, reason }
    );
    return res.data;
  },

  getReportUrl: (evaluation_id: string) => {
    return `${API_BASE}/evaluations/${evaluation_id}/report`;
  },

  getReportPdfUrl: (evaluation_id: string) => {
    return `${API_BASE}/evaluations/${evaluation_id}/report`;
  },

  verifyReliability: async (payload: {
    response_text: string;
    source_context?: string[];
  }) => {
    const res = await axios.post(`${API_BASE}/verify`, payload);
    return res.data;
  },

  uploadReferencePdf: async (subject: string, file: File) => {
    const formData = new FormData();
    formData.append('subject', subject);
    formData.append('file', file);
    const res = await axios.post(`${API_BASE}/references/upload`, formData);
    return res.data;
  },

  listReferenceDocuments: async () => {
    const res = await axios.get(`${API_BASE}/references`);
    return res.data;
  },

  deleteReferenceDocument: async (docId: string) => {
    const res = await axios.delete(`${API_BASE}/references/${docId}`);
    return res.data;
  },

  getFacultyDashboardSummary: async () => {
    const res = await axios.get(`${API_BASE}/faculty/dashboard-summary`);
    return res.data;
  },

  createFacultyAssessment: async (payload: {
    title: string;
    subject: string;
    instructions?: string;
    questions: {
      question_text: string;
      reference_answer: string;
      max_marks: number;
      topic?: string;
      question_type?: QuestionType;
      rubric_criteria?: { description: string; max_marks: number; keywords?: string[] }[];
    }[];
  }) => {
    const res = await axios.post(`${API_BASE}/faculty/assessments`, payload);
    return res.data;
  },

  listFacultyAssessments: async () => {
    const res = await axios.get(`${API_BASE}/faculty/assessments`);
    return res.data;
  },

  verifyFacultyQuestion: async (questionId: string) => {
    const res = await axios.post(`${API_BASE}/faculty/questions/${questionId}/verify`);
    return res.data;
  },

  editFacultyQuestion: async (questionId: string, reference_answer: string) => {
    const res = await axios.put(`${API_BASE}/faculty/questions/${questionId}`, { reference_answer });
    return res.data;
  },

  reviewFacultyQuestion: async (questionId: string, action: 'APPROVE' | 'REJECT') => {
    const res = await axios.post(`${API_BASE}/faculty/questions/${questionId}/review`, { action });
    return res.data;
  },

  publishFacultyAssessment: async (assignmentId: string) => {
    const res = await axios.post(`${API_BASE}/faculty/assessments/${assignmentId}/publish`);
    return res.data;
  },

  deleteFacultyAssessment: async (assignmentId: string) => {
    const res = await axios.delete(`${API_BASE}/faculty/assessments/${assignmentId}`);
    return res.data;
  },

  updateAssessmentRubric: async (
    assignmentId: string,
    criteria: { description: string; max_marks: number }[]
  ) => {
    const res = await axios.put(`${API_BASE}/faculty/assessments/${assignmentId}/rubric`, criteria);
    return res.data;
  },

  getFacultyVerificationHistory: async () => {
    const res = await axios.get(`${API_BASE}/faculty/verification-history`);
    return res.data;
  },
};
