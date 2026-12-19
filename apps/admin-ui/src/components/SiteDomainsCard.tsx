import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import type { FormEvent } from 'react';

import { updateSite } from '../api/sites';
import type { Site } from '../types/api';
import { Alert } from './ui/alert';
import { Button } from './ui/button';
import { Card } from './ui/card';
import { FormField } from './ui/form-field';
import { Input } from './ui/input';

interface Props {
  site: Site;
}

/** Edit the hosts that share this site's banner. */
export default function SiteDomainsCard({ site }: Props) {
  const queryClient = useQueryClient();
  const savedExtras = site.additional_domains ?? [];
  const savedKey = savedExtras.join('\n');
  const [domain, setDomain] = useState(site.domain);
  const [extras, setExtras] = useState<string[]>(savedExtras);
  const [draft, setDraft] = useState('');
  const [error, setError] = useState('');

  const mutation = useMutation({
    mutationFn: () =>
      updateSite(site.id, {
        domain: domain.trim(),
        additional_domains: extras,
      }),
    onSuccess: (updated) => {
      queryClient.setQueryData(['sites', site.id], updated);
      queryClient.invalidateQueries({ queryKey: ['sites'] });
      queryClient.invalidateQueries({ queryKey: ['sites', site.id, 'install'] });
      setError('');
    },
    onError: (err: unknown) => {
      setError(errorMessage(err));
    },
  });

  const dirty =
    domain.trim() !== site.domain || extras.join('\n') !== savedKey;

  function addDraft() {
    const value = draft.trim();
    if (!value) return;
    if (value === domain.trim() || extras.includes(value)) {
      setError('That domain is already listed.');
      return;
    }
    setExtras([...extras, value]);
    setDraft('');
    setError('');
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setError('');
    mutation.mutate();
  }

  return (
    <Card className="p-6">
      <h3 className="font-heading mb-1 text-sm font-semibold text-foreground">Domains</h3>
      <p className="mb-4 text-sm text-text-secondary">
        One banner covers every domain here. A domain includes its own subdomains.
        <code className="mx-1 rounded bg-mist px-1.5 py-0.5 font-mono text-xs">*.example.com</code>
        covers that domain and every subdomain, so you don't need a site for each one.
      </p>

      <form onSubmit={handleSubmit} className="space-y-4">
        {error && <Alert variant="error">{error}</Alert>}

        <FormField label="Primary domain" htmlFor="site-domain">
          <Input
            id="site-domain"
            value={domain}
            onChange={(event) => setDomain(event.target.value)}
            placeholder="example.com"
            required
          />
        </FormField>

        <FormField label="Other domains" htmlFor="extra-domain">
          {extras.length > 0 && (
            <ul className="mb-2 space-y-2">
              {extras.map((item) => (
                <li key={item} className="flex items-center justify-between gap-3">
                  <code className="truncate rounded bg-mist px-1.5 py-0.5 font-mono text-xs">
                    {item}
                  </code>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() => setExtras(extras.filter((domain) => domain !== item))}
                  >
                    Remove
                  </Button>
                </li>
              ))}
            </ul>
          )}
          <div className="flex gap-2">
            <Input
              id="extra-domain"
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === 'Enter') {
                  event.preventDefault();
                  addDraft();
                }
              }}
              placeholder="*.example.com"
            />
            <Button type="button" variant="outline" onClick={addDraft}>
              Add
            </Button>
          </div>
        </FormField>

        <div className="flex justify-end">
          <Button type="submit" disabled={!dirty || mutation.isPending}>
            {mutation.isPending ? 'Saving...' : 'Save domains'}
          </Button>
        </div>
      </form>
    </Card>
  );
}

function errorMessage(err: unknown): string {
  const detail = (err as { response?: { data?: { detail?: unknown } } }).response?.data?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    const first = detail[0] as { msg?: string } | undefined;
    if (first?.msg) return first.msg.replace(/^Value error,\s*/, '');
  }
  return "Couldn't save the domains. Check they look like example.com or *.example.com.";
}
