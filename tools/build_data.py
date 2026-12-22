#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_data.py —— GPT Pareto Explorer 数据源每日更新脚本（仓库内正本）。

数据来自 Artificial Analysis（artificialanalysis.ai）各 GPT 系列页的 Next.js
内嵌数据流，按精确型号 slug 提取逐档对象。

混合更新策略（Owner 2026-12-22 拍板）：
  - speed（输出速率）：AA 对所有型号仍提供 → 每次抓取到有限值就更新，记 speed_as_of。
  - index / cost（智能指数 / 每任务成本）：AA 已对部分型号下架（字段为 null / 缺失）
    → 抓到的有限值就更新并记 index_cost_as_of=构建日；抓不到就**保留旧值与旧 as_of**，
    绝不静默置空。两者成对处理（AA 同源提供，要么都有要么都没有）。
  - 状态（data.js）只增不减：某型号这次抓取失败/404 时保留其既有记录，不删除。

失败处理（供 GitHub Actions 使用）：
  - 全部型号抓取失败 → 退出码 2，**不写 data.js**（保留上一版好数据）。
  - 合并后数据严重退化（三全档 < 15 或总档 < 40）→ 退出码 3，不写。
  - 其余情况写 data.js 并退出 0。

用法：
  python3 tools/build_data.py                 # 日常：合并进现有 data.js
  python3 tools/build_data.py --seed FILE     # 首次：data.js 不存在时用种子初始化
  python3 tools/build_data.py --dry-run       # 只打印摘要，不写盘
  python3 tools/build_data.py --models a,b,c  # 覆盖型号清单
"""
import argparse
import datetime
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DATA_JS = REPO / 'data.js'
#  curated 型号清单（gpt-5-6 代际至 gpt-6-3）。新增型号在此追加；
#  AA 的 /api/nav 可辅助发现新型号，但是否纳入由人工判断（避免混入过旧无关型号）。
DEFAULT_MODELS = [
    'gpt-5-6-luna', 'gpt-6-luna', 'gpt-6-1-sol', 'gpt-5-6-terra',
    'gpt-5-6-sol', 'gpt-6-astra', 'gpt-6-1-terra', 'gpt-6-2-astra',
    'gpt-6-2-sol', 'gpt-6-3-astra',
]
UA = {'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36'}
MIN_TOTAL = 40          # 合并后最少档位数
MIN_FULL = 15           # 合并后最少「智能+速度+成本三全」档位数


# ---------------------------------------------------------------- AA 抓取与解析
def _get(url, tries=3, timeout=25):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode('utf-8', 'ignore')
        except Exception as e:  # noqa: BLE001
            last = e
            if i < tries - 1:
                time.sleep(3 * (i + 1))
    raise last


def _decode_next_f(html):
    for raw in re.findall(r'self\.__next_f\.push\((\[.*?\])\)</script>', html):
        try:
            block = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if len(block) > 1 and isinstance(block[1], str):
            yield block[1]


def extract_model(html, model):
    """按精确 slug 提取该系列各档对象。返回 {slug: obj}。"""
    found = {}
    for block in _decode_next_f(html):
        for m in re.finditer(r'\{"id":"[^"]+","slug":"' + re.escape(model) + r'(?:-[a-z0-9]+)?"', block):
            try:
                obj, _ = json.JSONDecoder().raw_decode(block[m.start():])
            except json.JSONDecodeError:
                continue
            if obj.get('release', {}).get('slug') != model or not isinstance(obj.get('effort'), dict):
                continue
            found[obj['slug']] = obj
    return found


def _finite(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def fetch_records(models):
    """抓取全部型号，返回 (records, ok_models, failed_models)。
    records: [{model,tier,index,speed,cost}]，index/cost/speed 可能为 None。"""
    records, ok, failed = [], [], []
    for model in models:
        url = 'https://artificialanalysis.ai/models/' + model
        try:
            html = _get(url)
            objs = extract_model(html, model)
            if not objs:
                failed.append(model)
                print(f'  [WARN] {model}: 200 但未解析到结构化记录', file=sys.stderr)
                continue
            for slug, obj in objs.items():
                perf = obj.get('performance') or {}
                headline = perf.get('headline') or obj.get('headline') or {}
                cost = ((obj.get('intelligenceIndexCostPerTask') or {}).get('cost') or {}).get('total')
                idx = obj.get('intelligenceIndex')
                spd = headline.get('outputSpeed')
                records.append({
                    'model': model,
                    'tier': obj['effort'].get('slug'),
                    'index': idx if _finite(idx) else None,
                    'speed': spd if _finite(spd) else None,
                    'cost': cost if _finite(cost) else None,
                })
            ok.append(model)
            print(f'  [OK] {model}: {len(objs)} 档', file=sys.stderr)
        except Exception as e:  # noqa: BLE001
            failed.append(model)
            print(f'  [ERR] {model}: {type(e).__name__}: {e}', file=sys.stderr)
    return records, ok, failed


# ---------------------------------------------------------------- 状态读写
def load_state():
    """读取现有 data.js；返回 (records, generated_at) 或 (None, None)。"""
    if not DATA_JS.exists():
        return None, None
    txt = DATA_JS.read_text(encoding='utf-8')
    m = re.search(r'window\.__PARETO_DATA__\s*=\s*(\{.*\})\s*;?\s*$', txt, re.S)
    if not m:
        raise ValueError('data.js 格式无法解析（找不到 window.__PARETO_DATA__ 赋值）')
    obj = json.loads(m.group(1))
    return obj.get('records', []), obj.get('generated_at')


def load_seed(path):
    txt = Path(path).read_text(encoding='utf-8')
    # 种子可为纯 JSON，或 data.js 形式
    m = re.search(r'window\.__PARETO_DATA__\s*=\s*(\{.*\})\s*;?\s*$', txt, re.S)
    obj = json.loads(m.group(1)) if m else json.loads(txt)
    return obj.get('records', []), obj.get('generated_at')


# ---------------------------------------------------------------- 混合合并
def merge(state_records, fresh_records, build_date):
    """混合合并。返回 (merged_records, stats)。
    规则：speed 有值即更新；index/cost 成对，双双有值才更新，否则保留旧值与旧 as_of。
    状态记录按 id 保留；新型号追加。"""
    by_key = {(r['model'], r['tier']): r for r in state_records}
    fresh_by_key = {(r['model'], r['tier']): r for r in fresh_records}
    merged = []
    next_id = max((r.get('id', -1) for r in state_records), default=-1) + 1

    # 1) 既有记录：逐档混合
    for r in state_records:
        key = (r['model'], r['tier'])
        out = dict(r)
        out.setdefault('speed_as_of', None)
        out.setdefault('index_cost_as_of', None)
        f = fresh_by_key.get(key)
        if f:
            if _finite(f['speed']):
                out['speed'] = f['speed']
                out['speed_as_of'] = build_date
            if _finite(f['index']) and _finite(f['cost']):
                out['index'] = f['index']
                out['cost'] = f['cost']
                out['index_cost_as_of'] = build_date
            # 否则保留旧 index/cost 与旧 index_cost_as_of（冻结）
        merged.append(out)

    # 2) 新型号/新档位：追加
    for key, f in fresh_by_key.items():
        if key in by_key:
            continue
        out = {
            'model': f['model'], 'tier': f['tier'],
            'index': f['index'], 'cost': f['cost'], 'speed': f['speed'],
            'id': next_id,
            'speed_as_of': build_date if _finite(f['speed']) else None,
            'index_cost_as_of': build_date if (_finite(f['index']) and _finite(f['cost'])) else None,
        }
        merged.append(out)
        next_id += 1

    # 3) 按 id 排序，保证 id == 数组下标（页面 V/F 以 id 索引 D）
    merged.sort(key=lambda r: r['id'])
    for i, r in enumerate(merged):
        r['id'] = i
    return merged


# ---------------------------------------------------------------- 校验与输出
def validate(merged, ok_count):
    if ok_count == 0:
        return False, '全部型号抓取失败'
    total = len(merged)
    full = sum(1 for r in merged if _finite(r.get('index')) and _finite(r.get('speed')) and _finite(r.get('cost')))
    if total < MIN_TOTAL:
        return False, f'合并后总档位 {total} < {MIN_TOTAL}'
    if full < MIN_FULL:
        return False, f'合并后三全档位 {full} < {MIN_FULL}'
    return True, f'total={total} full={full}'


def write_data_js(records, build_dt):
    payload = {
        'generated_at': build_dt.isoformat(timespec='seconds'),
        'records': records,
    }
    js = 'window.__PARETO_DATA__=' + json.dumps(payload, ensure_ascii=False, separators=(',', ':')) + ';\n'
    DATA_JS.write_text(js, encoding='utf-8')


def summarize(merged):
    stale = {}
    for r in merged:
        d = r.get('index_cost_as_of')
        if d:
            stale.setdefault(d, set()).add(r['model'])
    full = sum(1 for r in merged if _finite(r.get('index')) and _finite(r.get('speed')) and _finite(r.get('cost')))
    return full, stale


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--seed', help='data.js 不存在时用于初始化的种子文件')
    ap.add_argument('--models', help='逗号分隔，覆盖默认型号清单')
    ap.add_argument('--dry-run', action='store_true', help='只打印摘要，不写 data.js')
    args = ap.parse_args()

    models = [m.strip() for m in args.models.split(',')] if args.models else DEFAULT_MODELS
    build_dt = datetime.datetime.now().astimezone()
    build_date = build_dt.strftime('%Y-%m-%d')
    print(f'== build_data @ {build_dt.isoformat(timespec="seconds")} ==', file=sys.stderr)

    state, state_gen = load_state()
    if state is None:
        if not args.seed:
            print('[FATAL] data.js 不存在且未提供 --seed', file=sys.stderr)
            return 2
        state, state_gen = load_seed(args.seed)
        print(f'== 用种子初始化：{len(state)} 条（seed generated_at={state_gen}）==', file=sys.stderr)
    else:
        print(f'== 现有 data.js：{len(state)} 条（generated_at={state_gen}）==', file=sys.stderr)

    fresh, ok, failed = fetch_records(models)
    print(f'== 抓取：成功 {len(ok)} 型号 / 失败 {len(failed)} 型号，新记录 {len(fresh)} 条 ==', file=sys.stderr)
    if failed:
        print(f'   失败型号：{failed}', file=sys.stderr)

    merged = merge(state, fresh, build_date)
    okmsg, detail = validate(merged, len(ok))
    full, stale = summarize(merged)
    print(f'== 合并后：{detail}；三全档 {full} ==', file=sys.stderr)
    for d, ms in sorted(stale.items()):
        print(f'   index/cost as-of {d}: {sorted(ms)}', file=sys.stderr)

    if not okmsg:
        print(f'[FATAL] 校验失败：{detail} —— 不写 data.js', file=sys.stderr)
        return 3
    if args.dry_run:
        print('== dry-run：未写盘 ==', file=sys.stderr)
        return 0

    write_data_js(merged, build_dt)
    print(f'== 已写 {DATA_JS}（{len(merged)} 条）==', file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main())