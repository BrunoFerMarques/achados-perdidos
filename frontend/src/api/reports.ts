import { api } from './client'
import type { Report } from './types'

// só o admin (scope §13)
export const reportsApi = {
  summary: () => api<Report>('/v1/reports'),
}
