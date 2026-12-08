"""open_mahjong 牌谱正文的版本兼容层（旧平铺 / 平台外壳 / v2 容器）。

牌谱正文有三种形态，本项目都需要能读：

1. **旧平铺（≤ 0.4.x）**：``{"game_title": {...}, "game_round": {...}}``
2. **平台公开接口外壳**：``{"game_id", "rule", "players", "selected_table_id",
   "record": <上面任一种>}``（``/api/platform/record/<id>`` 的 ``data``）
3. **match record v2 容器（0.5.x 起）**：``open_mahjong_unity`` 把每桌牌谱包进
   ``tables``，正文在 ``tables[table_id].payload`` 里::

       {"format": "open_mahjong.match_record", "schema_version": 2, ...,
        "tables": {"main": {"payload": {"game_title": ..., "game_round": ...}}}}

   复式 2v2 有两桌（``open`` / ``closed``），普通对局只有 ``main``。

``select_payload`` 把任一种形态规整成「某一桌正文」（仍是 ``game_title`` +
``game_round`` 的双层结构），并返回选中的桌号。分析器只支持国标四人单桌，
但选桌规则与平台一致（``selected_table_id`` → ``main`` → ``open`` → ``closed``），
这样平台旧链接（指向 open/closed 桌）也能读到正确的正文。
"""

# 平台/客户端选桌优先级（与 open_mahjong_unity 客户端一致：普通对局 main，复式 open/closed）
TABLE_PRIORITY = ('main', 'open', 'closed')


def _payload_of(table):
    """取一桌的正文；缺桌/锁定桌（payload 为 null）返回 None。"""
    if not isinstance(table, dict):
        return None
    payload = table.get('payload')
    if isinstance(payload, dict) and isinstance(payload.get('game_round'), dict):
        return payload
    return None


def _pick_table(tables, table_id=None):
    """按 table_id → main → open → closed → 其余顺序挑一桌，返回 (桌号, payload)。"""
    order = []
    if isinstance(table_id, str) and table_id in tables:
        order.append(table_id)
    order.extend(key for key in TABLE_PRIORITY if key in tables)
    order.extend(key for key in tables if key not in order)
    for key in order:
        payload = _payload_of(tables.get(key))
        if payload is not None:
            return key, payload
    return None, None


def select_payload(record, table_id=None):
    """把任意形态的牌谱规整为（某桌正文, 桌号）。

    ``record`` 是平台接口返回的 ``data``、旧平铺正文、v2 容器，或其
    ``tables`` 中某桌的 ``payload`` 本身。``table_id`` 显式指定桌号时优先。

    抛 ``ValueError``：不是 JSON 对象、没有 ``game_round``、容器里没有可用的桌。
    """
    if not isinstance(record, dict):
        raise ValueError('牌谱正文必须是 JSON 对象，收到 %s' % type(record).__name__)

    # 平台公开接口外壳：record 字段里才是正文（其中 selected_table_id 指明桌号）
    wrapped = record.get('record')
    if isinstance(wrapped, dict):
        return select_payload(wrapped, table_id or record.get('selected_table_id'))

    tables = record.get('tables')
    if isinstance(tables, dict) and tables:
        key, payload = _pick_table(tables, table_id or record.get('selected_table_id'))
        if payload is None:
            raise ValueError('牌谱容器里没有可用的桌（%s），可能该桌被隐藏或数据缺失'
                             % ', '.join(str(k) for k in tables))
        return payload, key

    if not isinstance(record.get('game_round'), dict):
        raise ValueError('牌谱缺少 game_round：不是 open_mahjong 牌谱或格式版本不支持')
    return record, table_id


def table_players(record, table_id=None):
    """取选中桌的玩家快照（``tables[id].players``），没有则返回 []。

    旧牌谱没有该字段，调用方自行回退到平台接口顶层的 players。
    """
    if not isinstance(record, dict):
        return []
    wrapped = record.get('record')
    if isinstance(wrapped, dict):
        return table_players(wrapped, table_id or record.get('selected_table_id'))
    tables = record.get('tables')
    if not isinstance(tables, dict) or not tables:
        return []
    key = table_id
    if not isinstance(key, str) or key not in tables:
        key, _payload = _pick_table(tables)
    table = tables.get(key) if isinstance(key, str) else None
    players = table.get('players') if isinstance(table, dict) else None
    return players if isinstance(players, list) else []


def normalize_players(raw):
    """平台/容器玩家快照 → 分析器口径：``{original, user_id, username, score, rank}``。

    平台的座位字段是 ``original_player_index``（新 API 每桌 players 也用它）；
    旧平台缓存/调用方可能已归一化成 ``original``，两种都能读。
    """
    out = []
    for i, item in enumerate(raw or []):
        if not isinstance(item, dict):
            continue
        orig = item.get('original_player_index', item.get('original'))
        out.append({
            'original': orig if isinstance(orig, int) else len(out),
            'user_id': item.get('user_id'), 'username': item.get('username'),
            'score': item.get('score'), 'rank': item.get('rank'),
        })
    return out
