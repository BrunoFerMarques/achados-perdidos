import { useLoad } from './hooks'
import { api, patch, post } from './client'
import type { CatalogEntry, CatalogEntryUpdate } from './types'

/** As três listas fixas, pelo caminho delas na API. */
export type CatalogList = 'categories' | 'locations' | 'colors'

export const catalogApi = {
  // público, com as desativadas: as telas ainda mostram o nome delas nos itens antigos
  list: (list: CatalogList) => api<CatalogEntry[]>(`/v1/${list}`),
  categories: () => catalogApi.list('categories'),
  locations: () => catalogApi.list('locations'),
  colors: () => catalogApi.list('colors'),

  // só o admin (escopo §8)
  create: (list: CatalogList, name: string) =>
    api<CatalogEntry>(`/v1/${list}`, post({ name })),
  update: (list: CatalogList, id: number, data: CatalogEntryUpdate) =>
    api<CatalogEntry>(`/v1/${list}/${id}`, patch(data)),
}

/** Uma lista: `options` traz todas, para dar o nome de um id, e `choices` só as ativas, que são
 * as que um formulário oferece (a API recusa uma desativada com 422). */
function useOptions(load: () => Promise<CatalogEntry[]>) {
  const { data } = useLoad(load)
  const options = data ?? []
  const choices = options.filter((option) => option.active)
  const nameOf = (id: number) => options.find((option) => option.id === id)?.name ?? ''
  return { options, choices, nameOf }
}

/** The three lists, each loaded once when the screen opens. */
export function useCatalog() {
  const categories = useOptions(catalogApi.categories)
  const locations = useOptions(catalogApi.locations)
  const colors = useOptions(catalogApi.colors)
  return { categories, locations, colors }
}
