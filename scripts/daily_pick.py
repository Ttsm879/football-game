#!/usr/bin/env python3
"""每日二串一推荐：抓竞彩网赔率 -> AI/赔率隐含概率分析 -> 选二串一 -> 写报告。

用法：
    python scripts/daily_pick.py

环境变量：
    DEEPSEEK_API_KEY   DeepSeek 密钥（可选，未配置时用赔率隐含概率）
    DEEPSEEK_BASE_URL  DeepSeek API 地址，默认 https://api.deepseek.com
    DEEPSEEK_MODEL     模型名，默认 deepseek-chat
    SPORTTERY_API_URL  竞彩网赔率接口（一般无需改）
"""
import itertools
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

SPORTTERY_URL = os.getenv(
    "SPORTTERY_API_URL",
    "https://webapi.sporttery.cn/gateway/uniform/football/getMatchCalculatorV1.qry",
)
HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "Referer": "https://www.sporttery.cn/",
    "Origin": "https://www.sporttery.cn",
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
}
CN_TZ = timezone(timedelta(hours=8))

SYSTEM = (
    "你是一名审慎的足球概率分析器。根据给定赛事和胜平负赔率，输出严格 JSON 对象，"
    '键为 "matches"，值为数组。每项包含 match_no, home, draw, away'
    "（0到1且和为1）, pick（只能是 主胜/平/客胜）, probability（0到1）, "
    "reason（三条简短中文理由）, score（0到100）。"
    "不要声称掌握未提供的伤停或近期战绩；信息不足时只根据赔率隐含概率分析。"
    "只输出 JSON，不要多余文字。"
)

PICK_ODDS_KEY = {"主胜": "home_odds", "平": "draw_odds", "客胜": "away_odds"}


def fetch_matches(target):
    import time

    payload = None
    last_exc = None
    for attempt in range(3):
        try:
            resp = httpx.get(
                SPORTTERY_URL,
                params={"channel": "c", "poolCode": "had"},
                headers=HEADERS,
                timeout=30,
                follow_redirects=True,
            )
            resp.raise_for_status()
            payload = resp.json()
            break
        except Exception as exc:
            last_exc = exc
            print("抓取失败，第 " + str(attempt + 1) + "/3 次：" + str(exc))
            if attempt < 2:
                time.sleep(3 * (2 ** attempt))
    if payload is None:
        raise last_exc
    if str(payload.get("errorCode")) != "0" or not payload.get("success"):
        raise RuntimeError(payload.get("errorMessage") or "竞彩网返回异常")
    out = []
    for group in (payload.get("value") or {}).get("matchInfoList") or []:
        for item in group.get("subMatchList") or []:
            if (
                item.get("businessDate") != target
                or item.get("isHide")
                or item.get("matchStatus") != "Selling"
            ):
                continue
            had = item.get("had") or {}
            try:
                odds = [float(had["h"]), float(had["d"]), float(had["a"])]
            except (KeyError, TypeError, ValueError):
                continue
            out.append(
                {
                    "source_id": int(item["matchId"]),
                    "match_no": item["matchNumStr"],
                    "league": item["leagueAbbName"],
                    "home_team": item["homeTeamAllName"],
                    "away_team": item["awayTeamAllName"],
                    "match_time": f"{item['matchDate']} {item['matchTime'][:5]}",
                    "home_odds": odds[0],
                    "draw_odds": odds[1],
                    "away_odds": odds[2],
                }
            )
    return list({m["source_id"]: m for m in out}.values())


def fallback(matches):
    out = []
    for m in matches:
        odds = [m["home_odds"], m["draw_odds"], m["away_odds"]]
        inv = [1 / x for x in odds]
        total = sum(inv)
        ps = [x / total for x in inv]
        idx = max(range(3), key=ps.__getitem__)
        out.append(
            {
                "match_no": m["match_no"],
                "home": round(ps[0], 4),
                "draw": round(ps[1], 4),
                "away": round(ps[2], 4),
                "pick": ["主胜", "平", "客胜"][idx],
                "probability": round(ps[idx], 4),
                "reason": [
                    "赔率隐含概率在三个赛果中最高",
                    "市场定价方向相对清晰",
                    "风险指标处于策略可接受区间",
                ],
                "score": round(55 + ps[idx] * 45),
            }
        )
    return out, "赔率隐含概率（未配置 AI 密钥）"


def analyze(matches):
    key = os.getenv("DEEPSEEK_API_KEY")
    if not key:
        return fallback(matches)
    model = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
    try:
        resp = httpx.post(
            os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
            + "/chat/completions",
            headers={"Authorization": "Bearer " + key},
            json={
                "model": model,
                "messages": [
                    {"role": "system", "content": SYSTEM},
                    {
                        "role": "user",
                        "content": json.dumps(
                            [
                                {k: v for k, v in m.items() if k != "source_id"}
                                for m in matches
                            ],
                            ensure_ascii=False,
                        ),
                    },
                ],
                "temperature": 0.2,
                "response_format": {"type": "json_object"},
            },
            timeout=60,
        )
        resp.raise_for_status()
        raw = json.loads(resp.json()["choices"][0]["message"]["content"])
        data = raw.get("matches", raw) if isinstance(raw, dict) else raw
        if not isinstance(data, list):
            raise ValueError("AI 输出格式异常")
        return data, "DeepSeek AI（" + model + "）"
    except Exception as exc:
        print("AI 调用失败，回退赔率概率:", exc)
        return fallback(matches)


def write_report(target, lines):
    reports = Path("reports")
    reports.mkdir(parents=True, exist_ok=True)
    text = "\n".join(lines).rstrip() + "\n"
    (reports / (target + ".md")).write_text(text, encoding="utf-8")
    Path("latest-pick.md").write_text(text, encoding="utf-8")
    print("报告已写入 reports/" + target + ".md 与 latest-pick.md")


def main():
    now = datetime.now(CN_TZ)
    target = str(now.date())
    lines = [
        "# 每日二串一推荐 · " + target,
        "",
        "> 生成时间：" + now.strftime("%Y-%m-%d %H:%M:%S") + "（北京时间）",
        "",
    ]
    try:
        matches = fetch_matches(target)
    except Exception as exc:
        lines += [
            "## 今日休息",
            "",
            "赛事获取失败：" + str(exc),
            "",
            "> 数据源为竞彩网官方接口，接口异常或维护时会显示今日休息。",
        ]
        write_report(target, lines)
        return

    if len(matches) < 2:
        lines += ["## 今日休息", "", "在售赛事不足两场（" + str(len(matches)) + " 场），不生成推荐。"]
        write_report(target, lines)
        return

    preds, source = analyze(matches)
    cands = []
    for m, p in zip(matches, preds):
        try:
            odds = float(m[PICK_ODDS_KEY[p["pick"]]])
        except (KeyError, TypeError, ValueError):
            continue
        cands.append((m, p, odds))

    lines += [
        "数据源：竞彩网官方 · 在售赛事 " + str(len(matches)) + " 场 · 分析方式：" + source,
        "",
    ]
    combos = [c for c in itertools.combinations(cands, 2) if c[0][2] * c[1][2] >= 2.0]
    if not combos:
        lines += ["## 今日休息", "", "无总赔率达到 2.00 的二串一组合。"]
        write_report(target, lines)
        return

    best = max(combos, key=lambda c: c[0][1]["probability"] * c[1][1]["probability"])
    total = best[0][2] * best[1][2]
    prob = best[0][1]["probability"] * best[1][1]["probability"]
    lines += [
        "## 今日推荐 · 二串一",
        "",
        "- 总赔率：**" + format(total, ".2f") + "**",
        "- 命中概率（模型估计）：**" + format(prob * 100, ".1f") + "%**",
        "",
        "| 场次 | 联赛 | 对阵 | 开赛 | 推荐 | 赔率 | 概率 |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for m, p, odds in best:
        lines.append(
            "| " + m["match_no"] + " | " + m["league"] + " | "
            + m["home_team"] + " vs " + m["away_team"] + " | "
            + m["match_time"] + " | " + p["pick"] + " | "
            + format(odds, ".2f") + " | " + format(p["probability"] * 100, ".1f") + "% |"
        )
    lines += ["", "## 分析理由", ""]
    for i, (m, p, odds) in enumerate(best, 1):
        lines.append(
            "**" + str(i) + ". " + m["match_no"] + " " + m["home_team"]
            + " vs " + m["away_team"] + " · 推荐 " + p["pick"] + "**"
        )
        for reason in p.get("reason", []):
            lines.append("- " + str(reason))
        lines.append("")
    lines += [
        "---",
        "",
        "> 风险提示：以上为模型基于公开赔率的预测结果，仅供娱乐参考，不构成任何投注建议。",
    ]
    write_report(target, lines)


if __name__ == "__main__":
    main()
