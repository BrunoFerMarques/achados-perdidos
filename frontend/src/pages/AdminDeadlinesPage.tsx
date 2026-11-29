import { useState } from 'react'
import { deadlinesApi } from '../api/deadlines'
import { useAction } from '../api/hooks'
import type { DeadlineRun } from '../api/types'
import { FeedbackLine } from '../components/FeedbackLine'
import { Page } from '../components/Page'

// cada prazo, na ordem em que a API aplica, com o número que a rodada devolve
const DEADLINES: { rule: string; text: string; count: keyof DeadlineRun }[] = [
  {
    rule: 'RN03',
    text: 'Item registrado há 7 dias e nunca levado ao balcão: o registro é cancelado.',
    count: 'cancelled_items',
  },
  {
    rule: 'RN04',
    text: 'Item há 60 dias no ponto desde o recebimento, sem reivindicação pendente: expira e vai para a destinação.',
    count: 'expired_items',
  },
  {
    rule: 'RN44',
    text: 'Reivindicação aprovada há 5 dias e não retirada: expira, e o item volta para o mural.',
    count: 'expired_claims',
  },
  {
    rule: 'RN33',
    text: 'Relato de perda ativo há 60 dias: expira.',
    count: 'expired_reports',
  },
]

/** Os prazos automáticos. A API já roda sozinha quando sobe e a cada 15 minutos; aqui o admin
 * roda na hora e vê quanto cada prazo mudou. */
export function AdminDeadlinesPage() {
  const action = useAction()
  const [run, setRun] = useState<DeadlineRun | null>(null)

  async function runNow() {
    setRun(null)
    await action.run(async () => setRun(await deadlinesApi.run()), 'Prazos conferidos agora.')
  }

  return (
    <Page
      title="Prazos automáticos"
      subtitle="Rodam sozinhos quando a API sobe e a cada 15 minutos. Rodar de novo não muda o que já venceu."
    >
      <table>
        <thead>
          <tr>
            <th>Regra</th>
            <th>O que vence</th>
            {run && <th>Nesta rodada</th>}
          </tr>
        </thead>
        <tbody>
          {DEADLINES.map((deadline) => (
            <tr key={deadline.rule}>
              <td>{deadline.rule}</td>
              <td>{deadline.text}</td>
              {run && <td>{run[deadline.count]}</td>}
            </tr>
          ))}
        </tbody>
      </table>
      <FeedbackLine feedback={action.feedback} />
      <button type="button" disabled={action.pending} onClick={runNow}>
        {action.pending ? 'Rodando…' : 'Rodar prazos agora'}
      </button>
    </Page>
  )
}
