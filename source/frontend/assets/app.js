/* DagangJaga — Developer B frontend.
 * 设计要点：
 *  1) 离线演示是默认档，不依赖网络、不依赖后端，双击 index.html 即可跑（路演兜底）。
 *  2) 接 Developer A 的 API 只改一处：state.mode = 'live' + state.apiBase。
 *  3) 后端返回不合契约时 fail-soft（渲染成 failed 卡），绝不白屏。
 *  4) 所有风险结论都带「原句证据」，前端只做展示，不做判定（判定属于风险引擎）。
 */
(function () {
  'use strict';

  var STORAGE_KEY = 'dagangjaga.settings.v1';

  var state = {
    mode: 'offline',
    apiBase: '',
    orders: [],
    inventory: [],
    view: 'orders',        // orders | inventory
    filter: 'all',
    banner: null,
    loading: false
  };

  // ── helpers ────────────────────────────────────────────
  function $(sel) { return document.querySelector(sel); }
  function $all(sel) { return Array.prototype.slice.call(document.querySelectorAll(sel)); }

  function esc(s) {
    if (s === null || s === undefined) return '';
    return String(s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  function money(n, cur) {
    cur = cur || 'MYR';
    if (typeof n !== 'number' || isNaN(n)) return '—';
    return cur + ' ' + n.toFixed(2);
  }

  function timeLabel(iso) {
    var d = new Date(iso);
    if (isNaN(d.getTime())) return '—';
    var hh = String(d.getHours()).padStart(2, '0');
    var mm = String(d.getMinutes()).padStart(2, '0');
    return hh + ':' + mm;
  }

  /** 把 evidence 原句从 raw_text 里高亮出来；找不到就原样返回（不臆造）。 */
  function highlightEvidence(rawText, evidence) {
    if (!rawText) return '';
    if (!evidence) return esc(rawText);
    var idx = rawText.indexOf(evidence);
    if (idx < 0) {
      // 后端可能做了裁剪，退回按前 24 字符模糊定位
      var probe = evidence.slice(0, 24);
      if (probe.length >= 8) idx = rawText.indexOf(probe);
    }
    if (idx < 0) return esc(rawText);
    var len = evidence.length;
    // 模糊命中时把长度按 probe 处理，避免越界
    if (rawText.substr(idx, len) !== evidence) len = Math.min(len, rawText.length - idx);
    return esc(rawText.slice(0, idx)) +
      '<mark>' + esc(rawText.substr(idx, len)) + '</mark>' +
      esc(rawText.slice(idx + len));
  }

  function toast(msg) {
    var t = $('#toast');
    t.textContent = msg;
    t.hidden = false;
    requestAnimationFrame(function () { t.classList.add('is-show'); });
    clearTimeout(toast._t);
    toast._t = setTimeout(function () {
      t.classList.remove('is-show');
      setTimeout(function () { t.hidden = true; }, 200);
    }, 1900);
  }

  // ── persistence ────────────────────────────────────────
  function loadSettings() {
    try {
      var raw = localStorage.getItem(STORAGE_KEY);
      if (raw) {
        var s = JSON.parse(raw);
        if (s && (s.mode === 'offline' || s.mode === 'live')) {
          state.mode = s.mode;
          state.apiBase = s.apiBase || '';
        }
      }
    } catch (e) { /* localStorage 被禁也不影响演示 */ }

    // Integrated bundle: only an explicit local launch flag opts into Live mode.
    // Restrict automatic activation to loopback so a query on the public demo
    // can never make it silently call an arbitrary remote API.
    var localHost = location.hostname === 'localhost' || location.hostname === '127.0.0.1';
    if (localHost && new URLSearchParams(location.search).get('mode') === 'live') {
      state.mode = 'live';
      state.apiBase = location.origin;
      saveSettings();
      history.replaceState(null, '', location.pathname);
    }
  }
  function saveSettings() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify({ mode: state.mode, apiBase: state.apiBase }));
    } catch (e) { /* ignore */ }
  }

  // ── data source ────────────────────────────────────────
  /**
   * Member 4（risk_engine.py）的返回形状适配器。
   * 他给的是 { order:{flags:[{code,severity,evidence_quote,explanation_en/zh,...}]},
   *           risk_level, risk_score, injection_detected, advice:{en,zh,ms}, audit:{blocked_fields,...} }
   * 我们卡片用的是 { risk:{level,score,hits:[{rule_id,severity,title,evidence,detail}]} }。
   * 形状在这里对齐 ⇒ A 的真接口上线时，前端只需换 URL，不用改渲染。
   */
  var CODE_LABEL = {
    amount_mismatch:   { en: 'Amount does not match', zh: '金额对不上' },
    suspicious_link:   { en: 'Suspicious link', zh: '可疑链接' },
    duplicate_proof:   { en: 'Duplicate payment proof', zh: '付款截图重复' },
    prompt_injection:  { en: 'Prompt injection blocked', zh: '提示词注入已拦截' },
    urgency_pressure:  { en: 'Customer is rushing you', zh: '客户在催促' },
    off_platform:      { en: 'Wants to move off platform', zh: '想转到平台外交易' },
    verbal_abuse:      { en: 'Abusive language', zh: '辱骂/攻击性语言' },
    stock_insufficient:{ en: 'Not enough stock', zh: '库存不足' }
  };

  function adaptEngineA(payload) {
    var a = payload.a || payload;                 // 支持 {a:{...}} 包装和裸 A 返回
    var ord = a.order || {};
    var flags = Array.isArray(ord.flags) ? ord.flags : [];
    var hits = flags.map(function (f) {
      var label = CODE_LABEL[f.code] || { en: f.code || 'Risk', zh: f.code || '风险' };
      return {
        rule_id: f.code,
        severity: f.severity || 'medium',
        title: f.explanation_en ? label.en : label.en,
        evidence: f.evidence_quote || '',
        detail: f.explanation_zh || f.explanation_en || '',
        decided_by: f.decided_by || 'code',
        also_flagged_by: f.also_flagged_by || null
      };
    });
    var items = (ord.items || []).map(function (it) {
      return {
        name: it.raw_name || it.name,
        qty: it.qty, unit: it.unit, sku: it.sku,
        unit_price: it.unit_price, line_total: it.line_total
      };
    });
    var level = a.risk_level || 'low';
    return normalizeOrder({
      id: ord.order_id || payload.id,
      received_at: payload.received_at,
      channel: 'whatsapp_group',
      group: payload.group || '',
      lang: ord.language || payload.lang,
      sender: payload.sender || { name: ord.customer_name || 'Unknown sender' },
      raw_text: payload.raw_text || '',
      media: payload.media || {},
      extraction: {
        status: items.length ? 'ok' : 'failed',
        items: items,
        total: (a.amounts && a.amounts.claimed_amount) || (ord.claimed_payment || {}).amount,
        currency: 'MYR',
        delivery: ord.delivery || {},
        confidence: typeof ord.confidence === 'number' ? ord.confidence : 0
      },
      risk: {
        level: level,
        score: a.risk_score || 0,
        blocked: !!ord.needs_human && level === 'high',
        hits: hits,
        injection_detected: !!a.injection_detected,
        blocked_fields: (a.audit && a.audit.blocked_fields) || []
      },
      reply: a.advice ? { lang: 'en', text: a.advice.en } : null,
      meta: {
        engine: 'member4.risk_engine',
        risk_score: a.risk_score,
        injection_detected: !!a.injection_detected,
        blocked_fields: (a.audit && a.audit.blocked_fields) || [],
        dropped_llm_flags: (a.audit && a.audit.dropped_llm_flags) || []
      },
      inventory_delta: payload.inventory_delta || []
    });
  }

  function normalizeOrder(o) {
    if (o && (o.a || (o.risk_level && Array.isArray(o.flags)))) return adaptEngineA(o);
    // 宽进严出：后端少字段也不要炸，只标 failed
    var out = {
      id: o && o.id != null ? String(o.id) : ('unknown_' + Math.random().toString(36).slice(2, 8)),
      received_at: o && o.received_at,
      channel: (o && o.channel) || 'whatsapp_group',
      group: (o && o.group) || '',
      lang: (o && o.lang) || 'mixed',
      sender: (o && o.sender) || { name: 'Unknown sender' },
      raw_text: (o && o.raw_text) || '',
      media: (o && o.media) || {},
      extraction: (o && o.extraction) || {},
      risk: (o && o.risk) || { level: 'medium', hits: [] },
      reply: (o && o.reply) || null,
      inventory_delta: Array.isArray(o && o.inventory_delta) ? o.inventory_delta : [],
      meta: (o && o.meta) || {}
    };
    out.extraction.items = Array.isArray(out.extraction.items) ? out.extraction.items : [];
    out.extraction.status = out.extraction.status || (out.extraction.items.length ? 'ok' : 'failed');
    out.extraction.confidence = (typeof out.extraction.confidence === 'number') ? out.extraction.confidence : 0;
    out.risk.hits = Array.isArray(out.risk.hits) ? out.risk.hits : [];
    out.risk.level = out.risk.level || 'medium';
    if (!out.sender.initials) {
      out.sender.initials = String(out.sender.name || '?').replace(/\s+/g, '').slice(0, 2).toUpperCase() || '?';
    }
    return out;
  }

  // ── inventory (InventoryChange) ────────────────────────
  /** 库存主数据：/api/inventory 或 data/inventory.json。缺字段不炸，按 0 处理。 */
  function normalizeInventory(d) {
    var items = (d && Array.isArray(d.items)) ? d.items : [];
    return items.map(function (it) {
      return {
        sku: String((it && it.sku) || ''),
        name: (it && it.name) || (it && it.sku) || '(unnamed)',
        unit: (it && it.unit) || 'unit',
        on_hand: (it && typeof it.on_hand === 'number') ? it.on_hand : 0,
        reorder_point: (it && typeof it.reorder_point === 'number') ? it.reorder_point : 0
      };
    });
  }

  /** 把每张订单的 inventory_delta 按风险桶累加：
   *    clean   → committed（Approve 就会出库）
   *    review  → pending  （待人工确认，可能出库）
   *    blocked → onHold   （已拦截，不压可用库存，只作参考）
   *  同一份数据永远算出同一个结果（确定性），不靠模型估。 */
  function inventoryRows() {
    var bySku = {};
    state.inventory.forEach(function (it) {
      bySku[it.sku] = { item: it, committed: 0, pending: 0, onHold: 0 };
    });
    state.orders.forEach(function (o) {
      var b = bucket(o);
      (o.inventory_delta || []).forEach(function (d) {
        if (!d || !d.sku) return;
        var row = bySku[d.sku];
        if (!row) {
          row = bySku[d.sku] = {
            item: { sku: d.sku, name: d.name || d.sku, unit: 'unit', on_hand: 0, reorder_point: 0, unknown: true },
            committed: 0, pending: 0, onHold: 0
          };
        }
        var q = (typeof d.qty === 'number') ? d.qty : 0;
        if (b === 'clean') row.committed += q;
        else if (b === 'review') row.pending += q;
        else row.onHold += q;
      });
    });

    var rows = Object.keys(bySku).map(function (k) { return bySku[k]; });
    rows.forEach(function (r) {
      r.afterCommit = r.item.on_hand - r.committed;
      r.afterAll = r.afterCommit - r.pending;
      if (r.item.unknown) r.status = 'unknown';
      else if (r.afterAll < 0) r.status = 'oversold';
      else if (r.afterAll < r.item.reorder_point) r.status = 'low';
      else r.status = 'ok';
    });
    var rank = { oversold: 0, low: 1, ok: 2, unknown: 3 };
    rows.sort(function (a, b) {
      return (rank[a.status] - rank[b.status]) || (a.afterAll - b.afterAll);
    });
    return rows;
  }

  function invStatusLabel(r) {
    if (r.status === 'oversold') return 'Not enough stock';
    if (r.status === 'low') return 'Below reorder';
    if (r.status === 'unknown') return 'Not in stock list';
    return 'In stock';
  }

  function num(n) { return (Math.round(n * 100) / 100); }

  function invRowHTML(r) {
    var it = r.item;
    var pct = it.on_hand > 0 ? Math.max(0, Math.min(100, Math.round((r.afterAll / it.on_hand) * 100))) : 0;
    var short = (r.status === 'low' || r.status === 'oversold')
      ? ' · <span class="inv__todo">restock ' + num(Math.max(1, it.reorder_point - r.afterAll)) + '+</span>' : '';
    return '<article class="inv inv--' + esc(r.status) + '">' +
      '<div class="inv__head">' +
        '<div class="inv__name">' + esc(it.name) + '</div>' +
        '<span class="inv__badge inv__badge--' + esc(r.status) + '">' + esc(invStatusLabel(r)) + '</span>' +
      '</div>' +
      '<div class="inv__numbers">' +
        '<span><b>' + num(it.on_hand) + '</b> on hand</span>' +
        '<span>' + (r.committed > 0 ? '−' : '') + '<b>' + num(r.committed) + '</b> approved</span>' +
        '<span>' + (r.pending > 0 ? '−' : '') + '<b>' + num(r.pending) + '</b> pending review</span>' +
        (r.onHold ? '<span class="inv__hold">' + num(r.onHold) + ' on hold (blocked)</span>' : '') +
      '</div>' +
      '<div class="bar"><span class="bar__fill" style="width:' + pct + '%"></span></div>' +
      '<div class="inv__foot">After approved + pending: <b>' + num(r.afterAll) + '</b> ' + esc(it.unit) +
        ' · reorder at ' + num(it.reorder_point) + short + '</div>' +
      '</article>';
  }

  function renderInventory() {
    var feed = $('#feed');
    if (state.loading) {
      feed.innerHTML = '<div class="empty"><div class="empty__big">⏳</div>Loading stock…</div>';
      return;
    }
    if (!state.inventory.length) {
      feed.innerHTML = '<div class="empty"><div class="empty__big">📦</div>No stock data loaded.' +
        '<br><small>data/inventory.json 未加载，或 /api/inventory 未就绪。</small></div>';
      return;
    }
    var rows = inventoryRows();
    var short = rows.filter(function (r) { return r.status === 'low' || r.status === 'oversold'; }).length;
    var html = '<div class="inv-summary">' +
      '<span><b>' + rows.length + '</b> SKUs tracked</span>' +
      '<span class="inv-summary__flag' + (short ? ' is-low' : '') + '">' +
        (short ? short + ' need restocking' : 'All above reorder line') + '</span>' +
      '</div>' + rows.map(invRowHTML).join('');
    feed.innerHTML = html;
  }

  function loadInventoryLive() {
    if (!state.apiBase) return;
    var url = state.apiBase.replace(/\/+$/, '') + '/api/inventory';
    withTimeout(fetch(url, { headers: { 'Accept': 'application/json' } }), 6000)
      .then(function (r) {
        if (!r.ok) throw new Error('HTTP ' + r.status);
        return r.json();
      })
      .then(function (d) {
        state.inventory = normalizeInventory(d);
        if (state.view === 'inventory') render();
      })
      .catch(function () {
        // 后端没做库存接口时，退回随包库存主数据，不让库存页空白
        if (!state.inventory.length) state.inventory = normalizeInventory(window.OFFLINE_INVENTORY);
      });
  }

  function setBanner(kind, html) {
    state.banner = html ? { kind: kind, html: html } : null;
    var el = $('#banner');
    if (!state.banner) { el.hidden = true; el.innerHTML = ''; return; }
    el.hidden = false;
    el.className = 'banner' + (kind === 'error' ? ' banner--error' : '');
    el.innerHTML = html;
  }

  function withTimeout(promise, ms) {
    return new Promise(function (resolve, reject) {
      var id = setTimeout(function () { reject(new Error('timeout after ' + ms + 'ms')); }, ms);
      promise.then(function (v) { clearTimeout(id); resolve(v); },
                  function (e) { clearTimeout(id); reject(e); });
    });
  }

  function load() {
    state.loading = true;
    if (state.mode === 'offline') {
      setBanner(null);
      var samples = window.OFFLINE_SAMPLES;
      if (!samples || !Array.isArray(samples.orders)) {
        state.orders = [];
        setBanner('error', '<strong>离线样本缺失</strong> — data/samples.js 没加载成功。跑一下 <code>python tools/build_samples_js.py</code>。');
      } else {
        state.orders = samples.orders.map(normalizeOrder);
        $('#contractVer').textContent = samples.contract_version || '1.0';
      }
      state.inventory = normalizeInventory(window.OFFLINE_INVENTORY);
      $('#footerSource').textContent = 'offline precomputed samples';
      state.loading = false;
      render();
      return;
    }

    // live
    if (!state.apiBase) {
      setBanner('error', '<strong>未配置 API 地址</strong> — 点右上角 ⚙ 填入 Developer A 的 base URL。');
      state.orders = [];
      state.loading = false;
      render();
      return;
    }
    var url = state.apiBase.replace(/\/+$/, '') + '/api/orders?limit=50';
    setBanner(null);
    render();

    withTimeout(fetch(url, { headers: { 'Accept': 'application/json' } }), 6000)
      .then(function (res) {
        if (!res.ok) throw new Error('HTTP ' + res.status);
        return res.json();
      })
      .then(function (data) {
        var list = Array.isArray(data) ? data : (data && data.orders);
        if (!Array.isArray(list)) throw new Error('返回体不是契约信封（缺 orders[]）');
        state.orders = list.map(normalizeOrder);
        $('#contractVer').textContent = (data && data.contract_version) || '?';
        $('#footerSource').textContent = 'live · ' + state.apiBase;
        state.loading = false;
        render();
        loadInventoryLive();
      })
      .catch(function (err) {
        // 关键：live 失败不白屏，退回离线并如实告知（路演不会因此翻车）
        var fallback = (window.OFFLINE_SAMPLES && window.OFFLINE_SAMPLES.orders) || [];
        state.orders = fallback.map(normalizeOrder);
        $('#footerSource').textContent = 'offline fallback (live failed)';
        state.loading = false;
        setBanner('warn',
          '<strong>Live API 连不上</strong>（' + esc(err.message) + '）— 已自动切到离线样本继续演示。' +
          ' 检查 ' + esc(url) + ' 是否启动、CORS 是否放行。');
        render();
      });
  }

  // ── classify ───────────────────────────────────────────
  /**
   * 「需要人工确认」：抽取不完整（status=partial/failed）或后端置了 blocked 但风险等级仍是 low。
   * 这一档必须和 blocked 分开渲染 —— 否则卡上会同时出现 LOW + All checks passed + PARTIAL + Approve，
   * 评委一眼就看出自相矛盾（2026-12-06 整合评审 #2）。
   */
  function needsConfirm(o) {
    var st = o.extraction && o.extraction.status;
    return (st && st !== 'ok') || (o.risk.level === 'low' && !!o.risk.blocked);
  }

  function bucket(o) {
    if (o.risk.level === 'high' || (o.risk.blocked && !needsConfirm(o))) return 'blocked';
    if (needsConfirm(o) || o.risk.level === 'medium' || (o.risk.hits && o.risk.hits.length) || o.extraction.confidence < 0.7) return 'review';
    return 'clean';
  }

  // ── render ─────────────────────────────────────────────
  function renderStats() {
    var total = state.orders.length, review = 0, blocked = 0, clean = 0;
    state.orders.forEach(function (o) {
      var b = bucket(o);
      if (b === 'blocked') blocked++;
      else if (b === 'review') review++;
      else clean++;
    });
    $('#statTotal').textContent = total;
    $('#statReview').textContent = review;
    $('#statBlocked').textContent = blocked;
    $('#statClean').textContent = clean;
  }

  function riskIcon(level) {
    if (level === 'high') return '⛔';
    if (level === 'medium') return '⚠️';
    return '✅';
  }

  function riskTitle(o) {
    if (o.risk.level === 'high') return o.risk.blocked ? 'Blocked — needs a human' : 'High risk';
    if (needsConfirm(o)) return 'Needs confirmation — extraction incomplete';
    if (o.risk.level === 'medium') return 'Needs review';
    return 'All checks passed';
  }

  function cardHTML(o, i) {
    var lvl = o.risk.level;
    var x = o.extraction;
    var cur = x.currency || 'MYR';
    var conf = Math.round((x.confidence || 0) * 100);

    var itemsHTML = x.items.map(function (it) {
      var qty = (it.qty != null) ? ('× ' + it.qty) : '';
      return '<div class="item">' +
        '<span class="item__name">' + esc(it.name || '(unnamed item)') + '</span>' +
        '<span class="item__qty">' + esc(qty) + '</span>' +
        '<span class="item__amt">' + esc(money(it.line_total, cur)) + '</span>' +
        '</div>';
    }).join('');
    if (!itemsHTML) {
      itemsHTML = '<div class="item"><span class="item__name" style="color:#b91c1c">' +
        'Failed to extract items — send to human</span><span></span><span></span></div>';
    }

    var hitsHTML = '';
    if (o.risk.hits.length) {
      hitsHTML = '<ul class="risk__list">' + o.risk.hits.map(function (h) {
        return '<li class="hit">' +
          '<div class="hit__title">' + esc(h.title || h.rule_id) + '</div>' +
          '<div class="hit__rule">' + esc(h.rule_id || '') +
            (h.severity ? ' · ' + esc(h.severity) : '') + '</div>' +
          (h.evidence ? '<p class="hit__evidence">“' + esc(h.evidence) + '”</p>' : '') +
          (h.detail ? '<p class="hit__detail">' + esc(h.detail) + '</p>' : '') +
          '</li>';
      }).join('') + '</ul>';
    }

    // 展示档位：low 但需人工确认时按 review（琥珀）渲染，避免 LOW + Approve 自相矛盾
    var shown = (needsConfirm(o) && lvl === 'low') ? 'review' : lvl;

    var riskHTML = '<div class="risk risk--' + esc(shown) + '">' +
      '<div class="risk__head">' + riskIcon(lvl) + ' ' + esc(riskTitle(o)) +
      (o.risk.hits.length ? ' <span class="risk__count">· ' + o.risk.hits.length +
        ' rule' + (o.risk.hits.length > 1 ? 's' : '') + ' hit</span>' : '') +
      '</div>' + hitsHTML + '</div>';

    var replyHTML = '';
    if (o.reply && o.reply.text) {
      replyHTML = '<div class="reply">' +
        '<div class="reply__head"><span>Reply draft · ' + esc(o.reply.lang || o.lang) + '</span>' +
        '<button class="copy" data-copy="' + i + '" type="button">Copy</button></div>' +
        '<div class="reply__body">' + esc(o.reply.text) + '</div>' +
        '</div>';
    }

    // 原句里高亮所有命中证据
    var rawHTML = esc(o.raw_text);
    if (o.raw_text && o.risk.hits.length) {
      rawHTML = o.raw_text;
      var marks = [];
      o.risk.hits.forEach(function (h) {
        if (h.evidence && o.raw_text.indexOf(h.evidence) >= 0) {
          marks.push({ s: o.raw_text.indexOf(h.evidence), e: o.raw_text.indexOf(h.evidence) + h.evidence.length });
        }
      });
      marks.sort(function (a, b) { return a.s - b.s; });
      var out = '', cursor = 0;
      marks.forEach(function (m) {
        if (m.s < cursor) return;
        out += esc(o.raw_text.slice(cursor, m.s)) +
          '<mark>' + esc(o.raw_text.slice(m.s, m.e)) + '</mark>';
        cursor = m.e;
      });
      out += esc(o.raw_text.slice(cursor));
      rawHTML = out;
    }

    var confClass = conf < 70 ? 'conf conf--low' : 'conf conf--ok';
    var statusChip = (x.status && x.status !== 'ok')
      ? '<span class="meta-line__status">' + esc(x.status) + '</span>' : '';

    var action = (needsConfirm(o) || lvl !== 'low') ? 'review' : 'approve';
    var approveClass = 'btn btn--primary';

    return '<article class="card card--' + esc(shown) + '" data-id="' + esc(o.id) + '">' +
      '<div class="card__head">' +
        '<div class="avatar">' + esc(o.sender.initials) + '</div>' +
        '<div class="who">' +
          '<div class="who__name">' + esc(o.sender.name || 'Unknown sender') + '</div>' +
          '<div class="who__meta"><span class="lang">' + esc(o.lang) + '</span>' +
            '<span>' + esc(timeLabel(o.received_at)) + '</span>' +
            '<span>· ' + esc(o.group || o.channel) + '</span></div>' +
        '</div>' +
        '<span class="risk-badge risk-badge--' + esc(shown) + '">' + esc(shown) + '</span>' +
      '</div>' +
      '<div class="items">' + itemsHTML + '</div>' +
      '<div class="total"><span>Total (' + esc(cur) + ')</span>' +
        '<span class="total__amt">' + esc(money(x.total, cur)) + '</span></div>' +
      '<div class="meta-line">' +
        '<span class="' + confClass + '">Extraction confidence ' + conf + '%</span>' +
        '<span class="meta-line__addr">' + esc(x.delivery && x.delivery.address ? x.delivery.address : 'no address yet') + '</span>' +
        statusChip +
      '</div>' +
      riskHTML +
      replyHTML +
      '<details class="raw"><summary>Show original message</summary>' +
        '<div class="raw__text">' + rawHTML + '</div></details>' +
      '<div class="actions">' +
        '<button class="btn btn--danger" data-act="reject" data-id="' + esc(o.id) + '" type="button">Reject</button>' +
        '<button class="' + approveClass + '" data-act="' + action + '" data-id="' + esc(o.id) + '" type="button">' +
          (action === 'approve' ? 'Approve (record)' : (needsConfirm(o) ? 'Confirm & continue' : 'Send to review')) + '</button>' +
      '</div>' +
      '</article>';
  }

  function renderTabs() {
    $all('.tab').forEach(function (t) {
      t.classList.toggle('is-active', t.dataset.view === state.view);
    });
    var badge = $('#invBadge');
    var rows = state.inventory.length ? inventoryRows() : [];
    var short = rows.filter(function (r) { return r.status === 'low' || r.status === 'oversold'; }).length;
    if (short) { badge.textContent = short; badge.hidden = false; }
    else { badge.hidden = true; }
    $('#orderFilters').hidden = (state.view !== 'orders');
  }

  function render() {
    renderStats();
    renderTabs();

    // 粘贴抽取面板只对 Live API 开放（离线样本是预置的，不能假装在跑模型）
    var panel = $('#extractPanel');
    if (panel) panel.hidden = (state.mode !== 'live');

    // mode pill
    var pill = $('#modePill'), dot = $('#modeDot'), label = $('#modeLabel');
    if (state.mode === 'live') {
      pill.classList.add('is-live');
      label.textContent = 'Live API';
      pill.title = state.apiBase || 'live';
    } else {
      pill.classList.remove('is-live');
      label.textContent = 'Offline demo';
      pill.title = 'Precomputed samples — no network';
    }

    // chips active state
    $all('.chip').forEach(function (c) {
      c.classList.toggle('is-active', c.dataset.filter === state.filter);
    });

    if (state.view === 'inventory') { renderInventory(); return; }

    var feed = $('#feed');
    if (state.loading) {
      feed.innerHTML = '<div class="empty"><div class="empty__big">⏳</div>Loading orders…</div>';
      return;
    }

    var list = state.orders.filter(function (o) {
      if (state.filter === 'all') return true;
      return bucket(o) === state.filter;
    });

    if (!list.length) {
      feed.innerHTML = '<div class="empty"><div class="empty__big">🎉</div>' +
        (state.orders.length ? 'Nothing in this filter.' : 'No orders yet.') + '</div>';
      return;
    }

    feed.innerHTML = list.map(function (o) {
      var idx = state.orders.indexOf(o);
      return cardHTML(o, idx);
    }).join('');
  }

  // ── actions ────────────────────────────────────────────
  function findOrder(id) {
    for (var i = 0; i < state.orders.length; i++) {
      if (String(state.orders[i].id) === String(id)) return state.orders[i];
    }
    return null;
  }

  function submitFeedback(orderId, action) {
    if (state.mode !== 'live' || !state.apiBase) {
      toast(action === 'approve' ? 'Approved (demo — nothing sent)' : 'Sent to review (demo)');
      return;
    }
    var url = state.apiBase.replace(/\/+$/, '') + '/api/feedback';
    fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ order_id: orderId, action: action })
    }).then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      toast(action === 'approve' ? 'Approval recorded' : 'Sent to review');
    }).catch(function (e) {
      toast('反馈失败：' + e.message);
    });
  }

  function copyText(text, btn) {
    function done() {
      btn.classList.add('is-done');
      btn.textContent = 'Copied ✓';
      setTimeout(function () { btn.classList.remove('is-done'); btn.textContent = 'Copy'; }, 1400);
      toast('回复草稿已复制');
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done).catch(function () { fallback(); });
    } else { fallback(); }

    function fallback() {
      var ta = document.createElement('textarea');
      ta.value = text;
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      try { document.execCommand('copy'); done(); }
      catch (e) { toast('复制失败，请手动长按选取'); }
      document.body.removeChild(ta);
    }
  }

  // ── extract：把一条群消息交给 A 的 POST /api/extract ────
  // 请求：{ message, sender_name?, channel }；返回：{ contract_version, order, trace_id, cache_mode }
  function runExtract() {
    var btn = $('#extractBtn'), ta = $('#extractText');
    if (!btn || !ta) return;
    if (state.mode !== 'live' || !state.apiBase) { toast('先切到 Live API 并填 base URL'); return; }
    var msg = (ta.value || '').trim();
    if (msg.length < 3) { toast('消息太短（至少 3 个字符）'); return; }

    var url = state.apiBase.replace(/\/+$/, '') + '/api/extract';
    var body = { message: msg, channel: 'manual_upload' };
    var senderEl = $('#extractSender');
    var sender = senderEl ? (senderEl.value || '').trim() : '';
    if (sender) body.sender_name = sender;

    btn.disabled = true; btn.textContent = 'Extracting…';
    function done() { btn.disabled = false; btn.textContent = 'Extract order'; }

    withTimeout(fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' },
      body: JSON.stringify(body)
    }), 30000)
      .then(function (res) {
        if (!res.ok) {
          return res.text().then(function (t) {
            throw new Error('HTTP ' + res.status + ' · ' + t.slice(0, 140));
          });
        }
        return res.json();
      })
      .then(function (data) {
        var raw = (data && data.order) ? data.order : data;
        if (!raw || !raw.id) throw new Error('返回体里没有 order');
        var o = normalizeOrder(raw);
        state.orders = [o].concat(state.orders);
        state.view = 'orders';
        state.filter = 'all';
        if (data && data.contract_version) $('#contractVer').textContent = data.contract_version;
        ta.value = '';
        render();
        var hits = (o.risk.hits || []).length;
        toast('Extracted · ' + (hits ? hits + ' rule hit' + (hits > 1 ? 's' : '') : 'no rule hits'));
        done();
      })
      .catch(function (e) {
        toast('抽取失败：' + e.message);
        done();
      });
  }

  // ── events ─────────────────────────────────────────────
  document.addEventListener('click', function (e) {
    var t = e.target;

    if (t.matches('.tab')) {
      state.view = t.dataset.view;
      render();
      return;
    }

    if (t.matches('.chip')) {
      state.filter = t.dataset.filter;
      render();
      return;
    }

    if (t.matches('button[data-copy]')) {
      var o1 = state.orders[Number(t.dataset.copy)];
      if (o1 && o1.reply) copyText(o1.reply.text, t);
      return;
    }

    if (t.matches('button[data-act]')) {
      var o2 = findOrder(t.dataset.id);
      if (!o2) return;
      submitFeedback(o2.id, t.dataset.act);
      return;
    }
  });

  // settings sheet
  function openSheet() {
    $('#apiBase').value = state.apiBase;
    $all('input[name="mode"]').forEach(function (r) { r.checked = (r.value === state.mode); });
    $('#sheetScrim').hidden = false;
    $('#sheet').hidden = false;
  }
  function closeSheet() {
    $('#sheetScrim').hidden = true;
    $('#sheet').hidden = true;
  }

  $('#settingsBtn').addEventListener('click', openSheet);
  $('#cancelBtn').addEventListener('click', closeSheet);
  $('#sheetScrim').addEventListener('click', closeSheet);
  $('#applyBtn').addEventListener('click', function () {
    var picked = $all('input[name="mode"]').filter(function (r) { return r.checked; })[0];
    var mode = picked ? picked.value : 'offline';
    var base = ($('#apiBase').value || '').trim();
    if (mode === 'live' && !base) {
      toast('先填 API base URL');
      return;
    }
    state.mode = mode;
    state.apiBase = base;
    saveSettings();
    closeSheet();
    load();
  });
  $('#modePill').addEventListener('click', openSheet);

  // 粘贴 → 抽取（Ctrl/Cmd+Enter 也可提交）
  $('#extractBtn').addEventListener('click', runExtract);
  $('#extractText').addEventListener('keydown', function (e) {
    if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') { e.preventDefault(); runExtract(); }
  });

  // thumb-friendly: 下拉刷新（移动端演示用）
  var touchStartY = null;
  document.addEventListener('touchstart', function (e) {
    if (window.scrollY === 0) touchStartY = e.touches[0].clientY;
  }, { passive: true });
  document.addEventListener('touchend', function (e) {
    if (touchStartY === null) return;
    var dy = e.changedTouches[0].clientY - touchStartY;
    if (dy > 90) { load(); toast('Refreshed'); }
    touchStartY = null;
  }, { passive: true });

  // ── boot ───────────────────────────────────────────────
  loadSettings();
  load();
})();
