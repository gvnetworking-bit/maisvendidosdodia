#!/usr/bin/env python3
"""
Gerador do site maisvendidosdodia.com.br

Duas fontes de dados:
  1. fixtures/selecao.json  -> lista diária de mais vendidos coletada no Mercado Livre
                               (preço, nota, ficha técnica, avaliações, link de afiliado)
  2. API oficial do ML      -> quando houver credenciais (ML_CLIENT_ID etc.)

fixtures/analises.json guarda, por produto, o resumo do que os compradores dizem
e os pontos fortes / de atenção (escritos a partir das opiniões públicas e da ficha técnica).

Uso:
  python build.py                 # seleção diária (ou API, se houver credenciais)
  python build.py --mock FIXTURE  # dados de exemplo

Variáveis de ambiente:
  ML_CLIENT_ID, ML_CLIENT_SECRET, ML_REFRESH_TOKEN  credenciais do app
  AFF_WORD   (padrão gerval20062008)  etiqueta de afiliado (matt_word)
  AFF_TOOL   (padrão 81578441)        id da ferramenta (matt_tool)
  SITE_URL   (padrão https://maisvendidosdodia.com.br)
"""
import json, os, re, sys, time, html, math, statistics, unicodedata, urllib.request, urllib.parse, urllib.error
from datetime import datetime, timezone, timedelta

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "public")
DATA = os.path.join(ROOT, "data")
API = "https://api.mercadolibre.com"
SITE = os.environ.get("SITE_URL", "https://maisvendidosdodia.com.br").rstrip("/")
SITE_NAME = "Mais Vendidos do Dia"
WA_CHANNEL = "https://whatsapp.com/channel/0029Vb9Z69142DcmaR3weH0J"
AFF_WORD = os.environ.get("AFF_WORD", "gerval20062008")
AFF_TOOL = os.environ.get("AFF_TOOL", "81578441")
BASE = os.environ.get("BASE_PATH", "").rstrip("/")
STATIC = False  # True quando os dados vêm da coleta diária (fixtures/selecao.json)
BRT = timezone(timedelta(hours=-3))
NOW = datetime.now(BRT)
SKIP_CATS = {"MLB1743", "MLB1459", "MLB1540", "MLB218519", "MLB1953"}
HIST_DAYS = 120

# Guias rápidos de compra por categoria (conselhos gerais, sem citar marcas)
GUIDES = {
    "MLB1051": ("Como escolher um celular", [
        "RAM: 4 GB dá conta de WhatsApp e redes sociais; com 6 a 8 GB o aparelho fica rápido por mais tempo. “RAM Boost” ou “RAM Plus” usa o armazenamento e não substitui RAM de verdade.",
        "Armazenamento: 128 GB é o mínimo confortável hoje. Se gosta de fotos e vídeos, prefira 256 GB ou um modelo que aceite cartão de memória.",
        "Tela: Full HD é mais nítida que HD (720p). 90 Hz ou 120 Hz deixam a rolagem mais suave.",
        "Bateria de 5.000 mAh ou mais costuma aguentar o dia inteiro. Veja também se o carregador vem na caixa.",
        "NFC permite pagar por aproximação. 5G só faz diferença se a sua cidade e o seu plano tiverem cobertura.",
        "Confira se o anúncio tem o selo de homologação da Anatel e se é vendido por loja oficial ou vendedor com boa reputação."]),
    "MLB1000": ("Como escolher eletrônicos e acessórios", [
        "TV: para assistir de 2 a 3 metros, 43\" a 55\" funcionam bem. 4K só vale a pena a partir de 50\". Veja qual sistema (Google TV, Roku, Tizen, webOS) tem os apps que você usa.",
        "Caixa de som e fone: compare a potência RMS (não a “de pico”), a bateria e se é à prova d'água (IPX).",
        "Cabos: compare o comprimento e a versão (HDMI 2.1 para 4K a 120 Hz em videogame).",
        "Pilhas: alcalinas duram mais em brinquedos e controles de videogame. As comuns (zinco-carbono) servem para relógio e controle remoto.",
        "Desconfie de números muito altos no título (potência, alcance, capacidade) e compare com a ficha técnica."]),
    "MLB1574": ("Como escolher itens para casa", [
        "Roupa de cama: meça o colchão, inclusive a altura, antes de escolher o tamanho. Confira o tecido (algodão ou poliéster) e se pode ir à máquina.",
        "Chuveiro elétrico: escolha a voltagem certa (127 V ou 220 V) e confira se a fiação e o disjuntor aguentam a potência.",
        "Fotos de decoração enganam: confira as medidas em centímetros na ficha técnica.",
        "Leia as avaliações com foto: mostram a cor e o acabamento reais."]),
    "MLB5726": ("Como escolher eletrodomésticos", [
        "Veja a voltagem (127 V, 220 V ou bivolt) antes de comprar. Ligar na voltagem errada costuma queimar o aparelho e anular a garantia.",
        "Prefira produtos com selo do Inmetro e marca com assistência técnica na sua região.",
        "Potência maior acelera o preparo, mas confira se a tomada e a instalação aguentam.",
        "Air fryer: 4 a 5 litros servem 2 a 3 pessoas; acima de 7 litros, família grande.",
        "Ventilador: 30 cm para quarto; 40 cm para sala.",
        "Refil de filtro: confira o modelo exato do purificador e a troca a cada 6 meses."]),
    "MLB1246": ("Como escolher produtos de beleza e cuidado pessoal", [
        "Escolha pelo tipo de pele ou de cabelo indicado na embalagem (oleosa, seca, mista).",
        "Protetor solar: FPS 30 é o mínimo para o dia a dia; reaplique a cada 2 a 3 horas no sol.",
        "Perfume: eau de parfum costuma fixar mais que eau de toilette.",
        "Compre de loja oficial ou vendedor com muitas vendas para evitar produto falsificado ou vencido. Confira a validade quando chegar.",
        "Em caso de alergia, irritação ou acne persistente, procure um dermatologista."]),
    "MLB1276": ("Como escolher suplementos e itens de esporte", [
        "Creatina: monohidratada pura, 3 a 5 g por dia, é a forma mais estudada. Não precisa de sabor.",
        "Whey: concentrado é mais barato; isolado tem menos lactose e mais proteína por dose. Blend (3W) mistura os dois.",
        "Hipercalórico é para ganhar peso: tem muitas calorias por dose.",
        "Compare o preço por grama, não só o preço do pote.",
        "Confira se a marca tem registro e laudos. Quem tem doença, está grávida ou amamentando deve falar com médico ou nutricionista antes."]),
    "MLB263532": ("Como escolher ferramentas", [
        "Uso em casa: kits com maleta e parafusadeiras a bateria de 12 V a 21 V resolvem a maioria dos serviços. Uso profissional pede marcas com assistência e baterias extras.",
        "Esmerilhadeira: confira a potência (W), o tamanho do disco e a rotação máxima. O disco nunca pode ter rotação máxima menor que a da máquina.",
        "Use sempre óculos de proteção, luvas e, quando houver barulho alto, protetor auricular.",
        "Ferramentas a bateria: veja se a bateria e o carregador vêm inclusos."]),
    "MLB1144": ("Como escolher games e acessórios", [
        "Gift cards: confira a região (Brasil) e a validade. Códigos digitais chegam por e-mail ou na sua conta do Mercado Livre.",
        "Controles: originais (Sony, Microsoft) têm melhor durabilidade e garantia. Genéricos são mais baratos, mas variam bastante.",
        "Controle de PS4 funciona no PS5 só em jogos de PS4. Controle de Xbox usa pilhas ou bateria vendida à parte.",
        "Controles para celular: confira a entrada (USB-C ou Bluetooth) e o tamanho máximo do aparelho."]),
    "MLB1648": ("Como escolher itens de informática", [
        "Teclado: o padrão brasileiro é ABNT2 (tem Ç). Mecânicos duram mais e são mais firmes; os de membrana são silenciosos e baratos.",
        "Suporte de monitor: confira o padrão VESA (75x75 ou 100x100) e o peso máximo.",
        "Filamento 3D: use o diâmetro da sua impressora (quase sempre 1,75 mm). Tolerância menor (0,02 mm) dá impressões mais regulares. PLA é o mais fácil; PETG é mais resistente.",
        "Papel: 75 g é o comum para impressoras jato de tinta e laser."]),
    "MLB1071": ("Como escolher produtos para pets", [
        "Antipulgas e vermífugos: compre exatamente a faixa de peso do seu animal e siga a orientação do veterinário. Nunca dê remédio de cão para gato.",
        "Ração: escolha pela fase de vida (filhote, adulto, idoso) e condição (castrado). Troque de ração aos poucos, em 7 dias.",
        "Tapete higiênico: compare o tamanho e a quantidade de camadas.",
        "Compre medicamentos de loja oficial ou vendedor com boa reputação e confira a validade."]),
}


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


def num(v):
    return f"{v:,}".replace(",", ".")


def nota(v):
    return f"{v:.1f}".replace(".", ",")


def aff(url):
    p = urllib.parse.urlsplit(url)
    q = urllib.parse.parse_qsl(p.query)
    q = [(k, v) for k, v in q if k not in ("matt_word", "matt_tool")]
    q += [("matt_word", AFF_WORD), ("matt_tool", AFF_TOOL)]
    return urllib.parse.urlunsplit((p.scheme, p.netloc, p.path, urllib.parse.urlencode(q), ""))


def img(url):
    return (url or "").replace("http://", "https://")


def write(path, content):
    full = os.path.join(OUT, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    if BASE and path.endswith(".html"):
        content = content.replace('href="/', f'href="{BASE}/').replace('src="/', f'src="{BASE}/')
    with open(full, "w", encoding="utf-8") as f:
        f.write(content)


def sold_num(s):
    """'50mil' -> 50000, '1000' -> 1000"""
    if not s:
        return 0
    s = str(s).replace(" ", "").lower()
    m = re.match(r"(\d+)(mil)?", s)
    if not m:
        return 0
    return int(m.group(1)) * (1000 if m.group(2) else 1)


def sold_txt(s):
    n = sold_num(s)
    if not n:
        return ""
    return f"+{n // 1000} mil vendidos" if n >= 1000 and n % 1000 == 0 and n >= 10000 else f"+{num(n)} vendidos"


def short_name(name, n=60):
    return name if len(name) <= n else name[:n].rsplit(" ", 1)[0] + "…"


def parse_date(s):
    try:
        return datetime.strptime(s, "%d/%m/%Y").strftime("%Y-%m-%d")
    except Exception:
        return NOW.strftime("%Y-%m-%d")


def fmt_day(iso):
    y, m, d = iso.split("-")
    return f"{d}/{m}"


# ---------------------------------------------------------------- API do ML
class ML:
    def __init__(self):
        self.token = None
        self.new_refresh = None

    def _post_token(self, data):
        req = urllib.request.Request(API + "/oauth/token", data=urllib.parse.urlencode(data).encode(),
                                     headers={"accept": "application/json", "content-type": "application/x-www-form-urlencoded"})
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
        if self.new_refresh:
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


# --------------------------------------------------------- histórico de ranking e de preço
def apply_history(data):
    """Guarda, por dia, a posição e o preço de cada produto. Calcula movimento e histórico de preço."""
    path = os.path.join(DATA, "history.json")
    try:
        hist = json.load(open(path, encoding="utf-8"))
    except Exception:
        hist = {}
    today = parse_date(data["as_of"]) if data.get("as_of") else NOW.strftime("%Y-%m-%d")
    prev_days = sorted(d for d in hist if d < today)
    prev = hist.get(prev_days[-1], {}) if prev_days else {}

    def pos_of(v):
        return v[0] if isinstance(v, list) else v

    def price_of(v):
        return v[1] if isinstance(v, list) and len(v) > 1 else None

    snap = {}
    for c in data["categories"]:
        old = prev.get(c["id"], {})
        snap[c["id"]] = {}
        for it in c["items"]:
            snap[c["id"]][it["id"]] = [it["position"], it.get("price")]
            it["prev"] = pos_of(old[it["id"]]) if it["id"] in old else None
            it["_hist"] = bool(prev)
            days = 1
            for d in reversed(prev_days):
                if it["id"] in hist[d].get(c["id"], {}):
                    days += 1
                else:
                    break
            it["days"] = days
        c["new_count"] = sum(1 for it in c["items"] if it["prev"] is None) if prev else 0
    hist[today] = snap
    for d in sorted(hist)[:-HIST_DAYS]:
        del hist[d]
    # histórico de preço por produto (qualquer categoria)
    ph = {}
    for d in sorted(hist):
        for cid, items in hist[d].items():
            for pid, v in items.items():
                p = price_of(v)
                if p:
                    ph.setdefault(pid, {})[d] = p
    for c in data["categories"]:
        for it in c["items"]:
            it["price_hist"] = sorted(ph.get(it["id"], {}).items())
    os.makedirs(DATA, exist_ok=True)
    json.dump(hist, open(path, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    json.dump(data, open(os.path.join(DATA, "latest.json"), "w", encoding="utf-8"), ensure_ascii=False)


# ------------------------------------------------------------------- análise automática
def enrich(data, analises):
    """Calcula nota, estatísticas da categoria e pontos fortes / de atenção a partir dos dados."""
    seen = {}
    for c in data["categories"]:
        c["slug"] = slug(c["name"])
        for it in c["items"]:
            d = it.get("dist")
            if not it.get("rating") and d:
                it["rating"] = round(sum(p * s for p, s in zip(d, (5, 4, 3, 2, 1))) / max(sum(d), 1), 1)
            it["neg"] = round(d[3] + d[4], 1) if d else None
            it["page"] = f"/produto/{slug(short_name(it['name'], 70))[:70].strip('-')}-{it['id'].lower()}/"
            it["link"] = it.get("aff_url") or aff(it["url"])
            it["an"] = analises.get(it["id"], {})
            if it["id"] not in seen:
                seen[it["id"]] = (it, c)
        prices = [i["price"] for i in c["items"] if i.get("price")]
        negs = [i["neg"] for i in c["items"] if i.get("neg") is not None]
        c["med_price"] = statistics.median(prices) if prices else None
        c["med_neg"] = statistics.median(negs) if negs else None
        c["max_rev"] = max([i.get("reviews") or 0 for i in c["items"]] or [0])
    for c in data["categories"]:
        for it in c["items"]:
            it["auto_pros"], it["auto_cons"] = auto_points(it, c)
            it["verdict"] = price_verdict(it)
    return seen


def auto_points(it, c):
    pros, cons = [], []
    r, rev = it.get("rating"), it.get("reviews")
    if r and rev:
        if r >= 4.8 and rev >= 1000:
            pros.append(f"Nota {nota(r)} de 5 com {num(rev)} avaliações no Mercado Livre")
        elif r >= 4.5:
            pros.append(f"Nota {nota(r)} de 5 ({num(rev)} avaliações)")
        elif r < 4.3:
            cons.append(f"Nota {nota(r)}, abaixo da maioria da lista")
    if rev is not None and rev < 300:
        cons.append("Ainda tem poucas avaliações, então a nota pode mudar")
    d = it.get("dist")
    if d and d[0] >= 92:
        pros.append(f"{nota(d[0])}% das avaliações dão 5 estrelas")
    if it.get("neg") is not None and c.get("med_neg") is not None and it["neg"] >= max(4.0, c["med_neg"] * 1.8):
        cons.append(f"{nota(it['neg'])}% das avaliações dão 1 ou 2 estrelas, mais que o comum nesta lista")
    p, med = it.get("price"), c.get("med_price")
    if p and med:
        if p <= med * 0.6:
            pros.append(f"Entre os mais baratos do top {len(c['items'])} da categoria")
        elif p >= med * 2.5:
            cons.append(f"Bem mais caro que a média da categoria ({brl(med)})")
    if sold_num(it.get("sold")) >= 50000:
        pros.append(f"Um dos mais vendidos do Mercado Livre ({sold_txt(it['sold'])})")
    old = it.get("original_price")
    if old and p and old > p and (1 - p / old) >= 0.4:
        cons.append("Desconto grande anunciado: veja o histórico de preço abaixo para saber se é real")
    return pros[:3], cons[:2]


def price_verdict(it):
    h = it.get("price_hist") or []
    p = it.get("price")
    if not p or len(h) < 3:
        first = fmt_day(h[0][0]) if h else None
        return {"kind": "new", "txt": f"Começamos a acompanhar o preço deste produto em {first}. Salve nos favoritos para ver quando ele baixar." if first else ""}
    vals = [v for _, v in h]
    mn, avg = min(vals), sum(vals) / len(vals)
    n = len(vals)
    if p <= mn * 1.01:
        return {"kind": "good", "txt": f"Menor preço que registramos em {n} dias de acompanhamento."}
    if p <= avg * 0.98:
        return {"kind": "good", "txt": f"Abaixo da média dos últimos {n} dias ({brl(avg)}). O menor foi {brl(mn)}."}
    if p >= avg * 1.05:
        return {"kind": "high", "txt": f"Acima da média dos últimos {n} dias ({brl(avg)}). Já esteve por {brl(mn)}, talvez valha esperar."}
    return {"kind": "mid", "txt": f"Na média dos últimos {n} dias. O menor preço registrado foi {brl(mn)}."}


# ------------------------------------------------------------------- páginas
CSS_VER = str(int(time.time()))


def page(title, desc, path, body, schema=None, crumbs=None, og_img=None, og_type="website"):
    canon = f"{SITE}{path}"
    schemas = schema if isinstance(schema, list) else ([schema] if schema else [])
    if crumbs:
        bl = [{"@type": "ListItem", "position": 1, "name": "Início", "item": SITE + "/"}]
        for i, (n, u) in enumerate(crumbs):
            e = {"@type": "ListItem", "position": i + 2, "name": n}
            if u:
                e["item"] = SITE + u
            bl.append(e)
        schemas.append({"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": bl})
    ld = "".join(f'<script type="application/ld+json">{json.dumps(s, ensure_ascii=False)}</script>' for s in schemas)
    crumb_html = ""
    if crumbs:
        parts = ['<a href="/">Início</a>'] + [f'<a href="{esc(u)}">{esc(n)}</a>' if u else f"<span>{esc(n)}</span>" for n, u in crumbs]
        crumb_html = f'<nav class="crumbs" aria-label="Você está em">{" › ".join(parts)}</nav>'
    ogi = f'<meta property="og:image" content="{esc(og_img)}">' if og_img else ""
    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{canon}">
<meta property="og:type" content="{og_type}"><meta property="og:site_name" content="{SITE_NAME}">
<meta property="og:title" content="{esc(title)}"><meta property="og:description" content="{esc(desc)}"><meta property="og:url" content="{canon}">{ogi}
<meta name="theme-color" content="#0a2540">
<link rel="icon" href="/favicon.svg" type="image/svg+xml"><link rel="manifest" href="/manifest.webmanifest">
<link rel="alternate" type="application/rss+xml" title="{SITE_NAME}" href="/feed.xml">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://http2.mlstatic.com">
<link href="https://fonts.googleapis.com/css2?family=Hanken+Grotesk:wght@300;500;700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/style.css?v={CSS_VER}">
{ld}
</head>
<body>
<header class="top"><div class="wrap bar">
<a class="logo" href="/"><span class="dot" aria-hidden="true"></span>{SITE_NAME}</a>
<form class="search" action="/busca/" role="search"><label class="vh" for="q">Buscar produto</label><input id="q" name="q" type="search" placeholder="Buscar produto" autocomplete="off"></form>
<nav class="menu"><a href="/categorias/">Categorias</a><a href="/ofertas/">Ofertas</a><a href="/favoritos/">Favoritos <span class="favcount" data-favcount></span></a><a href="/sobre/">Como escolhemos</a></nav>
</div></header>
{crumb_html}
<main>{body}</main>
<footer class="foot"><div class="wrap">
<p><b>{SITE_NAME}</b> mostra todos os dias os produtos mais vendidos de cada categoria do Mercado Livre, com preço, nota dos compradores, ficha técnica e histórico de preço.</p>
<p>Transparência: participamos do Programa de Afiliados do Mercado Livre. Quando você compra pelos nossos links, recebemos uma comissão, sem nenhum custo a mais para você. A comissão não muda a ordem nem o que escrevemos. Preços e estoque podem mudar a qualquer momento: confira sempre na página do produto.</p>
<p><a href="/sobre/">Como escolhemos</a> · <a href="/ofertas/">Ofertas do dia</a> · <a href="/categorias/">Todas as categorias</a> · <a href="{WA_CHANNEL}" target="_blank" rel="noopener">Canal no WhatsApp</a> · <a href="/feed.xml">Receber por RSS</a> · <a href="/privacidade/">Privacidade</a></p>
<p class="small">Não somos o Mercado Livre nem temos ligação oficial com ele. Mercado Livre é marca de seus respectivos donos.</p>
</div></footer>
<script src="/app.js?v={CSS_VER}" defer></script>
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


def stars(r):
    if not r:
        return ""
    pct = max(0, min(100, r / 5 * 100))
    return f'<span class="stars" role="img" aria-label="Nota {nota(r)} de 5"><span style="width:{pct:.0f}%"></span></span>'


def price_block(it, big=False):
    price = brl(it.get("price"))
    if not price:
        return '<div class="price soft">Ver preço atual</div>'
    old = it.get("original_price")
    off = ""
    if old and old > it["price"]:
        off = f'<div class="was"><s>{brl(old)}</s> <span class="off">{round((1 - it["price"] / old) * 100)}% OFF</span></div>'
    return f'<div class="price{" big" if big else ""}">{price}</div>{off}'


def fav_btn(it):
    return (f'<button class="fav" type="button" data-fav="{esc(it["id"])}" data-name="{esc(short_name(it["name"], 80))}" data-price="{it.get("price") or ""}" '
            f'data-img="{esc(img(it.get("image")))}" data-page="{esc(it["page"])}" aria-pressed="false" aria-label="Salvar nos favoritos">♡</button>')


def product_card(it, cat_name=None, rank=True):
    pic = f'<img src="{esc(img(it.get("image")))}" alt="{esc(it["name"])}" loading="lazy" width="160" height="160">' if it.get("image") else '<div class="noimg"></div>'
    cat = f'<span class="cat">{esc(cat_name)}</span>' if cat_name else ""
    pos = f'<span class="pos">{it["position"]}º</span>' if rank else ""
    meta = []
    if it.get("rating"):
        meta.append(f'{stars(it["rating"])}<span class="meta">{nota(it["rating"])}{" (" + num(it["reviews"]) + ")" if it.get("reviews") else ""}</span>')
    if it.get("sold"):
        meta.append(f'<span class="meta">{sold_txt(it["sold"])}</span>')
    days = f'<span class="meta">{it["days"]} dias seguidos na lista</span>' if it.get("days", 1) >= 3 else ""
    vk = (it.get("verdict") or {}).get("kind")
    vb = '<span class="mv deal">preço baixo</span>' if vk == "good" else ""
    return f"""<li class="item">
<a class="pic" href="{it['page']}">{pos}{pic}</a>
<div class="info">{cat}<h3><a href="{it['page']}">{esc(it["name"])}</a></h3><div class="row">{move_badge(it)}{vb}{days}</div>
<div class="row">{"".join(meta)}</div>
{price_block(it)}
<div class="acts"><a class="btn" href="{esc(it['link'])}" target="_blank" rel="sponsored noopener nofollow">Ver no Mercado Livre</a><a class="btn ghost" href="{it['page']}">Análise</a>{fav_btn(it)}</div></div>
</li>"""


def itemlist_schema(name, items, url):
    els = []
    for it in items:
        els.append({"@type": "ListItem", "position": it["position"], "url": SITE + it["page"], "name": it["name"]})
    return {"@context": "https://schema.org", "@type": "ItemList", "name": name, "url": url, "itemListElement": els}


def sparkline(h):
    if len(h) < 2:
        return ""
    vals = [v for _, v in h]
    mn, mx = min(vals), max(vals)
    W, H, pad = 560, 120, 8
    rng = (mx - mn) or 1
    pts = []
    for i, v in enumerate(vals):
        x = pad + i * (W - 2 * pad) / (len(vals) - 1)
        y = H - pad - (v - mn) / rng * (H - 2 * pad)
        pts.append(f"{x:.1f},{y:.1f}")
    lx, ly = pts[-1].split(",")
    return (f'<svg class="spark" viewBox="0 0 {W} {H}" role="img" aria-label="Variação de preço de {fmt_day(h[0][0])} a {fmt_day(h[-1][0])}: mínimo {brl(mn)}, máximo {brl(mx)}">'
            f'<polyline points="{" ".join(pts)}" fill="none" stroke="currentColor" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/>'
            f'<circle cx="{lx}" cy="{ly}" r="6" class="spark-dot"/></svg>'
            f'<div class="spark-legend"><span>{fmt_day(h[0][0])}</span><span>mín. {brl(mn)} · máx. {brl(mx)}</span><span>hoje</span></div>')


def dist_bars(d, rev):
    if not d:
        return ""
    rows = "".join(f'<div class="dbar"><span>{s}★</span><span class="track"><span style="width:{p}%"></span></span><span>{nota(p)}%</span></div>' for s, p in zip((5, 4, 3, 2, 1), d))
    return f'<div class="dist" aria-label="Distribuição das notas">{rows}</div><p class="meta">{num(rev) + " avaliações" if rev else ""} no Mercado Livre.</p>'


def compare_table(rows, c, highlight=None, sortable=True, spec_keys=None):
    if spec_keys is None:
        cnt = {}
        for it in rows:
            for k, _ in it.get("specs") or []:
                if k not in ("Marca", "Linha", "Modelo", "Fabricante", "Modelo alfanumérico", "Nome", "Nome comercial"):
                    cnt[k] = cnt.get(k, 0) + 1
        need = len(rows) if len(rows) <= 4 else max(2, round(len(rows) * 0.6))
        spec_keys = [k for k, n in sorted(cnt.items(), key=lambda x: -x[1]) if n >= need][:4]
    head = "".join(f"<th>{esc(k)}</th>" for k in spec_keys)
    body = []
    for it in rows:
        sp = dict(it.get("specs") or [])
        hl = ' class="me"' if highlight is it else ""
        cells = "".join(f"<td>{esc(sp.get(k, '–'))}</td>" for k in spec_keys)
        body.append(f'<tr{hl}><td class="pn"><a href="{it["page"]}">{esc(short_name(it["name"], 55))}</a></td>'
                    f'<td data-v="{it.get("price") or 0}">{brl(it.get("price")) or "–"}</td>'
                    f'<td data-v="{it.get("rating") or 0}">{nota(it["rating"]) if it.get("rating") else "–"}</td>'
                    f'<td data-v="{it.get("reviews") or 0}">{num(it["reviews"]) if it.get("reviews") else "–"}</td>'
                    f'<td data-v="{it["position"]}">{it["position"]}º</td>{cells}</tr>')
    cls = "cmp sortable" if sortable else "cmp"
    return (f'<div class="tscroll"><table class="{cls}"><thead><tr><th>Produto</th><th>Preço</th><th>Nota</th><th>Avaliações</th><th>Posição</th>{head}</tr></thead>'
            f'<tbody>{"".join(body)}</tbody></table></div>')


def quick_picks(c):
    items = c["items"]
    picks = []
    picks.append(("Mais vendido", items[0]))
    rated = [i for i in items[1:] if i.get("rating") and (i.get("reviews") or 0) >= 500]
    if rated:
        best = max(rated, key=lambda i: (i["rating"], i.get("reviews") or 0))
        picks.append(("Melhor avaliado", best))
    cheap = [i for i in items if i.get("price") and (i.get("rating") or 0) >= 4.7]
    if cheap:
        ch = min(cheap, key=lambda i: i["price"])
        if all(ch is not p for _, p in picks):
            picks.append(("Mais barato bem avaliado", ch))
    out = []
    for lab, it in picks:
        out.append(f'<li class="pick"><span class="plab">{lab}</span><a class="ppic" href="{it["page"]}"><img src="{esc(img(it.get("image")))}" alt="" loading="lazy" width="96" height="96"></a>'
                   f'<a class="pname" href="{it["page"]}">{esc(short_name(it["name"], 70))}</a><span class="pprice">{brl(it.get("price"))}</span>'
                   f'<span class="meta">{"Nota " + nota(it["rating"]) if it.get("rating") else ""}</span></li>')
    return f'<ul class="picks">{"".join(out)}</ul>'


def cat_intro(c):
    items = c["items"]
    top = items[0]
    prices = [i["price"] for i in items if i.get("price")]
    parts = [f'O produto mais vendido em {esc(c["name"])} hoje é <b>{esc(short_name(top["name"], 80))}</b>.']
    if top.get("days", 1) >= 2:
        parts.append(f'Ele está na lista há {top["days"]} dias seguidos.')
    if c.get("new_count"):
        n = c["new_count"]
        parts.append(f'{n} produto{"s" if n > 1 else ""} {"entraram" if n > 1 else "entrou"} na lista desde ontem.')
    if len(prices) >= 3:
        parts.append(f'Os preços vão de {brl(min(prices))} a {brl(max(prices))}.')
    return " ".join(parts)


def share_box(url, title):
    u = urllib.parse.quote(SITE + url, safe="")
    t = urllib.parse.quote(title + " " + SITE + url, safe="")
    return (f'<div class="share"><span class="meta">Compartilhar:</span>'
            f'<a class="chip" href="https://wa.me/?text={t}" target="_blank" rel="noopener">WhatsApp</a>'
            f'<a class="chip" href="https://t.me/share/url?url={u}" target="_blank" rel="noopener">Telegram</a>'
            f'<button class="chip" type="button" data-copy="{SITE + url}">Copiar link</button></div>')


def product_page(it, c, date_txt):
    an = it.get("an") or {}
    pros = (an.get("pros") or []) + [p for p in it["auto_pros"]]
    cons = (an.get("contras") or []) + [p for p in it["auto_cons"]]
    pros, cons = pros[:6], cons[:5]
    v = it.get("verdict") or {}
    vcls = {"good": "v-good", "high": "v-high", "mid": "v-mid"}.get(v.get("kind"), "v-new")
    vtitle = {"good": "Bom momento para comprar", "high": "Preço acima do normal", "mid": "Preço na média"}.get(v.get("kind"), "Acompanhando o preço")
    others = [o for o in c["items"] if o["id"] != it["id"]]
    near = sorted(others, key=lambda o: abs(o["position"] - it["position"]))[:3]
    cmp_rows = sorted([it] + near, key=lambda o: o["position"])
    specs = it.get("specs") or []
    spec_html = ("".join(f"<tr><th>{esc(k)}</th><td>{esc(v2)}</td></tr>" for k, v2 in specs))
    rating_line = ""
    if it.get("rating"):
        rating_line = f'<div class="row">{stars(it["rating"])}<b>{nota(it["rating"])}</b><span class="meta">{num(it["reviews"]) + " avaliações" if it.get("reviews") else ""}{" · " + sold_txt(it["sold"]) if it.get("sold") else ""}</span></div>'
    cta = f'<a class="btn big" href="{esc(it["link"])}" target="_blank" rel="sponsored noopener nofollow">Ver preço e frete no Mercado Livre</a>'
    resumo = an.get("resumo") or ""
    lis = lambda xs: "".join(f"<li>{esc(x)}</li>" for x in xs)
    guide = GUIDES.get(c["id"])
    brand = dict(specs).get("Marca")
    title = f"{short_name(it['name'], 65)}: vale a pena? Preço, prós e contras"
    desc = (f"{short_name(it['name'], 80)} é o {it['position']}º mais vendido em {c['name']} no Mercado Livre. "
            f"{('Nota ' + nota(it['rating']) + ' de 5. ') if it.get('rating') else ''}Veja pontos fortes, pontos de atenção, ficha técnica e histórico de preço.")
    schema = {"@context": "https://schema.org", "@type": "Product", "name": it["name"], "image": img(it.get("image")), "url": SITE + it["page"]}
    if brand:
        schema["brand"] = {"@type": "Brand", "name": brand}
    if it.get("price"):
        schema["offers"] = {"@type": "Offer", "price": f'{it["price"]:.2f}', "priceCurrency": "BRL", "url": it["url"], "availability": "https://schema.org/InStock"}
    hist_html = sparkline(it.get("price_hist") or [])
    body = f"""<section class="band pdp"><div class="wrap pgrid">
<div class="pmedia"><div class="pic big"><span class="pos">{it['position']}º</span><img src="{esc(img(it.get('image')))}" alt="{esc(it['name'])}" width="480" height="480"></div></div>
<div class="pmain">
<a class="cat" href="/categoria/{c['slug']}/">{it['position']}º mais vendido em {esc(c['name'])}</a>
<h1 class="ptitle">{esc(it['name'])}</h1>
{rating_line}
<div class="row">{move_badge(it)}{('<span class="meta">' + str(it['days']) + ' dias seguidos na lista</span>') if it.get('days', 1) >= 2 else ''}</div>
{price_block(it, big=True)}
<p class="meta">Preço consultado em {date_txt}. Pode mudar a qualquer momento.</p>
<div class="acts">{cta}{fav_btn(it)}</div>
<p class="disc">Link de afiliado: se você comprar, ganhamos uma comissão do Mercado Livre e você não paga nada a mais.</p>
<div class="verdict {vcls}"><b>{vtitle}</b><span>{esc(v.get('txt'))}</span></div>
</div></div></section>
<section class="band alt"><div class="wrap two">
<div>{('<h2>O que os compradores dizem</h2><p class="lead2">' + esc(resumo) + '</p><p class="meta">Resumo nosso das opiniões públicas do produto no Mercado Livre.</p>') if resumo else '<h2>Avaliações</h2>'}
{dist_bars(it.get('dist'), it.get('reviews'))}</div>
<div class="pc"><div class="pros"><h2>Pontos fortes</h2><ul>{lis(pros) or '<li>Sem dados suficientes ainda.</li>'}</ul></div>
<div class="cons"><h2>Pontos de atenção</h2><ul>{lis(cons) or '<li>Nada relevante encontrado nas opiniões e na ficha técnica. Mesmo assim, confira voltagem, tamanho e modelo no anúncio.</li>'}</ul></div></div>
</div></section>
{('<section class="band"><div class="wrap"><h2>Histórico de preço</h2>' + hist_html + '</div></section>') if hist_html else ''}
<section class="band"><div class="wrap"><h2>Compare com os vizinhos na lista</h2>
<p class="meta">Os produtos mais próximos no ranking de {esc(c['name'])}. Toque no nome para ver a análise de cada um.</p>
{compare_table(cmp_rows, c, highlight=it, sortable=False)}</div></section>
{('<section class="band alt"><div class="wrap"><h2>Ficha técnica</h2><div class="tscroll"><table class="specs">' + spec_html + '</table></div><p class="meta">Dados informados pelo vendedor no Mercado Livre. Se algo parecer estranho, confira no anúncio.</p></div></section>') if specs else ''}
{('<section class="band"><div class="wrap prose"><h2>' + esc(guide[0]) + '</h2><ul class="tips">' + lis(guide[1]) + '</ul></div></section>') if guide else ''}
<section class="band alt"><div class="wrap">{share_box(it['page'], short_name(it['name'], 60))}
<h2 style="margin-top:28px">Outros mais vendidos em {esc(c['name'])}</h2>
<ol class="list grid">{"".join(product_card(o, rank=True) for o in others[:6])}</ol>
<p><a class="btn ghost" href="/categoria/{c['slug']}/">Ver o top {len(c['items'])} completo</a></p></div></section>"""
    return page(title, desc, it["page"], body, schema, [(c["name"], f"/categoria/{c['slug']}/"), (short_name(it["name"], 40), None)],
                og_img=img(it.get("image")), og_type="product")


def build(data, analises):
    if os.path.isdir(OUT):
        import shutil
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    date_txt = data.get("as_of") or NOW.strftime("%d/%m/%Y")
    cats = data["categories"]
    uniq = enrich(data, analises)
    stamp = f"Atualizado em {date_txt}"

    # ---------------- páginas de produto
    for pid, (it, c) in uniq.items():
        write(it["page"].strip("/") + "/index.html", product_page(it, c, date_txt))

    # ---------------- páginas de categoria
    for c in cats:
        url = f"/categoria/{c['slug']}/"
        title = f"Mais vendidos em {c['name']} hoje ({date_txt}): top {len(c['items'])} com análise"
        desc = f"Os {len(c['items'])} produtos de {c['name']} mais vendidos no Mercado Livre hoje, com nota, prós e contras, comparativo e histórico de preço."
        others = "".join(f'<a href="/categoria/{o["slug"]}/">{esc(o["name"])}</a>' for o in cats if o is not c)
        guide = GUIDES.get(c["id"])
        guide_html = (f'<section class="band"><div class="wrap prose"><h2>{esc(guide[0])}</h2><ul class="tips">{"".join(f"<li>{esc(x)}</li>" for x in guide[1])}</ul></div></section>' if guide else "")
        body = f"""<section class="hero small"><div class="wrap">
<h1>Mais vendidos em {esc(c["name"])} hoje</h1>
<p class="stamp">{stamp}</p>
<p class="lead">{cat_intro(c)}</p></div></section>
<section class="band alt"><div class="wrap"><h2>Escolhas rápidas</h2>{quick_picks(c)}</div></section>
<section class="band"><div class="wrap"><h2>O top {len(c["items"])}</h2><ol class="list">{"".join(product_card(i) for i in c["items"])}</ol></div></section>
<section class="band alt"><div class="wrap"><h2>Comparativo da categoria</h2><p class="meta">Toque no título de uma coluna para ordenar por preço, nota ou avaliações.</p>{compare_table(c["items"], c)}</div></section>
{guide_html}
<section class="band alt"><div class="wrap faq">
<h2>Perguntas frequentes</h2>
<details><summary>Como os produtos são escolhidos?</summary><p>Todo dia de manhã copiamos a lista de mais vendidos de {esc(c['name'])} do próprio Mercado Livre, na mesma ordem. Não aceitamos pagamento por posição.</p></details>
<details><summary>O preço é o mesmo do Mercado Livre?</summary><p>É o preço no momento da atualização ({date_txt}). Ofertas mudam ao longo do dia, então o valor final é sempre o da página do produto.</p></details>
<details><summary>De onde vêm os pontos fortes e de atenção?</summary><p>Da ficha técnica do anúncio, das notas e das opiniões públicas dos compradores no Mercado Livre. Não testamos os produtos fisicamente. <a href="/sobre/">Veja como fazemos</a>.</p></details>
<details><summary>O que significam as setas?</summary><p>▲ mostra quantas posições o produto subiu desde ontem, ▼ quantas caiu, e “novo” indica que ele entrou na lista hoje.</p></details>
</div></section>
<section class="band"><div class="wrap"><h2>Outras categorias</h2><nav class="chips">{others}</nav></div></section>"""
        write(url.strip("/") + "/index.html", page(title, desc, url, body, itemlist_schema(title, c["items"], SITE + url), [("Categorias", "/categorias/"), (c["name"], None)]))

    # ---------------- início
    all_items = [it for it, _ in uniq.values()]
    tops = [dict(c["items"][0], _cat=c) for c in cats]
    risers = sorted([(it["prev"] - it["position"], it, c) for c in cats for it in c["items"] if it.get("prev") and it["prev"] > it["position"]], key=lambda x: -x[0])
    drops = []
    for it, c in uniq.values():
        h = it.get("price_hist") or []
        if len(h) >= 2 and it.get("price") and h[-2][1] and it["price"] < h[-2][1] * 0.97:
            drops.append((1 - it["price"] / h[-2][1], it, c))
    drops.sort(key=lambda x: -x[0])
    tr = data.get("trends", [])[:18]
    trend_html = "".join(f'<a href="{esc(aff(t["url"]))}" target="_blank" rel="sponsored noopener nofollow">{esc(t["keyword"])}</a>' for t in tr if t.get("url"))
    cat_links = "".join(f'<a href="/categoria/{c["slug"]}/">{esc(c["name"])}</a>' for c in cats)
    sec = lambda t, rows, alt=False: (f'<section class="band{" alt" if alt else ""}"><div class="wrap"><h2>{t}</h2><ol class="list grid">{rows}</ol></div></section>')
    riser_html = sec("Os que mais subiram desde ontem", "".join(product_card(it, c["name"]) for _, it, c in risers[:6]), True) if risers else ""
    drop_html = sec("Baixaram de preço desde ontem", "".join(product_card(it, c["name"], rank=False) for _, it, c in drops[:6])) if drops else ""
    total = sum(len(c["items"]) for c in cats)
    notas = [i.get("rating") for i in all_items if i.get("rating")]
    trend_sec = (f'<section class="band"><div class="wrap"><h2>O que o Brasil está buscando agora</h2><nav class="chips hot">{trend_html}</nav><p class="meta"><a href="/em-alta/">Ver todas as buscas em alta</a></p></div></section>' if trend_html else "")
    body = f"""<section class="hero"><div class="wrap herogrid">
<div><h1>Os mais vendidos do Mercado Livre, hoje</h1>
<p class="lead">Todo dia de manhã trazemos a lista de mais vendidos de cada categoria, com nota dos compradores, prós e contras, ficha técnica e se o preço está bom.</p>
<p class="stamp">{stamp}</p>
<p><a class="btn wa" href="{WA_CHANNEL}" target="_blank" rel="noopener">Receba os mais vendidos no WhatsApp</a></p></div>
<div class="figs"><div><b>{len(cats)}</b>categorias</div><div><b>{total}</b>produtos com análise</div><div><b>{nota(statistics.median(notas)) if notas else len(cats)}</b>{"nota mediana" if notas else "categorias"}</div></div>
</div></section>
<section class="band"><div class="wrap"><h2>O nº 1 de cada categoria</h2>
<ol class="list grid">{"".join(product_card(t, t["_cat"]["name"], rank=False) for t in tops)}</ol></div></section>
{drop_html}
{riser_html}
{trend_sec}
<section class="band alt"><div class="wrap two">
<div class="prose"><h2>Por que confiar</h2><ul class="tips">
<li>A ordem é a do próprio Mercado Livre. Ninguém paga para aparecer aqui.</li>
<li>Mostramos também os pontos de atenção, inclusive quando o título do anúncio não bate com a ficha técnica.</li>
<li>Acompanhamos o preço todo dia para dizer se o desconto é real.</li>
<li>Somos afiliados e deixamos isso claro em cada link. <a href="/sobre/">Saiba como trabalhamos</a>.</li></ul></div>
<div class="prose"><h2>Volte amanhã</h2><p>A lista muda todo dia. Salve produtos nos <a href="/favoritos/">favoritos</a> (♡) para ver quando o preço baixar, ou adicione o site à tela inicial do celular. Para receber os destaques do dia sem precisar entrar no site, <a href="{WA_CHANNEL}" target="_blank" rel="noopener">siga nosso canal no WhatsApp</a>.</p>
<nav class="chips">{cat_links}</nav></div></div></section>"""
    schema = {"@context": "https://schema.org", "@type": "WebSite", "name": SITE_NAME, "url": SITE + "/",
              "potentialAction": {"@type": "SearchAction", "target": SITE + "/busca/?q={search_term_string}", "query-input": "required name=search_term_string"}}
    write("index.html", page(f"Mais vendidos do Mercado Livre hoje ({date_txt}) | {SITE_NAME}",
                             "Os produtos mais vendidos do Mercado Livre em cada categoria, com nota, prós e contras, comparativo e histórico de preço. Atualizado todo dia.",
                             "/", body, schema))

    # ---------------- ofertas
    offers = sorted([it for it in all_items if it.get("original_price") and it.get("price") and it["original_price"] > it["price"]],
                    key=lambda i: -(1 - i["price"] / i["original_price"]))
    off_rows = "".join(product_card(it, uniq[it["id"]][1]["name"], rank=False) for it in offers[:30])
    write("ofertas/index.html", page(f"Ofertas do dia entre os mais vendidos ({date_txt}) | {SITE_NAME}",
                                     "Os maiores descontos entre os produtos mais vendidos do Mercado Livre hoje, com histórico de preço para saber se a oferta é real.",
                                     "/ofertas/", f"""<section class="hero small"><div class="wrap"><h1>Ofertas do dia</h1><p class="stamp">{stamp}</p>
<p class="lead">Os maiores descontos anunciados entre os mais vendidos. Lembre que o “preço de antes” é informado pelo vendedor: abra a análise para ver o nosso histórico de preço.</p></div></section>
<section class="band"><div class="wrap"><ol class="list grid">{off_rows}</ol></div></section>""", crumbs=[("Ofertas", None)]))

    # ---------------- categorias (índice)
    rows = "".join(f'<li><a href="/categoria/{c["slug"]}/"><b>{esc(c["name"])}</b><span>Nº 1: {esc(short_name(c["items"][0]["name"], 70))}</span></a></li>' for c in cats)
    write("categorias/index.html", page(f"Todas as categorias | {SITE_NAME}", "Escolha uma categoria e veja os produtos mais vendidos do Mercado Livre hoje.",
                                        "/categorias/", f'<section class="hero small"><div class="wrap"><h1>Todas as categorias</h1><p class="stamp">{stamp}</p></div></section><section class="band"><div class="wrap"><ul class="catlist">{rows}</ul></div></section>',
                                        crumbs=[("Categorias", None)]))

    # ---------------- busca e favoritos (funcionam no navegador)
    idx = [{"id": it["id"], "n": it["name"], "p": it.get("price"), "i": img(it.get("image")), "u": it["page"], "c": c["name"], "r": it.get("rating")} for it, c in uniq.values()]
    write("dados.json", json.dumps({"as_of": date_txt, "items": idx}, ensure_ascii=False, separators=(",", ":")))
    write("busca/index.html", page(f"Buscar produto | {SITE_NAME}", "Busque entre os produtos mais vendidos do Mercado Livre hoje.", "/busca/",
                                   '<section class="hero small"><div class="wrap"><h1>Buscar</h1><p class="lead" data-search-msg>Digite o que procura no campo de busca.</p></div></section><section class="band"><div class="wrap"><ol class="list grid" data-search-results></ol></div></section>',
                                   crumbs=[("Busca", None)]).replace('<meta name="description"', '<meta name="robots" content="noindex"><meta name="description"'))
    write("favoritos/index.html", page(f"Meus favoritos | {SITE_NAME}", "Produtos salvos e variação de preço desde que você salvou.", "/favoritos/",
                                       '<section class="hero small"><div class="wrap"><h1>Meus favoritos</h1><p class="lead">Ficam salvos só neste aparelho. Mostramos se o preço mudou desde o dia em que você salvou.</p></div></section><section class="band"><div class="wrap"><p data-fav-empty class="meta">Você ainda não salvou nenhum produto. Toque no ♡ de qualquer produto para salvar.</p><ol class="list grid" data-fav-list></ol></div></section>',
                                       crumbs=[("Favoritos", None)]).replace('<meta name="description"', '<meta name="robots" content="noindex"><meta name="description"'))

    # ---------------- buscas em alta (só com API)
    allt = data.get("trends", [])
    if allt:
        lis = "".join(f'<li><span class="n">{i + 1}</span><a href="{esc(aff(t["url"]))}" target="_blank" rel="sponsored noopener nofollow">{esc(t["keyword"])}</a></li>' for i, t in enumerate(allt) if t.get("url"))
        write("em-alta/index.html", page(f"Buscas em alta no Mercado Livre hoje ({date_txt}) | {SITE_NAME}",
                                         "As buscas que mais cresceram no Mercado Livre hoje.", "/em-alta/",
                                         f'<section class="hero small"><div class="wrap"><h1>Buscas em alta no Mercado Livre hoje</h1><p class="stamp">{stamp}</p></div></section><section class="band"><div class="wrap"><ol class="trends">{lis}</ol></div></section>',
                                         crumbs=[("Buscas em alta", None)]))

    # ---------------- institucionais
    write("sobre/index.html", page(f"Como escolhemos e analisamos | {SITE_NAME}", "Como montamos a lista diária de mais vendidos do Mercado Livre, de onde vêm as análises e como ganhamos dinheiro.", "/sobre/",
                                   """<section class="hero small"><div class="wrap"><h1>Como escolhemos e analisamos</h1></div></section><section class="band"><div class="wrap prose">
<h2>De onde vem a lista</h2>
<p>Todo dia de manhã consultamos a lista de mais vendidos de cada categoria no próprio Mercado Livre e copiamos os 10 primeiros, na mesma ordem. Não mudamos posições e não aceitamos pagamento para incluir produtos.</p>
<h2>Como fazemos a análise de cada produto</h2>
<ul class="tips">
<li><b>Nota e avaliações:</b> são as do Mercado Livre, com a distribuição de estrelas.</li>
<li><b>O que os compradores dizem:</b> é um resumo escrito por nós a partir das opiniões públicas do produto.</li>
<li><b>Pontos fortes e de atenção:</b> vêm da ficha técnica, das opiniões e da comparação com os outros produtos da mesma lista. Quando o título do anúncio promete algo que a ficha técnica não confirma, avisamos.</li>
<li><b>Histórico de preço:</b> registramos o preço todos os dias. Com alguns dias de dados, dizemos se o preço está abaixo, na média ou acima do normal.</li>
</ul>
<p><b>O que não fazemos:</b> não testamos os produtos fisicamente e não inventamos avaliações ou depoimentos. Por isso falamos em “o que os compradores dizem”, e não em “nós testamos”.</p>
<h2>Como o site se mantém</h2>
<p>Os links levam para o Mercado Livre com a nossa identificação de afiliado. Se você comprar, o Mercado Livre nos paga uma pequena comissão e o preço para você é exatamente o mesmo. A comissão não muda a ordem nem os pontos de atenção que mostramos.</p>
<h2>Dicas para comprar com segurança</h2>
<ul class="tips"><li>Prefira lojas oficiais e vendedores com boa reputação (termômetro verde).</li><li>Confira voltagem, tamanho e modelo antes de finalizar.</li><li>Pague sempre dentro do Mercado Livre: assim você tem a Compra Garantida.</li></ul>
</div></section>""", crumbs=[("Como escolhemos", None)]))
    write("privacidade/index.html", page(f"Privacidade | {SITE_NAME}", "Política de privacidade do site.", "/privacidade/",
                                         """<section class="hero small"><div class="wrap"><h1>Política de privacidade</h1></div></section><section class="band"><div class="wrap prose">
<p>Este site não pede cadastro e não coleta dados pessoais. Os favoritos ficam guardados apenas no seu próprio navegador (armazenamento local) e não são enviados para nós.</p>
<p>Ao clicar em um link de produto, você vai para o Mercado Livre, que segue a própria política de privacidade e pode usar cookies para identificar que a visita veio deste site.</p>
<p>Podemos usar ferramentas de estatística, como o Google Search Console, que trazem dados agregados e anônimos sobre visitas e buscas.</p>
</div></section>""", crumbs=[("Privacidade", None)]))
    write("404.html", page(f"Página não encontrada | {SITE_NAME}", "Página não encontrada.", "/404.html",
                           '<section class="hero small"><div class="wrap"><h1>Página não encontrada</h1><p class="lead">A lista muda todo dia e este produto pode ter saído dela. <a href="/">Veja os mais vendidos de hoje</a> ou use a busca.</p></div></section>'))

    # ---------------- SEO técnico, RSS e app
    urls = ["/", "/categorias/", "/ofertas/"] + (["/em-alta/"] if allt else []) + ["/sobre/", "/privacidade/"] + [f"/categoria/{c['slug']}/" for c in cats] + [it["page"] for it in all_items]
    lastmod = parse_date(date_txt)
    sm = "".join(f"<url><loc>{SITE}{u}</loc><lastmod>{lastmod}</lastmod></url>" for u in urls)
    write("sitemap.xml", f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{sm}</urlset>')
    write("robots.txt", f"User-agent: *\nAllow: /\nDisallow: /busca/\nDisallow: /favoritos/\nSitemap: {SITE}/sitemap.xml\n")
    pub = NOW.strftime("%a, %d %b %Y %H:%M:%S -0300")
    rss_items = "".join(f"<item><title>{esc(c['name'])}: {esc(short_name(c['items'][0]['name'], 90))} é o nº 1 hoje</title><link>{SITE}/categoria/{c['slug']}/</link>"
                        f"<guid isPermaLink=\"false\">{c['slug']}-{lastmod}</guid><pubDate>{pub}</pubDate><description>{esc(cat_intro(c))}</description></item>" for c in cats)
    write("feed.xml", f'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>{SITE_NAME}</title><link>{SITE}/</link><description>Os mais vendidos do Mercado Livre, todo dia.</description><language>pt-br</language>{rss_items}</channel></rss>')
    write("manifest.webmanifest", json.dumps({"name": SITE_NAME, "short_name": "Mais Vendidos", "start_url": "/", "display": "standalone",
                                              "background_color": "#0a2540", "theme_color": "#0a2540", "lang": "pt-BR",
                                              "icons": [{"src": "/favicon.svg", "sizes": "any", "type": "image/svg+xml"}]}, ensure_ascii=False))
    write("CNAME", SITE.split("//")[1] + "\n")
    write(".nojekyll", "")
    write("favicon.svg", '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="8" fill="#0a2540"/><path d="M7 22l6-7 5 4 7-9" fill="none" stroke="#ff5c8a" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/></svg>')
    for f in ("style.css", "app.js"):
        with open(os.path.join(ROOT, f), encoding="utf-8") as fh:
            write(f, fh.read())
    print(f"OK: {len(cats)} categorias, {len(uniq)} produtos, {len(urls)} páginas no sitemap")


def load_analises():
    try:
        return json.load(open(os.path.join(ROOT, "fixtures", "analises.json"), encoding="utf-8"))
    except Exception:
        return {}


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--mock":
        data = json.load(open(sys.argv[2], encoding="utf-8"))
    elif not os.environ.get("ML_CLIENT_ID") and os.path.exists(os.path.join(ROOT, "fixtures", "selecao.json")):
        STATIC = True
        data = json.load(open(os.path.join(ROOT, "fixtures", "selecao.json"), encoding="utf-8"))
    else:
        try:
            data = fetch_live()
        except Exception as e:
            print("Falha ao ler a API:", e)
            data = None
        if not data or not data["categories"]:
            prev = os.path.join(DATA, "latest.json")
            if os.path.exists(prev):
                print("Usando os dados da última atualização.")
                data = json.load(open(prev, encoding="utf-8"))
            else:
                sys.exit("Sem dados para gerar o site.")
    apply_history(data)
    build(data, load_analises())
