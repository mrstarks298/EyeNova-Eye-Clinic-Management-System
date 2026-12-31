'use strict';
// One function for every backend call: sends JSON and the token, and gives clear error messages.
(() => {
  // Calls the backend with the login token and returns the answer.
  // A refusal becomes an Error with the server's message.
  async function request(path, { method = 'GET', body, token } = {}) {
    const headers = { Accept: 'application/json' };
    if (body) headers['Content-Type'] = 'application/json';
    if (token) headers.Authorization = `Bearer ${token}`;
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 20000);
    try {
      const response = await fetch(path, {
        method,
        headers,
        body: body ? JSON.stringify(body) : undefined,
        cache: 'no-store',
        credentials: 'omit',
        signal: controller.signal,
      });
      const data = await response.json();
      if (response.ok) return data;
      const detail = Array.isArray(data.detail)
        ? data.detail.map((e) => e.msg).join(' ')
        : data.detail;
      const error = new Error(
        typeof detail === 'string' ? detail : 'Please check the form and try again.',
      );
      error.status = response.status;
      throw error;
    } catch (error) {
      if (error.name === 'AbortError')
        throw new Error(
          'The request timed out. Check whether the change was saved before retrying.',
        );
      if (error instanceof TypeError)
        throw new Error('Cannot reach the server. Check that the backend is running.');
      throw error;
    } finally {
      clearTimeout(timer);
    }
  }
  window.EyeNovaApi = { request };
})();
