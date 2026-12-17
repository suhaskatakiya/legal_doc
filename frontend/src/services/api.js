import axios from 'axios'

const TOKEN_KEY = 'lexguard_access_token'
const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/+$/, '')

let unauthorizedHandler = null

export function setUnauthorizedHandler(fn) {
  unauthorizedHandler = fn
}

export const tokenStorage = {
  get() {
    try {
      return window.sessionStorage.getItem(TOKEN_KEY)
    } catch {
      return null
    }
  },
  set(token) {
    try {
      if (token) {
        window.sessionStorage.setItem(TOKEN_KEY, token)
      }
    } catch {
      // Ignore storage failures in restricted contexts
    }
  },
  clear() {
    try {
      window.sessionStorage.removeItem(TOKEN_KEY)
    } catch {
      // Ignore
    }
  },
}

export function extractErrorMessage(err, fallback = 'An unexpected error occurred.') {
  const data = err?.response?.data
  if (typeof data?.detail === 'string' && data.detail.trim()) {
    return data.detail
  }
  if (Array.isArray(data?.detail) && data.detail.length > 0) {
    return data.detail
      .map((item) => {
        const loc = Array.isArray(item.loc) ? item.loc.slice(1).join('.') : ''
        return loc ? `${loc}: ${item.msg}` : item.msg
      })
      .join('; ')
  }
  if (typeof err?.message === 'string' && err.message.trim()) {
    return err.message
  }
  return fallback
}

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 120000,
})

apiClient.interceptors.request.use((config) => {
  const token = tokenStorage.get()
  if (token) {
    config.headers = config.headers || {}
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    const status = error?.response?.status
    const url = error?.config?.url || ''
    const isAuthCredentialEndpoint =
      url.includes('/api/v1/auth/login') ||
      url.includes('/api/v1/auth/register') ||
      url.includes('/api/v1/auth/change-password')

    if (status === 401 && !isAuthCredentialEndpoint) {
      tokenStorage.clear()
      if (typeof unauthorizedHandler === 'function') {
        unauthorizedHandler()
      }
    }
    return Promise.reject(error)
  },
)

export const systemApi = {
  async health() {
    const { data } = await apiClient.get('/health')
    return data
  },
}

export const authApi = {
  async register({ email, password, fullName }) {
    const { data } = await apiClient.post('/api/v1/auth/register', {
      email,
      password,
      full_name: fullName || '',
    })
    return data
  },
  async login({ email, password }) {
    const { data } = await apiClient.post('/api/v1/auth/login', {
      email,
      password,
    })
    return data
  },
  async me() {
    const { data } = await apiClient.get('/api/v1/auth/me')
    return data
  },
  async updateProfile({ fullName }) {
    const { data } = await apiClient.patch('/api/v1/auth/me', {
      full_name: fullName,
    })
    return data
  },
  async changePassword({ currentPassword, newPassword }) {
    const { data } = await apiClient.post('/api/v1/auth/change-password', {
      current_password: currentPassword,
      new_password: newPassword,
    })
    return data
  },
}

export const documentsApi = {
  async list() {
    const { data } = await apiClient.get('/api/v1/documents')
    return data
  },
  async get(documentId) {
    const { data } = await apiClient.get(`/api/v1/documents/${encodeURIComponent(documentId)}`)
    return data
  },
  async upload(file, { replaceExisting = false, onUploadProgress } = {}) {
    const formData = new FormData()
    formData.append('file', file)
    const { data } = await apiClient.post(
      `/api/v1/documents/upload?replace_existing=${replaceExisting ? 'true' : 'false'}`,
      formData,
      {
        headers: { 'Content-Type': 'multipart/form-data' },
        onUploadProgress,
      },
    )
    return data
  },
  async delete(documentId) {
    const { data } = await apiClient.delete(`/api/v1/documents/${encodeURIComponent(documentId)}`)
    return data
  },
  async getChunks(documentId) {
    const { data } = await apiClient.get(
      `/api/v1/documents/${encodeURIComponent(documentId)}/chunks`,
    )
    return data
  },
  async fetchFileBlob(documentId, { download = false } = {}) {
    const response = await apiClient.get(
      `/api/v1/documents/${encodeURIComponent(documentId)}/download?download=${download ? 'true' : 'false'}`,
      { responseType: 'blob' },
    )
    return response.data
  },
  async listJobs() {
    const { data } = await apiClient.get('/api/v1/documents/jobs')
    return data
  },
  async getJob(jobId) {
    const { data } = await apiClient.get(`/api/v1/documents/jobs/${encodeURIComponent(jobId)}`)
    return data
  },
}

export const chatApi = {
  async createConversation({ title = null, documentIds = null } = {}) {
    const payload = {}
    if (title) payload.title = title
    if (Array.isArray(documentIds) && documentIds.length > 0) {
      payload.document_ids = documentIds
    }
    const { data } = await apiClient.post('/api/v1/chat/conversations', payload)
    return data
  },
  async listConversations() {
    const { data } = await apiClient.get('/api/v1/chat/conversations')
    return data
  },
  async getConversation(conversationId) {
    const { data } = await apiClient.get(
      `/api/v1/chat/conversations/${encodeURIComponent(conversationId)}`,
    )
    return data
  },
  async renameConversation(conversationId, title) {
    const { data } = await apiClient.patch(
      `/api/v1/chat/conversations/${encodeURIComponent(conversationId)}`,
      { title },
    )
    return data
  },
  async deleteConversation(conversationId) {
    const { data } = await apiClient.delete(
      `/api/v1/chat/conversations/${encodeURIComponent(conversationId)}`,
    )
    return data
  },
  async ask({ question, conversationId = null, documentIds = null, topK = null }) {
    const payload = { question }
    if (conversationId) payload.conversation_id = conversationId
    if (Array.isArray(documentIds) && documentIds.length > 0) {
      payload.document_ids = documentIds
    }
    if (topK) payload.top_k = topK
    const { data } = await apiClient.post('/api/v1/chat/ask', payload)
    return data
  },
}

export const analysisApi = {
  async getAnalysis(documentId) {
    const { data } = await apiClient.get(`/api/v1/analysis/${encodeURIComponent(documentId)}`)
    return data
  },
  async getHistory(documentId) {
    const { data } = await apiClient.get(
      `/api/v1/analysis/${encodeURIComponent(documentId)}/history`,
    )
    return data
  },
  async extractClauses(documentId, { forceRefresh = false } = {}) {
    const { data } = await apiClient.post(
      `/api/v1/analysis/${encodeURIComponent(documentId)}/clauses?force_refresh=${forceRefresh ? 'true' : 'false'}`,
    )
    return data
  },
  async analyzeRisks(documentId, { forceRefresh = false } = {}) {
    const { data } = await apiClient.post(
      `/api/v1/analysis/${encodeURIComponent(documentId)}/risks?force_refresh=${forceRefresh ? 'true' : 'false'}`,
    )
    return data
  },
  async runFullAnalysis(documentId, { forceRefresh = false } = {}) {
    const { data } = await apiClient.post(
      `/api/v1/analysis/${encodeURIComponent(documentId)}/run?force_refresh=${forceRefresh ? 'true' : 'false'}`,
    )
    return data
  },
  async deleteAnalysis(documentId) {
    const { data } = await apiClient.delete(`/api/v1/analysis/${encodeURIComponent(documentId)}`)
    return data
  },
}

export const comparisonsApi = {
  async compare({ documentAId, documentBId }) {
    const { data } = await apiClient.post('/api/v1/comparisons/compare', {
      document_a_id: documentAId,
      document_b_id: documentBId,
    })
    return data
  },
  async list() {
    const { data } = await apiClient.get('/api/v1/comparisons')
    return data
  },
  async get(comparisonId) {
    const { data } = await apiClient.get(
      `/api/v1/comparisons/${encodeURIComponent(comparisonId)}`,
    )
    return data
  },
  async delete(comparisonId) {
    const { data } = await apiClient.delete(
      `/api/v1/comparisons/${encodeURIComponent(comparisonId)}`,
    )
    return data
  },
}

export const reportsApi = {
  async generate(
    documentId,
    {
      includeClauses = true,
      includeRisks = true,
      comparisonId = null,
      forceRefreshAnalysis = false,
    } = {},
  ) {
    const payload = {
      include_clauses: includeClauses,
      include_risks: includeRisks,
      force_refresh_analysis: forceRefreshAnalysis,
    }
    if (comparisonId) payload.comparison_id = comparisonId
    const { data } = await apiClient.post(
      `/api/v1/reports/generate/${encodeURIComponent(documentId)}`,
      payload,
    )
    return data
  },
  async list() {
    const { data } = await apiClient.get('/api/v1/reports')
    return data
  },
  async get(reportId) {
    const { data } = await apiClient.get(`/api/v1/reports/${encodeURIComponent(reportId)}`)
    return data
  },
  async downloadBlob(reportId) {
    const response = await apiClient.get(
      `/api/v1/reports/${encodeURIComponent(reportId)}/download`,
      { responseType: 'blob' },
    )
    return response.data
  },
  async delete(reportId) {
    const { data } = await apiClient.delete(`/api/v1/reports/${encodeURIComponent(reportId)}`)
    return data
  },
}

export function triggerBlobDownload(blob, filename) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
