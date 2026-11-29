import { useCallback, useState, type FormEvent } from 'react'
import { catalogApi, type CatalogList } from '../api/catalog'
import { useAction, useLoad } from '../api/hooks'
import type { CatalogEntry } from '../api/types'
import { FeedbackLine } from '../components/FeedbackLine'
import { LoadState, Page } from '../components/Page'

// RN52: o mural esconde a descrição dos documentos pelo nome desta categoria, então a API
// recusa (409) renomeá-la ou desativá-la
const DOCUMENTS = 'Documentos'

const LISTS: { list: CatalogList; title: string; label: string }[] = [
  { list: 'categories', title: 'Categorias', label: 'Nova categoria' },
  { list: 'locations', title: 'Locais', label: 'Novo local' },
  { list: 'colors', title: 'Cores', label: 'Nova cor' },
]

/** As listas fixas que o registro do item e o relato de perda usam (escopo §8). Nada é apagado: uma
 * entrada desativada some dos formulários e continua nos itens e relatos que já a usam. */
export function AdminCatalogPage() {
  return (
    <Page
      title="Catálogo"
      subtitle="Categorias, locais e cores que o registro do item e o relato de perda oferecem. Desativar tira a opção dos formulários sem mexer nos itens antigos."
    >
      {LISTS.map((props) => (
        <CatalogSection key={props.list} {...props} />
      ))}
    </Page>
  )
}

function CatalogSection({ list, title, label }: { list: CatalogList; title: string; label: string }) {
  const load = useCallback(() => catalogApi.list(list), [list])
  const entries = useLoad(load)
  const [name, setName] = useState('')
  const action = useAction()

  async function handleCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const created = await action.run(
      () => catalogApi.create(list, name),
      `${name.trim()} entrou na lista.`,
    )
    if (!created) return
    setName('')
    entries.reload()
  }

  async function rename(entry: CatalogEntry, newName: string) {
    const done = await action.run(
      () => catalogApi.update(list, entry.id, { name: newName }),
      `${entry.name} agora se chama ${newName.trim()}.`,
    )
    if (done) entries.reload()
  }

  async function toggle(entry: CatalogEntry) {
    const done = await action.run(
      () => catalogApi.update(list, entry.id, { active: !entry.active }),
      entry.active ? `${entry.name} saiu dos formulários.` : `${entry.name} voltou aos formulários.`,
    )
    if (done) entries.reload()
  }

  return (
    <section className="card">
      <h2>{title}</h2>
      <form className="inline" onSubmit={handleCreate}>
        <input
          aria-label={label}
          placeholder={label}
          value={name}
          maxLength={120}
          onChange={(e) => setName(e.target.value)}
          required
        />
        <button type="submit" disabled={action.pending}>
          Adicionar
        </button>
      </form>
      <FeedbackLine feedback={action.feedback} />
      <LoadState loading={entries.loading && !entries.data} error={entries.error} />
      {entries.data && (
        <table>
          <tbody>
            {entries.data.map((entry) => (
              <EntryRow
                // o nome na chave recomeça o campo quando a lista volta com o nome novo
                key={`${entry.id}-${entry.name}`}
                entry={entry}
                locked={list === 'categories' && entry.name === DOCUMENTS}
                pending={action.pending}
                onRename={(newName) => rename(entry, newName)}
                onToggle={() => toggle(entry)}
              />
            ))}
          </tbody>
        </table>
      )}
    </section>
  )
}

function EntryRow({
  entry,
  locked,
  pending,
  onRename,
  onToggle,
}: {
  entry: CatalogEntry
  locked: boolean
  pending: boolean
  onRename: (name: string) => void
  onToggle: () => void
}) {
  const [name, setName] = useState(entry.name)
  const changed = name.trim() !== '' && name.trim() !== entry.name

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (changed) onRename(name)
  }

  return (
    <tr>
      <td>
        <form className="inline" onSubmit={handleSubmit}>
          <input
            aria-label={`Nome de ${entry.name}`}
            value={name}
            maxLength={120}
            readOnly={locked}
            onChange={(e) => setName(e.target.value)}
            required
          />
          {changed && (
            <button type="submit" disabled={pending}>
              Salvar
            </button>
          )}
        </form>
        {locked && (
          <span className="muted">Fixa: o mural esconde a descrição dos documentos por ela.</span>
        )}
        {!entry.active && <span className="muted">Desativada: fora dos formulários.</span>}
      </td>
      <td>
        {!locked && (
          <button
            type="button"
            disabled={pending}
            aria-label={`${entry.active ? 'Desativar' : 'Reativar'} ${entry.name}`}
            onClick={onToggle}
          >
            {entry.active ? 'Desativar' : 'Reativar'}
          </button>
        )}
      </td>
    </tr>
  )
}
