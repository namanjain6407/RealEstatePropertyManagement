/**
 * EstateOne Property Operations Module
 *
 * Client-side module for searching listings, viewing property details,
 * publishing new listings, and managing prices and status via EstateOne Flask JSON APIs.
 */

import { apiRequest } from './api.js';

/**
 * Searches and filters public property listings.
 *
 * @param {Object} [filters={}] - Filter criteria
 * @param {string} [filters.city] - Target city (e.g. 'Bengaluru', 'Mumbai')
 * @param {string} [filters.listing_type] - 'Sale' or 'Rent'
 * @param {number|string} [filters.minimum_budget] - Minimum price/budget in INR
 * @param {number|string} [filters.maximum_budget] - Maximum price/budget in INR
 * @param {number|string} [filters.rooms] - Number of rooms/BHK count
 * @returns {Promise<Object>} Backend response: { success: true, count: number, properties: Array }
 */
export async function searchProperties(filters = {}) {
  const allowedParams = ['city', 'listing_type', 'minimum_budget', 'maximum_budget', 'rooms'];
  const params = new URLSearchParams();

  for (const key of allowedParams) {
    const value = filters[key];
    if (value !== undefined && value !== null && String(value).trim() !== '') {
      params.append(key, String(value).trim());
    }
  }

  const queryString = params.toString();
  const url = queryString ? `/api/properties?${queryString}` : '/api/properties';

  return await apiRequest(url, {
    method: 'GET'
  });
}

/**
 * Fetches comprehensive details for a single property by its ID.
 *
 * @param {string} propertyId - 24-character hexadecimal MongoDB ObjectId
 * @returns {Promise<Object>} Backend response: { success: true, property: Object }
 */
export async function getPropertyDetails(propertyId) {
  const cleanId = encodeURIComponent(String(propertyId).trim());
  return await apiRequest(`/api/properties/${cleanId}`, {
    method: 'GET'
  });
}

/**
 * Publishes a new property listing.
 * Requires an authenticated user with an Approved Agent profile.
 *
 * @param {Object} propertyData - Property specification payload
 * @param {string} propertyData.title - Descriptive property headline
 * @param {string} propertyData.property_type - Category ('Flat', 'House', 'Plot', etc.)
 * @param {string} propertyData.listing_type - Agreement ('Sale' or 'Rent')
 * @param {number} propertyData.area_sqft - Built-up area in square feet
 * @param {number} propertyData.price - Price or monthly rental in INR
 * @param {number} propertyData.rooms - Number of rooms
 * @param {string} [propertyData.description] - Detailed property description
 * @param {Object} [propertyData.location] - Structured location object
 * @returns {Promise<Object>} Backend response: { success: true, message: string, property_id: string }
 */
export async function createProperty(propertyData) {
  return await apiRequest('/api/agent/properties', {
    method: 'POST',
    body: propertyData
  });
}

/**
 * Fetches all property listings belonging to the authenticated Agent.
 * Requires an authenticated user with an Approved Agent profile.
 *
 * @returns {Promise<Object>} Backend response: { success: true, count: number, properties: Array }
 */
export async function getAgentProperties() {
  return await apiRequest('/api/agent/properties', {
    method: 'GET'
  });
}

/**
 * Updates the price and/or status of an existing property listing.
 * Requires the authenticated listing Agent or an Active Admin.
 *
 * @param {string} propertyId - Target property ObjectId
 * @param {Object} updateData - Update payload
 * @param {number} [updateData.new_price] - Revised price in INR
 * @param {string} [updateData.new_status] - New status ('Available', 'Under Contract', etc.)
 * @returns {Promise<Object>} Backend response: { success: true, message: string }
 */
export async function updatePropertyPrice(propertyId, updateData) {
  const cleanId = encodeURIComponent(String(propertyId).trim());
  return await apiRequest(`/api/properties/${cleanId}`, {
    method: 'PATCH',
    body: updateData
  });
}

/**
 * Marks an active property listing as Sold.
 * Requires the authenticated listing Agent or an Active Admin.
 *
 * @param {string} propertyId - Target property ObjectId
 * @returns {Promise<Object>} Backend response: { success: true, message: string }
 */
export async function markPropertySold(propertyId) {
  const cleanId = encodeURIComponent(String(propertyId).trim());
  return await apiRequest(`/api/properties/${cleanId}/sold`, {
    method: 'PATCH'
  });
}
