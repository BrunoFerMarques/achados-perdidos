import { useCallback, useState } from 'react'
import { Link } from 'react-router'
import { useCatalog } from '../api/catalog'
import { useLoad } from '../api/hooks'
import { itemsApi } from '../api/items'
import { usePoints } from '../api/points'
import { CLAIMANTS, STAFF } from '../auth/roles'
import { useAuth } from '../auth/useAuth'
import { categoryIcon } from '../components/categoryIcon'
import { ColorDot, Icon, type IconName } from '../components/Icon'
import { LoadState } from '../components/Page'
import { formatDate } from '../labels'
import './home.css'

// o caminho de quem perdeu algo, em três passos, logo abaixo do título
const STEPS: { icon: IconName; title: string; text: string }[] = [
  {
    icon: 'search',
    title: 'Procure no mural',
    text: 'O que é achado no campus aparece aqui depois de conferido no balcão.',
  },
  {
    icon: 'shield',
    title: 'Prove que é seu',
    text: 'Responda às perguntas sobre o objeto: só o dono sabe os detalhes.',
  },
  {
    icon: 'store',
    title: 'Retire no balcão',
    text: 'Aprovada a reivindicação, leve o código e um documento ao ponto de coleta.',
  },
]

export function HomePage() {
  const { user } = useAuth()
  const { categories, locations, colors } = useCatalog()
  const { pointName } = usePoints()

  // one state per filter; '' means no filter ("Todas", "Todos", no date)
  const [q, setQ] = useState('')
  const [categoryId, setCategoryId] = useState('')
  const [locationId, setLocationId] = useState('')
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const filtering = q !== '' || categoryId !== '' || locationId !== '' || from !== '' || to !== ''

  // a new load whenever a filter changes, so useLoad asks the API again
  const load = useCallback(() => {
    const params = new URLSearchParams()
    if (q) params.set('q', q)
    if (categoryId) params.set('category_id', categoryId)
    if (locationId) params.set('location_id', locationId)
    if (from) params.set('found_from', from)
    if (to) params.set('found_to', to)
    return itemsApi.listPublic(params)
  }, [q, categoryId, locationId, from, to])

  const { data, error, loading } = useLoad(load)
  const items = data ?? []
  // a visitor goes through the login first; the staff doesn't claim items
  const canClaim = !user || CLAIMANTS.includes(user.role)
  const isStaff = user !== null && STAFF.includes(user.role)

  function clearFilters() {
    setQ('')
    setCategoryId('')
    setLocationId('')
    setFrom('')
    setTo('')
  }

  const count = items.length === 1 ? '1 item' : `${items.length} itens`

  return (
    <main className="home">
      <section className="hero">
        <div className={isStaff ? 'hero-inner' : 'hero-inner with-steps'}>
          <div>
            <span className="eyebrow">Achados e Perdidos do campus</span>
            <h1>Perdeu alguma coisa?</h1>
            <p className="hero-lead">
              Veja o que já está guardado nos pontos de coleta e reivindique o que é seu.
            </p>
            <label className="hero-search">
              <Icon name="search" size={22} />
              <input
                type="search"
                aria-label="Buscar"
                placeholder="Busque por fone, garrafa, chave, mochila…"
                value={q}
                onChange={(e) => setQ(e.target.value)}
              />
            </label>
          </div>
          {/* a equipe já conhece o caminho; para ela, o topo fica só com a busca */}
          {!isStaff && (
            <section className="steps" aria-labelledby="como-funciona">
              <h2 id="como-funciona">Como funciona</h2>
              <ol>
                {STEPS.map((step, index) => (
                  <li key={step.title}>
                    <span className="step-icon">
                      <Icon name={step.icon} size={20} />
                    </span>
                    <div>
                      <strong>
                        {index + 1}. {step.title}
                      </strong>
                      <p>{step.text}</p>
                    </div>
                  </li>
                ))}
              </ol>
            </section>
          )}
        </div>
      </section>

      <div className="page">
        {/* a categoria vira uma fileira de botões; o resto fica em campos menores, ao lado da
            contagem */}
        <section aria-label="Filtros">
          <div className="category-pills" role="group" aria-label="Categoria">
            <button
              type="button"
              className={categoryId === '' ? 'pill active' : 'pill'}
              aria-pressed={categoryId === ''}
              onClick={() => setCategoryId('')}
            >
              Todas
            </button>
            {categories.options.map((option) => {
              const active = categoryId === String(option.id)
              return (
                <button
                  key={option.id}
                  type="button"
                  className={active ? 'pill active' : 'pill'}
                  aria-pressed={active}
                  onClick={() => setCategoryId(active ? '' : String(option.id))}
                >
                  <Icon name={categoryIcon(option.name)} size={16} />
                  {option.name}
                </button>
              )
            })}
          </div>
          <div className="results-head">
            <h2>
              {loading ? 'Buscando…' : filtering ? `${count} encontrados` : `${count} no mural`}
            </h2>
            {filtering && (
              <button type="button" className="link-button" onClick={clearFilters}>
                Limpar filtros
              </button>
            )}
            <div className="filter-fields">
              <label>
                Local
                <select value={locationId} onChange={(e) => setLocationId(e.target.value)}>
                  <option value="">Todos</option>
                  {locations.options.map((option) => (
                    <option key={option.id} value={option.id}>
                      {option.name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Achado de
                <input type="date" value={from} onChange={(e) => setFrom(e.target.value)} />
              </label>
              <label>
                Até
                <input type="date" value={to} onChange={(e) => setTo(e.target.value)} />
              </label>
            </div>
          </div>
        </section>

        <LoadState loading={loading && items.length === 0} error={error} />
        {!loading && !error && items.length === 0 && (
          <div className="empty">
            <span className="icon-circle">
              <Icon name="search" size={22} />
            </span>
            <strong>Nenhum item encontrado</strong>
            <span>
              {filtering
                ? 'Tente outra palavra ou tire algum filtro.'
                : 'Quando um objeto achado for conferido no balcão, ele aparece aqui.'}
            </span>
          </div>
        )}

        <ul className="item-grid">
          {items.map((item) => {
            const category = categories.nameOf(item.category_id)
            const color = colors.nameOf(item.color_id)
            return (
              <li key={item.id} className="item-card">
                <div className="item-top">
                  <span className="item-icon">
                    <Icon name={categoryIcon(category)} size={22} />
                  </span>
                  <span className="item-category">{category}</span>
                  <span className="item-number">nº {item.id}</span>
                </div>
                <h3>{item.public_description}</h3>
                <ul className="item-meta">
                  <li>
                    <ColorDot name={color} />
                    {color}
                  </li>
                  <li>
                    <Icon name="pin" size={16} />
                    Achado em {locations.nameOf(item.location_id)}
                  </li>
                  <li>
                    <Icon name="calendar" size={16} />
                    {formatDate(item.found_date)}
                  </li>
                  <li>
                    <Icon name="store" size={16} />
                    Guardado em {pointName(item.collection_point_id)}
                  </li>
                </ul>
                <div className="item-actions">
                  {canClaim && (
                    <Link to={`/itens/${item.id}/reivindicar`} className="button soft">
                      É meu, quero reivindicar
                      <Icon name="arrow" size={16} />
                    </Link>
                  )}
                  {isStaff && (
                    <Link to={`/atendimento/historico?item=${item.id}`} className="button">
                      Ver histórico
                    </Link>
                  )}
                </div>
              </li>
            )
          })}
        </ul>
      </div>
    </main>
  )
}
