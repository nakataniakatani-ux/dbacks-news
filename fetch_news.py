"""Dbacksのニュースを集めて日本語に翻訳・要約し、index.html を作るスクリプト"""
import difflib
import json
import os
import re
import html
import time
import urllib.request
from datetime import datetime, timezone, timedelta

import feedparser

FEEDS = [
    "https://news.google.com/rss/search?q=Arizona+Diamondbacks&hl=en-US&gl=US&ceid=US:en",
    "https://www.mlb.com/dbacks/feeds/news/rss.xml",
    "https://www.azsnakepit.com/rss/index.xml",
]
MAX_ITEMS = 30       # 表示する記事数
LOAD_ITEMS = 40      # 重複を除く前に読み込む記事数
CACHE_FILE = "translations.json"
CACHE_VERSION = 3
GEMINI_MODEL = "gemini-3.5-flash-lite"
CLAUDE_MODEL = "claude-haiku-5-5"
JST = timezone(timedelta(hours=9))

# 題名による重複判定のきびしさ(小さくすると、より多く重複とみなす)
JACCARD_LIMIT = 0.6
RATIO_LIMIT = 0.85

PROMPT = """あなたは野球に詳しい翻訳者です。MLBのニュース記事を日本語にしてください。
ルール:
- Arizona Diamondbacks は「Dbacks」と書く
- 他のチーム名もカタカナにせず、英語のまま書く(例: Dodgers, Padres, Red Sox, Angels)
- 選手名はカタカナ表記(例: Corbin Carroll → コービン・キャロル)
- 野球用語は日本の野球ファンが使う言い方にする
- title は自然な日本語のタイトルに翻訳する
- body(記事本文)がある場合、summary_ja には本文の要点を、自分の言葉で3〜4文の日本語にまとめる。原文をそのまま訳さない
- body が空なら、summary_ja は summary の翻訳にする。summary も空なら空文字にする
- idは入力の番号をそのまま返す
- 出力はJSON配列のみ。説明やコードブロックは不要
入力は {id, title, summary, body} の配列です。
出力は、必ず title_ja と summary_ja という項目名を使い、{id, title_ja, summary_ja} の配列にしてください。
"""

DEDUPE_PROMPT = """次は野球ニュース記事の題名の一覧です({id, title} の配列)。
同じ出来事・同じ話題を扱っている記事(媒体が違っても内容が同じもの)を探して、グループにしてください。
ルール:
- 同じ出来事についての記事だけを同じグループにする(言い回しや媒体が違ってもよい)
- 同じ選手やチームの記事でも、別の出来事・別の回なら別のグループにする
- 迷うときは、まとめずに別にする
- 重複のあるグループだけを、idの配列の配列で出力する(例: [[0,5],[3,8,9]])
- 重複がなければ [] と出力する
- 出力はJSONのみ。説明やコードブロックは不要
"""


def clean(text):
    text = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def norm_title(t):
    """題名から媒体名(' - Yahoo Sports' など)を除き、単語のリストにする"""
    t = re.sub(r"\s[-–—|]\s[^-–—|]{2,40}$", "", t)
    return re.findall(r"[a-z0-9]+", t.lower())


def similar(a, b):
    ta, tb = norm_title(a), norm_title(b)
    if not ta or not tb:
        return False
    sa, sb = set(ta), set(tb)
    jaccard = len(sa & sb) / len(sa | sb)
    ratio = difflib.SequenceMatcher(None, " ".join(ta), " ".join(tb)).ratio()
    return jaccard >= JACCARD_LIMIT or ratio >= RATIO_LIMIT


def quality(a):
    """重複したとき、どちらを残すか(本文があり、要約が長いほうが良い)"""
    return (1 if a["body"] else 0, len(a["summary"]))


def dedupe(articles):
    kept = []
    for a in articles:
        for i, k in enumerate(kept):
            if similar(a["title"], k["title"]):
                if quality(a) > quality(k):
                    kept[i] = a
                break
        else:
            kept.append(a)
    kept.sort(key=lambda x: x["time"], reverse=True)
    return kept


def fetch_body(url):
    """記事ページから本文(段落)を取り出す。取れなければ空文字。"""
    if "news.google.com" in url:
        return ""
    try:
        req = urllib.request.Request(
            url, headers={"User-Agent": "Mozilla/5.0 (compatible; personal-dbacks-news)"}
        )
        with urllib.request.urlopen(req, timeout=10) as r:
            raw = r.read(1_500_000).decode("utf-8", errors="ignore")
        paras = re.findall(r"<p[^>]*>(.*?)</p>", raw, flags=re.S | re.I)
        texts = [clean(p) for p in paras]
        text = " ".join(t for t in texts if len(t) > 40)
        return text[:3000]
    except Exception as ex:
        print("本文取得失敗:", url[:70], ex)
        return ""


def load_articles():
    articles, seen = [], set()
    for url in FEEDS:
        feed = feedparser.parse(url)
        for e in feed.entries:
            link = e.get("link")
            if not link or link in seen:
                continue
            seen.add(link)
            published = e.get("published_parsed") or e.get("updated_parsed")
            ts = datetime(*published[:6], tzinfo=timezone.utc) if published else datetime.now(timezone.utc)
            summary = clean(e.get("summary", ""))
            title = clean(e.get("title", ""))
            if summary.startswith(title[:30]):
                summary = ""
            body = ""
            if e.get("content"):
                body = clean(e["content"][0].get("value", ""))[:3000]
            articles.append({
                "id": link,
                "title": title,
                "summary": summary[:400],
                "body": body if len(body) > 300 else "",
                "source": clean(e.get("source", {}).get("title", "")) or feed.feed.get("title", ""),
                "time": ts,
            })
    articles.sort(key=lambda a: a["time"], reverse=True)
    before = len(articles)
    articles = dedupe(articles)
    print(f"題名の比較で重複記事を {before - len(articles)} 件除外しました")
    return articles[:LOAD_ITEMS]


def call_gemini(prompt):
    key = os.environ["GEMINI_API_KEY"]
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
    body = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json"},
    }).encode("utf-8")
    for _ in range(3):
        try:
            req = urllib.request.Request(
                url, data=body,
                headers={"Content-Type": "application/json", "x-goog-api-key": key},
            )
            with urllib.request.urlopen(req, timeout=120) as r:
                data = json.load(r)
            return data["candidates"][0]["content"]["parts"][0]["text"]
        except Exception as ex:
            print("Gemini呼び出し失敗:", ex)
            time.sleep(20)
    return "[]"


def call_claude(prompt):
    import anthropic
    client = anthropic.Anthropic()
    msg = client.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=4000,
        messages=[{"role": "user", "content": prompt}],
    )
    return msg.content[0].text


def get_caller():
    if os.environ.get("ANTHROPIC_API_KEY"):
        return call_claude
    if os.environ.get("GEMINI_API_KEY"):
        return call_gemini
    return None


def parse_json(raw):
    text = re.sub(r"^```(?:json)?|```$", "", raw.strip()).strip()
    data = json.loads(text)
    if isinstance(data, dict):
        data = next((v for v in data.values() if isinstance(v, list)), [])
    return data


def translate(items):
    caller = get_caller()
    if caller is None:
        print("APIキーが設定されていないので、翻訳せずに英語のまま表示します")
        return {}
    print("Claudeで翻訳します" if caller is call_claude else "Geminiで翻訳します")

    result = {}
    for i in range(0, len(items), 10):
        batch = items[i:i + 10]
        payload = [
            {"id": n, "title": a["title"], "summary": a["summary"], "body": a["body"]}
            for n, a in enumerate(batch)
        ]
        raw = caller(PROMPT + json.dumps(payload, ensure_ascii=False))
        try:
            for r in parse_json(raw):
                a = batch[int(r["id"])]
                result[a["id"]] = {
                    "v": CACHE_VERSION,
                    "title_ja": r.get("title_ja") or r.get("title", ""),
                    "summary_ja": r.get("summary_ja") or r.get("summary", ""),
                }
        except Exception as ex:
            print("翻訳結果の読み取りに失敗:", repr(ex))
            print("返ってきた内容の先頭:", raw[:300])
        time.sleep(5)
    return result


def ai_dedupe(articles, cache):
    """日本語の題名をAIに見せて、同じ出来事の記事を1件にまとめる"""
    caller = get_caller()
    if caller is None or len(articles) < 2:
        return articles

    def jp_title(a):
        return cache.get(a["id"], {}).get("title_ja") or a["title"]

    items = [{"id": n, "title": jp_title(a)} for n, a in enumerate(articles)]
    try:
        raw = caller(DEDUPE_PROMPT + json.dumps(items, ensure_ascii=False))
        groups = parse_json(raw)
    except Exception as ex:
        print("AIの重複判定に失敗(題名比較のみで続行):", repr(ex))
        return articles

    remove = set()
    for g in groups:
        try:
            idx = [int(i) for i in g if 0 <= int(i) < len(articles) and int(i) not in remove]
        except (TypeError, ValueError):
            continue
        if len(idx) < 2:
            continue
        best = max(idx, key=lambda i: quality(articles[i]))
        for i in idx:
            if i != best:
                remove.add(i)
                print("AI判定で除外:", jp_title(articles[i]), "→ 残す:", jp_title(articles[best]))
    print(f"AI判定で重複記事を {len(remove)} 件除外しました")
    return [a for i, a in enumerate(articles) if i not in remove]


def build_html(articles, cache):
    cards = []
    for a in articles:
        t = cache.get(a["id"], {})
        title_ja = html.escape(t.get("title_ja") or a["title"])
        summary_ja = html.escape(t.get("summary_ja", ""))
        when = a["time"].astimezone(JST).strftime("%m/%d %H:%M")
        cards.append(f"""
    <article>
      <a class="ja" href="{html.escape(a['id'])}" target="_blank" rel="noopener">{title_ja}</a>
      <p class="en">{html.escape(a['title'])}</p>
      {f'<p class="sum">{summary_ja}</p>' if summary_ja else ''}
      <p class="meta">{html.escape(a['source'])} ・ {when}</p>
    </article>""")
    updated = datetime.now(JST).strftime("%Y/%m/%d %H:%M")
    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Diamondbacks ニュースまとめ</title>
<style>
  :root {{ --bg:#fff; --fg:#222; --sub:#666; --card:#f6f3f4; --accent:#a71930; }}
  @media (prefers-color-scheme: dark) {{
    :root {{ --bg:#16161a; --fg:#eee; --sub:#aaa; --card:#23232a; --accent:#e3d4ad; }}
  }}
  body {{ font-family:-apple-system,"Hiragino Sans",sans-serif; background:var(--bg); color:var(--fg);
         max-width:720px; margin:0 auto; padding:16px; line-height:1.6; }}
  h1 {{ color:var(--accent); font-size:1.4rem; }}
  article {{ background:var(--card); border-radius:10px; padding:12px 14px; margin:12px 0; }}
  .ja {{ font-weight:bold; color:var(--fg); text-decoration:none; font-size:1.05rem; }}
  .en {{ color:var(--sub); font-size:.8rem; margin:4px 0; }}
  .sum {{ font-size:.9rem; margin:6px 0; }}
  .meta {{ color:var(--sub); font-size:.75rem; margin:0; }}
</style>
</head>
<body>
<h1>🐍 Diamondbacks ニュースまとめ</h1>
<p class="meta">最終更新: {updated}</p>
{''.join(cards)}
</body>
</html>"""


def main():
    cache = {}
    if os.path.exists(CACHE_FILE):
        with open(CACHE_FILE, encoding="utf-8") as f:
            cache = json.load(f)

    candidates = load_articles()
    new_items = [a for a in candidates if cache.get(a["id"], {}).get("v") != CACHE_VERSION]
    print(f"記事 {len(candidates)} 件、うち新規・更新 {len(new_items)} 件を処理します")
    for a in new_items:
        if not a["body"]:
            a["body"] = fetch_body(a["id"])
    print("本文を取得できた記事:", sum(1 for a in new_items if a["body"]), "件")
    if new_items:
        cache.update(translate(new_items))

    articles = ai_dedupe(candidates, cache)[:MAX_ITEMS]

    # 除外した記事の翻訳も保存しておく(次回の翻訳のやり直しを防ぐ)
    keep = {a["id"] for a in candidates}
    cache = {k: v for k, v in cache.items() if k in keep}
    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, indent=1)
    with open("index.html", "w", encoding="utf-8") as f:
        f.write(build_html(articles, cache))
    print("index.html を作成しました")


if __name__ == "__main__":
    main()
