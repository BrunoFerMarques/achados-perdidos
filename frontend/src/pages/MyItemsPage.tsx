import { Link } from 'react-router'
import { useCatalog } from '../api/catalog'
import { useAction, useLoad } from '../api/hooks'
import { itemsApi } from '../api/items'
import { usePoints } from '../api/points'
import type { MyItem } from '../api/types'
import { FeedbackLine } from '../components/FeedbackLine'
import { Empty, LoadState, Page } from '../components/Page'
import { formatDate, ITEM_STATUS } from '../labels'

/** What the logged-in person registered, and the status of each item. Never who claimed it
 * (RN53). While an item was not taken to a counter, the finder may cancel it (RN01). */
export function MyItemsPage() {
  const { data: items, error, loading, reload } = useLoad(itemsApi.mine)
  const { categories } = useCatalog()
  const { pointName } = usePoints()
  const action = useAction()

  async function cancel(item: MyItem) {
    // cancelar não tem volta: o item vira "Registro cancelado" para sempre
    if (!window.confirm(`Cancelar o registro do item nº ${item.id}? Não dá para desfazer.`)) return
    await action.run(() => itemsApi.cancel(item.id), `Registro do item nº ${item.id} cancelado.`)
    // dando certo ou não (o balcão pode ter recebido antes, 409), a lista mostra o status de agora
    reload()
  }

  return (
    <Page title="Meus itens" subtitle="O que você achou e registrou, do mais novo para o mais antigo.">
      <FeedbackLine feedback={action.feedback} />
      <LoadState loading={loading && !items} error={error} />
      {items?.length === 0 && (
        <Empty>
          Você ainda não registrou nenhum item. <Link to="/itens/novo">Registrar item</Link>
        </Empty>
      )}
      <ul className="grid">
        {items?.map((item) => (
          <li key={item.id} className="card">
            <span className="chip">{categories.nameOf(item.category_id)}</span>
            <strong>{item.description}</strong>
            <span>{ITEM_STATUS[item.status]}</span>
            <span className="muted">
              Item nº {item.id} · achado em {formatDate(item.found_date)}
            </span>
            <span className="muted">Ponto de coleta: {pointName(item.collection_point_id)}</span>
            {/* só antes do balcão: depois, o objeto já está com o ponto de coleta */}
            {item.status === 'registrado' && (
              <button
                type="button"
                disabled={action.pending}
                aria-label={`Cancelar o registro do item nº ${item.id}`}
                onClick={() => cancel(item)}
              >
                Cancelar registro
              </button>
            )}
          </li>
        ))}
      </ul>
    </Page>
  )
}
