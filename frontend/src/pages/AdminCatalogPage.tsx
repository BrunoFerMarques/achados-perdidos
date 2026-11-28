import { useState, type FormEvent } from 'react'
import { catalogAdminApi, catalogApi, type CatalogKind } from '../api/catalog'
import { useAction, useLoad } from '../api/hooks'
import type { Option } from '../api/types'
import { FeedbackLine } from '../components/FeedbackLine'
import { LoadState, Page } from '../components/Page'

// as três listas, com o nome que a tela mostra e a rota que carrega cada uma
const LISTS: { kind: CatalogKind; title: string; load: () => Promise<Option[]> }[] = [
  { kind: 'categories', title: 'Categorias', load: catalogApi.categories },
  { kind: 'locations', title: 'Locais', load: catalogApi.locations },
  { kind: 'colors', title: 'Cores', load: catalogApi.colors },
]

// RN52: o mural esconde os documentos pelo nome desta categoria, e a API recusa renomeá-la
const PROTECTED = 'Documentos'

/** As listas fixas dos formulários e filtros. O admin acrescenta e renomeia; não há exclusão,
 * porque itens e relatos apontam para as entradas. */
export function AdminCatalogPage() {
  return (
    <Page
      title="Listas"
      subtitle="Categorias, locais e cores que aparecem nos formulários e nos filtros do mural."
    >
      {LISTS.map((list) => (
        <CatalogList key={list.kind} {...list} />
      ))}
    </Page>
  )
}

function CatalogList({
  kind,
  title,
  load,
}: {
  kind: CatalogKind
  title: string
  load: () => Promise<Option[]>
}) {
  const entries = useLoad(load)
  const [name, setName] = useState('')
  const create = useAction()

  async function handleCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const done = await create.run(
      () => catalogAdminApi.create(kind, name),
      `${name.trim()} acrescentado.`,
    )
    if (!done) return
    setName('')
    entries.reload()
  }

  return (
    <section className="card">
      <h2>{title}</h2>
      <LoadState loading={entries.loading && !entries.data} error={entries.error} />
      {entries.data && (
        <table>
          <tbody>
            {entries.data.map((entry) => (
              <EntryRow key={entry.id} kind={kind} entry={entry} onRenamed={entries.reload} />
            ))}
          </tbody>
        </table>
      )}
      <form className="inline" onSubmit={handleCreate}>
        <input
          aria-label={`Novo nome em ${title}`}
          placeholder="Novo nome"
          maxLength={80}
          value={name}
          onChange={(e) => setName(e.target.value)}
          required
        />
        <button type="submit" disabled={create.pending}>
          {create.pending ? 'Acrescentando…' : 'Acrescentar'}
        </button>
      </form>
      <FeedbackLine feedback={create.feedback} />
    </section>
  )
}

/** Uma entrada: o nome, e um campo para trocá-lo quando o admin clica em Renomear. */
function EntryRow({
  kind,
  entry,
  onRenamed,
}: {
  kind: CatalogKind
  entry: Option
  onRenamed: () => void
}) {
  const [editing, setEditing] = useState(false)
  const [name, setName] = useState(entry.name)
  const action = useAction()
  const locked = kind === 'categories' && entry.name === PROTECTED

  async function handleRename(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const done = await action.run(() => catalogAdminApi.rename(kind, entry.id, name))
    if (!done) return
    setEditing(false)
    onRenamed()
  }

  if (editing) {
    return (
      <tr>
        <td colSpan={2}>
          <form className="inline" onSubmit={handleRename}>
            <input
              aria-label={`Novo nome para ${entry.name}`}
              maxLength={80}
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
            />
            <button type="submit" disabled={action.pending}>
              Salvar
            </button>
            <button type="button" onClick={() => setEditing(false)}>
              Cancelar
            </button>
          </form>
          <FeedbackLine feedback={action.feedback} />
        </td>
      </tr>
    )
  }

  return (
    <tr>
      <td>{entry.name}</td>
      <td>
        {locked ? (
          <span className="muted">O mural esconde os documentos por esta categoria</span>
        ) : (
          <button
            type="button"
            aria-label={`Renomear ${entry.name}`}
            onClick={() => {
              setName(entry.name)
              setEditing(true)
            }}
          >
            Renomear
          </button>
        )}
      </td>
    </tr>
  )
}
