import { useCatalog } from '../api/catalog'
import { useAction, useLoad } from '../api/hooks'
import { disposalApi } from '../api/items'
import { usePoints } from '../api/points'
import type { RegisteredItem } from '../api/types'
import { FeedbackLine } from '../components/FeedbackLine'
import { Empty, LoadState, Page } from '../components/Page'
import { formatDate } from '../labels'

/** Destinação: os itens que ficaram 60 dias no ponto sem dono (RN04) e esperam ser doados ou
 * descartados. A fila traz os itens dos pontos do atendente; a API confere de novo (RN41). */
export function DisposalPage() {
  const queue = useLoad(disposalApi.list)
  const { categories } = useCatalog()
  const { pointName } = usePoints()
  const action = useAction()

  async function dispose(item: RegisteredItem) {
    await action.run(
      () => disposalApi.dispose(item.id),
      `Item nº ${item.id} marcado como doado ou descartado.`,
    )
    // dando certo ou não (outro atendente pode ter feito antes), a fila mostra o que vale agora
    queue.reload()
  }

  return (
    <Page
      title="Destinação"
      subtitle="Itens com o prazo de guarda vencido (60 dias), esperando doação ou descarte."
    >
      <FeedbackLine feedback={action.feedback} />
      <LoadState loading={queue.loading && !queue.data} error={queue.error} />
      {queue.data?.length === 0 && <Empty>Nenhum item esperando destinação nos seus pontos.</Empty>}
      {queue.data && queue.data.length > 0 && (
        <table>
          <thead>
            <tr>
              <th>Item</th>
              <th>Ponto</th>
              <th>Ação</th>
            </tr>
          </thead>
          <tbody>
            {queue.data.map((item) => (
              <tr key={item.id}>
                <td>
                  nº {item.id}: {item.description}
                  <br />
                  <span className="muted">
                    {categories.nameOf(item.category_id)} · achado em {formatDate(item.found_date)}
                  </span>
                </td>
                <td>{pointName(item.collection_point_id)}</td>
                <td>
                  <button
                    type="button"
                    disabled={action.pending}
                    aria-label={`Marcar o item nº ${item.id} como doado ou descartado`}
                    onClick={() => dispose(item)}
                  >
                    Doado ou descartado
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Page>
  )
}
