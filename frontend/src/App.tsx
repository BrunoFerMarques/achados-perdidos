import { Route, Routes } from 'react-router'
import { RequireAuth } from './auth/RequireAuth'
import { RequireRole } from './auth/RequireRole'
import { ADMINS, CLAIMANTS, STAFF } from './auth/roles'
import { Footer } from './components/Footer'
import { Header } from './components/Header'
import { Page } from './components/Page'
import { AdminCatalogPage } from './pages/AdminCatalogPage'
import { AdminDeadlinesPage } from './pages/AdminDeadlinesPage'
import { AdminPointsPage } from './pages/AdminPointsPage'
import { AdminReportsPage } from './pages/AdminReportsPage'
import { AdminUsersPage } from './pages/AdminUsersPage'
import { ClaimItemRoute } from './pages/ClaimItemPage'
import { DisposalPage } from './pages/DisposalPage'
import { HistoryPage } from './pages/HistoryPage'
import { HomePage } from './pages/HomePage'
import { LoginPage } from './pages/LoginPage'
import { LostReportsPage } from './pages/LostReportsPage'
import { AccountPage } from './pages/AccountPage'
import { MyClaimsPage } from './pages/MyClaimsPage'
import { NotificationsPage } from './pages/NotificationsPage'
import { MyItemsPage } from './pages/MyItemsPage'
import { PickupPage } from './pages/PickupPage'
import { ReceiveItemsPage } from './pages/ReceiveItemsPage'
import { RegisterItemPage } from './pages/RegisterItemPage'
import { ReviewClaimsPage } from './pages/ReviewClaimsPage'
import { SignUpPage } from './pages/SignUpPage'
import { TransfersPage } from './pages/TransfersPage'
import { TriagePage } from './pages/TriagePage'

function App() {
  return (
    <>
      <Header />
      <Routes>
        <Route path="/" element={<HomePage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/criar-conta" element={<SignUpPage />} />
        <Route
          path="/minha-conta"
          element={<RequireAuth><AccountPage /></RequireAuth>}
        />
        <Route
          path="/itens/novo"
          element={<RequireAuth><RegisterItemPage /></RequireAuth>}
        />
        <Route
          path="/itens/meus"
          element={<RequireAuth><MyItemsPage /></RequireAuth>}
        />
        <Route
          path="/itens/:id/reivindicar"
          element={<RequireRole roles={CLAIMANTS}><ClaimItemRoute /></RequireRole>}
        />
        <Route
          path="/perdi-algo"
          element={<RequireRole roles={CLAIMANTS}><LostReportsPage /></RequireRole>}
        />
        <Route
          path="/avisos"
          element={<RequireRole roles={CLAIMANTS}><NotificationsPage /></RequireRole>}
        />
        <Route
          path="/reivindicacoes"
          element={<RequireRole roles={CLAIMANTS}><MyClaimsPage /></RequireRole>}
        />
        <Route
          path="/atendimento/recebimento"
          element={<RequireRole roles={STAFF}><ReceiveItemsPage /></RequireRole>}
        />
        <Route
          path="/atendimento/registrar"
          element={<RequireRole roles={STAFF}><RegisterItemPage atCounter /></RequireRole>}
        />
        <Route
          path="/atendimento/triagem"
          element={<RequireRole roles={STAFF}><TriagePage /></RequireRole>}
        />
        <Route
          path="/atendimento/destinacao"
          element={<RequireRole roles={STAFF}><DisposalPage /></RequireRole>}
        />
        <Route
          path="/atendimento/analise"
          element={<RequireRole roles={STAFF}><ReviewClaimsPage /></RequireRole>}
        />
        <Route
          path="/atendimento/retirada"
          element={<RequireRole roles={STAFF}><PickupPage /></RequireRole>}
        />
        <Route
          path="/atendimento/transferencias"
          element={<RequireRole roles={STAFF}><TransfersPage /></RequireRole>}
        />
        <Route
          path="/atendimento/historico"
          element={<RequireRole roles={STAFF}><HistoryPage /></RequireRole>}
        />
        <Route
          path="/admin/pontos"
          element={<RequireRole roles={ADMINS}><AdminPointsPage /></RequireRole>}
        />
        <Route
          path="/admin/catalogo"
          element={<RequireRole roles={ADMINS}><AdminCatalogPage /></RequireRole>}
        />
        <Route
          path="/admin/relatorios"
          element={<RequireRole roles={ADMINS}><AdminReportsPage /></RequireRole>}
        />
        <Route
          path="/admin/prazos"
          element={<RequireRole roles={ADMINS}><AdminDeadlinesPage /></RequireRole>}
        />
        <Route
          path="/admin/usuarios"
          element={<RequireRole roles={ADMINS}><AdminUsersPage /></RequireRole>}
        />
        <Route
          path="*"
          element={<Page title="Página não encontrada">Confira o endereço.</Page>}
        />
      </Routes>
      <Footer />
    </>
  )
}

export default App
