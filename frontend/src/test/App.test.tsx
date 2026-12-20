import { describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import { LoginPage } from '../pages/LoginPage';
import { IntegrationsPage } from '../pages/IntegrationsPage';
import { AuthProvider } from '../lib/auth';

vi.mock('../lib/api', async () => {
  const actual = await vi.importActual<any>('../lib/api');
  return {
    ...actual,
    apiFetch: vi.fn(async (path: string) => {
      if (path === '/access') return { sandbox: true };
      if (path === '/integrations') {
        return {
          items: [
            {
              provider: 'gemini',
              name: 'Google Gemini AI',
              description: 'Structured JSON research',
              configured: false,
              mode: 'mock',
              status: 'mock',
              required_env_vars: ['GEMINI_API_KEY'],
            },
          ],
        };
      }
      return {};
    }),
  };
});

describe('Revenue Engine Frontend', () => {
  it('renders login and demo workspace launch button', async () => {
    const qc = new QueryClient();
    render(
      <QueryClientProvider client={qc}>
        <AuthProvider>
          <LoginPage />
        </AuthProvider>
      </QueryClientProvider>,
    );
    expect(screen.getByText('Autonomous B2B Revenue Engine')).toBeInTheDocument();
    expect(await screen.findByRole('button', { name: /Launch Demo Workspace/i })).toBeInTheDocument();
  });

  it('renders integration cards without exposing secrets', async () => {
    const qc = new QueryClient();
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <IntegrationsPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );
    expect(await screen.findByText('Google Gemini AI')).toBeInTheDocument();
    expect(screen.getByText('GEMINI_API_KEY')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Test Connection/i })).toBeInTheDocument();
  });
});
