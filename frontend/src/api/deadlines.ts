import { api, post } from './client'
import type { DeadlineRun } from './types'

// os prazos automáticos já rodam sozinhos na API; o admin pode rodar na hora
export const deadlinesApi = {
  run: () => api<DeadlineRun>('/v1/deadlines/run', post()),
}
