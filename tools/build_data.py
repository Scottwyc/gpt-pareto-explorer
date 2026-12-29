#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_data.py —— Combined Pareto Explorer（GPT · Gemini · Claude）纯最新 AA 实时抓取脚本。

口径（Owner 2026-12-30 拍板）：
- **不使用历史冻结快照**，每次直接从 Artificial Analysis 在线抓取全部 20 个模型的最新值。
- 某型号/档位若在 AA 当前返回 null/缺失（如部分旧 GPT 已下架 index/cost），则如实保留 null，不借用旧值。
- 全部记录均为同一次运行抓取（统一 generated_at）。

失败处理（供 GitHub Actions 使用）：
- 全部型号抓取失败 → 退出码 2，不写 data.js（保留上一份已提交数据）。
- 抓取后数据严重退化（总档位 < 80 或三全档 < 50）→ 退出码 3，不写 data.js。
- 其余情况写 data.js 并退出 0。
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

GPT_MODELS = [
    'gpt-5-6-luna', 'gpt-6-luna', 'gpt-6-1-sol', 'gpt-5-6-terra',
    'gpt-5-6-sol', 'gpt-6-astra', 'gpt-6-1-terra', 'gpt-6-2-astra',
    'gpt-6-2-sol', 'gpt-6-3-astra',
]
GEMINI_MODELS = [
    'gemini-helium', 'gemini-4-hydrogen', 'gemini-4-neon', 'gemini-4-carbon',
]
CLAUDE_MODELS = [
    'claude-opus-5-6', 'claude-sonnet-5-6', 'claude-fable-5-2',
    'claude-opus-5-5', 'claude-sonnet-5-5', 'claude-haiku-5-5',
]
DEFAULT_MODELS = GPT_MODELS + GEMINI_MODELS + CLAUDE_MODELS

# Antigravity (11435 agy Pro) 实际暴露的 Gemini/Claude 档位；其余标 agy_exposed=False（†）
AGY_EFFORTS = {
    'gemini-helium': {'low', 'medium', 'high', 'xhigh'},
    'gemini-4-hydrogen': {'low', 'medium', 'high', 'xhigh'},
    'gemini-4-neon': {'low', 'medium', 'high', 'xhigh'},
    'gemini-4-carbon': {'low', 'medium', 'high'},
    'claude-opus-5-5': {'low', 'medium', 'high'},
    'claude-sonnet-5-5': {'low', 'medium', 'high'},
}
UA = {'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36'}
MIN_TOTAL = 80
MIN_FULL = 50


def family_of(model: str) -> str:
    if model.startswith('gpt-'):
        return 'gpt'
    if model.startswith('gemini-'):
        return 'gemini'
    if model.startswith('claude-'):
        return 'claude'
    return 'other'


def _finite(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _get(url: str, tries: int = 3, timeout: int = 25) -> str:
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode('utf-8', 'ignore')
        except Exception as e:
            last = e
            if i < tries - 1:
                time.sleep(3 * (i + 1))
    raise last


def _decode_next_f(html: str):
    for raw in re.findall(r'self\.__next_f\.push\((\[.*?\])\)</script>', html):
        try:
            block = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if len(block) > 1 and isinstance(block[1], str):
            yield block[1]


def extract_model(html: str, model: str) -> dict:
    found = {}
    for block in _decode_next_f(html):
        for m in re.finditer(r'\{"id":"[^"]+","slug":"' + re.escape(model) + r'(?:-[a-z0-9-]+)?"', block):
            try:
                obj, _ = json.JSONDecoder().raw_decode(block[m.start():])
            except json.JSONDecodeError:
                continue
            if obj.get('release', {}).get('slug') != model or not isinstance(obj.get('effort'), dict):
                continue
            found[obj['slug']] = obj
    return found


def fetch_records(models: list[str], build_date: str):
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
            for slug, obj in sorted(objs.items()):
                perf = obj.get('performance') or {}
                headline = perf.get('headline') or obj.get('headline') or {}
                cost = ((obj.get('intelligenceIndexCostPerTask') or {}).get('cost') or {}).get('total')
                idx = obj.get('intelligenceIndex')
                spd = headline.get('outputSpeed')
                ttft = headline.get('timeToFirstToken')
                tier = obj['effort'].get('slug')
                records.append({
                    'model': model,
                    'family': family_of(model),
                    'tier': tier,
                    'index': idx if _finite(idx) else None,
                    'speed': spd if _finite(spd) else None,
                    'cost': cost if _finite(cost) else None,
                    'ttft': ttft if _finite(ttft) else None,
                    'speed_as_of': build_date if _finite(spd) else None,
                    'index_cost_as_of': build_date if (_finite(idx) and _finite(cost)) else None,
                    'agy_exposed': tier in AGY_EFFORTS.get(model, set()),
                })
            ok.append(model)
            print(f'  [OK] {model}: {len(objs)} 档', file=sys.stderr)
        except Exception as e:
            failed.append(model)
            print(f'  [ERR] {model}: {type(e).__name__}: {e}', file=sys.stderr)
    return records, ok, failed


def validate(records: list[dict], ok_count: int):
    if ok_count == 0:
        return False, '全部型号抓取失败'
    total = len(records)
    full = sum(1 for r in records if _finite(r.get('index')) and _finite(r.get('speed')) and _finite(r.get('cost')))
    if total < MIN_TOTAL:
        return False, f'抓取总档位 {total} < {MIN_TOTAL}'
    if full < MIN_FULL:
        return False, f'抓取三全档位 {full} < {MIN_FULL}'
    return True, f'total={total} full3={full}'


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()

    build_dt = datetime.datetime.now().astimezone()
    build_date = build_dt.strftime('%Y-%m-%d')
    print(f'== live fetch from AA @ {build_dt.isoformat(timespec="seconds")} (no snapshot fallback) ==', file=sys.stderr)

    fresh, ok, failed = fetch_records(DEFAULT_MODELS, build_date)
    print(f'== 抓取：成功 {len(ok)} / 失败 {len(failed)}，记录 {len(fresh)} ==', file=sys.stderr)
    if failed:
        print(f'   失败型号：{failed}', file=sys.stderr)

    for i, r in enumerate(fresh):
        r['id'] = i

    okmsg, detail = validate(fresh, len(ok))
    by_fam = {}
    for r in fresh:
        by_fam.setdefault(r['family'], [0, 0])
        by_fam[r['family']][0] += 1
        if _finite(r['index']) and _finite(r['speed']) and _finite(r['cost']):
            by_fam[r['family']][1] += 1
    print(f'== 汇总：{detail} ==', file=sys.stderr)
    for fam, (tot, full) in sorted(by_fam.items()):
        print(f'   family={fam:6s}: total={tot:2d}, full3={full:2d}', file=sys.stderr)

    if not okmsg:
        print(f'[FATAL] 校验失败：{detail} —— 不写 data.js', file=sys.stderr)
        return 3
    if args.dry_run:
        print('== dry-run：未写盘 ==', file=sys.stderr)
        return 0

    payload = {
        'generated_at': build_dt.isoformat(timespec='seconds'),
        'source': 'artificialanalysis.ai live (no frozen snapshots)',
        'records': fresh,
    }
    DATA_JS.write_text(
        'window.__PARETO_DATA__=' + json.dumps(payload, ensure_ascii=False, separators=(',', ':')) + ';\n',
        encoding='utf-8',
    )
    print(f'== 已写纯实时 {DATA_JS}（{len(fresh)} 条）==', file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main())
