import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

import SitePoliciesTab from '../components/SitePoliciesTab';

vi.mock('../api/legalDocuments', () => ({
  listLegalDocuments: vi.fn(() =>
    Promise.resolve([
      {
        id: 'doc-1',
        site_id: 'site-1',
        kind: 'privacy_policy',
        slug: 'privacy',
        locale: 'en',
        title: 'Privacy Policy',
        body_markdown: '# Privacy',
        public_path: '/c/site-1/privacy',
        created_at: '2026-01-01T00:00:00Z',
        updated_at: '2026-01-01T00:00:00Z',
      },
    ]),
  ),
  createLegalDocument: vi.fn(),
  updateLegalDocument: vi.fn(),
  deleteLegalDocument: vi.fn(),
  previewLegalDocument: vi.fn(),
}));

vi.mock('../api/sites', () => ({
  getSiteInstall: vi.fn(() =>
    Promise.resolve({ api_base: 'https://cmp.example', cdn_base: null, domains: ['example.com'] }),
  ),
}));

vi.mock('../stores/auth', () => ({
  useAuthStore: () => ({ user: { role: 'admin' } }),
}));

function renderTab() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <SitePoliciesTab siteId="site-1" />
    </QueryClientProvider>,
  );
}

describe('SitePoliciesTab', () => {
  it('lists documents and shows the public URL', async () => {
    renderTab();
    await waitFor(() => {
      expect(screen.getByDisplayValue('Privacy Policy')).toBeInTheDocument();
    });
    expect(screen.getByText('https://cmp.example/c/site-1/privacy')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Add document' })).toBeInTheDocument();
  });
});
