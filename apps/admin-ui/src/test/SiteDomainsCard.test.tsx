import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import SiteDomainsCard from '../components/SiteDomainsCard';
import type { Site } from '../types/api';

const mockUpdateSite = vi.fn<(id: string, body: Partial<Site>) => Promise<Site>>();

vi.mock('../api/sites', () => ({
  updateSite: (id: string, body: Partial<Site>) => mockUpdateSite(id, body),
}));

const SITE: Site = {
  id: 'site-1',
  organisation_id: 'org-1',
  domain: 'example.com',
  name: 'Example',
  display_name: 'Example',
  is_active: true,
  additional_domains: ['shop.example.org'],
  site_group_id: null,
  live_revision_id: null,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
};

function renderCard(site: Site = SITE) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <SiteDomainsCard site={site} />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  mockUpdateSite.mockReset();
});

describe('SiteDomainsCard', () => {
  it('saves an edited primary domain and a wildcard', async () => {
    mockUpdateSite.mockImplementation(async (_id, body) => ({ ...SITE, ...body }));
    renderCard();

    fireEvent.change(screen.getByLabelText('Primary domain'), {
      target: { value: 'kumpeapps.com' },
    });
    fireEvent.change(screen.getByLabelText('Other domains'), {
      target: { value: '*.kumpeapps.com' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Add' }));
    fireEvent.click(screen.getByRole('button', { name: 'Save domains' }));

    await waitFor(() =>
      expect(mockUpdateSite).toHaveBeenCalledWith('site-1', {
        domain: 'kumpeapps.com',
        additional_domains: ['shop.example.org', '*.kumpeapps.com'],
      }),
    );
  });

  it('shows the API error when a domain is rejected', async () => {
    mockUpdateSite.mockRejectedValue({
      response: { data: { detail: [{ msg: 'Value error, Enter a domain like example.com or *.example.com' }] } },
    });
    renderCard();

    fireEvent.change(screen.getByLabelText('Primary domain'), { target: { value: '*.com' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save domains' }));

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Enter a domain like example.com or *.example.com',
    );
  });
});
