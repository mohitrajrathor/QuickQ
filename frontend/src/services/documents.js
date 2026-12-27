import api from './api'

export const documentService = {
  list: (chatbotId) => api.get(`/chatbots/${chatbotId}/documents`).then((r) => r.data),
  get: (chatbotId, docId) => api.get(`/chatbots/${chatbotId}/documents/${docId}`).then((r) => r.data),
  /** Upload a file with progress callback (0-100). */
  upload: (chatbotId, file, { onProgress, signal } = {}) => {
    const form = new FormData()
    form.append('file', file)
    return api
      .post(`/chatbots/${chatbotId}/documents`, form, {
        headers: { 'Content-Type': 'multipart/form-data' },
        timeout: 0,
        signal,
        onUploadProgress: (e) => {
          if (onProgress && e.total) onProgress(Math.round((e.loaded / e.total) * 100))
        },
      })
      .then((r) => r.data)
  },
  ingestUrl: (chatbotId, url) => {
    const form = new FormData()
    form.append('source_url', url)
    return api
      .post(`/chatbots/${chatbotId}/documents`, form, { headers: { 'Content-Type': 'multipart/form-data' } })
      .then((r) => r.data)
  },
  remove: (chatbotId, docId) => api.delete(`/chatbots/${chatbotId}/documents/${docId}`),
}
