/**
 * EstateOne GridFS Image Operations Module
 *
 * Client-side module for uploading, referencing, and deleting property
 * images stored in MongoDB GridFS via EstateOne Flask JSON APIs.
 */

import { apiRequest } from './api.js';

/**
 * Uploads one or more image files for a specific property listing.
 * Requires an authenticated listing Agent or an active Admin.
 *
 * @param {string} propertyId - 24-character hexadecimal MongoDB ObjectId
 * @param {FileList|Array<File>|File} files - Image file(s) to upload (maximum 5 images, max 2 MB each)
 * @returns {Promise<Object>} Backend response: { success: true, message: string, uploaded: Array }
 */
export async function uploadPropertyImages(propertyId, files) {
  const cleanPropertyId = encodeURIComponent(String(propertyId).trim());
  const formData = new FormData();

  const fileList = Array.isArray(files) || (typeof FileList !== 'undefined' && files instanceof FileList)
    ? Array.from(files)
    : [files];

  for (const file of fileList) {
    formData.append('images', file);
  }

  return await apiRequest(`/api/properties/${cleanPropertyId}/images`, {
    method: 'POST',
    body: formData
  });
}

/**
 * Constructs the public retrieval URL for an image stored in MongoDB GridFS.
 *
 * @param {string} fileId - 24-character hexadecimal GridFS file ObjectId
 * @returns {string} Relative URL to stream the image (e.g. '/api/images/6afc688...')
 */
export function getImageUrl(fileId) {
  const cleanFileId = encodeURIComponent(String(fileId).trim());
  return `/api/images/${cleanFileId}`;
}

/**
 * Deletes a specific image from GridFS and removes its reference from the property.
 * Requires an authenticated listing Agent or an active Admin.
 *
 * @param {string} propertyId - 24-character hexadecimal property ObjectId
 * @param {string} fileId - 24-character hexadecimal GridFS file ObjectId
 * @returns {Promise<Object>} Backend response: { success: true, message: string }
 */
export async function deletePropertyImage(propertyId, fileId) {
  const cleanPropertyId = encodeURIComponent(String(propertyId).trim());
  const cleanFileId = encodeURIComponent(String(fileId).trim());

  return await apiRequest(`/api/properties/${cleanPropertyId}/images/${cleanFileId}`, {
    method: 'DELETE'
  });
}
