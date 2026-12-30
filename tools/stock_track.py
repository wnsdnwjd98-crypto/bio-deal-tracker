#!/usr/bin/env python3
"""딜·임상 이벤트 전후 주가 반응 계산 → data/prices.json
사용: python3 tools/stock_track.py <data_dir>
주가: Yahoo Finance chart API(일봉 종가, 수정주가 adjclose 우선). 기준가 = 이벤트일 직전 거래일 종가(D-1).
r["-20"], r["-5"] = D-20(또는 D-5) 종가 대비 D-1 종가 수익률(사전 움직임). D+k = 이벤트일 당일 또는 이후 첫 거래일을 D+0(=D+1 표기 아님)으로 두고 k번째 거래일 종가. 화면 표기 D+1 = 첫 거래일 종가."""
import json, sys, time, datetime as dt, urllib.request, urllib.parse
D = sys.argv[1] if len(sys.argv) > 1 else "data"
J = lambda n: json.load(open(f"{D}/{n}.json", encoding="utf-8"))
deals, results, tick = J("deals"), J("results"), J("tickers")
WIN = [-20, -5, 1, 5, 20, 60]
UA = {"User-Agent": "Mozilla/5.0"}
cache = {}
def hist(t):
    if t in cache: return cache[t]
    p1 = int(dt.datetime(2025, 11, 1).timestamp()); p2 = int(time.time()) + 86400
    u = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(t)}?period1={p1}&period2={p2}&interval=1d&events=split"
    for a in range(3):
        try:
            r = json.load(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30))["chart"]["result"][0]
            break
        except Exception as e:
            err = e; time.sleep(2 + a * 3)
    else:
        cache[t] = None; print("FAIL", t, err, file=sys.stderr); return None
    tz = r["meta"].get("gmtoffset", 0)
    ts = [dt.datetime.utcfromtimestamp(x + tz).strftime("%Y-%m-%d") for x in r.get("timestamp", [])]
    q = (r["indicators"].get("adjclose") or [{}])[0].get("adjclose") or r["indicators"]["quote"][0]["close"]
    rows = [(d, c) for d, c in zip(ts, q) if c is not None]
    cache[t] = {"rows": rows, "name": r["meta"].get("longName") or r["meta"].get("shortName") or "", "cur": r["meta"].get("currency", "")}
    time.sleep(0.4)
    return cache[t]
def calc(h, date):
    rows = h["rows"]; dates = [d for d, _ in rows]
    i0 = next((i for i, d in enumerate(dates) if d >= date), None)
    if i0 is None or i0 == 0: return None
    base = rows[i0 - 1][1]
    def at(k):  # k>=1: k번째 거래일(이벤트일 포함), k<0: 이벤트 전
        if k > 0:
            j = i0 + k - 1
            return rows[j][1] / base * 100 - 100 if j < len(rows) else None
        j = i0 - 1 + k  # 사전 움직임: D+k 종가 → D-1 종가 수익률
        return base / rows[j][1] * 100 - 100 if j >= 0 else None
    r = {str(k): at(k) for k in WIN}
    r["cur"] = rows[-1][1] / base * 100 - 100
    ser = [[k, round(rows[i0 - 1 + k][1] / base * 100, 2)] for k in range(-20, 61) if 0 <= i0 - 1 + k < len(rows)]
    return {"base_date": rows[i0 - 1][0], "d0": rows[i0][0], "last": rows[-1][0], "r": r, "ser": ser, "n_after": len(rows) - i0}
ev = []
for d in deals:
    t = tick.get(d["target"])
    if t and d["date"]: ev.append(("딜", d["id"], d["target"], t, d["date"], f'{d["buyer"]} {d["type"]} · {d["asset"]}', d.get("total"), d["region"]))
for x in results:
    t = tick.get(x["company"])
    if t and x["date"]: ev.append((x["outcome"], x["id"], x["company"], t, x["date"], f'{x["drug"]} · {x["trial"]} · {x["indication"]}', None, ""))
out, skipped = [], []
for kind, eid, co, t, date, desc, total, region in ev:
    if len(date) != 10: skipped.append({"id": eid, "company": co, "date": date, "why": "발표일이 월 단위로만 확인됨"}); continue
    h = hist(t["ticker"]); b = hist(t["bench"])
    if not h or not h["rows"]: skipped.append({"id": eid, "company": co, "date": date, "why": f'{t["ticker"]} 주가 조회 실패'}); continue
    c = calc(h, date)
    if not c: skipped.append({"id": eid, "company": co, "date": date, "why": "이벤트일 전후 주가 없음(상장 전 또는 데이터 시작 전)"}); continue
    cb = calc(b, date) if b and b["rows"] else None
    ex = {k: (v - cb["r"][k]) if (v is not None and cb and cb["r"].get(k) is not None) else None for k, v in c["r"].items()}
    rnd = lambda m: {k: (round(v, 2) if v is not None else None) for k, v in m.items()}
    out.append({"id": eid, "kind": kind, "company": co, "ticker": t["ticker"], "yname": h["name"], "currency": h["cur"],
                "bench": t["bench"], "date": date, "desc": desc, "total": total, "region": region,
                "base_date": c["base_date"], "d0": c["d0"], "last": c["last"], "n_after": c["n_after"],
                "r": rnd(c["r"]), "ex": rnd(ex), "ser": c["ser"], "bser": cb["ser"] if cb else []})
out.sort(key=lambda x: x["date"], reverse=True)
asof = max((x["last"] for x in out), default="")
json.dump({"asof": asof, "generated": dt.datetime.utcnow().strftime("%Y-%m-%dT%H:%MZ"), "source": "Yahoo Finance (일봉 수정종가)",
           "events": out, "skipped": skipped}, open(f"{D}/prices.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
print(f"events {len(out)} skipped {len(skipped)} asof {asof}")
