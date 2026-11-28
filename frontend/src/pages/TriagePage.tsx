import { useState, type FormEvent } from 'react'
import { useCatalog } from '../api/catalog'
import { useAction, useLoad, type Feedback } from '../api/hooks'
import { triageApi } from '../api/items'
import { usePoints } from '../api/points'
import type { QuestionInput, RegisteredItem } from '../api/types'
import { FeedbackLine } from '../components/FeedbackLine'
import { Empty, LoadState, Page } from '../components/Page'
import { formatDate } from '../labels'

// RN20: de 2 a 5 perguntas de verificação (fora disso a API responde 422)
const MIN_QUESTIONS = 2
const MAX_QUESTIONS = 5
const emptyQuestion: QuestionInput = { question: '', answer: '' }

/** Triagem: o objeto já está no ponto, e o atendente, com ele na mão, escreve as perguntas que
 * só o dono saberia responder. Com elas, o item entra no mural. A fila traz os itens dos pontos
 * do atendente; a API confere de novo (RN41). */
export function TriagePage() {
  const queue = useLoad(triageApi.list)
  const { categories, locations, colors } = useCatalog()
  const { pointName } = usePoints()
  const [done, setDone] = useState<Feedback | null>(null)

  function published(item: RegisteredItem) {
    setDone({ ok: true, text: `Item nº ${item.id} publicado no mural.` })
    queue.reload()
  }

  return (
    <Page title="Triagem">
      <FeedbackLine feedback={done} />
      <LoadState loading={queue.loading} error={queue.error} />
      {queue.data?.length === 0 && <Empty>Nenhum item esperando as perguntas.</Empty>}
      {queue.data?.map((item) => (
        <TriageCard
          key={item.id}
          item={item}
          details={[
            categories.nameOf(item.category_id),
            colors.nameOf(item.color_id),
            `achado em ${locations.nameOf(item.location_id)}`,
            formatDate(item.found_date),
            `guardado em ${pointName(item.collection_point_id)}`,
          ].join(' · ')}
          onDone={() => published(item)}
          onFailed={queue.reload}
        />
      ))}
    </Page>
  )
}

function TriageCard({
  item,
  details,
  onDone,
  onFailed,
}: {
  item: RegisteredItem
  details: string
  onDone: () => void
  onFailed: () => void
}) {
  const [questions, setQuestions] = useState([emptyQuestion, emptyQuestion])
  const send = useAction()

  // uma lista nova com um campo de uma pergunta trocado; as outras ficam como estavam
  function updateQuestion(index: number, field: keyof QuestionInput, value: string) {
    setQuestions(questions.map((q, i) => (i === index ? { ...q, [field]: value } : q)))
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const ok = await send.run(() => triageApi.publish(item.id, { questions }))
    if (ok) onDone()
    // outro atendente pode ter publicado antes (409): a fila recarrega e tira o cartão. O que foi
    // digitado nos outros cartões fica, porque a key de cada um é o id do item
    else onFailed()
  }

  return (
    <form className="card" onSubmit={handleSubmit}>
      <h2>Item nº {item.id}</h2>
      <p>{details}</p>
      <p>{item.description}</p>
      {/* RN52: num documento, o nome que está nele vira uma pergunta, nunca a descrição */}
      <p className="muted">
        Pergunte o que só o dono saberia e não está na descrição: marca escondida, conteúdo,
        adesivo, número de série. Num documento, pergunte o nome que está nele.
      </p>
      {questions.map((q, index) => (
        <fieldset key={index}>
          <legend>Pergunta {index + 1}</legend>
          <label>
            Pergunta
            <input
              type="text"
              required
              maxLength={500}
              value={q.question}
              onChange={(e) => updateQuestion(index, 'question', e.target.value)}
            />
          </label>
          <label>
            Resposta esperada
            <input
              type="text"
              required
              maxLength={500}
              value={q.answer}
              onChange={(e) => updateQuestion(index, 'answer', e.target.value)}
            />
          </label>
          <button
            type="button"
            disabled={questions.length <= MIN_QUESTIONS}
            onClick={() => setQuestions(questions.filter((_, i) => i !== index))}
          >
            Remover
          </button>
        </fieldset>
      ))}
      <button
        type="button"
        disabled={questions.length >= MAX_QUESTIONS}
        onClick={() => setQuestions([...questions, emptyQuestion])}
      >
        Adicionar pergunta
      </button>
      <FeedbackLine feedback={send.feedback} />
      <button
        type="submit"
        disabled={send.pending}
        aria-label={`Publicar o item nº ${item.id} no mural`}
      >
        {send.pending ? 'Publicando…' : 'Publicar no mural'}
      </button>
    </form>
  )
}
