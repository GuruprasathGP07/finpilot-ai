/** In-memory-only access token store (never uses localStorage or sessionStorage). */

let inMemoryAccessToken: string | null = null;
let sessionExpiredListener: (() => void) | null = null;

export function getAccessToken(): string | null {
  return inMemoryAccessToken;
}

export function setAccessToken(token: string | null): void {
  inMemoryAccessToken = token && token.trim() ? token.trim() : null;
}

export function clearAccessToken(): void {
  inMemoryAccessToken = null;
}

export function buildAuthHeaders(token: string | null = inMemoryAccessToken): Record<string, string> {
  return token ? { Authorization: `Bearer ${token}` } : {};
}

export function setSessionExpiredListener(fn: (() => void) | null): void {
  sessionExpiredListener = fn;
}

export function notifySessionExpired(): void {
  clearAccessToken();
  if (sessionExpiredListener) {
    sessionExpiredListener();
  }
}
