import json
from fastapi.testclient import TestClient
import main
from tests.record_fixtures import load_flat, wrap_v2, platform_data

def _load():
    with open('tests/fixtures/guobiao_example.json') as f:
        return json.load(f)

class _StubModel:
    def logits(self, obs, mask):
        import numpy as np
        lg = np.zeros(235); lg[2:36] = 0.1; lg[2 + 18] = 1.0  # 偏好 B1（tile_id 21=筒1，B 段起始索引 18）
        m = np.asarray(mask, dtype=np.float32)
        lg = np.where(m > 0, lg, -1e30)
        lg = lg - lg.max()
        p = np.exp(lg) * (m > 0)
        return p / p.sum()

def _patch(monkeypatch):
    monkeypatch.setattr(main, '_MODEL', _StubModel())

def test_prepare_then_step(monkeypatch):
    _patch(monkeypatch)
    client = TestClient(main.app)
    data = _load()
    r = client.post('/api/analyze/prepare', json={'record': data})
    assert r.status_code == 200
    body = r.json()
    meta = body['meta']
    aid = body['analysis_id']
    assert meta['game_id'] == 'upload'
    assert body['record']['game_title']            # record 随响应返回（前端渲染需要）
    node = meta['rounds'][1]['viewers']['1']['nodes'][0]     # JSON 后 viewers 键为 str
    r2 = client.get('/api/analysis/%s/step' % aid,
                    params={'round': node and meta['rounds'][1]['round_index'],
                            'step': node['step'], 'viewer': 1})
    assert r2.status_code == 200
    assert r2.json()['actual_tile'] == 'B1'
    assert r2.json()['ai_top'][0]['tile'] == 'B1'

def test_prepare_v2_container_upload(monkeypatch):
    """上传 0.5.x 的 match record v2 容器（tables.main.payload）也能分析。"""
    _patch(monkeypatch)
    client = TestClient(main.app)
    flat = load_flat()
    container = wrap_v2(flat)
    r = client.post('/api/analyze/prepare', json={'record': container})
    assert r.status_code == 200
    body = r.json()
    # 响应里的 record 已解包成前端用的平铺结构，并带上容器/平台元信息
    assert set(body['record']['game_round']) == {'round_index_1', 'round_index_2'}
    assert body['record']['game_title'] == flat['game_title']
    assert body['record']['game_id'] == 'test-match'
    assert body['record']['rule'] == 'guobiao'
    assert len(body['record']['players']) == 4
    # 与旧平铺上传得到相同的回合/节点
    flat_r = client.post('/api/analyze/prepare', json={'record': flat})
    assert flat_r.status_code == 200
    flat_meta = flat_r.json()['meta']
    assert [(r['round_index'], len(r['viewers']['0']['nodes'])) for r in body['meta']['rounds']] \
        == [(r['round_index'], len(r['viewers']['0']['nodes'])) for r in flat_meta['rounds']]

def test_prepare_platform_payload_upload(monkeypatch):
    """上传平台接口的完整 data（{game_id, players, record: 容器}）也兼容。"""
    _patch(monkeypatch)
    client = TestClient(main.app)
    data = platform_data(wrap_v2(load_flat()))
    r = client.post('/api/analyze/prepare', json={'record': data})
    assert r.status_code == 200
    body = r.json()
    assert body['meta']['game_id'] == 'v2game01'
    assert body['record']['sub_rule'] == 'guobiao/standard'
    assert body['record']['room_type'] == 'match'
    assert [p['original'] for p in body['record']['players']] == [0, 1, 2, 3]

def test_prepare_rejects_empty_rounds(monkeypatch):
    """没有小局的牌谱（容器未选中桌/非 open_mahjong 格式）明确返回 400。"""
    _patch(monkeypatch)
    client = TestClient(main.app)
    r = client.post('/api/analyze/prepare', json={'record': {'game_title': {}, 'game_round': {}}})
    assert r.status_code == 400
    assert 'game_round' in r.json()['detail']
    r2 = client.post('/api/analyze/prepare', json={'record': {'tables': {
        'main': {'table_id': 'main', 'payload': None, 'record_state': 'missing'}}}})
    assert r2.status_code == 400

def test_unknown_aid_404(monkeypatch):
    _patch(monkeypatch)
    client = TestClient(main.app)
    r = client.get('/api/analysis/nope/step', params={'round': 2, 'step': 1, 'viewer': 0})
    assert r.status_code == 404

def test_bad_body_400():
    client = TestClient(main.app)
    r = client.post('/api/analyze/prepare', json={})
    assert r.status_code == 400


def test_health_ok(monkeypatch):
    _patch(monkeypatch)
    client = TestClient(main.app)
    r = client.get('/api/health')
    assert r.status_code == 200
    body = r.json()
    assert body['status'] == 'ok'
    assert body['model'] == 'ready'

def test_health_model_missing(monkeypatch):
    monkeypatch.setattr(main, '_MODEL', None)
    monkeypatch.setattr(main, '_MODEL_ERR', '缺少模型权重: /nonexistent')
    client = TestClient(main.app)
    r = client.get('/api/health')
    assert r.status_code == 503
    assert r.json()['status'] == 'degraded'
    assert '缺少模型权重' in r.json()['detail']


def test_record_disk_cache_skips_fetch(monkeypatch, tmp_path):
    """game_id 路径：磁盘缓存命中时不再调用 fetch_record。"""
    import main
    _patch(monkeypatch)
    # 指向临时缓存目录，避免污染真实缓存
    monkeypatch.setattr(main, '_RECORD_DISK', __import__('cache_store').DiskCache(str(tmp_path)))
    calls = []

    def fake_fetch(game_id, platform):
        calls.append(game_id)
        return {'game_id': game_id, 'rule': 'guobiao', 'players': [],
                'record': _load()}     # 需有可分析的小局，否则 prepare 返回 400

    monkeypatch.setattr(main, 'fetch_record', fake_fetch)
    client = TestClient(main.app)

    r1 = client.post('/api/analyze/prepare', json={'game_id': 'abc123XYZ'})
    assert r1.status_code == 200
    assert calls == ['abc123XYZ']

    r2 = client.post('/api/analyze/prepare', json={'game_id': 'abc123XYZ'})
    assert r2.status_code == 200
    assert calls == ['abc123XYZ']    # 未再拉取


def test_game_id_injection_rejected():
    """非法 game_id（路径注入）返回 400。"""
    client = TestClient(main.app)
    r = client.post('/api/analyze/prepare', json={'game_id': '../admin'})
    assert r.status_code == 400
    r2 = client.post('/api/analyze/prepare', json={'game_id': 'a b'})
    assert r2.status_code == 400
