/**
 * EstateOne Inquiry Management Module
 *
 * Client-side module for submitting buyer inquiries and managing inquiry
 * statuses for Agents and Admins via EstateOne Flask JSON APIs.
 */

import { apiRequest } from './api.js';

/**
 * Submits a new property inquiry on behalf of an authenticated Buyer.
 *
 * @param {Object} inquiryData - Inquiry payload
 * @param {string} inquiryData.property_id - 24-character hexadecimal MongoDB ObjectId
 * @param {string} inquiryData.message - Inquiry message (5–1000 characters)
 * @param {string} [inquiryData.phone] - Optional contact phone number
 * @returns {Promise<Object>} Backend response: { success: true, message: string, inquiry_id: string }
 */
export async function submitInquiry(inquiryData) {
  return await apiRequest('/api/inquiries', {
    method: 'POST',
    body: inquiryData
  });
}

/**
 * Retrieves inquiries associated with listings assigned to the logged-in Agent.
 *
 * @param {Object} [filters={}] - Query filters
 * @param {string} [filters.status] - Inquiry status filter ('New', 'Contacted', 'Closed')
 * @param {string} [filters.property_id] - Filter by specific property ObjectId
 * @returns {Promise<Object>} Backend response: { success: true, inquiries: Array }
 */
export async function getAgentInquiries(filters = {}) {
  const allowedParams = ['status', 'property_id'];
  const params = new URLSearchParams();

  for (const key of allowedParams) {
    const value = filters[key];
    if (value !== undefined && value !== null && String(value).trim() !== '') {
      params.append(key, String(value).trim());
    }
  }

  const queryString = params.toString();
  const url = queryString ? `/api/agent/inquiries?${queryString}` : '/api/agent/inquiries';

  return await apiRequest(url, {
    method: 'GET'
  });
}

/**
 * Retrieves all platform inquiries across all properties.
 * Requires an active Admin account.
 *
 * @returns {Promise<Object>} Backend response: { success: true, inquiries: Array }
 */
export async function getAdminInquiries() {
  return await apiRequest('/api/admin/inquiries', {
    method: 'GET'
  });
}

/**
 * Updates the workflow status of an existing inquiry.
 * Requires the assigned listing Agent or an active Admin.
 *
 * @param {string} inquiryId - 24-character hexadecimal inquiry ObjectId
 * @param {string} newStatus - New inquiry status ('New', 'Contacted', or 'Closed')
 * @returns {Promise<Object>} Backend response: { success: true, message: string }
 */
export async function updateInquiryStatus(inquiryId, newStatus) {
  const cleanId = encodeURIComponent(String(inquiryId).trim());
  return await apiRequest(`/api/inquiries/${cleanId}/status`, {
    method: 'PATCH',
    body: {
      status: newStatus
    }
  });
}
