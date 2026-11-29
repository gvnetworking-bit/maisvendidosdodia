// Mais Vendidos do Dia: favoritos, busca, ordenação de tabelas e compartilhar.
(function () {
  var KEY = "mvd_favs";
  function load() { try { return JSON.parse(localStorage.getItem(KEY) || "{}"); } catch (e) { return {}; } }
  function save(f) { try { localStorage.setItem(KEY, JSON.stringify(f)); } catch (e) {} }
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  function brl(v) { return v == null || v === "" ? "" : "R$ " + Number(v).toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }

  var favs = load();
  function paint() {
    document.querySelectorAll("[data-fav]").forEach(function (b) {
      var on = !!favs[b.getAttribute("data-fav")];
      b.setAttribute("aria-pressed", on ? "true" : "false");
      b.textContent = on ? "♥" : "♡";
      b.setAttribute("aria-label", on ? "Remover dos favoritos" : "Salvar nos favoritos");
    });
    var n = Object.keys(favs).length;
    document.querySelectorAll("[data-favcount]").forEach(function (e) { e.textContent = n ? "(" + n + ")" : ""; });
  }
  document.addEventListener("click", function (ev) {
    var b = ev.target.closest("[data-fav]");
    if (b) {
      var id = b.getAttribute("data-fav");
      if (favs[id]) delete favs[id];
      else favs[id] = { n: b.dataset.name, p: parseFloat(b.dataset.price) || null, i: b.dataset.img, u: b.dataset.page, t: new Date().toISOString().slice(0, 10) };
      save(favs); paint();
      if (document.querySelector("[data-fav-list]")) renderFavs();
      return;
    }
    var c = ev.target.closest("[data-copy]");
    if (c) {
      var url = c.getAttribute("data-copy");
      if (navigator.share) { navigator.share({ url: url, title: document.title }).catch(function () {}); return; }
      if (navigator.clipboard) navigator.clipboard.writeText(url).then(function () { c.textContent = "Link copiado"; });
    }
  });

  var dataP = null;
  function getData() {
    if (!dataP) dataP = fetch("/dados.json", { cache: "no-cache" }).then(function (r) { return r.json(); }).catch(function () { return { items: [] }; });
    return dataP;
  }
  function card(x, extra) {
    return '<li class="item"><a class="pic" href="' + esc(x.u) + '"><img src="' + esc(x.i) + '" alt="" loading="lazy" width="160" height="160"></a>' +
      '<div class="info"><span class="cat">' + esc(x.c || "") + '</span><h3><a href="' + esc(x.u) + '">' + esc(x.n) + "</a></h3>" +
      (extra || "") + '<div class="price">' + brl(x.p) + '</div><div class="acts"><a class="btn ghost" href="' + esc(x.u) + '">Ver análise</a>' +
      (x.id ? '<button class="fav" type="button" data-fav="' + esc(x.id) + '" data-name="' + esc(x.n) + '" data-price="' + (x.p || "") + '" data-img="' + esc(x.i) + '" data-page="' + esc(x.u) + '">♡</button>' : "") +
      "</div></div></li>";
  }

  function renderFavs() {
    var list = document.querySelector("[data-fav-list]"), empty = document.querySelector("[data-fav-empty]");
    var ids = Object.keys(favs);
    if (empty) empty.hidden = ids.length > 0;
    if (!ids.length) { list.innerHTML = ""; return; }
    getData().then(function (d) {
      var now = {}; (d.items || []).forEach(function (x) { now[x.id] = x; });
      list.innerHTML = ids.map(function (id) {
        var f = favs[id], x = now[id], msg;
        if (!x) msg = '<p class="meta">Saiu da lista de mais vendidos hoje. Último preço visto: ' + brl(f.p) + "</p>";
        else if (f.p && x.p && x.p < f.p) msg = '<p class="drop">Baixou ' + brl(f.p - x.p) + " desde que você salvou</p>";
        else if (f.p && x.p && x.p > f.p) msg = '<p class="meta">Subiu ' + brl(x.p - f.p) + " desde que você salvou</p>";
        else msg = '<p class="meta">Mesmo preço de quando você salvou</p>';
        var o = x ? Object.assign({}, x) : { id: id, n: f.n, p: f.p, i: f.i, u: f.u };
        o.id = id;
        return card(o, msg);
      }).join("");
      paint();
    });
  }

  function norm(s) { return (s || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, ""); }
  function search() {
    var box = document.querySelector("[data-search-results]");
    if (!box) return;
    var q = new URLSearchParams(location.search).get("q") || "";
    var inp = document.getElementById("q"); if (inp) inp.value = q;
    var msg = document.querySelector("[data-search-msg]");
    if (!q.trim()) return;
    getData().then(function (d) {
      var words = norm(q).split(/\s+/).filter(Boolean);
      var res = (d.items || []).filter(function (x) { var t = norm(x.n + " " + x.c); return words.every(function (w) { return t.indexOf(w) >= 0; }); });
      msg.textContent = res.length ? res.length + " resultado(s) para “" + q + "” entre os mais vendidos de hoje." : "Nada encontrado para “" + q + "” entre os mais vendidos de hoje. Tente outra palavra.";
      box.innerHTML = res.map(function (x) { return card(x); }).join("");
      paint();
    });
  }

  document.querySelectorAll("table.sortable").forEach(function (t) {
    t.querySelectorAll("thead th").forEach(function (th, i) {
      if (i === 0) return;
      th.tabIndex = 0; th.setAttribute("role", "button"); th.title = "Ordenar";
      var dir = 1;
      function go() {
        var rows = Array.prototype.slice.call(t.tBodies[0].rows);
        rows.sort(function (a, b) {
          var x = a.cells[i].dataset.v, y = b.cells[i].dataset.v;
          if (x != null && y != null) return (parseFloat(x) - parseFloat(y)) * dir;
          return a.cells[i].textContent.localeCompare(b.cells[i].textContent, "pt-BR", { numeric: true }) * dir;
        });
        rows.forEach(function (r) { t.tBodies[0].appendChild(r); });
        dir = -dir;
      }
      th.addEventListener("click", go);
      th.addEventListener("keydown", function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); go(); } });
    });
  });

  paint();
  if (document.querySelector("[data-fav-list]")) renderFavs();
  search();
})();
