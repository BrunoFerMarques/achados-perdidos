import { startTransition, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router'
import { ApiError } from '../api/client'
import { useAction } from '../api/hooks'
import { usersApi } from '../api/users'
import type { User } from '../api/types'
import { useAuth } from '../auth/useAuth'
import { FeedbackLine } from '../components/FeedbackLine'
import { Page } from '../components/Page'
import { ROLE } from '../labels'

// o 422 do Pydantic vem em inglês; na tela, uma frase em português (como no Criar conta)
async function inPortuguese<T>(request: Promise<T>, text: string): Promise<T> {
  try {
    return await request
  } catch (err) {
    if (err instanceof ApiError && err.status === 422) throw new ApiError(422, text)
    throw err
  }
}

/** Minha conta: o nome, o e-mail e a senha da própria conta, e excluí-la. O papel não muda
 * aqui: só o admin troca papéis. */
export function AccountPage() {
  const { user } = useAuth()
  // o RequireAuth só abre esta tela com alguém logado
  if (!user) return null

  return (
    <Page title="Minha conta" subtitle={`Você entra como ${ROLE[user.role].toLowerCase()}.`}>
      <ProfileForm user={user} />
      <PasswordForm user={user} />
      <DeleteAccount user={user} />
    </Page>
  )
}

function ProfileForm({ user }: { user: User }) {
  const { updateUser } = useAuth()
  const [name, setName] = useState(user.name)
  const [email, setEmail] = useState(user.email)
  const save = useAction()

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    // só manda o que mudou; a API mantém o resto
    const changes = {
      ...(name.trim() !== user.name && { name }),
      ...(email.trim() !== user.email && { email }),
    }
    await save.run(async () => {
      if (Object.keys(changes).length === 0) return
      const updated = await inPortuguese(
        usersApi.update(user.id, changes),
        'Confira o nome e o e-mail.',
      )
      // o topo mostra o nome novo na hora
      updateUser(updated)
    }, 'Dados salvos.')
  }

  return (
    <form className="card" onSubmit={handleSubmit}>
      <h2>Seus dados</h2>
      <label>
        Nome
        <input value={name} maxLength={120} onChange={(e) => setName(e.target.value)} required />
      </label>
      <label>
        E-mail
        <input
          type="email"
          value={email}
          maxLength={254}
          onChange={(e) => setEmail(e.target.value)}
          required
        />
      </label>
      <FeedbackLine feedback={save.feedback} />
      <button type="submit" disabled={save.pending}>
        {save.pending ? 'Salvando…' : 'Salvar'}
      </button>
    </form>
  )
}

function PasswordForm({ user }: { user: User }) {
  const [password, setPassword] = useState('')
  const [repeated, setRepeated] = useState('')
  const save = useAction()

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const done = await save.run(async () => {
      // a API só confere o tamanho; a repetição é para a pessoa não errar a digitação
      if (password !== repeated) throw new ApiError(422, 'As duas senhas não são iguais.')
      await inPortuguese(
        usersApi.update(user.id, { password }),
        'A senha precisa ter de 8 a 128 caracteres.',
      )
    }, 'Senha trocada. Use a nova no próximo login.')
    if (!done) return
    setPassword('')
    setRepeated('')
  }

  return (
    <form className="card" onSubmit={handleSubmit}>
      <h2>Trocar a senha</h2>
      <label>
        Nova senha
        <input
          type="password"
          autoComplete="new-password"
          minLength={8}
          maxLength={128}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          required
        />
      </label>
      <label>
        Repita a nova senha
        <input
          type="password"
          autoComplete="new-password"
          minLength={8}
          maxLength={128}
          value={repeated}
          onChange={(e) => setRepeated(e.target.value)}
          required
        />
      </label>
      <FeedbackLine feedback={save.feedback} />
      <button type="submit" disabled={save.pending}>
        {save.pending ? 'Trocando…' : 'Trocar a senha'}
      </button>
    </form>
  )
}

function DeleteAccount({ user }: { user: User }) {
  const { logout } = useAuth()
  const navigate = useNavigate()
  const remove = useAction()

  async function handleDelete() {
    const ok = window.confirm(
      'Excluir a sua conta? Suas reivindicações e relatos somem, e uma reivindicação aprovada devolve o item ao mural. Não dá para desfazer.',
    )
    if (!ok) return
    const done = await remove.run(() => usersApi.remove(user.id))
    if (!done) return
    // como no Sair do topo: o navigate é uma transition, e o logout vai junto com ele
    navigate('/')
    startTransition(logout)
  }

  return (
    <section className="card">
      <h2>Excluir a conta</h2>
      <p className="muted">
        Os itens que você registrou continuam no sistema, sem o seu nome, porque já estão com um
        ponto de coleta.
      </p>
      <FeedbackLine feedback={remove.feedback} />
      <button type="button" className="danger" disabled={remove.pending} onClick={handleDelete}>
        {remove.pending ? 'Excluindo…' : 'Excluir minha conta'}
      </button>
    </section>
  )
}
