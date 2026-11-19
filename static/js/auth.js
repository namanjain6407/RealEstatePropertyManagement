/**
 * EstateOne Authentication Module
 *
 * Client-side module for managing user authentication, registration,
 * session verification, and logout via EstateOne Flask JSON APIs.
 */

import { apiRequest } from './api.js';

/**
 * Registers a new user account (Buyer or Agent).
 *
 * @param {Object} userData - User registration payload
 * @param {string} userData.name - Full name of the user
 * @param {string} userData.email - Email address
 * @param {string} userData.password - Account password (minimum 8 characters)
 * @param {string} userData.role - User role: 'Buyer' or 'Agent'
 * @param {string} [userData.phone] - Optional phone number (recommended for Agents)
 * @param {string} [userData.agency_name] - Optional agency name (for Agents)
 * @returns {Promise<Object>} Backend response: { success: true, message: string }
 */
export async function registerUser(userData) {
  return await apiRequest('/api/register', {
    method: 'POST',
    body: userData
  });
}

/**
 * Authenticates a user with email and password.
 * On success, the backend sets an HTTP-only Flask session cookie.
 *
 * @param {string} email - Registered email address
 * @param {string} password - Account password
 * @returns {Promise<Object>} Backend response: { success: true, message: string, user: Object }
 */
export async function loginUser(email, password) {
  return await apiRequest('/api/login', {
    method: 'POST',
    body: {
      email,
      password
    }
  });
}

/**
 * Retrieves the currently authenticated user's profile and session status.
 *
 * @returns {Promise<Object>} Backend response:
 *   - Authenticated: { authenticated: true, user: { id, name, email, role, status, agent_profile? } }
 *   - Unauthenticated: { authenticated: false, user: null }
 */
export async function getCurrentUser() {
  return await apiRequest('/api/auth/me', {
    method: 'GET'
  });
}

/**
 * Terminates the active user session and clears authentication cookies.
 *
 * @returns {Promise<Object>} Backend response: { success: true, message: string }
 */
export async function logoutUser() {
  return await apiRequest('/api/logout', {
    method: 'POST'
  });
}
