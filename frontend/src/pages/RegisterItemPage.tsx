import { useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { useCatalog } from '../api/catalog'
import { useAction, useLoad } from '../api/hooks'
import { itemsApi } from '../api/items'
import { pointsApi, usePoints } from '../api/points'
import { FeedbackLine } from '../components/FeedbackLine'
import { OptionSelect } from '../components/OptionSelect'
import { Page } from '../components/Page'

/** Registering a found item: the object, where and when it was found and the counter it goes
 * to. The questions only the owner can answer are written by the attendant, in the triage.
 *
 * `atCounter`: the staff registers what someone left at the counter without an account (flow
 * 4.1). The counter is one of the attendant's points, and the item is born in triage there. */
export function RegisterItemPage({ atCounter = false }: { atCounter?: boolean }) {
  const { categories, locations, colors } = useCatalog()
  const { points: allPoints, pointName } = usePoints()
  // no balcão, só os pontos onde o atendente trabalha (o admin recebe todos); a API confere (RN41)
  const myPoints = useLoad(atCounter ? pointsApi.mine : noPoints)
  const points = atCounter ? (myPoints.data ?? []) : allPoints
  const [categoryId, setCategoryId] = useState('')
  const [colorId, setColorId] = useState('')
  const [locationId, setLocationId] = useState('')
  const [pointId, setPointId] = useState('')
  const [foundDate, setFoundDate] = useState('')
  const [description, setDescription] = useState('')
  const [itemId, setItemId] = useState<number | null>(null)
  const send = useAction()

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    await send.run(async () => {
      const register = atCounter ? itemsApi.registerAtCounter : itemsApi.register
      const item = await register({
        // the selects hold text; the API wants numbers
        category_id: Number(categoryId),
        location_id: Number(locationId),
        color_id: Number(colorId),
        collection_point_id: Number(pointId),
        description,
        found_date: foundDate,
      })
      setItemId(item.id)
    })
  }

  if (itemId !== null && atCounter) {
    return (
      <Page title="Item registrado no balcão">
        <p className="ok">
          Item nº {itemId} registrado em {pointName(Number(pointId))} e já em triagem. Escreva as
          perguntas de verificação para ele entrar no mural.
        </p>
        <p>
          <Link to="/atendimento/triagem">Ir para a triagem</Link>
        </p>
      </Page>
    )
  }

  if (itemId !== null) {
    return (
      <Page title="Item registrado">
        <p className="ok">
          Item nº {itemId} registrado. Leve o objeto ao balcão de {pointName(Number(pointId))}: ele
          só aparece no mural depois que o atendente receber e escrever as perguntas de verificação.
        </p>
        <p>
          <Link to="/">Voltar ao mural</Link>
        </p>
      </Page>
    )
  }

  return (
    <Page
      title={atCounter ? 'Registrar no balcão' : 'Registrar item achado'}
      subtitle={
        atCounter
          ? 'Para o objeto que alguém deixou no balcão sem se cadastrar. Ele entra direto na triagem.'
          : undefined
      }
    >
      <form onSubmit={handleSubmit}>
        <OptionSelect label="Categoria" value={categoryId} options={categories.options} onChange={setCategoryId} />
        <OptionSelect label="Cor" value={colorId} options={colors.options} onChange={setColorId} />
        <OptionSelect label="Onde achou" value={locationId} options={locations.options} onChange={setLocationId} />
        <OptionSelect label={atCounter ? 'Balcão' : 'Ponto de coleta'} value={pointId} options={points} onChange={setPointId} />
        <label>
          Data em que achou
          <input type="date" required value={foundDate} onChange={(e) => setFoundDate(e.target.value)} />
        </label>
        <label>
          Descrição pública
          <textarea
            required
            maxLength={500}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />
        </label>
        {/* RN51: what identifies the owner stays with the attendant, never the public description */}
        <p className="muted">
          Todos vão ler esta descrição. Não coloque o que só o dono saberia (nome, número, marca
          escondida): o atendente confere o objeto e usa isso nas perguntas para o dono.
        </p>

        <FeedbackLine feedback={send.feedback} />
        <button type="submit" disabled={send.pending}>
          {send.pending ? 'Registrando…' : 'Registrar item'}
        </button>
      </form>
    </Page>
  )
}

// fora do balcão, a tela não pede os pontos do atendente; função de módulo, estável para o useLoad
async function noPoints() {
  return []
}
