import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { ThemeProvider } from '../context/ThemeContext';
import { ToastProvider } from '../context/ToastContext';
import AuthPage from '../pages/AuthPage';
import IntegrationsPage from '../pages/IntegrationsPage';
import PlaygroundPage from '../pages/PlaygroundPage';
import DatasetsPage from '../pages/DatasetsPage';
import FailureAnalysisPage from '../pages/FailureAnalysisPage';

function renderWithProviders(ui, initialEntries = ['/']) {
  return render(
    <ThemeProvider>
      <ToastProvider>
        <MemoryRouter initialEntries={initialEntries}>{ui}</MemoryRouter>
      </ToastProvider>
    </ThemeProvider>
  );
}

describe('RAGLAB Frontend User Workflows', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    localStorage.clear();
    sessionStorage.clear();
  });

  it('authenticates user via login form and switches to register mode', async () => {
    const mockFetch = vi.fn().mockResolvedValue({
      ok: true,
      headers: new Headers({ 'content-type': 'application/json' }),
      json: async () => ({
        access_token: 'jwt.token.value',
        user: { id: 1, username: 'engineer_one', email: 'engineer@example.com' },
      }),
    });
    globalThis.fetch = mockFetch;

    const onAuth = vi.fn();
    render(
      <ThemeProvider>
        <ToastProvider>
          <AuthPage onAuthenticated={onAuth} />
        </ToastProvider>
      </ThemeProvider>
    );

    fireEvent.change(screen.getByPlaceholderText('Username or engineer@company.com'), {
      target: { value: 'engineer@example.com' },
    });
    fireEvent.change(screen.getByPlaceholderText('Enter your password'), {
      target: { value: 'strong-password-123' },
    });
    fireEvent.click(screen.getByRole('button', { name: /^sign in$/i }));

    await waitFor(() => {
      expect(onAuth).toHaveBeenCalledWith({ id: 1, username: 'engineer_one', email: 'engineer@example.com' });
    });
    expect(sessionStorage.getItem('raglab_access_token')).toBe('jwt.token.value');
    expect(localStorage.getItem('raglab_access_token')).toBeNull();

    fireEvent.click(screen.getByRole('button', { name: /create account/i }));
    expect(screen.getByRole('heading', { name: 'Create your account' })).toBeInTheDocument();
    expect(screen.getByPlaceholderText('e.g. ayush_rag')).toBeInTheDocument();
  });

  it('connects and tests an external RAG system integration', async () => {
    sessionStorage.setItem('raglab_access_token', 'test-jwt');
    const systems = [
      {
        id: 1,
        name: 'Built-in Local RAG (TF-IDF Extractive)',
        system_type: 'builtin_local',
        http_method: 'LOCAL',
        auth_type: 'none',
        answer_field: 'answer',
        contexts_field: 'retrieved_context',
        last_test_status: 'healthy',
      },
    ];

    globalThis.fetch = vi.fn(async (url, opts) => {
      const path = String(url);
      if (path.endsWith('/rag-systems') && (!opts?.method || opts.method === 'GET')) {
        return {
          ok: true,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({ total_systems: systems.length, systems }),
        };
      }
      if (path.endsWith('/rag-systems') && opts?.method === 'POST') {
        const body = JSON.parse(opts.body);
        const created = {
          id: 2,
          ...body,
          has_credentials: Boolean(body.api_key),
          masked_credential: '••••1234',
          last_test_status: 'untested',
        };
        systems.push(created);
        return {
          ok: true,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({ system: created }),
        };
      }
      if (path.endsWith('/rag-systems/2/test')) {
        return {
          ok: true,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({
            ok: true,
            http_status: 200,
            latency_ms: 42.5,
            extracted_answer: 'Customers can return items within 7 days.',
            extracted_contexts: [{ text: '7 days policy' }],
            extracted_sources: [{ source: 'refund_policy.pdf' }],
          }),
        };
      }
      return {
        ok: true,
        headers: new Headers({ 'content-type': 'application/json' }),
        json: async () => ({}),
      };
    });

    renderWithProviders(<IntegrationsPage />);

    await waitFor(() => {
      expect(screen.getByText('Built-in Local RAG (TF-IDF Extractive)')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /add external rag/i }));
    fireEvent.change(screen.getByPlaceholderText(/support bot v2/i), {
      target: { value: 'External Support Bot' },
    });
    fireEvent.change(screen.getByPlaceholderText(/https:\/\/api\.yourdomain\.com/i), {
      target: { value: 'https://rag.example.com/chat' },
    });
    fireEvent.click(screen.getByRole('button', { name: /create integration/i }));

    await waitFor(() => {
      expect(screen.getByText('External Support Bot')).toBeInTheDocument();
    });

    const testButtons = screen.getAllByRole('button', { name: /^test$/i });
    fireEvent.click(testButtons[testButtons.length - 1]);

    await waitFor(() => {
      expect(screen.getByText('Customers can return items within 7 days.')).toBeInTheDocument();
    });
  });

  it('submits a playground question, renders contexts/citations, and retries failed API responses', async () => {
    sessionStorage.setItem('raglab_access_token', 'test-jwt');
    let callNum = 0;

    globalThis.fetch = vi.fn(async (url, opts) => {
      const path = String(url);
      if (path.endsWith('/rag-systems')) {
        return {
          ok: true,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({
            systems: [{ id: 10, name: 'External RAG', system_type: 'external_api', endpoint_url: 'https://rag.example.com/chat' }],
          }),
        };
      }
      if (path.endsWith('/documents')) {
        return { ok: true, headers: new Headers({ 'content-type': 'application/json' }), json: async () => ({ documents: [] }) };
      }
      if (path.endsWith('/playground/sessions')) {
        return { ok: true, headers: new Headers({ 'content-type': 'application/json' }), json: async () => ({ sessions: [] }) };
      }
      if (path.endsWith('/playground/query') && opts?.method === 'POST') {
        callNum += 1;
        if (callNum === 1) {
          return {
            ok: true,
            headers: new Headers({ 'content-type': 'application/json' }),
            json: async () => ({
              session: { id: 1, title: 'Refund question', external_session_id: 'pg-1' },
              success: false,
              error_type: 'timeout',
              error_message: 'External API request timed out after 30s.',
              user_message: { id: 1, role: 'user', content: 'What is the refund period?' },
              response_message: {
                id: 2,
                role: 'error',
                content: 'External API request timed out after 30s.',
                error_message: 'External API request timed out after 30s.',
                latency_ms: 30010,
              },
            }),
          };
        }
        return {
          ok: true,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({
            session: { id: 1, title: 'Refund question', external_session_id: 'pg-1' },
            success: true,
            user_message: { id: 3, role: 'user', content: 'What is the refund period?' },
            response_message: {
              id: 4,
              role: 'assistant',
              content: 'Refunds are accepted within 7 days.',
              http_status: 200,
              latency_ms: 120,
              contexts: [{ text: 'Refunds are accepted within 7 days of delivery.', filename: 'refund.pdf', chunk_id: 0 }],
              citations: [{ filename: 'refund.pdf' }],
            },
          }),
        };
      }
      return { ok: true, headers: new Headers({ 'content-type': 'application/json' }), json: async () => ({}) };
    });

    renderWithProviders(<PlaygroundPage />);

    await waitFor(() => {
      expect(screen.getByPlaceholderText(/ask a question/i)).toBeInTheDocument();
    });

    fireEvent.change(screen.getByPlaceholderText(/ask a question/i), {
      target: { value: 'What is the refund period?' },
    });
    fireEvent.click(screen.getByRole('button', { name: /send/i }));

    await waitFor(() => {
      expect(screen.getAllByText(/External API request timed out/i).length).toBeGreaterThanOrEqual(1);
    });

    fireEvent.click(screen.getByRole('button', { name: /retry/i }));

    await waitFor(() => {
      expect(screen.getByText('Refunds are accepted within 7 days.')).toBeInTheDocument();
      expect(screen.getByText(/Retrieved Contexts \(1\)/i)).toBeInTheDocument();
    });
  });

  it('displays datasets and failure analysis categories cleanly', async () => {
    sessionStorage.setItem('raglab_access_token', 'test-jwt');
    globalThis.fetch = vi.fn(async (url) => {
      const path = String(url);
      if (path.endsWith('/datasets')) {
        return {
          ok: true,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({
            datasets: [{ id: 5, name: 'Refund Suite', source_type: 'json', question_count: 1, created_at: '2026-12-10T00:00:00Z' }],
          }),
        };
      }
      if (path.endsWith('/datasets/5')) {
        return {
          ok: true,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({
            dataset: { id: 5, name: 'Refund Suite', source_type: 'json', question_count: 1 },
            questions: [
              {
                id: 11,
                question: 'When can I get a refund?',
                expected_answer: 'Within 7 days.',
                reference_contexts: ['Within 7 days of delivery.'],
                relevant_doc_ids: ['refund.pdf'],
                relevant_chunk_ids: [0],
              },
            ],
          }),
        };
      }
      if (path.includes('/failures')) {
        return {
          ok: true,
          headers: new Headers({ 'content-type': 'application/json' }),
          json: async () => ({
            total_failures: 1,
            category_counts: { hallucinated_information: 1 },
            failures: [
              {
                id: 1,
                benchmark_run_id: 9,
                system_name: 'Weak Bot',
                dataset_name: 'Refund Suite',
                category: 'hallucinated_information',
                severity: 'high',
                classification_method: 'heuristic',
                reason: 'Unsupported numeric values in answer: 90',
                question: 'When can I get a refund?',
                expected_answer: 'Within 7 days.',
                actual_answer: 'Within 90 days.',
                retrieved_contexts: [],
                evidence: { flags: ['Unsupported numeric values: 90'] },
                metrics: { answer_correctness: 0.2, hallucination_risk: 0.8 },
              },
            ],
          }),
        };
      }
      return { ok: true, headers: new Headers({ 'content-type': 'application/json' }), json: async () => ({ systems: [] }) };
    });

    const { unmount } = renderWithProviders(<DatasetsPage />);
    await waitFor(() => {
      expect(screen.getByText('When can I get a refund?')).toBeInTheDocument();
    });
    unmount();

    renderWithProviders(
      <Routes>
        <Route path="/failures" element={<FailureAnalysisPage />} />
      </Routes>,
      ['/failures']
    );
    await waitFor(() => {
      expect(screen.getByText('Within 90 days.')).toBeInTheDocument();
      expect(screen.getByText(/Method: heuristic/i)).toBeInTheDocument();
    });
  });
});
