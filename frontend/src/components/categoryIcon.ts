import type { IconName } from './Icon'

// o ícone de cada categoria, pelo nome; uma categoria nova (o admin cria em /admin/catalogo) cai na caixa
const CATEGORY_ICON: Record<string, IconName> = {
  'Carteiras e bolsas': 'wallet',
  Chaves: 'key',
  Documentos: 'card',
  Eletrônicos: 'phone',
  'Garrafas e copos': 'bottle',
  'Material escolar': 'book',
  Mochilas: 'backpack',
  'Roupas e acessórios': 'shirt',
}

export function categoryIcon(name: string): IconName {
  return CATEGORY_ICON[name] ?? 'box'
}
