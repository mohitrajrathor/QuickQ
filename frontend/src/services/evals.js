import api from './api'

export const evalService = {
  list: (chatbotId) => api.get(`/chatbots/${chatbotId}/eval`).then((r) => r.data),
  get: (chatbotId, runId) => api.get(`/chatbots/${chatbotId}/eval/${runId}`).then((r) => r.data),
  create: (chatbotId, file, mode) => {
    const form = new FormData()
    form.append('file', file)
    if (mode) form.append('mode', mode)
    return api
      .post(`/chatbots/${chatbotId}/eval`, form, { headers: { 'Content-Type': 'multipart/form-data' } })
      .then((r) => r.data)
  },
  resume: (chatbotId, runId) => api.post(`/chatbots/${chatbotId}/eval/${runId}/resume`).then((r) => r.data),
}
