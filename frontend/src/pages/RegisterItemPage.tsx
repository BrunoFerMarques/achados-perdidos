import { useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { useCatalog } from '../api/catalog'
import { useAction } from '../api/hooks'
import { itemsApi } from '../api/items'
import { usePoints } from '../api/points'
import type { Option } from '../api/types'
import { FeedbackLine } from '../components/FeedbackLine'
import { Page } from '../components/Page'

/** One required list field: the first entry is empty, so the browser asks to choose one. */
function OptionSelect(props: {
  label: string
  value: string
  options: Option[]
  onChange: (value: string) => void
}) {
  return (
    <label>
      {props.label}
      <select required value={props.value} onChange={(e) => props.onChange(e.target.value)}>
        <option value="">Escolha…</option>
        {props.options.map((option) => (
          <option key={option.id} value={option.id}>
            {option.name}
          </option>
        ))}
      </select>
    </label>
  )
}

/** Registering a found item: the object, where and when it was found and the counter it goes
 * to. The questions only the owner can answer are written by the attendant, in the triage. */
export function RegisterItemPage() {
  const { categories, locations, colors } = useCatalog()
  const { points, pointName } = usePoints()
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
      const item = await itemsApi.register({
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
    <Page title="Registrar item achado">
      <form onSubmit={handleSubmit}>
        <OptionSelect label="Categoria" value={categoryId} options={categories.options} onChange={setCategoryId} />
        <OptionSelect label="Cor" value={colorId} options={colors.options} onChange={setColorId} />
        <OptionSelect label="Onde achou" value={locationId} options={locations.options} onChange={setLocationId} />
        <OptionSelect label="Ponto de coleta" value={pointId} options={points} onChange={setPointId} />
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