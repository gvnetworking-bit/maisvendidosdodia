#!/usr/bin/env python3
"""
Gerador do site maisvendidosdodia.com.br

Lê os rankings oficiais do Mercado Livre (API /highlights e /trends),
monta páginas estáticas com links de afiliado e salva em ./public.

Uso:
  python build.py                 # usa a API (precisa das variáveis ML_*)
  python build.py --mock FIXTURE  # usa dados de exemplo, sem API

Variáveis de ambiente:
  ML_CLIENT_ID, ML_CLIENT_SECRET, ML_REFRESH_TOKEN  credenciais do app
  AFF_WORD   (padrão gerval20062008)  etiqueta de afiliado (matt_word)
  AFF_TOOL   (padrão 81578441)        id da ferramenta (matt_tool)
  SITE_URL   (padrão https://maisvendidosdodia.com.br)
"""
import json, os, re, sys, time, html, unicodedata, urllib.request, urllib.parse, urllib.error
from datetime import datetime, timezone, timedelta

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "public")
DATA = os.path.join(ROOT, "data")
API = "https://api.mercadolibre.com"
SITE = os.environ.get("SITE_URL", "https://maisvendidosdodia.com.br").rstrip("/")
SITE_NAME = "Mais Vendidos do Dia"
AFF_WORD = os.environ.get("AFF_WORD", "gerval20062008")
AFF_TOOL = os.environ.get("AFF_TOOL", "81578441")
BASE = os.environ.get("BASE_PATH", "").rstrip("/")  # ex.: /maisvendidosdodia enquanto o domínio não está ativo
STATIC = False  # True quando o site usa a seleção fixa (sem API)
BRT = timezone(timedelta(hours=-3))
NOW = datetime.now(BRT)
# Categorias sem ranking de produto ou fora do perfil do site
SKIP_CATS = {"MLB1743", "MLB1459", "MLB1540", "MLB218519", "MLB1953"}  # veículos, imóveis, serviços, ingressos, mais categorias


# ----------------------------------------------------------------- utilidades
def esc(s):
    return html.escape(str(s or ""), quote=True)


def slug(s):
    s = unicodedata.normalize("NFD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def brl(v):
    if v is None:
        return ""
    s = f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {s}"


def aff(url):
    """Acrescenta a etiqueta de afiliado a um link do Mercado Livre."""
    p = urllib.parse.urlsplit(url)
    q = urllib.parse.parse_qsl(p.query)
    q = [(k, v) for k, v in q if k not in ("matt_word", "matt_tool")]
    q += [("matt_word", AFF_WORD), ("matt_tool", AFF_TOOL)]
    return urllib.parse.urlunsplit((p.scheme, p.netloc, p.path, urllib.parse.urlencode(q), ""))


def img(url):
    if not url:
        return ""
    return url.replace("http://", "https://")


def write(path, content):
    full = os.path.join(OUT, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    if BASE and path.endswith(".html"):
        content = content.replace('href="/', f'href="{BASE}/').replace('src="/', f'src="{BASE}/')
    with open(full, "w", encoding="utf-8") as f:
        f.write(content)


# ---------------------------------------------------------------- API do ML
class ML:
    def __init__(self):
        self.token = None
        self.new_refresh = None

    def _post_token(self, data):
        req = urllib.request.Request(
            API + "/oauth/token",
            data=urllib.parse.urlencode(data).encode(),
            headers={"accept": "application/json", "content-type": "application/x-www-form-urlencoded"},
        )
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)

    def auth(self):
        cid, sec = os.environ["ML_CLIENT_ID"], os.environ["ML_CLIENT_SECRET"]
        rt = os.environ.get("ML_REFRESH_TOKEN", "")
        if rt:
            d = self._post_token({"grant_type": "refresh_token", "client_id": cid, "client_secret": sec, "refresh_token": rt})
            self.new_refresh = d.get("refresh_token")
        else:
            d = self._post_token({"grant_type": "client_credentials", "client_id": cid, "client_secret": sec})
        self.token = d["access_token"]
        if self.new_refresh:  # o refresh token é de uso único: guarda o novo para o workflow
            with open(os.path.join(ROOT, ".new_refresh_token"), "w") as f:
                f.write(self.new_refresh)

    def get(self, path, tries=3):
        for i in range(tries):
            req = urllib.request.Request(API + path, headers={"Authorization": f"Bearer {self.token}"})
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    return json.load(r)
            except urllib.error.HTTPError as e:
                if e.code in (404, 403, 400):
                    return None
                time.sleep(2 * (i + 1))
            except Exception:
                time.sleep(2 * (i + 1))
        return None


def fetch_live():
    ml = ML()
    ml.auth()
    cats = [c for c in (ml.get("/sites/MLB/categories") or []) if c["id"] not in SKIP_CATS]
    out = {"categories": [], "trends": []}
    for c in cats:
        hl = ml.get(f"/highlights/MLB/category/{c['id']}")
        if not hl or not hl.get("content"):
            continue
        items = []
        item_ids = [x["id"] for x in hl["content"] if x["type"] == "ITEM"]
        item_map = {}
        for i in range(0, len(item_ids), 20):
            res = ml.get("/items?ids=" + ",".join(item_ids[i:i + 20]) + "&attributes=id,title,price,original_price,thumbnail,pictures,permalink") or []
            for r in res:
                b = r.get("body") or {}
                if r.get("code") == 200 and b.get("id"):
                    item_map[b["id"]] = b
        for x in hl["content"]:
            pid, typ, pos = x["id"], x["type"], x["position"]
            p = None
            if typ == "PRODUCT":
                d = ml.get(f"/products/{pid}")
                if d:
                    bb = d.get("buy_box_winner") or {}
                    pics = d.get("pictures") or []
                    p = {"name": d.get("name"), "price": bb.get("price"), "original_price": bb.get("original_price"),
                         "image": pics[0]["url"] if pics else "", "url": d.get("permalink") or f"https://www.mercadolivre.com.br/p/{pid}"}
            elif typ == "USER_PRODUCT":
                d = ml.get(f"/user-products/{pid}")
                if d:
                    pics = d.get("pictures") or []
                    p = {"name": d.get("name") or d.get("title"), "price": None, "original_price": None,
                         "image": (pics[0].get("url") or pics[0].get("secure_url")) if pics else "",
                         "url": f"https://www.mercadolivre.com.br/up/{pid}"}
            else:
                b = item_map.get(pid)
                if b:
                    pics = b.get("pictures") or []
                    p = {"name": b.get("title"), "price": b.get("price"), "original_price": b.get("original_price"),
                         "image": (pics[0].get("secure_url") if pics else b.get("thumbnail")), "url": b.get("permalink")}
            if p and p.get("name") and p.get("url"):
                p.update({"id": pid, "type": typ, "position": pos})
                items.append(p)
        if len(items) >= 5:
            out["categories"].append({"id": c["id"], "name": c["name"], "items": items})
        time.sleep(0.3)
    tr = ml.get("/trends/MLB") or []
    out["trends"] = [{"keyword": t.get("keyword"), "url": t.get("url")} for t in tr if t.get("keyword")][:50]
    return out


# --------------------------------------------------------- histórico e movimento
def apply_history(data):
    path = os.path.join(DATA, "history.json")
    try:
        hist = json.load(open(path, encoding="utf-8"))
    except Exception:
        hist = {}
    today = NOW.strftime("%Y-%m-%d")
    prev_day = sorted([d for d in hist if d < today])[-1:] if hist else []
    prev = hist.get(prev_day[0], {}) if prev_day else {}
    snap = {}
    for c in data["categories"]:
        old = prev.get(c["id"], {})
        snap[c["id"]] = {}
        for it in c["items"]:
            snap[c["id"]][it["id"]] = it["position"]
            it["prev"] = old.get(it["id"])
            it["_hist"] = bool(prev)
            # dias seguidos no ranking
            days = 1
            for d in sorted(hist, reverse=True):
                if d >= today:
                    continue
                if it["id"] in hist[d].get(c["id"], {}):
                    days += 1
                else:
                    break
            it["days"] = days
        c["new_count"] = sum(1 for it in c["items"] if it["prev"] is None) if prev else 0
    hist[today] = snap
    for d in sorted(hist)[:-30]:  # guarda 30 dias
        del hist[d]
    os.makedirs(DATA, exist_ok=True)
    json.dump(hist, open(path, "w", encoding="utf-8"), ensure_ascii=False)
    json.dump(data, open(os.path.join(DATA, "latest.json"), "w", encoding="utf-8"), ensure_ascii=False)


# ------------------------------------------------------------------- páginas
CSS_VER = str(int(time.time()))


def page(title, desc, path, body, schema=None, crumbs=None):
    canon = f"{SITE}{path}"
    ld = f'<script type="application/ld+json">{json.dumps(schema, ensure_ascii=False)}</script>' if schema else ""
    crumb_html = ""
    if crumbs:
        parts = [f'<a href="/">Início</a>'] + [f'<a href="{esc(u)}">{esc(n)}</a>' if u else f"<span>{esc(n)}</span>" for n, u in crumbs]
        crumb_html = f'<nav class="crumbs" aria-label="Você está em">{" › ".join(parts)}</nav>'
    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{canon}">
<meta property="og:type" content="website"><meta property="og:site_name" content="{SITE_NAME}">
<meta property="og:title" content="{esc(title)}"><meta property="og:description" content="{esc(desc)}"><meta property="og:url" content="{canon}">
<meta name="theme-color" content="#0a2540">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://http2.mlstatic.com">
<link href="https://fonts.googleapis.com/css2?family=Hanken+Grotesk:wght@300;500;700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/style.css?v={CSS_VER}">
{ld}
</head>
<body>
<header class="top"><div class="wrap bar">
<a class="logo" href="/"><span class="dot" aria-hidden="true"></span>{SITE_NAME}</a>
<nav class="menu"><a href="/categorias/">Categorias</a>{'' if STATIC else '<a href="/em-alta/">Buscas em alta</a>'}<a href="/sobre/">Como funciona</a></nav>
</div></header>
{crumb_html}
<main>{body}</main>
<footer class="foot"><div class="wrap">
<p><b>{SITE_NAME}</b> mostra todos os dias os produtos mais vendidos de cada categoria do Mercado Livre, a partir dos rankings oficiais da plataforma.</p>
<p>Transparência: participamos do Programa de Afiliados do Mercado Livre. Quando você compra pelos nossos links, recebemos uma comissão, sem nenhum custo a mais para você. Preços e estoque podem mudar a qualquer momento. Confira sempre na página do produto.</p>
<p><a href="/sobre/">Como funciona</a> · <a href="/privacidade/">Privacidade</a> · <a href="/categorias/">Todas as categorias</a></p>
<p class="small">Não somos o Mercado Livre nem temos ligação oficial com ele. Mercado Livre é marca de seus respectivos donos.</p>
</div></footer>
</body></html>"""


def move_badge(it):
    if it.get("prev") is None:
        return '<span class="mv new">novo</span>' if it.get("_hist") else ""
    d = it["prev"] - it["position"]
    if d > 0:
        return f'<span class="mv up" title="Subiu {d} posições desde ontem">▲ {d}</span>'
    if d < 0:
        return f'<span class="mv down" title="Caiu {-d} posições desde ontem">▼ {-d}</span>'
    return '<span class="mv same" title="Mesma posição de ontem">=</span>'


def product_card(it, cat_name=None, rank=True):
    price = brl(it.get("price"))
    old = it.get("original_price")
    off = ""
    if old and it.get("price") and old > it["price"]:
        off = f'<s>{brl(old)}</s> <span class="off">{round((1 - it["price"] / old) * 100)}% OFF</span>'
    pic = f'<img src="{esc(img(it.get("image")))}" alt="{esc(it["name"])}" loading="lazy" width="160" height="160">' if it.get("image") else '<div class="noimg"></div>'
    cat = f'<span class="cat">{esc(cat_name)}</span>' if cat_name else ""
    pos = f'<span class="pos">{it["position"]}º</span>' if rank else ""
    days = f'<span class="meta">{it["days"]} dias seguidos no ranking</span>' if it.get("days", 1) >= 3 else ""
    price_html = f'<div class="price">{price}</div><div class="was">{off}</div>' if price else '<div class="price soft">Ver preço atual</div>'
    return f"""<li class="item">
<div class="pic">{pos}{pic}</div>
<div class="info">{cat}<h3>{esc(it["name"])}</h3><div class="row">{move_badge(it)}{days}</div>
{price_html}
<a class="btn" href="{esc(it.get("aff_url") or aff(it["url"]))}" target="_blank" rel="sponsored noopener nofollow">Ver no Mercado Livre</a></div>
</li>"""


def itemlist_schema(name, items, url):
    els = []
    for it in items:
        prod = {"@type": "Product", "name": it["name"], "url": it["url"]}
        if it.get("image"):
            prod["image"] = img(it["image"])
        if it.get("price"):
            prod["offers"] = {"@type": "Offer", "price": f'{it["price"]:.2f}', "priceCurrency": "BRL", "availability": "https://schema.org/InStock"}
        els.append({"@type": "ListItem", "position": it["position"], "item": prod})
    return {"@context": "https://schema.org", "@type": "ItemList", "name": name, "url": url, "itemListElement": els}


def cat_intro(c):
    items = c["items"]
    top = items[0]
    prices = [i["price"] for i in items if i.get("price")]
    if STATIC:
        prices = [i["price"] for i in items if i.get("price")]
        txt = f'Selecionamos {len(items)} produtos de {esc(c["name"])} entre os mais vendidos e mais bem avaliados do Mercado Livre.'
        if prices:
            txt += f' Os preços vão de {brl(min(prices))} a {brl(max(prices))}.'
        return txt
    parts = [f'O produto mais vendido em {esc(c["name"])} hoje é <b>{esc(top["name"])}</b>.']
    if top.get("days", 1) >= 2:
        parts.append(f'Ele está no ranking há {top["days"]} dias seguidos.')
    if c.get("new_count"):
        n = c["new_count"]
        parts.append(f'{n} produto{"s" if n > 1 else ""} {"entraram" if n > 1 else "entrou"} no top {len(items)} desde ontem.')
    if len(prices) >= 3:
        parts.append(f'Os preços da lista vão de {brl(min(prices))} a {brl(max(prices))}.')
    ups = sorted([i for i in items if i.get("prev") and i["prev"] > i["position"]], key=lambda i: i["prev"] - i["position"], reverse=True)
    if ups:
        u = ups[0]
        parts.append(f'O que mais subiu foi {esc(u["name"])}, que ganhou {u["prev"] - u["position"]} posições.')
    return " ".join(parts)


def build(data):
    if os.path.isdir(OUT):
        import shutil
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    date_txt = data.get("as_of") or NOW.strftime("%d/%m/%Y")
    time_txt = NOW.strftime("%H:%M")
    cats = data["categories"]
    for c in cats:
        c["slug"] = slug(c["name"])

    # ---------------- páginas de categoria
    for c in cats:
        url = f"/categoria/{c['slug']}/"
        title = f"Mais vendidos em {c['name']} ({date_txt})" if STATIC else f"Mais vendidos em {c['name']} hoje ({date_txt})"
        desc = (f"Os {len(c['items'])} produtos de {c['name']} mais vendidos e bem avaliados no Mercado Livre, com preço e link direto." if STATIC
                else f"Top {len(c['items'])} de {c['name']} no Mercado Livre hoje: ranking oficial atualizado todo dia, com preço, posição e quem subiu desde ontem.")
        stamp = f"Preços consultados em {date_txt}" if STATIC else f"Atualizado em {date_txt} às {time_txt}"
        faq1 = ("Escolhemos produtos com muitas vendas e nota alta dos compradores no Mercado Livre. Em breve esta página passa a mostrar o ranking oficial de mais vendidos, atualizado todo dia." if STATIC
                else f"Do ranking oficial de mais vendidos do Mercado Livre para a categoria {esc(c['name'])}, consultado automaticamente todos os dias. Nós não escolhemos nem pagamos pelas posições.")
        others = "".join(f'<a href="/categoria/{o["slug"]}/">{esc(o["name"])}</a>' for o in cats if o is not c)
        body = f"""<section class="hero small"><div class="wrap">
<h1>Mais vendidos em {esc(c["name"])}{"" if STATIC else " hoje"}</h1>
<p class="stamp">{stamp}</p>
<p class="lead">{cat_intro(c)}</p></div></section>
<section class="band"><div class="wrap"><ol class="list">{"".join(product_card(i, rank=not STATIC) for i in c["items"])}</ol></div></section>
<section class="band alt"><div class="wrap faq">
<h2>Perguntas frequentes</h2>
<details><summary>Como os produtos foram escolhidos?</summary><p>{faq1}</p></details>
<details><summary>O preço é o mesmo do Mercado Livre?</summary><p>É o preço no momento da atualização ({date_txt}, {time_txt}). Ofertas mudam ao longo do dia, então o valor final é sempre o que aparece na página do produto.</p></details>
{"" if STATIC else '<details><summary>O que significam as setas?</summary><p>▲ mostra quantas posições o produto subiu desde a atualização de ontem, ▼ quantas caiu, e "novo" indica que ele entrou no ranking hoje.</p></details>'}
</div></section>
<section class="band"><div class="wrap"><h2>Outras categorias</h2><nav class="chips">{others}</nav></div></section>"""
        write(url.strip("/") + "/index.html", page(title, desc, url, body, itemlist_schema(title, c["items"], SITE + url), [("Categorias", "/categorias/"), (c["name"], None)]))

    # ---------------- início
    tops = [dict(c["items"][0], _cat=c) for c in cats]
    risers = []
    for c in cats:
        for it in c["items"]:
            if it.get("prev") and it["prev"] > it["position"]:
                risers.append((it["prev"] - it["position"], it, c))
    risers.sort(key=lambda x: -x[0])
    tr = data.get("trends", [])[:18]
    trend_html = "".join(f'<a href="{esc(aff(t["url"]))}" target="_blank" rel="sponsored noopener nofollow">{esc(t["keyword"])}</a>' for t in tr if t.get("url"))
    cat_links = "".join(f'<a href="/categoria/{c["slug"]}/">{esc(c["name"])}</a>' for c in cats)
    riser_html = ""
    if risers:
        riser_html = f"""<section class="band alt"><div class="wrap"><h2>Os que mais subiram desde ontem</h2>
<ol class="list grid">{"".join(product_card(it, c["name"]) for _, it, c in risers[:6])}</ol></div></section>"""
    total = sum(len(c["items"]) for c in cats)
    if STATIC:
        lead = "Os produtos mais vendidos e mais bem avaliados do Mercado Livre, separados por categoria, com preço e link direto."
        stamp = f"Preços consultados em {date_txt}"
        notas = [i.get("rating") for c in cats for i in c["items"] if i.get("rating")]
        fig3 = (f"{min(notas):.1f}+".replace(".", ",")) if notas else str(len(cats))
        fig3_txt = "nota mínima dos compradores" if notas else "categorias"
    else:
        lead = "Todo dia, às 6h, consultamos o ranking oficial de cada categoria e mostramos aqui o que os brasileiros mais estão comprando, com preço e movimento no ranking."
        stamp = f"Atualizado em {date_txt} às {time_txt}"
        fig3, fig3_txt = len(risers), "subiram desde ontem"
    trend_sec = (f'<section class="band"><div class="wrap"><h2>O que o Brasil está buscando agora</h2><nav class="chips hot">{trend_html}</nav><p class="meta"><a href="/em-alta/">Ver todas as buscas em alta</a></p></div></section>' if trend_html else "")
    body = f"""<section class="hero"><div class="wrap herogrid">
<div><h1>Os mais vendidos do Mercado Livre{"" if STATIC else ", hoje"}</h1>
<p class="lead">{lead}</p>
<p class="stamp">{stamp}</p></div>
<div class="figs"><div><b>{len(cats)}</b>categorias</div><div><b>{total}</b>{"produtos selecionados" if STATIC else "produtos no ranking"}</div><div><b>{fig3}</b>{fig3_txt}</div></div>
</div></section>
<section class="band"><div class="wrap"><h2>O nº 1 de cada categoria</h2>
<ol class="list grid">{"".join(product_card(t, t["_cat"]["name"], rank=False) for t in tops)}</ol></div></section>
{riser_html}
{trend_sec}
<section class="band alt"><div class="wrap"><h2>Todas as categorias</h2><nav class="chips">{cat_links}</nav></div></section>"""
    schema = {"@context": "https://schema.org", "@type": "WebSite", "name": SITE_NAME, "url": SITE + "/"}
    write("index.html", page(f"Mais vendidos do Mercado Livre{'' if STATIC else ' hoje'} ({date_txt}) | {SITE_NAME}",
                             "Ranking diário dos produtos mais vendidos do Mercado Livre em cada categoria, com preço, quem subiu e as buscas em alta. Atualizado todo dia.",
                             "/", body, schema))

    # ---------------- categorias (índice)
    rows = "".join(f'<li><a href="/categoria/{c["slug"]}/"><b>{esc(c["name"])}</b><span>Nº 1: {esc(c["items"][0]["name"])}</span></a></li>' for c in cats)
    write("categorias/index.html", page(f"Todas as categorias | {SITE_NAME}", "Escolha uma categoria e veja os produtos mais vendidos do Mercado Livre hoje.",
                                        "/categorias/", f'<section class="hero small"><div class="wrap"><h1>Todas as categorias</h1><p class="stamp">Atualizado em {date_txt}</p></div></section><section class="band"><div class="wrap"><ul class="catlist">{rows}</ul></div></section>',
                                        crumbs=[("Categorias", None)]))

    # ---------------- buscas em alta
    allt = data.get("trends", [])
    lis = "".join(f'<li><span class="n">{i + 1}</span><a href="{esc(aff(t["url"]))}" target="_blank" rel="sponsored noopener nofollow">{esc(t["keyword"])}</a></li>' for i, t in enumerate(allt) if t.get("url"))
    if allt: write("em-alta/index.html", page(f"Buscas em alta no Mercado Livre hoje ({date_txt}) | {SITE_NAME}",
                                     "As 50 buscas que mais cresceram e as mais populares no Mercado Livre hoje, atualizadas todo dia.",
                                     "/em-alta/", f"""<section class="hero small"><div class="wrap"><h1>Buscas em alta no Mercado Livre hoje</h1>
<p class="stamp">Atualizado em {date_txt} às {time_txt}</p><p class="lead">As 10 primeiras são as buscas que mais cresceram, as próximas 20 são as mais desejadas e as últimas 20 são as mais populares da semana, segundo o próprio Mercado Livre.</p></div></section>
<section class="band"><div class="wrap"><ol class="trends">{lis}</ol></div></section>""", crumbs=[("Buscas em alta", None)]))

    # ---------------- institucionais
    write("sobre/index.html", page(f"Como funciona | {SITE_NAME}", "Como montamos o ranking diário dos mais vendidos do Mercado Livre.", "/sobre/",
                                   """<section class="hero small"><div class="wrap"><h1>Como funciona</h1></div></section><section class="band"><div class="wrap prose">""" + ("<p><b>Fase inicial:</b> por enquanto as páginas mostram uma seleção fixa de produtos mais vendidos e bem avaliados, com preços consultados na data indicada. O ranking automático diário entra no ar em breve.</p>" if STATIC else "") + """
<p>Todos os dias, às 6h da manhã, um robô consulta a API oficial do Mercado Livre e baixa o ranking de mais vendidos de cada categoria e a lista de buscas em alta. Com esses dados, as páginas deste site são refeitas do zero.</p>
<p>Comparamos o ranking do dia com o do dia anterior para mostrar quem subiu, quem caiu e quem é novidade. Não mudamos a ordem, não aceitamos pagamento por posição e não escrevemos avaliações falsas.</p>
<p>Os links levam para o Mercado Livre com a nossa identificação de afiliado. Se você comprar, recebemos uma pequena comissão do Mercado Livre, e o preço para você é exatamente o mesmo. É isso que mantém o site no ar.</p>
</div></section>""", crumbs=[("Como funciona", None)]))
    write("privacidade/index.html", page(f"Privacidade | {SITE_NAME}", "Política de privacidade do site.", "/privacidade/",
                                         """<section class="hero small"><div class="wrap"><h1>Política de privacidade</h1></div></section><section class="band"><div class="wrap prose">
<p>Este site não pede cadastro e não coleta dados pessoais diretamente. Ao clicar em um link de produto, você vai para o Mercado Livre, que segue a própria política de privacidade e pode usar cookies para identificar que a visita veio deste site.</p>
<p>Podemos usar ferramentas de estatística, como o Google Search Console, que trazem dados agregados e anônimos sobre visitas e buscas. Em caso de dúvida, fale conosco pelo e-mail informado na página Como funciona.</p>
</div></section>""", crumbs=[("Privacidade", None)]))
    write("404.html", page(f"Página não encontrada | {SITE_NAME}", "Página não encontrada.", "/404.html",
                           '<section class="hero small"><div class="wrap"><h1>Página não encontrada</h1><p class="lead">O ranking muda todo dia e esta página pode ter saído do ar. <a href="/">Veja os mais vendidos de hoje</a>.</p></div></section>'))

    # ---------------- SEO técnico
    urls = ["/", "/categorias/"] + (["/em-alta/"] if allt else []) + ["/sobre/", "/privacidade/"] + [f"/categoria/{c['slug']}/" for c in cats]
    lastmod = NOW.strftime("%Y-%m-%d")
    sm = "".join(f"<url><loc>{SITE}{u}</loc><lastmod>{lastmod}</lastmod><changefreq>daily</changefreq></url>" for u in urls)
    write("sitemap.xml", f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{sm}</urlset>')
    write("robots.txt", f"User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap.xml\n")
    write("CNAME", SITE.split("//")[1] + "\n")
    write(".nojekyll", "")
    write("favicon.svg", '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="8" fill="#0a2540"/><path d="M7 22l6-7 5 4 7-9" fill="none" stroke="#ff5c8a" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/></svg>')
    with open(os.path.join(ROOT, "style.css"), encoding="utf-8") as f:
        write("style.css", f.read())
    print(f"OK: {len(cats)} categorias, {sum(len(c['items']) for c in cats)} produtos, {len(urls)} páginas no sitemap")


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--mock":
        data = json.load(open(sys.argv[2], encoding="utf-8"))
    elif not os.environ.get("ML_CLIENT_ID") and os.path.exists(os.path.join(ROOT, "fixtures", "selecao.json")):
        # sem credenciais da API: publica a seleção fixa
        STATIC = True
        build(json.load(open(os.path.join(ROOT, "fixtures", "selecao.json"), encoding="utf-8")))
        sys.exit(0)
    else:
        try:
            data = fetch_live()
        except Exception as e:
            print("Falha ao ler a API:", e)
            data = None
        if not data or not data["categories"]:
            # se a API falhar, reaproveita os dados de ontem para o site não sair do ar
            prev = os.path.join(DATA, "latest.json")
            if os.path.exists(prev):
                print("Usando os dados da última atualização.")
                data = json.load(open(prev, encoding="utf-8"))
                build(data)
                sys.exit(0)
            sys.exit("Sem dados para gerar o site.")
    apply_history(data)
    build(data)
