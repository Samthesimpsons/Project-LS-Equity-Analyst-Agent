(() => {
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const root = document.documentElement;
  const tiles = $$('.tile');
  const cards = new Map($$('#details .card').map((c) => [c.id, c]));
  const state = { action: '', role: '', q: '', sort: 'action' };
  let open = null;

  // A focused tile above the view scrolls to the top edge. Keep it below the sticky toolbar, which can wrap.
  const bar = $('.toolbar');
  function padTop() {
    const sticky = getComputedStyle(bar).position === 'sticky';
    root.style.scrollPaddingTop = sticky ? `${bar.offsetHeight + 12}px` : '';
  }
  padTop();
  window.addEventListener('resize', padTop);

  // The date menu of the site: open the page of that review, with the same stock card open.
  $('#run')?.addEventListener('change', (ev) => { location.href = `${ev.target.value}.html${location.hash}`; });

  $('#theme').addEventListener('click', () => {
    const dark = root.dataset.theme ? root.dataset.theme === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
    root.dataset.theme = dark ? 'light' : 'dark';
    try { localStorage.setItem('lsea-theme', root.dataset.theme); } catch (_) { /* no storage */ }
  });

  function compare(a, b) {
    const byTicker = a.dataset.ticker.localeCompare(b.dataset.ticker);
    if (state.sort === 'ticker') return byTicker;
    return a.dataset.order - b.dataset.order || byTicker;
  }

  function apply() {
    for (const t of tiles) {
      t.hidden = !((!state.action || t.dataset.action === state.action)
        && (!state.role || t.dataset.role === state.role)
        && (!state.q || t.dataset.search.includes(state.q)));
    }
    for (const group of $$('.group')) {
      const grid = $('.grid', group);
      const items = $$('.tile', grid).sort(compare);
      items.forEach((t) => grid.appendChild(t));
      const shown = items.filter((t) => !t.hidden).length;
      $('.count', group).textContent = shown;  // the group title counts the stocks that the filters show
      $('.empty', group).hidden = shown > 0;
    }
    $('#clear').disabled = !state.action && !state.role;
  }

  $('#action').addEventListener('change', (ev) => { state.action = ev.target.value; apply(); });
  $('#role')?.addEventListener('change', (ev) => { state.role = ev.target.value; apply(); });
  $('#clear').addEventListener('click', () => {
    state.action = state.role = '';
    for (const menu of $$('#action, #role')) menu.value = '';
    apply();
  });
  $('#q').addEventListener('input', (ev) => { state.q = ev.target.value.trim().toLowerCase(); apply(); });
  $('#sort').addEventListener('change', (ev) => { state.sort = ev.target.value; apply(); });

  function selectTab(card, key) {
    $$('[data-tab]', card).forEach((b) => b.setAttribute('aria-selected', String(b.dataset.tab === key)));
    $$('.pane', card).forEach((p) => { p.hidden = p.dataset.pane !== key; });
  }

  function show(id) {
    if (open) open.classList.remove('open');
    open = cards.get(id) || null;
    document.body.classList.toggle('detail-open', Boolean(open));
    if (!open) return;
    const tab = $('[data-tab][aria-selected="true"]', open) || $('[data-tab]', open);
    if (tab) selectTab(open, tab.dataset.tab);
    open.classList.add('open');
    $('#details').scrollTop = 0;
    $('[data-close]', open).focus({ preventScroll: true });
  }

  function close() {
    // The tile of the card in view: after arrow steps, the user is there, not at the tile that opened the panel.
    const tile = open && tiles.find((t) => t.dataset.ticker === open.id);
    history.replaceState(null, '', location.pathname + location.search);
    show(null);
    if (tile) tile.focus();
  }

  function step(delta) {
    const ids = $$('.tile').filter((t) => !t.hidden).map((t) => t.dataset.ticker);
    // The hash, not open: open changes only when the hashchange event runs, after a quick second key.
    const i = open ? ids.indexOf(decodeURIComponent(location.hash.slice(1))) : -1;
    if (i < 0) return;
    location.hash = ids[(i + delta + ids.length) % ids.length];
  }

  window.addEventListener('hashchange', () => show(decodeURIComponent(location.hash.slice(1))));
  $('#scrim').addEventListener('click', close);
  document.addEventListener('click', (ev) => {
    if (ev.target.closest('[data-close]')) close();
    const s = ev.target.closest('[data-step]');
    if (s) step(Number(s.dataset.step));
    const tab = ev.target.closest('[data-tab]');
    if (tab) selectTab(tab.closest('.card'), tab.dataset.tab);
  });
  document.addEventListener('keydown', (ev) => {
    const typing = /^(INPUT|SELECT|TEXTAREA)$/.test(document.activeElement && document.activeElement.tagName);
    if (ev.key === 'Escape' && open) close();
    else if (open && !typing && ev.key === 'ArrowRight') step(1);
    else if (open && !typing && ev.key === 'ArrowLeft') step(-1);
    else if (!open && !typing && ev.key === '/') { ev.preventDefault(); $('#q').focus(); }
  });

  const tip = $('#tip');
  document.addEventListener('mouseover', (ev) => {
    const m = ev.target.closest('[data-tip]');
    tip.hidden = !m;
    if (m) tip.textContent = m.dataset.tip;
  });
  document.addEventListener('mousemove', (ev) => {
    if (tip.hidden) return;
    tip.style.left = `${Math.min(ev.clientX + 12, innerWidth - tip.offsetWidth - 8)}px`;
    tip.style.top = `${ev.clientY + 14}px`;
  });

  for (const card of cards.values()) {
    const first = $('[data-tab]', card);
    if (first) selectTab(card, first.dataset.tab);
  }
  apply();
  if (location.hash) show(decodeURIComponent(location.hash.slice(1)));
})();
