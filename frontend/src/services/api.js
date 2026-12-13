const _rawApiBase = (import.meta.env.VITE_API_BASE_URL || '').trim().replace(/\/+$/, '');
const API_BASE_URL = !_rawApiBase
  ? (import.meta.env.DEV ? 'http://127.0.0.1:8000' : '')
  : /^https?:\/\//i.test(_rawApiBase)
    ? _rawApiBase
    : `https://${_rawApiBase}`;
const TOKEN_KEY = 'raglab_access_token';

// Use sessionStorage so closing the browser/tab clears the authenticated session
// and always requires signing in again on next launch, while purging any old localStorage token.
export const getToken = () => {
  try {
    localStorage.removeItem(TOKEN_KEY);
  } catch {
    // ignore storage access issues
  }
  return sessionStorage.getItem(TOKEN_KEY);
};

export const saveToken = (token) => {
  try {
    localStorage.removeItem(TOKEN_KEY);
  } catch {
    // ignore storage access issues
  }
  sessionStorage.setItem(TOKEN_KEY, token);
};

export const clearToken = () => {
  try {
    localStorage.removeItem(TOKEN_KEY);
  } catch {
    // ignore storage access issues
  }
  sessionStorage.removeItem(TOKEN_KEY);
};

async function request(path, options = {}) {
  let response;
  const headers = new Headers(options.headers || {});
  const token = getToken();
  if (token) headers.set('Authorization', `Bearer ${token}`);

  try {
    response = await fetch(`${API_BASE_URL}${path}`, { ...options, headers });
  } catch {
    throw new Error('Cannot connect to the backend. Start the FastAPI server and try again.');
  }

  if (options.responseType === 'blob') {
    if (!response.ok) {
      let msg = `Download failed (${response.status}).`;
      try {
        const errData = await response.json();
        msg = errData.detail || msg;
      } catch {
        // ignore non-json error
      }
      throw new Error(msg);
    }
    return response.blob();
  }

  const contentType = response.headers.get('content-type') || '';
  const data = contentType.includes('application/json') ? await response.json() : await response.text();
  if (!response.ok) {
    if (response.status === 401 && path !== '/auth/login' && path !== '/auth/register') {
      clearToken();
      window.dispatchEvent(new Event('raglab:unauthorized'));
    }
    let message = typeof data === 'object' ? data.detail : data;
    if (typeof message === 'object' && message !== null) {
      const err = new Error(message.message || `Request failed (${response.status}).`);
      err.details = message;
      throw err;
    }
    throw new Error(message || `Request failed (${response.status}).`);
  }
  return data;
}

const jsonReq = (method, payload) => ({
  method,
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(payload),
});

// Auth
export async function login(payload) {
  const data = await request('/auth/login', jsonReq('POST', payload));
  saveToken(data.access_token);
  return { user: data.user, notification: data.notification };
}
export async function register(payload) {
  const data = await request('/auth/register', jsonReq('POST', payload));
  saveToken(data.access_token);
  return data.user;
}
export const getMe = () => request('/auth/me');
export const logout = () => clearToken();
export const getHealth = () => request('/health');

// Dashboard
export const getDashboard = () => request('/dashboard');

// Documents
export const getDocuments = () => request('/documents');
export const getDocumentChunks = (id) => request(`/documents/${id}/chunks`);
export async function uploadDocument(file) {
  const body = new FormData();
  body.append('file', file);
  return request('/documents/extract', { method: 'POST', body });
}
export const loadSampleDocuments = () => request('/documents/load-samples', { method: 'POST' });
export const deleteDocument = (id) => request(`/documents/${id}`, { method: 'DELETE' });

// RAG Systems / Integrations
export const getRagSystems = () => request('/rag-systems');
export const createRagSystem = (payload) => request('/rag-systems', jsonReq('POST', payload));
export const updateRagSystem = (id, payload) => request(`/rag-systems/${id}`, jsonReq('PUT', payload));
export const deleteRagSystem = (id) => request(`/rag-systems/${id}`, { method: 'DELETE' });
export const testRagSystem = (id, test_query) =>
  request(`/rag-systems/${id}/test`, jsonReq('POST', { test_query: test_query || 'What is your refund period?' }));
export const testDraftRagSystem = (payload) => request('/rag-systems/test-draft', jsonReq('POST', payload));

// Playground
export const getPlaygroundSessions = () => request('/playground/sessions');
export const createPlaygroundSession = (payload) => request('/playground/sessions', jsonReq('POST', payload));
export const getPlaygroundMessages = (sessionId) => request(`/playground/sessions/${sessionId}/messages`);
export const deletePlaygroundSession = (sessionId) => request(`/playground/sessions/${sessionId}`, { method: 'DELETE' });
export const sendPlaygroundQuery = (payload) => request('/playground/query', jsonReq('POST', payload));

// Datasets
export const getDatasets = () => request('/datasets');
export const createDataset = (payload) => request('/datasets', jsonReq('POST', payload));
export const getDatasetDetail = (id) => request(`/datasets/${id}`);
export const deleteDataset = (id) => request(`/datasets/${id}`, { method: 'DELETE' });
export const addDatasetQuestion = (datasetId, payload) =>
  request(`/datasets/${datasetId}/questions`, jsonReq('POST', payload));
export const deleteDatasetQuestion = (datasetId, questionId) =>
  request(`/datasets/${datasetId}/questions/${questionId}`, { method: 'DELETE' });
export async function importDatasetFile({ file, name, description }) {
  const body = new FormData();
  body.append('file', file);
  body.append('name', name);
  if (description) body.append('description', description);
  return request('/datasets/import', { method: 'POST', body });
}
export const loadSampleDataset = () => request('/datasets/load-sample', { method: 'POST' });

// Benchmarks & Comparison
export const getBenchmarks = (params = {}) => {
  const qs = new URLSearchParams();
  if (params.dataset_id) qs.set('dataset_id', params.dataset_id);
  if (params.rag_system_id) qs.set('rag_system_id', params.rag_system_id);
  const suffix = qs.toString() ? `?${qs.toString()}` : '';
  return request(`/benchmarks${suffix}`);
};
export const runBenchmark = (payload) => request('/benchmarks/run', jsonReq('POST', payload));
export const compareSystems = (payload) => request('/benchmarks/compare', jsonReq('POST', payload));
export const getComparisonRuns = (params = {}) => {
  const qs = new URLSearchParams();
  if (params.dataset_id) qs.set('dataset_id', params.dataset_id);
  if (params.run_ids) qs.set('run_ids', params.run_ids);
  const suffix = qs.toString() ? `?${qs.toString()}` : '';
  return request(`/benchmarks/comparison${suffix}`);
};
export const getBenchmarkDetail = (runId) => request(`/benchmarks/${runId}`);
export const deleteBenchmarkRun = (runId) => request(`/benchmarks/${runId}`, { method: 'DELETE' });

// Failure Analysis
export const getFailures = (params = {}) => {
  const qs = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== '') qs.set(k, v);
  });
  const suffix = qs.toString() ? `?${qs.toString()}` : '';
  return request(`/failures${suffix}`);
};

// Reports
export const getReportsList = () => request('/reports');
export const downloadBenchmarkReport = (runId, format) =>
  request(`/reports/benchmark/${runId}/${format}`, { responseType: 'blob' });
export const getLegacyReport = (runId) => request(`/reports/${runId}`);

// Settings & Methodology
export const getSettings = () => request('/settings');
export const updateSettings = (payload) => request('/settings', jsonReq('PUT', payload));
export const testLlmJudge = () => request('/settings/test-judge', { method: 'POST' });
export const testEmailAlert = () => request('/settings/test-email', { method: 'POST' });
export const getDatabaseSummary = () => request('/database/summary');
export const getMethodology = () => request('/methodology');
export const getSecurityStatus = () => request('/security/status');

// Legacy compatibility
export const queryRAG = (payload) => request('/rag/query', jsonReq('POST', payload));
export const evaluateRAG = (payload) => request('/evaluate', jsonReq('POST', payload));
export const getExperiments = () => request('/experiments');
