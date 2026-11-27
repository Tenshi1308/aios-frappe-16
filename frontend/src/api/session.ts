import { ApiError, apiFetch, readBody, safeMessage, unwrapMessage } from './client';
import type { SessionContext } from '../types';

export async function fetchSessionContext(): Promise<SessionContext> {
  const ctx = unwrapMessage<SessionContext>(await apiFetch('/api/method/aios_v1.setup.get_session_context'));
  if (!ctx || typeof ctx.csrf_token !== 'string' || !ctx.csrf_token) {
    throw new ApiError('Sesi tidak valid. Silakan masuk kembali.');
  }
  return ctx;
}

export interface SiteRegistrationStatus {
  can_register: boolean;
  site_role: string;
}

export async function fetchRegistrationStatus(): Promise<SiteRegistrationStatus> {
  const raw = await apiFetch('/api/method/aios_v1.auth.get_registration_status');
  const data = unwrapMessage<SiteRegistrationStatus>(raw);
  return {
    can_register: Boolean(data?.can_register),
    site_role: typeof data?.site_role === 'string' ? data.site_role : 'client',
  };
}

export async function login(usr: string, pwd: string): Promise<void> {
  let res: Response;
  try {
    res = await fetch('/api/method/login', {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: new URLSearchParams({ usr, pwd }).toString(),
    });
  } catch (err) {
    console.error('Login network error:', err instanceof Error ? err.message : 'Network error');
    throw new ApiError('Tidak dapat menghubungi server. Periksa koneksi.');
  }
  if (!res.ok) {
    if (res.status === 401 || res.status === 403) {
      throw new ApiError('Email atau password salah.');
    }
    if (res.status === 429) {
      throw new ApiError('Terlalu banyak percobaan masuk. Coba beberapa saat lagi.');
    }
    if (res.status === 502 || res.status === 503 || res.status === 504) {
      throw new ApiError('Tidak dapat menghubungi server. Periksa koneksi.');
    }
    throw new ApiError('Terjadi kesalahan pada server. Coba beberapa saat lagi.');
  }
}

export async function logout(): Promise<void> {
  // Bawaan Frappe (frappe/handler.py::logout). CSRF dikirim oleh pemanggil
  // di stores/session.ts; method bawaan ini memang allow_guest, itu keputusan
  // Frappe, bukan method AIOS.
  await apiFetch('/api/method/logout', { method: 'POST' });
}

export type RegistrationStatus = 'PENDING_PROVISIONING';

export interface RegisterPayload {
  full_name: string;
  email: string;
  company_name: string;
}

export async function registerAccount(payload: RegisterPayload): Promise<RegistrationStatus> {
  const raw = await apiFetch('/api/method/aios_v1.auth.register_account', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  const status = unwrapMessage<{ status?: string }>(raw)?.status;
  if (status !== 'PENDING_PROVISIONING') {
    throw new ApiError('Respons pendaftaran tidak dikenal.');
  }
  return status;
}

export async function updatePasswordWithKey(
  key: string,
  newPassword: string,
  csrfToken?: string,
): Promise<void> {
  let res: Response;
  const headers: Record<string, string> = {
    'Content-Type': 'application/x-www-form-urlencoded',
  };
  if (csrfToken?.trim()) {
    headers['X-Frappe-CSRF-Token'] = csrfToken.trim();
  }
  try {
    res = await fetch('/api/method/frappe.core.doctype.user.user.update_password', {
      method: 'POST',
      credentials: 'same-origin',
      headers,
      body: new URLSearchParams({
        key,
        new_password: newPassword,
      }).toString(),
    });
  } catch (err) {
    console.error('Update password network error:', err instanceof Error ? err.message : 'Network error');
    throw new ApiError('Tidak dapat menghubungi server. Periksa koneksi.');
  }
  const data = await readBody(res);
  if (res.status === 410) {
    throw new ApiError('Tautan undangan tidak valid atau sudah kedaluwarsa.');
  }
  if (!res.ok) {
    throw new ApiError(safeMessage(data, 'Kata sandi tidak memenuhi syarat atau tautan sudah tidak berlaku.'));
  }
}
