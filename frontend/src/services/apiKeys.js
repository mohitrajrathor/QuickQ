import api from './api'

export const apiKeyService = {
  list: (chatbotId) => api.get(`/chatbots/${chatbotId}/keys`).then((r) => r.data),
  create: (chatbotId, keyName) => api.post(`/chatbots/${chatbotId}/keys`, { key_name: keyName }).then((r) => r.data),
  revoke: (chatbotId, keyId) => api.delete(`/chatbots/${chatbotId}/keys/${keyId}`),
}
