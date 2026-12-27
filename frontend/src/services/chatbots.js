import api from './api'

export const chatbotService = {
  list: () => api.get('/chatbots').then((r) => r.data),
  get: (id) => api.get(`/chatbots/${id}`).then((r) => r.data),
  create: (payload) => api.post('/chatbots', payload).then((r) => r.data),
  update: (id, payload) => api.put(`/chatbots/${id}`, payload).then((r) => r.data),
  remove: (id) => api.delete(`/chatbots/${id}`),
}
