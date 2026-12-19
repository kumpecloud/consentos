import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useMemo, useState } from 'react';
import type { FormEvent } from 'react';

import {
  createLegalDocument,
  deleteLegalDocument,
  listLegalDocuments,
  previewLegalDocument,
  updateLegalDocument,
} from '../api/legalDocuments';
import { getSiteInstall } from '../api/sites';
import { useAuthStore } from '../stores/auth';
import type { LegalDocument, LegalDocumentKind } from '../types/api';
import { canEdit, canPublish } from './permissions';
import { Alert } from './ui/alert';
import { Button } from './ui/button';
import { Card, CardContent } from './ui/card';
import { EmptyState } from './ui/empty-state';
import { FormField } from './ui/form-field';
import { Input } from './ui/input';
import { LoadingState } from './ui/loading-state';
import { Select } from './ui/select';
import { Textarea } from './ui/textarea';

const BUILTIN: { kind: LegalDocumentKind; label: string; title: string }[] = [
  { kind: 'privacy_policy', label: 'Privacy policy', title: 'Privacy Policy' },
  { kind: 'terms_of_service', label: 'Terms of service', title: 'Terms of Service' },
  { kind: 'cookie_policy', label: 'Cookie policy', title: 'Cookie Policy' },
];

const KIND_LABELS: Record<LegalDocumentKind, string> = {
  privacy_policy: 'Privacy policy',
  terms_of_service: 'Terms of service',
  cookie_policy: 'Cookie policy',
  custom: 'Custom page',
};

interface Props {
  siteId: string;
}

export default function SitePoliciesTab({ siteId }: Props) {
  const queryClient = useQueryClient();
  const { user } = useAuthStore();
  const editable = canEdit(user);
  const canDelete = canPublish(user);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);

  const { data: documents, isLoading, isError } = useQuery({
    queryKey: ['sites', siteId, 'legal-documents'],
    queryFn: () => listLegalDocuments(siteId),
  });
  const { data: install } = useQuery({
    queryKey: ['sites', siteId, 'install'],
    queryFn: () => getSiteInstall(siteId),
  });

  const origin = install?.api_base || window.location.origin;
  const selected = documents?.find((document) => document.id === selectedId) ?? documents?.[0];

  if (isLoading) return <LoadingState message="Loading policies..." />;
  if (isError || !documents) {
    return <Alert variant="error">Couldn't load the site's policies.</Alert>;
  }

  return (
    <div className="space-y-6">
      <Card>
        <CardContent className="p-6">
          <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
            <div>
              <h3 className="font-heading text-sm font-semibold text-foreground">Legal documents</h3>
              <p className="mt-0.5 text-xs text-text-secondary">
                Store privacy policies, terms of service, cookie policies and other pages here.
                Visitors see them after you publish. If the banner's privacy or terms link is empty,
                it uses the hosted page automatically.
              </p>
            </div>
            {editable && (
              <Button onClick={() => setCreating(true)}>Add document</Button>
            )}
          </div>

          {documents.length === 0 ? (
            <EmptyState message="No policies yet. Add a privacy policy, terms of service or cookie policy to host them on ConsentOS." />
          ) : (
            <div className="flex flex-wrap gap-2">
              {documents.map((document) => (
                <button
                  key={document.id}
                  type="button"
                  onClick={() => setSelectedId(document.id)}
                  className={`rounded-md border px-3 py-1.5 text-sm ${
                    selected?.id === document.id
                      ? 'border-copper bg-surface font-medium text-foreground'
                      : 'border-border-subtle text-text-secondary hover:text-foreground'
                  }`}
                >
                  {KIND_LABELS[document.kind]}
                  {document.kind === 'custom' ? ` · ${document.slug}` : ''} · {document.locale}
                </button>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      {selected && (
        <DocumentEditor
          key={selected.id}
          siteId={siteId}
          document={selected}
          publicUrl={`${origin}${selected.public_path}`}
          editable={editable}
          canDelete={canDelete}
          onDeleted={() => {
            setSelectedId(null);
            queryClient.invalidateQueries({ queryKey: ['sites', siteId, 'legal-documents'] });
            queryClient.invalidateQueries({ queryKey: ['sites', siteId, 'draft'] });
          }}
        />
      )}

      {creating && (
        <CreateDocumentForm
          siteId={siteId}
          existing={documents}
          onClose={() => setCreating(false)}
          onCreated={(document) => {
            setCreating(false);
            setSelectedId(document.id);
            queryClient.invalidateQueries({ queryKey: ['sites', siteId, 'legal-documents'] });
            queryClient.invalidateQueries({ queryKey: ['sites', siteId, 'draft'] });
          }}
        />
      )}
    </div>
  );
}

function DocumentEditor({
  siteId,
  document,
  publicUrl,
  editable,
  canDelete,
  onDeleted,
}: {
  siteId: string;
  document: LegalDocument;
  publicUrl: string;
  editable: boolean;
  canDelete: boolean;
  onDeleted: () => void;
}) {
  const queryClient = useQueryClient();
  const [title, setTitle] = useState(document.title);
  const [body, setBody] = useState(document.body_markdown);
  const [copied, setCopied] = useState(false);

  const saveMutation = useMutation({
    mutationFn: () =>
      updateLegalDocument(siteId, document.id, {
        title,
        body_markdown: body,
        expected_updated_at: document.updated_at,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['sites', siteId, 'legal-documents'] });
      queryClient.invalidateQueries({ queryKey: ['sites', siteId, 'draft'] });
    },
  });
  const deleteMutation = useMutation({
    mutationFn: () => deleteLegalDocument(siteId, document.id),
    onSuccess: onDeleted,
  });

  async function copyUrl() {
    await navigator.clipboard.writeText(publicUrl);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 2000);
  }

  async function openPreview() {
    const html = await previewLegalDocument(siteId, document.id);
    const blob = new Blob([html], { type: 'text/html' });
    window.open(URL.createObjectURL(blob), '_blank', 'noopener');
  }

  return (
    <Card>
      <CardContent className="p-6">
        <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
          <div>
            <h3 className="font-heading text-sm font-semibold text-foreground">
              {KIND_LABELS[document.kind]}
            </h3>
            <p className="mt-0.5 text-xs text-text-secondary">
              Public page after publish:{' '}
              <a className="text-copper underline" href={publicUrl} target="_blank" rel="noreferrer">
                {publicUrl}
              </a>
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button type="button" variant="outline" onClick={copyUrl}>
              {copied ? 'Copied' : 'Copy URL'}
            </Button>
            <Button type="button" variant="outline" onClick={openPreview}>
              Preview draft
            </Button>
            {canDelete && (
              <Button
                type="button"
                variant="destructive"
                onClick={() => deleteMutation.mutate()}
                disabled={deleteMutation.isPending}
              >
                Delete
              </Button>
            )}
          </div>
        </div>

        <form
          className="space-y-4"
          onSubmit={(event) => {
            event.preventDefault();
            saveMutation.mutate();
          }}
        >
          <FormField label="Title" htmlFor="policy-title">
            <Input
              id="policy-title"
              value={title}
              onChange={(event) => setTitle(event.target.value)}
              disabled={!editable}
            />
          </FormField>
          <FormField label="Content (Markdown)" htmlFor="policy-body">
            <Textarea
              id="policy-body"
              value={body}
              onChange={(event) => setBody(event.target.value)}
              rows={18}
              disabled={!editable}
            />
          </FormField>
          {saveMutation.isError && (
            <Alert variant="error">Couldn't save this document.</Alert>
          )}
          {saveMutation.isSuccess && (
            <Alert variant="success">Saved to the draft. Publish to make it live.</Alert>
          )}
          {editable && (
            <Button type="submit" disabled={saveMutation.isPending}>
              Save draft
            </Button>
          )}
        </form>
      </CardContent>
    </Card>
  );
}

function CreateDocumentForm({
  siteId,
  existing,
  onClose,
  onCreated,
}: {
  siteId: string;
  existing: LegalDocument[];
  onClose: () => void;
  onCreated: (document: LegalDocument) => void;
}) {
  const [kind, setKind] = useState<LegalDocumentKind>('privacy_policy');
  const [slug, setSlug] = useState('');
  const [locale, setLocale] = useState('en');
  const [title, setTitle] = useState('Privacy Policy');
  const [body, setBody] = useState('# Privacy Policy\n\nDescribe how this site uses personal data.');
  const taken = useMemo(
    () => new Set(existing.map((document) => `${document.kind}:${document.locale}`)),
    [existing],
  );

  const createMutation = useMutation({
    mutationFn: () =>
      createLegalDocument(siteId, {
        kind,
        slug: kind === 'custom' ? slug : undefined,
        locale,
        title,
        body_markdown: body,
      }),
    onSuccess: onCreated,
  });

  function onKindChange(next: LegalDocumentKind) {
    setKind(next);
    const builtin = BUILTIN.find((item) => item.kind === next);
    if (builtin) {
      setTitle(builtin.title);
      setBody(`# ${builtin.title}\n\n`);
    } else {
      setTitle('');
      setBody('');
    }
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    createMutation.mutate();
  }

  return (
    <Card>
      <CardContent className="p-6">
        <h3 className="font-heading mb-4 text-sm font-semibold text-foreground">Add a document</h3>
        <form className="space-y-4" onSubmit={onSubmit}>
          <FormField label="Type" htmlFor="policy-kind">
            <Select
              id="policy-kind"
              value={kind}
              onChange={(event) => onKindChange(event.target.value as LegalDocumentKind)}
            >
              {BUILTIN.map((item) => (
                <option
                  key={item.kind}
                  value={item.kind}
                  disabled={taken.has(`${item.kind}:${locale}`)}
                >
                  {item.label}
                </option>
              ))}
              <option value="custom">Custom page</option>
            </Select>
          </FormField>
          {kind === 'custom' && (
            <FormField label="Slug" htmlFor="policy-slug">
              <Input
                id="policy-slug"
                value={slug}
                onChange={(event) => setSlug(event.target.value)}
                placeholder="imprint"
              />
            </FormField>
          )}
          <FormField label="Locale" htmlFor="policy-locale">
            <Input
              id="policy-locale"
              value={locale}
              onChange={(event) => setLocale(event.target.value)}
              placeholder="en"
            />
          </FormField>
          <FormField label="Title" htmlFor="policy-new-title">
            <Input
              id="policy-new-title"
              value={title}
              onChange={(event) => setTitle(event.target.value)}
            />
          </FormField>
          <FormField label="Content (Markdown)" htmlFor="policy-new-body">
            <Textarea
              id="policy-new-body"
              value={body}
              onChange={(event) => setBody(event.target.value)}
              rows={10}
            />
          </FormField>
          {createMutation.isError && (
            <Alert variant="error">Couldn't create this document. Check the slug and locale.</Alert>
          )}
          <div className="flex gap-2">
            <Button type="submit" disabled={createMutation.isPending}>
              Create draft
            </Button>
            <Button type="button" variant="outline" onClick={onClose}>
              Cancel
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}
