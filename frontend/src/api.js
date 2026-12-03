// Central API client: base URL, token handling, and helpers.

export const API_BASE = import.meta.env.VITE_API_BASE || 'http://localhost:8000';

const TOKEN_KEY = 'lostitem_token';

export const getToken = () => localStorage.getItem(TOKEN_KEY);
export const setToken = (token) => localStorage.setItem(TOKEN_KEY, token);
export const clearToken = () => localStorage.removeItem(TOKEN_KEY);

/**
 * Authenticated fetch wrapper.
 * @param {string} path - API path (e.g. '/items/')
 * @param {object} options - fetch options
 */
export async function apiFetch(path, options = {}) {
    const token = getToken();
    const headers = new Headers(options.headers || {});
    if (token) headers.set('Authorization', `Bearer ${token}`);
    // Let the browser set the multipart boundary for FormData bodies
    if (!(options.body instanceof FormData) && options.body && !headers.has('Content-Type')) {
        headers.set('Content-Type', 'application/json');
    }

    const response = await fetch(`${API_BASE}${path}`, { ...options, headers });

    if (response.status === 401) {
        // token expired/invalid: force re-login
        clearToken();
        window.location.reload();
        throw new Error('Session expired');
    }
    return response;
}

export const wsUrl = () =>
    `ws://${API_BASE.replace(/^https?:\/\//, '')}/ws?token=${encodeURIComponent(getToken() || '')}`;

export const fullUrl = (path) => (path ? `${API_BASE}${path}` : path);
