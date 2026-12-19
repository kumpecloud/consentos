import type { LegalDocument, LegalDocumentKind } from '../types/api';
import apiClient from './client';

export async function listLegalDocuments(siteId: string): Promise<LegalDocument[]> {
  const { data } = await apiClient.get<LegalDocument[]>(`/sites/${siteId}/legal-documents/`);
  return data;
}

export async function createLegalDocument(
  siteId: string,
  body: {
    kind: LegalDocumentKind;
    slug?: string;
    locale: string;
    title: string;
    body_markdown: string;
  },
): Promise<LegalDocument> {
  const { data } = await apiClient.post<LegalDocument>(`/sites/${siteId}/legal-documents/`, body);
  return data;
}

export async function updateLegalDocument(
  siteId: string,
  documentId: string,
  body: { title?: string; body_markdown?: string; expected_updated_at: string },
): Promise<LegalDocument> {
  const { data } = await apiClient.patch<LegalDocument>(
    `/sites/${siteId}/legal-documents/${documentId}`,
    body,
  );
  return data;
}

export async function deleteLegalDocument(siteId: string, documentId: string): Promise<void> {
  await apiClient.delete(`/sites/${siteId}/legal-documents/${documentId}`);
}

export async function previewLegalDocument(siteId: string, documentId: string): Promise<string> {
  const { data } = await apiClient.get<string>(
    `/sites/${siteId}/legal-documents/${documentId}/preview`,
    { responseType: 'text' },
  );
  return data;
}
