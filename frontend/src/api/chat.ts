import { ApiError, apiFetch, unwrapMessage } from './client';
import type {
  ArtifactEvent,
  AttachmentMeta,
  ChatMessage,
  ContextUsageStats,
  ConversationItem,
  ConversationReferral,
  DraftActionResult,
  DraftDetail,
  DraftListStatus,
  FileEntry,
  FileArtifact,
  HandoffEvent,
  PendingDraft,
  TraceEvent,
} from '../types';

/** Prefix method whitelisted resmi Frappe (Fase 1 migrasi Opsi A). */
const CHAT_API = '/api/method/aios_v1.api.chat';

/** Cermin batas backend (MAX_WORKSPACE_BYTES) untuk umpan balik cepat di klien;
 *  sumber kebenaran tetap divalidasi server. */
export const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;
export const UPLOAD_EXTENSIONS = ['csv', 'pdf', 'xlsx'];
export const IMAGE_EXTENSIONS = ['png', 'jpg', 'jpeg', 'webp'];

export function isImageFormat(format: string | undefined | null): boolean {
  return IMAGE_EXTENSIONS.includes((format ?? '').trim().toLowerCase());
}

export function uploadExtensionsForBranch(branchKey: string | undefined | null): string[] {
  return (branchKey ?? '').trim().toLowerCase() === 'marketing'
    ? [...UPLOAD_EXTENSIONS, ...IMAGE_EXTENSIONS]
    : UPLOAD_EXTENSIONS;
}

export interface StreamHandlers {
  onMeta?: (conversationId: string) => void;
  onThinking?: (text: string) => void;
  onDelta?: (text: string) => void;
  onTrace?: (event: TraceEvent) => void;
  onArtifact?: (artifact: ArtifactEvent) => void;
  onOpenModule?: (moduleKey: string) => void;
  onOpenDomain?: (domainKey: string) => void;
  onOpenWindow?: (windowKey: string) => void;
  onHandoff?: (event: HandoffEvent) => void;
  onDone?: (tokens?: number, context?: ContextUsageStats) => void;
}

interface RawConversationList {
  conversations?: {
    id?: unknown;
    title?: unknown;
    updatedAt?: unknown;
    isPinned?: unknown;
    isArchived?: unknown;
  }[];
  has_more?: unknown;
}

interface RawConversationDetail {
  conversation?: {
    id?: unknown;
    title?: unknown;
    messages?: { id?: unknown; role?: unknown; content?: unknown; artifacts?: unknown }[];
    legacyFiles?: unknown;
    context?: ContextUsageStats;
    referral?: ConversationReferral | null;
  };
}

interface RawFileEntry {
  file_id?: unknown;
  conversation_id?: unknown;
  conversation_title?: unknown;
  branch?: unknown;
  file_name?: unknown;
  file_url?: unknown;
  file_size?: unknown;
  format?: unknown;
  creation?: unknown;
  message_role?: unknown;
}

export async function fetchConversations(
  branch: string,
  opts: { archived?: boolean; sort?: 'asc' | 'desc'; offset?: number } = {},
): Promise<{ conversations: ConversationItem[]; hasMore: boolean }> {
  const params = new URLSearchParams({ branch });
  if (opts.archived) params.set('archived', '1');
  if (opts.sort) params.set('sort', opts.sort);
  if (opts.offset && opts.offset > 0) params.set('offset', String(opts.offset));
  const raw = unwrapMessage<RawConversationList>(
    await apiFetch(`${CHAT_API}.list_conversations?${params.toString()}`),
  );
  const list = raw?.conversations ?? [];
  const conversations = list
    .filter((c) => (typeof c.id === 'string' && !!c.id) || typeof c.id === 'number')
    .map((c) => ({
      id: String(c.id),
      title: typeof c.title === 'string' && c.title ? c.title : 'Percakapan',
      updatedAt: typeof c.updatedAt === 'string' ? c.updatedAt : '',
      isPinned: Boolean(c.isPinned),
      isArchived: Boolean(c.isArchived),
    }));
  return {
    conversations,
    hasMore: Boolean(raw?.has_more),
  };
}

export async function renameConversation(
  conversationId: string,
  title: string,
  csrfToken: string,
): Promise<{ id: string; title: string }> {
  const raw = unwrapMessage<{ id?: string; title?: string }>(
    await apiFetch(`${CHAT_API}.rename_conversation`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Frappe-CSRF-Token': csrfToken },
      body: JSON.stringify({ conversation_id: conversationId, title }),
    }),
  );
  return { id: String(raw?.id ?? conversationId), title: String(raw?.title ?? title) };
}

export async function setConversationPin(
  conversationId: string,
  pinned: boolean,
  csrfToken: string,
): Promise<{ id: string; isPinned: boolean }> {
  const raw = unwrapMessage<{ id?: string; isPinned?: boolean }>(
    await apiFetch(`${CHAT_API}.set_conversation_pin`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Frappe-CSRF-Token': csrfToken },
      body: JSON.stringify({ conversation_id: conversationId, pinned }),
    }),
  );
  return { id: String(raw?.id ?? conversationId), isPinned: Boolean(raw?.isPinned ?? pinned) };
}

export async function setConversationArchive(
  conversationId: string,
  archived: boolean,
  csrfToken: string,
): Promise<{ id: string; isArchived: boolean }> {
  const raw = unwrapMessage<{ id?: string; isArchived?: boolean }>(
    await apiFetch(`${CHAT_API}.set_conversation_archive`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Frappe-CSRF-Token': csrfToken },
      body: JSON.stringify({ conversation_id: conversationId, archived }),
    }),
  );
  return { id: String(raw?.id ?? conversationId), isArchived: Boolean(raw?.isArchived ?? archived) };
}

export async function deleteConversation(
  conversationId: string,
  csrfToken: string,
): Promise<void> {
  await apiFetch(`${CHAT_API}.delete_conversation`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-Frappe-CSRF-Token': csrfToken },
    body: JSON.stringify({ conversation_id: conversationId }),
  });
}

export async function stopStream(
  conversationId: string,
  csrfToken: string,
): Promise<void> {
  await apiFetch(`${CHAT_API}.stop_stream`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-Frappe-CSRF-Token': csrfToken },
    body: JSON.stringify({ conversation_id: conversationId }),
  });
}

function toFileEntry(row: RawFileEntry): FileEntry | null {
  if (
    typeof row.conversation_id !== 'string' ||
    typeof row.file_name !== 'string' ||
    typeof row.file_url !== 'string'
  ) {
    return null;
  }
  return {
    file_id: typeof row.file_id === 'string' ? row.file_id : undefined,
    conversation_id: row.conversation_id,
    conversation_title: typeof row.conversation_title === 'string' ? row.conversation_title : '',
    branch: typeof row.branch === 'string' ? row.branch : '',
    file_name: row.file_name,
    file_url: row.file_url,
    file_size: typeof row.file_size === 'number' ? row.file_size : Number(row.file_size) || 0,
    format: typeof row.format === 'string' ? row.format : '',
    creation: typeof row.creation === 'string' ? row.creation : '',
    message_role: typeof row.message_role === 'string' ? row.message_role : '',
  };
}

function toFileArtifacts(value: unknown, conversationId: string): FileArtifact[] {
  if (!Array.isArray(value)) return [];
  return value
    .filter((item): item is Record<string, unknown> => !!item && typeof item === 'object')
    .filter((item) => item.type === 'FILE' && typeof item.file_name === 'string' && typeof item.file_url === 'string')
    .map((item) => ({
      type: 'FILE' as const,
      file_id: typeof item.file_id === 'string' ? item.file_id : undefined,
      file_name: item.file_name as string,
      file_url: item.file_url as string,
      format: typeof item.format === 'string' ? item.format : '',
      size: typeof item.size === 'number' ? item.size : Number(item.size) || 0,
      conversation_id:
        typeof item.conversation_id === 'string' ? item.conversation_id : conversationId,
    }));
}

/** Daftar file privat conversation dari endpoint server-side, bukan cache browser. */
export async function fetchMyFiles(conversationId?: string): Promise<FileEntry[]> {
  const query = conversationId ? `?conversation_id=${encodeURIComponent(conversationId)}` : '';
  const raw = unwrapMessage<unknown>(
    await apiFetch(`/api/method/aios_v1.lib.workspace.list_my_files${query}`),
  );
  if (!Array.isArray(raw)) return [];
  return raw
    .filter((row): row is RawFileEntry => !!row && typeof row === 'object')
    .map(toFileEntry)
    .filter((row): row is FileEntry => row !== null);
}

/** Pratinjau spreadsheet .xlsx server-side (openpyxl + defusedxml) dengan isolasi kepemilikan. */
export async function fetchXlsxPreview(opts: {
  fileId?: string;
  fileUrl?: string;
}): Promise<{ sheet: string; rows: string[][]; truncated: boolean }> {
  const params = new URLSearchParams();
  if (opts.fileId) params.set('file_id', opts.fileId);
  if (opts.fileUrl) params.set('file_url', opts.fileUrl);
  const raw = unwrapMessage<{ sheet?: unknown; rows?: unknown; truncated?: unknown }>(
    await apiFetch(`/api/method/aios_v1.lib.workspace.preview_xlsx?${params.toString()}`),
  );
  const rows = Array.isArray(raw?.rows)
    ? raw.rows.map((row) => (Array.isArray(row) ? row.map((cell) => String(cell ?? '')) : []))
    : [];
  return {
    sheet: typeof raw?.sheet === 'string' ? raw.sheet : '',
    rows,
    truncated: Boolean(raw?.truncated),
  };
}

export async function fetchConversationMessages(
  branch: string,
  conversationId: string,
): Promise<{
  messages: ChatMessage[];
  legacyFiles: FileEntry[];
  context?: ContextUsageStats;
  referral?: ConversationReferral | null;
}> {
  const raw = unwrapMessage<RawConversationDetail>(
    await apiFetch(
      `${CHAT_API}.get_conversation?conversation_id=${encodeURIComponent(conversationId)}`
      + `&branch=${encodeURIComponent(branch)}`,
    ),
  );
  const list = raw?.conversation?.messages ?? [];
  const messages = list
    .filter((m) => typeof m.content === 'string')
    .map((m, i) => ({
      id: (typeof m.id === 'string' || typeof m.id === 'number') && String(m.id)
        ? String(m.id)
        : `hist-${conversationId}-${i}`,
      role: m.role === 'user' ? ('user' as const) : ('agent' as const),
      text: m.content as string,
      artifacts: toFileArtifacts(m.artifacts, conversationId),
    }));
  const legacyFiles = Array.isArray(raw?.conversation?.legacyFiles)
    ? raw.conversation.legacyFiles
        .filter((row): row is RawFileEntry => !!row && typeof row === 'object')
        .map(toFileEntry)
        .filter((row): row is FileEntry => row !== null)
    : [];
  const context = raw?.conversation?.context && typeof raw.conversation.context === 'object'
    ? (raw.conversation.context as ContextUsageStats)
    : undefined;
  const referral = raw?.conversation?.referral && typeof raw.conversation.referral === 'object'
    ? raw.conversation.referral
    : null;
  return { messages, legacyFiles, context, referral };
}

export async function uploadAttachment(
  file: File,
  opts: { conversationId?: string | null; branch?: string | null; newConversation?: boolean },
  csrfToken: string,
  onProgress?: (percent: number) => void,
): Promise<{ conversationId: string; attachment: AttachmentMeta }> {
  const form = new FormData();
  form.append('file', file);
  if (opts.newConversation) {
    // Sesi baru: conversationId sengaja tidak dikirim; backend membuat
    // conversation baru berdasarkan branch.
    form.append('new_conversation', '1');
    if (opts.branch) form.append('branch', opts.branch);
  } else if (opts.conversationId) {
    form.append('conversationId', opts.conversationId);
  } else if (opts.branch) {
    form.append('branch', opts.branch);
  }

  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('POST', `${CHAT_API}.upload_file`);
    xhr.setRequestHeader('X-Frappe-CSRF-Token', csrfToken);
    xhr.responseType = 'text';
    xhr.upload.onprogress = (ev) => {
      if (ev.lengthComputable && onProgress) onProgress(Math.round((ev.loaded / ev.total) * 100));
    };
    xhr.onerror = () => reject(new ApiError('Tidak dapat menghubungi server. Periksa koneksi.'));
    xhr.onload = () => {
      let data: unknown = null;
      try {
        data = xhr.responseText ? JSON.parse(xhr.responseText) : null;
      } catch {
        data = null;
      }
      // Frappe membungkus hasil method dalam `{"message": ...}`; XHR raw
      // tidak lewat apiFetch, jadi unwrap di sini.
      const payload = unwrapMessage<{ conversationId?: unknown; attachment?: Record<string, unknown> }>(data);
      if (xhr.status >= 200 && xhr.status < 300 && payload && typeof payload === 'object') {
        const body = payload;
        const attachment = body.attachment ?? {};
        if (typeof body.conversationId === 'undefined' || typeof attachment.id !== 'string') {
          reject(new ApiError('Respons unggahan tidak dikenal.'));
          return;
        }
        resolve({
          conversationId: String(body.conversationId),
          attachment: {
            id: attachment.id,
            file_id: attachment.id,
            file_name: typeof attachment.file_name === 'string' ? attachment.file_name : 'lampiran',
            file_url: typeof attachment.file_url === 'string' ? attachment.file_url : '',
            file_size: typeof attachment.file_size === 'number' ? attachment.file_size : 0,
            format: typeof attachment.format === 'string' ? attachment.format : '',
          },
        });
        return;
      }
      const message =
        data && typeof data === 'object' && 'error' in data && typeof (data as { error?: unknown }).error === 'string'
          ? (data as { error: string }).error
          : 'Unggahan gagal.';
      reject(new ApiError(message));
    };
    xhr.send(form);
  });
}

/** Konsumsi SSE dari POST /api/method/aios_v1.api.chat.stream_chat via fetch ReadableStream. */
export async function streamChat(
  branch: string,
  payload: {
    message: string;
    workerKey?: string;
    conversationId?: string | null;
    file_ids?: string[];
    new_conversation?: boolean;
    handoff?: {
      from_branch: string;
      from_branch_name?: string;
      reason?: string;
      referral_summary?: string;
      source_conversation_id?: string;
      handoff_token?: string;
    };
  },
  csrfToken: string,
  handlers: StreamHandlers,
  signal?: AbortSignal,
): Promise<void> {
  let res: Response;
  try {
    res = await fetch(`${CHAT_API}.stream_chat`, {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', 'X-Frappe-CSRF-Token': csrfToken },
      // `branch` ikut di body: `frappe.app.make_form_dict` untuk body JSON
      // tidak menggabungkan query string (frappe/app.py:363-382).
      body: JSON.stringify({ ...payload, branch }),
      signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') {
      throw err;
    }
    if (err instanceof Error && err.name === 'AbortError') {
      throw err;
    }
    throw new ApiError('Tidak dapat menghubungi server. Periksa koneksi.');
  }
  if (!res.ok) {
    const text = await res.text();
    let data: unknown = null;
    try {
      data = text ? JSON.parse(text) : null;
    } catch {
      data = null;
    }
    const message =
      data && typeof data === 'object' && 'error' in data && typeof (data as { error?: unknown }).error === 'string'
        ? (data as { error: string }).error
        : 'Pesan gagal terkirim.';
    throw new ApiError(message);
  }
  if (!res.body) throw new ApiError('Streaming tidak didukung.');

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  let doneCalled = false;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let boundary = buffer.indexOf('\n\n');
    while (boundary !== -1) {
      const rawEvent = buffer.slice(0, boundary);
      buffer = buffer.slice(boundary + 2);
      for (const line of rawEvent.split('\n')) {
        if (!line.startsWith('data: ')) continue;
        let event: { type?: string; [key: string]: unknown };
        try {
          event = JSON.parse(line.slice(6));
        } catch {
          continue;
        }
        if (event.type === 'meta' && typeof event.conversationId !== 'undefined') {
          handlers.onMeta?.(String(event.conversationId));
        } else if (event.type === 'thinking' && typeof event.text === 'string') {
          handlers.onThinking?.(event.text);
        } else if (event.type === 'delta' && typeof event.text === 'string') {
          handlers.onDelta?.(event.text);
        } else if (typeof event.type === 'string' && event.type.startsWith('trace_')) {
          handlers.onTrace?.(event as unknown as TraceEvent);
        } else if (event.type === 'artifact_created' && event.artifact) {
          handlers.onArtifact?.(event.artifact as ArtifactEvent);
        } else if (event.type === 'open_module' && typeof event.module === 'string' && event.module.trim()) {
          handlers.onOpenModule?.(event.module.trim());
        } else if (event.type === 'open_domain' && typeof event.domain === 'string' && event.domain.trim()) {
          handlers.onOpenDomain?.(event.domain.trim());
        } else if (event.type === 'open_window' && typeof event.window === 'string' && event.window.trim()) {
          handlers.onOpenWindow?.(event.window.trim());
        } else if (event.type === 'handoff' && typeof event.to_branch === 'string' && event.to_branch.trim()) {
          handlers.onHandoff?.(event as unknown as HandoffEvent);
        } else if (event.type === 'done') {
          const tokens = typeof event.tokens === 'number' ? event.tokens : undefined;
          const context = event.context && typeof event.context === 'object'
            ? (event.context as ContextUsageStats)
            : undefined;
          doneCalled = true;
          handlers.onDone?.(tokens, context);
        }
      }
      boundary = buffer.indexOf('\n\n');
    }
  }
  if (!doneCalled) {
    doneCalled = true;
    handlers.onDone?.();
  }
}

// ---------------------------------------------------------------------------
// Pending Action Draft (docs/04 Alur 5) — dipakai Approval Card UI #12 fase 2a.
// ---------------------------------------------------------------------------

const DRAFT_API = '/api/method/aios_v1.lib.draft_manager';

export async function fetchPendingDrafts(
  csrfToken: string,
  status: DraftListStatus = 'PENDING_APPROVAL',
): Promise<PendingDraft[]> {
  const raw = unwrapMessage<PendingDraft[]>(
    await apiFetch(`${DRAFT_API}.list_pending_drafts?status=${encodeURIComponent(status)}`, {
      headers: { 'X-Frappe-CSRF-Token': csrfToken },
    }),
  );
  if (!Array.isArray(raw)) return [];
  return raw.filter((d) => d && typeof d.name === 'string');
}

export async function fetchDraft(draftId: string, csrfToken: string): Promise<DraftDetail> {
  const raw = unwrapMessage<DraftDetail>(
    await apiFetch(
      `${DRAFT_API}.get_draft?draft_id=${encodeURIComponent(draftId)}`,
      { headers: { 'X-Frappe-CSRF-Token': csrfToken } },
    ),
  );
  if (!raw || typeof raw.name !== 'string') throw new ApiError('Draft tidak ditemukan.');
  return raw;
}

export async function approveDraft(
  draftId: string,
  csrfToken: string,
): Promise<DraftActionResult> {
  const raw = unwrapMessage<DraftActionResult>(
    await apiFetch(`${DRAFT_API}.approve_and_execute_draft`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Frappe-CSRF-Token': csrfToken },
      body: JSON.stringify({ draft_id: draftId }),
    }),
  );
  return raw ?? {};
}

export async function rejectDraft(
  draftId: string,
  reason: string,
  csrfToken: string,
): Promise<DraftActionResult> {
  const raw = unwrapMessage<DraftActionResult>(
    await apiFetch(`${DRAFT_API}.reject_draft`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Frappe-CSRF-Token': csrfToken },
      body: JSON.stringify({ draft_id: draftId, reason }),
    }),
  );
  return raw ?? {};
}

export async function closeDraft(
  draftId: string,
  csrfToken: string,
): Promise<DraftActionResult> {
  const raw = unwrapMessage<DraftActionResult>(
    await apiFetch(`${DRAFT_API}.close_expired_draft`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Frappe-CSRF-Token': csrfToken },
      body: JSON.stringify({ draft_id: draftId }),
    }),
  );
  return raw ?? {};
}

export async function confirmDraftCashPayment(
  draftId: string,
  csrfToken: string,
): Promise<DraftActionResult> {
  const raw = unwrapMessage<DraftActionResult>(
    await apiFetch(`${DRAFT_API}.confirm_draft_cash_payment`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Frappe-CSRF-Token': csrfToken },
      body: JSON.stringify({ draft_id: draftId }),
    }),
  );
  return raw ?? {};
}

const SALES_PROACTIVE_API = '/api/method/aios_v1.api.sales_proactive';

export interface UnreadSalesInsightsResult {
  unread_count: number;
  conversation_id: string | null;
}

export async function sendDeskHeartbeat(csrfToken: string): Promise<void> {
  await apiFetch(`${SALES_PROACTIVE_API}.heartbeat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-Frappe-CSRF-Token': csrfToken },
    body: JSON.stringify({}),
  });
}

export async function fetchUnreadSalesInsights(): Promise<UnreadSalesInsightsResult> {
  const raw = unwrapMessage<UnreadSalesInsightsResult>(
    await apiFetch(`${SALES_PROACTIVE_API}.get_unread_sales_insights`),
  );
  return {
    unread_count: Number(raw?.unread_count ?? 0),
    conversation_id: raw?.conversation_id ?? null,
  };
}

export async function markSalesInsightsRead(csrfToken: string): Promise<void> {
  await apiFetch(`${SALES_PROACTIVE_API}.mark_sales_insights_read`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-Frappe-CSRF-Token': csrfToken },
    body: JSON.stringify({}),
  });
}

export interface InsightLogEntry {
  name: string;
  rule_key: string;
  reference_doctype: string;
  reference_name: string;
  insight_date: string;
  status: string;
  channel: string;
  conversation: string | null;
  reason: string;
  creation: string;
}

export interface InsightLogEntriesResult {
  entries: InsightLogEntry[];
  total: number;
}

/** Daftar Insight Log terfilter (tanggal + penerima sesi; rule_key opsional) —
 *  tujuan tautan "Lihat semua temuan" di ringkasan proaktif (Ten 22 Nov 16:22). */
export async function fetchInsightLogEntries(
  insightDate: string,
  ruleKey?: string,
): Promise<InsightLogEntriesResult> {
  const params = new URLSearchParams({ insight_date: insightDate });
  if (ruleKey) params.set('rule_key', ruleKey);
  const raw = unwrapMessage<InsightLogEntriesResult>(
    await apiFetch(`${SALES_PROACTIVE_API}.list_insight_log_entries?${params.toString()}`),
  );
  return { entries: raw?.entries ?? [], total: Number(raw?.total ?? 0) };
}
