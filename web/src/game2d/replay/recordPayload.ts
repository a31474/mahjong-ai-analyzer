import type { PublicGameRecord, RecordRound } from './recordReplay'

/**
 * open_mahjong 牌谱正文的版本兼容层（与后端 backend/record_format.py 对应）。
 *
 * 0.5.x 起服务端把牌谱正文改成 match record v2 容器：
 *
 *   {"format": "open_mahjong.match_record", "schema_version": 2, ...,
 *    "tables": {"main": {"payload": {"game_title": ..., "game_round": ...}}}}
 *
 * 平台的 /api/platform/record/<id> 还会在外面再包一层
 * `{game_id, rule, players, selected_table_id, record: <上面任一>}`。
 * 本模块把三种形态统一成回放需要的 payload（含 game_round）。
 */

export interface RecordPayload {
  game_title?: Record<string, unknown>
  game_round: Record<string, RecordRound>
}

export interface RecordTable {
  table_id?: string
  payload?: RecordPayload | null
  players?: unknown[]
}

export interface RecordSelection {
  payload: RecordPayload
  table?: RecordTable
  tableId?: string
}

// 与平台/客户端选桌优先级一致：普通对局 main，复式 2v2 的 open/closed
const TABLE_PRIORITY = ['main', 'open', 'closed']

function isObject(value: unknown): value is Record<string, any> {
  return value != null && typeof value === 'object' && !Array.isArray(value)
}

function isPayload(value: unknown): value is RecordPayload {
  return isObject(value) && isObject(value.game_round)
}

export function selectRecordPayload(
  source: unknown,
  tableId?: string | null,
): RecordSelection | null {
  if (!isObject(source)) return null

  if (isObject(source.tables) && Object.keys(source.tables).length) {
    const tables = source.tables as Record<string, unknown>
    const wanted = tableId ?? (typeof source.selected_table_id === 'string' ? source.selected_table_id : null)
    const order = [
      ...(wanted && wanted in tables ? [wanted] : []),
      ...TABLE_PRIORITY.filter((key) => key in tables),
      ...Object.keys(tables).filter((key) => key !== wanted && !TABLE_PRIORITY.includes(key)),
    ]
    for (const key of order) {
      const table = tables[key]
      if (isObject(table) && isPayload(table.payload)) {
        return { payload: table.payload, table: table as RecordTable, tableId: key }
      }
    }
    return null
  }

  if (isPayload(source)) return { payload: source as RecordPayload }

  // 平台外壳：{game_id, players, selected_table_id, record: <正文>}
  if (isObject(source.record)) {
    return selectRecordPayload(source.record, tableId ?? source.selected_table_id)
  }
  return null
}

/**
 * 把后端响应 / 平台接口 / 上传 JSON / 本地牌谱统一规整为回放用的 PublicGameRecord。
 *
 * 旧的「后端只返回 {game_round} 内层」等形态仍兼容；0.5.x 的容器在这里被解包。
 * `metaPlayers` 是 prepare 接口 meta.players（平台外壳/容器都没有 players 时兜底）。
 */
export function toPublicGameRecord(
  source: Record<string, any>,
  fallbackGameId: string,
  metaPlayers?: unknown[],
): PublicGameRecord {
  const selection = selectRecordPayload(source)
  const payload = selection?.payload
  // 选中桌的 players 优先（复式容器里顶层 players 含两桌）；再退平台顶层/后端 meta
  const tablePlayers = selection?.table?.players
  const rawPlayers: Record<string, any>[] = Array.isArray(source.players) && source.players.length
    ? source.players
    : Array.isArray(tablePlayers) && tablePlayers.length
      ? tablePlayers as Record<string, any>[]
      : (metaPlayers ?? []) as Record<string, any>[]
  const scoped = selection?.tableId
    ? rawPlayers.filter((player) => player.table_id == null || player.table_id === selection.tableId)
    : rawPlayers
  const title = (payload?.game_title ?? {}) as Record<string, any>
  return {
    game_id: String(source.game_id ?? fallbackGameId),
    created_at: String(source.created_at ?? ''),
    rule: String(source.rule ?? title.rule ?? 'guobiao'),
    sub_rule: source.sub_rule != null ? String(source.sub_rule) : title.sub_rule != null ? String(title.sub_rule) : null,
    room_type: source.room_type != null ? String(source.room_type) : title.room_type != null ? String(title.room_type) : null,
    match_type: source.match_type != null ? String(source.match_type) : null,
    players: scoped.map((player, index) => ({
      user_id: Number(player.user_id ?? 0),
      username: String(player.username ?? `玩家 ${index + 1}`),
      score: Number(player.score ?? 0),
      rank: Number(player.rank ?? 0),
      original_player_index: Number(player.original_player_index ?? player.original ?? index),
    })),
    record: {
      game_title: title,
      game_round: (payload?.game_round ?? {}) as Record<string, RecordRound>,
    },
  }
}
