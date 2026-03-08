/** API client for Joy-Roam backend */

const BASE = '/api';

async function fetchJSON<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    throw new Error(`API ${res.status}: ${res.statusText}`);
  }
  if (res.status === 204) return undefined as T;
  return res.json();
}

// --- Types ---

export interface PageResponse {
  id: number;
  title: string;
  content: string;
  bookmarked: boolean;
  created_at: string;
  updated_at: string;
}

export interface BlockResponse {
  id: number;
  content: string;
  indent: number;
  order: number;
  children: BlockResponse[];
}

export interface PageDetailResponse {
  id: number;
  title: string;
  content: string;
  bookmarked: boolean;
  blocks: BlockResponse[];
  metadata: Record<string, string>;
  created_at: string;
  updated_at: string;
}

export interface BacklinkResponse {
  source_page: string;
  block_content: string;
  children: BlockResponse[];
}

export interface PageWithBacklinks {
  page: PageDetailResponse;
  backlinks: BacklinkResponse[];
}

export interface SearchResult {
  id: number;
  title: string;
  snippet: string;
}

export interface BrowseItem {
  title: string;
  ref_count: number;
  last_ref_date: string | null;
  item_type: 'page' | 'tag';
}

export interface DailyNoteResponse {
  page: PageResponse;
  is_today: boolean;
}

// --- Pages ---

export async function createPage(title: string, content: string = ''): Promise<PageResponse> {
  return fetchJSON(`${BASE}/pages`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title, content }),
  });
}

export async function getPage(title: string): Promise<PageWithBacklinks> {
  return fetchJSON(`${BASE}/pages/${encodeURIComponent(title)}`);
}

export async function deletePage(pageId: number): Promise<void> {
  return fetchJSON(`${BASE}/pages/${pageId}`, { method: 'DELETE' });
}

export async function toggleBookmark(pageId: number): Promise<PageResponse> {
  return fetchJSON(`${BASE}/pages/${pageId}/bookmark`, { method: 'PUT' });
}

export async function getBookmarks(): Promise<PageResponse[]> {
  return fetchJSON(`${BASE}/bookmarks`);
}

// --- Blocks ---

export async function createBlock(
  pageId: number,
  content: string,
  parentId: number | null = null,
  order: number = 0,
): Promise<BlockResponse> {
  return fetchJSON(`${BASE}/pages/${pageId}/blocks`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ content, parent_id: parentId, order }),
  });
}

export async function updateBlock(blockId: number, content: string): Promise<BlockResponse> {
  return fetchJSON(`${BASE}/blocks/${blockId}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ content }),
  });
}

export async function moveBlock(
  blockId: number,
  parentId: number | null,
  order: number,
): Promise<BlockResponse> {
  return fetchJSON(`${BASE}/blocks/${blockId}/move`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ parent_id: parentId, order }),
  });
}

export async function deleteBlock(blockId: number): Promise<void> {
  return fetchJSON(`${BASE}/blocks/${blockId}`, { method: 'DELETE' });
}

// --- Query ---

export async function getDailyNotes(
  before?: string,
  limit: number = 10,
): Promise<DailyNoteResponse[]> {
  const params = new URLSearchParams({ limit: String(limit) });
  if (before) params.set('before', before);
  return fetchJSON(`${BASE}/daily-notes?${params}`);
}

export async function createDailyNote(): Promise<PageResponse> {
  return fetchJSON(`${BASE}/daily-notes`, { method: 'POST' });
}

export async function searchPages(query: string): Promise<SearchResult[]> {
  return fetchJSON(`${BASE}/search?q=${encodeURIComponent(query)}`);
}

export async function getBrowseList(query?: string): Promise<BrowseItem[]> {
  const params = query ? `?q=${encodeURIComponent(query)}` : '';
  return fetchJSON(`${BASE}/browse${params}`);
}

export async function getRecentPages(): Promise<PageResponse[]> {
  return fetchJSON(`${BASE}/recent`);
}

export async function autocompletePages(query: string): Promise<string[]> {
  return fetchJSON(`${BASE}/autocomplete?q=${encodeURIComponent(query)}`);
}
