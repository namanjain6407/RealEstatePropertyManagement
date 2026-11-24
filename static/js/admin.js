/**
 * EstateOne Admin Management Module
 *
 * Client-side module for managing agent accreditation requests and administrative
 * review actions via EstateOne Flask JSON APIs.
 */

import { apiRequest } from './api.js';

/**
 * Retrieves all agents with 'Pending' accreditation status.
 * Requires an active Admin session.
 *
 * @returns {Promise<Object>} Backend response: { success: true, count: number, agents: Array }
 */
export async function getPendingAgents() {
  return await apiRequest('/api/admin/pending-agents', {
    method: 'GET'
  });
}

/**
 * Approves an agent application, promoting approval_status to 'Approved'
 * and activating the linked user account.
 *
 * @param {string} agentId - 24-character hexadecimal MongoDB ObjectId
 * @returns {Promise<Object>} Backend response: { success: true, message: string }
 */
export async function approveAgent(agentId) {
  if (!agentId || typeof agentId !== 'string') {
    throw new Error('Valid agent ID is required.');
  }
  const cleanId = encodeURIComponent(String(agentId).trim());
  return await apiRequest(`/api/admin/agents/${cleanId}/approve`, {
    method: 'POST'
  });
}

/**
 * Rejects an agent application, setting approval_status to 'Rejected'
 * and rejecting the linked user account.
 *
 * @param {string} agentId - 24-character hexadecimal MongoDB ObjectId
 * @returns {Promise<Object>} Backend response: { success: true, message: string }
 */
export async function rejectAgent(agentId) {
  if (!agentId || typeof agentId !== 'string') {
    throw new Error('Valid agent ID is required.');
  }
  const cleanId = encodeURIComponent(String(agentId).trim());
  return await apiRequest(`/api/admin/agents/${cleanId}/reject`, {
    method: 'POST'
  });
}
