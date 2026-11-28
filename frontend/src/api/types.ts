export type Role = 'usuario' | 'atendente' | 'admin'

export type User = {
  id: number
  name: string
  email: string
  role: Role
  created_at: string
}

export type Token = {
  access_token: string
  token_type: string
}
export type CollectionPoint = {
  id: number
  name: string
}

export type Question = {
  position: number
  question: string
}

export type ClaimStatus =
  | 'pendente'
  | 'aprovada'
  | 'rejeitada'
  | 'cancelada'
  | 'concluida'
  | 'expirada'

// o que o reivindicante vê (ClaimOut): sem nota, sem motivo e sem resposta esperada
export type Claim = {
  id: number
  item_id: number
  status: ClaimStatus
  collection_point_id: number
  pickup_code: string | null
  pickup_deadline: string | null
  created_at: string
}

export type ReviewedAnswer = {
  position: number
  question: string
  expected: string
  given: string
}

// o que o atendente analisa (ClaimReviewOut)
export type ClaimReview = {
  id: number
  item_id: number
  claimant_id: number
  status: ClaimStatus
  score: number
  collection_point_id: number
  created_at: string
  answers: ReviewedAnswer[]
}

// fila do balcão (ClaimPickupOut): tem o nome pra conferir o documento, mas não o código
export type ClaimPickup = {
  id: number
  item_id: number
  item_description: string
  claimant_id: number
  claimant_name: string
  status: ClaimStatus
  collection_point_id: number
  pickup_deadline: string | null
}

export type ItemStatus =
  | 'registrado'
  | 'em_triagem'
  | 'disponivel'
  | 'em_transferencia'
  | 'reservado'
  | 'devolvido'
  | 'expirado'
  | 'destinado'
  | 'cancelado'

// item em transferência visto pela equipe (ItemTransferOut). Só os campos que a tela usa, a
// API manda mais
export type ItemTransfer = {
  id: number
  description: string
  status: ItemStatus
  collection_point_id: number
  transfer_to_id: number | null
  found_date: string
  created_at: string
}

// o que o atendente envia no balcão (PickupIn)
export type PickupIn = {
  collection_point_id: number
  pickup_code: string
  document_checked: boolean
}

// one entry of the public lists: categories, locations and colors (CategoryOut, LocationOut, ColorOut)
export type Option = {
  id: number
  name: string
}

// what anyone sees on the public listing (ItemPublicOut, RN50): no questions, no finder, no status
export type PublicItem = {
  id: number
  category_id: number
  location_id: number
  color_id: number
  collection_point_id: number
  public_description: string
  found_date: string
}

// uma pergunta de verificação com a resposta esperada, enviada só pelo atendente na triagem
// (RN20, RN23)
export type QuestionInput = {
  question: string
  answer: string
}

// o corpo de POST /v1/items/{id}/questions (TriageIn): de 2 a 5 perguntas (RN20)
export type TriageIn = {
  questions: QuestionInput[]
}

// the body of POST /v1/items (ItemCreate): no status, no finder and no questions; the API fills
// the first two in, and the attendant writes the questions in the triage
export type ItemCreate = {
  category_id: number
  location_id: number
  color_id: number
  collection_point_id: number
  description: string
  found_date: string
}

// item visto pela equipe nas filas do recebimento e da triagem (ItemOut). Só os campos que a
// tela usa, a API manda mais
export type RegisteredItem = {
  id: number
  category_id: number
  location_id: number
  color_id: number
  collection_point_id: number
  description: string
  found_date: string
}

// o que o atendente envia ao receber (ReceiveIn): o balcão onde ele está (RN02) e a descrição
// pública, que ele pode ter editado (RN51)
export type ReceiveIn = {
  collection_point_id: number
  description: string
}