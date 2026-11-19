/**
 * EstateOne Shared API Helper
 *
 * Unified Fetch API client for communicating with EstateOne Flask JSON endpoints.
 * Handles same-origin session credentials, payload serialization, and structured error extraction.
 */

/**
 * Executes an HTTP request against the application backend.
 *
 * @param {string} url - Target endpoint URL (e.g. '/api/login', '/api/properties')
 * @param {Object} [options={}] - Fetch configuration options
 * @param {string} [options.method='GET'] - HTTP method (GET, POST, PATCH, PUT, DELETE)
 * @param {Object|string|FormData} [options.body] - Request payload
 * @param {Object|Headers} [options.headers] - Additional HTTP headers
 * @returns {Promise<any>} Parsed response data (JSON object, string, or null)
 * @throws {Error} If response.ok is false, with .status and .data properties attached
 */
export async function apiRequest(url, options = {}) {
  const method = (options.method || 'GET').toUpperCase();

  // Normalize headers into a plain object
  const headers = options.headers instanceof Headers
    ? Object.fromEntries(options.headers.entries())
    : { ...(options.headers || {}) };

  let body = options.body;

  // Handle payload serialization and Content-Type header
  if (body !== undefined && body !== null) {
    const isFormData = typeof FormData !== 'undefined' && body instanceof FormData;

    if (isFormData) {
      // Do NOT set Content-Type for FormData; browser sets multipart/form-data with boundary
      delete headers['Content-Type'];
      delete headers['content-type'];
    } else if (
      typeof body === 'object' &&
      !(typeof Blob !== 'undefined' && body instanceof Blob) &&
      !(typeof URLSearchParams !== 'undefined' && body instanceof URLSearchParams)
    ) {
      // Automatically serialize ordinary JavaScript objects to JSON
      body = JSON.stringify(body);
      if (!headers['Content-Type'] && !headers['content-type']) {
        headers['Content-Type'] = 'application/json';
      }
    }
  }

  // Construct fetch configuration with forced same-origin credentials for Flask sessions
  const fetchConfig = {
    ...options,
    method,
    headers,
    body,
    credentials: 'same-origin'
  };

  const response = await fetch(url, fetchConfig);

  // Parse response body safely (handles JSON, plain text, and empty responses)
  let data = null;
  const rawText = await response.text();

  if (rawText && rawText.trim().length > 0) {
    try {
      data = JSON.parse(rawText);
    } catch {
      // Fallback for non-JSON responses
      data = rawText;
    }
  }

  // Handle HTTP error responses
  if (!response.ok) {
    let errorMessage = `HTTP ${response.status}: ${response.statusText || 'Request failed'}`;

    if (data && typeof data === 'object') {
      errorMessage = data.message || data.error || errorMessage;
    } else if (typeof data === 'string' && data.trim()) {
      errorMessage = data.trim();
    }

    const error = new Error(errorMessage);
    error.status = response.status;
    error.statusText = response.statusText;
    error.data = data;
    error.response = response;

    throw error;
  }

  return data;
}

export default apiRequest;
