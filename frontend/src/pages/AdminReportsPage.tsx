import { useCatalog } from '../api/catalog'
import { useLoad } from '../api/hooks'
import { reportsApi } from '../api/reports'
import { LoadState, Page } from '../components/Page'
import './reports.css'

const percent = new Intl.NumberFormat('pt-BR', { style: 'percent', maximumFractionDigits: 0 })
const decimal = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 1 })

function days(value: number) {
  return `${decimal.format(value)} ${value === 1 ? 'dia' : 'dias'}`
}

/** Os números do admin (escopo §13): quanto volta ao dono, em quanto tempo, e onde mais se perde
 * e se acha. A API manda os locais pelo id; o nome vem do catálogo. */
export function AdminReportsPage() {
  const report = useLoad(reportsApi.summary)
  const { locations } = useCatalog()
  const data = report.data

  return (
    <Page title="Relatórios" subtitle="Os números de todos os pontos de coleta, desde o começo.">
      <LoadState loading={report.loading && !data} error={report.error} />
      {data && (
        <>
          <section className="stats" aria-label="Números gerais">
            <Stat
              label="Taxa de devolução"
              value={data.return_rate === null ? '—' : percent.format(data.return_rate)}
              note={
                data.return_rate === null
                  ? 'Nenhum item saiu de um ponto ainda.'
                  : 'Dos itens que já saíram de um ponto, os que voltaram ao dono.'
              }
            />
            <Stat
              label="Tempo médio até a devolução"
              value={
                data.average_days_to_return === null ? '—' : days(data.average_days_to_return)
              }
              note="Do recebimento no balcão até a retirada pelo dono."
            />
            <Stat
              label="Em custódia"
              value={String(data.in_custody)}
              note="Nos pontos, esperando o dono."
            />
            <Stat
              label="Saíram dos pontos"
              value={String(data.returned + data.expired + data.disposed)}
              note={`${data.returned} devolvidos, ${data.expired} expirados e ${data.disposed} destinados.`}
            />
          </section>
          <RankedBars
            title="Onde mais se perde"
            unit="relatos de perda"
            empty="Nenhum relato de perda ainda."
            rows={data.locations.map((row) => ({
              name: locations.nameOf(row.location_id),
              value: row.lost_reports,
            }))}
          />
          <RankedBars
            title="Onde mais se acha"
            unit="itens achados"
            empty="Nenhum item achado ainda."
            rows={data.locations.map((row) => ({
              name: locations.nameOf(row.location_id),
              value: row.found_items,
            }))}
          />
        </>
      )}
    </Page>
  )
}

function Stat({ label, value, note }: { label: string; value: string; note: string }) {
  return (
    <div className="stat">
      <p className="stat-label">{label}</p>
      <p className="stat-value">{value}</p>
      <p className="stat-note">{note}</p>
    </div>
  )
}

/** Barras horizontais de uma série só, da maior para a menor. Os locais com zero ficam de fora,
 * e o número de cada barra está escrito ao lado dela. */
function RankedBars({
  title,
  unit,
  empty,
  rows,
}: {
  title: string
  unit: string
  empty: string
  rows: { name: string; value: number }[]
}) {
  // estável: no empate, fica a ordem que a API mandou (mais perdas, depois o nome)
  const ranked = rows.filter((row) => row.value > 0).sort((a, b) => b.value - a.value)
  const max = ranked[0]?.value ?? 0

  return (
    <section className="card">
      <h2>{title}</h2>
      <p className="muted">Por local, em {unit}.</p>
      {ranked.length === 0 ? (
        <p>{empty}</p>
      ) : (
        <ul className="bars">
          {ranked.map((row) => (
            <li key={row.name} title={`${row.name}: ${row.value} ${unit}`}>
              <span className="bar-name">{row.name}</span>
              <span className="bar-track" aria-hidden="true">
                <span className="bar" style={{ width: `${(row.value / max) * 100}%` }} />
              </span>
              <span className="bar-count">{row.value}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
