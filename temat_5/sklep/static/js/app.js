'use strict';

// ---------------------------------------------------------------------------
// Stan aplikacji i komunikacja z API
// ---------------------------------------------------------------------------

const state = { catalog: null, config: null, step: 1, quoteOk: false,
                cart: JSON.parse(localStorage.getItem('cart') ?? '[]') };
const sessionId = localStorage.sessionId ??= crypto.randomUUID();

async function api(path, body) {
  const res = await fetch(path, body === undefined ? {} : {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  const data = await res.json();
  if (!res.ok) throw Object.assign(new Error(data.error), { status: res.status, details: data.details });
  return data;
}

const track = (type, payload) =>          // analityka nie może zepsuć konfiguratora
  api('/api/events', { sessionId, type, payload }).catch(() => {});

const zl = grosze => (grosze / 100).toLocaleString('pl-PL', { style: 'currency', currency: 'PLN' });
const $ = sel => document.querySelector(sel);

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === false || v === null || v === undefined) continue;
    if (k === 'class') node.className = v;
    else if (k === 'text') node.textContent = v;
    else if (k.startsWith('on')) node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v === true ? '' : v);
  }
  node.append(...children.filter(c => c !== null && c !== undefined));
  return node;
}

const byId = list => Object.fromEntries(list.map(o => [o.id, o]));

// ---------------------------------------------------------------------------
// Kroki
// ---------------------------------------------------------------------------

function goTo(step, focus = true) {
  if (step === 2 && !state.config) startConfig(state.catalog.defaultConfig);
  state.step = step;
  for (const n of [1, 2, 3]) $(`#step-${n}`).hidden = n !== step;
  document.querySelectorAll('.steps__btn').forEach(btn => {
    const n = Number(btn.dataset.goto);
    if (n === step) btn.setAttribute('aria-current', 'step');
    else btn.removeAttribute('aria-current');
  });
  $('#progress-fill').style.width = `${(step / 3) * 100}%`;
  if (step === 3) renderCart();
  if (focus) $(`#h-step-${step}`).focus();
}

function startConfig(config) {
  state.config = structuredClone(config);
  const klucz = `started:${sessionId}`;
  if (!localStorage.getItem(klucz)) {             // raz na sesję
    localStorage.setItem(klucz, '1');
    track('config_started', {});
  }
  buildControls();
  renderPreview();
  refreshQuote();
}

// ---------------------------------------------------------------------------
// Krok 1 – presety
// ---------------------------------------------------------------------------

function renderPresets() {
  const lista = $('#presets');
  lista.replaceChildren(...state.catalog.presets.map(preset => el('li', {},
    el('button', {
      type: 'button', class: 'preset',
      onclick: () => {
        track('preset_chosen', { preset: preset.id });
        startConfig(preset.config);
        goTo(2);
      },
    },
      el('span', { class: 'preset__thumb', 'aria-hidden': 'true' }, lanternSvg(preset.config, 90)),
      el('span', { class: 'preset__name', text: preset.name }),
      el('span', { class: 'preset__desc', text: describe(preset.config) }),
    ),
  )));
  lista.removeAttribute('aria-busy');
}

// ---------------------------------------------------------------------------
// Krok 2 – kontrolki zbudowane z /api/catalog
// ---------------------------------------------------------------------------

const GROUPS = [
  { field: 'shape', legend: 'Kształt', key: 'shapes', scaled: true },
  { field: 'size', legend: 'Rozmiar', key: 'sizes' },
  { field: 'material', legend: 'Materiał', key: 'materials', scaled: true },
  { field: 'color', legend: 'Kolor', key: 'colors' },
  { field: 'pattern', legend: 'Wzór', key: 'patterns', scaled: true },
  { field: 'light', legend: 'Światło', key: 'lights' },
];

// Zaokrąglenie „szkolne” – to samo co round_half_up po stronie serwera
const roundHalfUp = x => Math.floor(x + 0.5);

function priceNote(group, opcja) {
  if (opcja.price === undefined) return null;
  // kształt, materiał i wzór zależą od rozmiaru – pokazujemy cenę dla aktualnie wybranego
  const czynnik = group.scaled ? byId(state.catalog.sizes)[state.config.size].factor : 1;
  const kwota = roundHalfUp(opcja.price * czynnik);
  return kwota === 0 ? 'w cenie' : '+' + zl(kwota);
}

function updatePriceNotes() {
  for (const group of GROUPS.filter(g => g.scaled)) {
    for (const opcja of state.catalog[group.key]) {
      const pole = document.getElementById(`price-${group.field}-${opcja.id}`);
      if (pole) pole.textContent = priceNote(group, opcja);
    }
  }
}

function buildControls() {
  const kontener = $('#controls');
  const grupy = GROUPS.map(group => el('fieldset', {
    class: `group group--${group.field}`,
    'aria-describedby': group.field === 'size' ? 'size-hint' : null,
  },
    el('legend', { text: group.legend }),
    el('div', { class: 'options' }, ...state.catalog[group.key].map(opcja => {
      const id = `opt-${group.field}-${opcja.id}`;
      const notka = priceNote(group, opcja);
      return el('label', { class: 'option', for: id },
        el('input', {
          type: 'radio', name: group.field, id, value: opcja.id,
          checked: state.config[group.field] === opcja.id,
          onchange: () => onConfigChange(group.field, opcja.id),
        }),
        el('span', { class: 'option__body' },
          opcja.hex ? el('span', { class: 'swatch', style: `background:${opcja.hex}`, 'aria-hidden': 'true' }) : null,
          el('span', { class: 'option__label', text: opcja.label }),
          notka ? el('span', { class: 'option__price', id: `price-${group.field}-${opcja.id}`, text: notka }) : null,
          opcja.outdoor ? el('span', { class: 'option__tag', text: 'na zewnątrz' }) : null,
        ),
      );
    })),
    group.field === 'size'
      ? el('p', { class: 'hint', id: 'size-hint', text: 'Rozmiar zmienia cenę materiału, kształtu i wzoru (M ×1,45, L ×2,1). Ceny przy opcjach są już przeliczone.' })
      : null,
  ));

  const dodatki = el('fieldset', { class: 'group group--extras' },
    el('legend', { text: 'Dodatki' }),
    el('div', { class: 'options' }, ...state.catalog.extras.map(opcja => {
      const id = `opt-extra-${opcja.id}`;
      return el('label', { class: 'option', for: id },
        el('input', {
          type: 'checkbox', name: 'extras', id, value: opcja.id,
          checked: state.config.extras.includes(opcja.id),
          onchange: event => toggleExtra(opcja.id, event.target.checked),
        }),
        el('span', { class: 'option__body' },
          el('span', { class: 'option__label', text: opcja.label }),
          el('span', { class: 'option__price', text: '+' + zl(opcja.price) }),
        ),
      );
    })),
    el('div', { class: 'field', id: 'text-field', hidden: !state.config.extras.includes('personalizacja') },
      el('label', { for: 'opt-text', text: 'Napis na lampionie' }),
      el('input', {
        id: 'opt-text', name: 'text', maxlength: state.catalog.maxTextLength,
        value: state.config.text, 'aria-describedby': 'text-counter',
        oninput: event => { onConfigChange('text', event.target.value, false); updateCounter(); },
        onchange: event => track('option_changed', { field: 'text', length: event.target.value.length }),
      }),
      el('p', { class: 'hint', id: 'text-counter' }),
    ),
  );
  kontener.replaceChildren(...grupy, dodatki);
  updateCounter();
}

function updateCounter() {
  const dlugosc = state.config.text.length;
  $('#text-counter').textContent = `${dlugosc} / ${state.catalog.maxTextLength} znaków`;
}

function toggleExtra(kod, wlaczony) {
  const zbior = new Set(state.config.extras);
  wlaczony ? zbior.add(kod) : zbior.delete(kod);
  onConfigChange('extras', [...zbior].sort());
  if (kod === 'personalizacja') {
    $('#text-field').hidden = !wlaczony;
    if (wlaczony) $('#opt-text').focus();
  }
}

let quoteTimer;
function onConfigChange(field, value, sledz = true) {
  state.config[field] = value;
  if (field === 'size') updatePriceNotes();
  renderPreview();                          // natychmiast
  clearTimeout(quoteTimer);                 // wycena: dopiero gdy użytkownik przestanie klikać
  quoteTimer = setTimeout(refreshQuote, 250);
  if (sledz) track('option_changed', { field, value });
}

async function refreshQuote() {
  const config = structuredClone(state.config);
  try {
    const wycena = await api('/api/quote', { items: [{ config, qty: 1 }] });
    const pozycja = wycena.items[0];
    state.quoteOk = true;
    $('#price').textContent = zl(pozycja.unit);
    $('#price-lines').replaceChildren(...pozycja.lines.map(linia =>
      el('li', {}, el('span', { text: linia.label }), el('span', { text: zl(linia.amount) }))));
    $('#price-tax').textContent = `netto ${zl(wycena.net)} + VAT ${zl(wycena.vat)}`;
    showWarnings(pozycja.warnings, []);
  } catch (error) {
    state.quoteOk = false;
    $('#price').textContent = '–';
    $('#price-lines').replaceChildren();
    $('#price-tax').textContent = '';
    const bledy = (error.details ?? []).map(d => humanize(d.message));
    showWarnings([], bledy.length ? bledy : [error.message || 'Nie udało się policzyć ceny.']);
  }
  $('#add-to-cart').disabled = !state.quoteOk;
}

function humanize(komunikat) {
  if (komunikat.startsWith('text: personalizacja')) return 'Wpisz napis albo odznacz personalizację.';
  if (komunikat.startsWith('text: napis')) return `Napis może mieć najwyżej ${state.catalog.maxTextLength} znaków.`;
  return komunikat;
}

function showWarnings(ostrzezenia, bledy) {
  $('#warnings').replaceChildren(
    ...bledy.map(t => el('li', { class: 'warning warning--error' }, el('strong', { text: 'Błąd: ' }), t)),
    ...ostrzezenia.map(t => el('li', { class: 'warning' }, el('strong', { text: 'Uwaga: ' }), t)),
  );
}

// ---------------------------------------------------------------------------
// Podgląd SVG
// ---------------------------------------------------------------------------

const SVG_NS = 'http://www.w3.org/2000/svg';
const GLOW = { led_ciepla: '#FFC46B', led_neutralna: '#FFF4DA', swieca: '#FFB14A',
               rgb: '#B48CFF', solar: '#FFE27A' };
const HEIGHT = { S: 0.62, M: 0.8, L: 1 };

function svg(tag, attrs = {}, ...children) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  node.append(...children);
  return node;
}

let svgCounter = 0;

function patternDef(id, pattern) {
  const ink = 'rgba(0,0,0,0.28)';
  const p = svg('pattern', { id, width: 18, height: 18, patternUnits: 'userSpaceOnUse' });
  if (pattern === 'gwiazdy') {
    p.append(svg('path', { d: 'M9 3l1.6 3.6 3.9.3-3 2.5.9 3.8L9 11.2 5.6 13.2l.9-3.8-3-2.5 3.9-.3z', fill: ink }));
  } else if (pattern === 'fale') {
    p.append(svg('path', { d: 'M0 9q4.5-6 9 0t9 0', fill: 'none', stroke: ink, 'stroke-width': 2 }));
  } else if (pattern === 'kwiaty') {
    for (const [x, y] of [[9, 5], [5, 9], [13, 9], [9, 13]]) p.append(svg('circle', { cx: x, cy: y, r: 2.6, fill: ink }));
    p.append(svg('circle', { cx: 9, cy: 9, r: 1.6, fill: 'rgba(255,255,255,0.6)' }));
  } else if (pattern === 'geometria') {
    p.append(svg('path', { d: 'M0 18L18 0M-4 4L4 -4M14 22L22 14', stroke: ink, 'stroke-width': 2 }));
  }
  return p;
}

function shapePath(shape, cx, top, w, h) {
  const left = cx - w / 2, right = cx + w / 2, bottom = top + h;
  switch (shape) {
    case 'kula': return svg('ellipse', { cx, cy: top + h / 2, rx: w / 2, ry: h / 2 });
    case 'stozek': return svg('path', { d: `M${cx - w * 0.22} ${top} L${cx + w * 0.22} ${top} L${right} ${bottom} L${left} ${bottom} Z` });
    case 'latarnia': return svg('path', {
      d: `M${cx - w * 0.3} ${top} L${cx + w * 0.3} ${top} Q${right} ${top + h * 0.12} ${right} ${top + h * 0.3}
          L${right} ${bottom - h * 0.12} Q${right} ${bottom} ${cx + w * 0.3} ${bottom}
          L${cx - w * 0.3} ${bottom} Q${left} ${bottom} ${left} ${bottom - h * 0.12}
          L${left} ${top + h * 0.3} Q${left} ${top + h * 0.12} ${cx - w * 0.3} ${top} Z` });
    default: return svg('rect', { x: left, y: top, width: w, height: h, rx: w * 0.12 });
  }
}

function lanternSvg(config, size = 260) {
  const kolory = byId(state.catalog.colors);
  const id = `l${svgCounter++}`;
  const h = 150 * HEIGHT[config.size];
  const w = config.shape === 'kula' ? h * 0.95 : (config.shape === 'walec' ? h * 0.62 : h * 0.72);
  const cx = 100, top = 120 - h / 2;
  const fill = kolory[config.color]?.hex ?? '#F3E9D2';

  const glowColor = GLOW[config.light] ?? '#FFC46B';
  const defs = svg('defs', {},
    svg('radialGradient', { id: `${id}-glow` },
      svg('stop', { offset: '0%', 'stop-color': glowColor, 'stop-opacity': '0.95' }),
      svg('stop', { offset: '100%', 'stop-color': glowColor, 'stop-opacity': '0' })),
    svg('clipPath', { id: `${id}-clip` }, shapePath(config.shape, cx, top, w, h)),
  );
  if (config.pattern !== 'brak') defs.append(patternDef(`${id}-pat`, config.pattern));

  const korpus = shapePath(config.shape, cx, top, w, h);
  korpus.setAttribute('fill', fill);
  korpus.setAttribute('stroke', 'rgba(0,0,0,0.35)');
  korpus.setAttribute('stroke-width', '2');

  const elementy = [
    defs,
    svg('circle', { cx, cy: 120, r: h * 0.75, fill: `url(#${id}-glow)`, class: 'glow' }),
  ];
  if (config.extras.includes('zawieszka')) {
    elementy.push(svg('path', { d: `M${cx} 8 L${cx} ${top - 6}`, stroke: 'currentColor', 'stroke-width': 2, 'stroke-dasharray': '4 3' }));
  }
  elementy.push(
    svg('rect', { x: cx - 12, y: top - 8, width: 24, height: 8, rx: 2, fill: '#2b2b2b' }),
    korpus,
  );
  if (config.pattern !== 'brak') {
    elementy.push(svg('rect', { x: 0, y: 0, width: 200, height: 240, fill: `url(#${id}-pat)`, 'clip-path': `url(#${id}-clip)` }));
  }
  elementy.push(
    svg('ellipse', { cx, cy: 120, rx: w * 0.22, ry: h * 0.22, fill: glowColor, opacity: '0.55', 'clip-path': `url(#${id}-clip)` }),
    svg('rect', { x: cx - 12, y: top + h, width: 24, height: 6, rx: 2, fill: '#2b2b2b' }),
  );
  if (config.extras.includes('personalizacja') && config.text) {
    const napis = svg('text', { x: cx, y: top + h * 0.82, 'text-anchor': 'middle', 'font-size': 11, fill: '#1b1b1b', 'font-weight': 600 });
    napis.textContent = config.text;
    elementy.push(napis);
  }
  if (config.extras.includes('ip44')) {
    const odznaka = svg('text', { x: 176, y: 228, 'text-anchor': 'end', 'font-size': 12, fill: 'currentColor' });
    odznaka.textContent = 'IP44';
    elementy.push(odznaka);
  }
  return svg('svg', { viewBox: '0 0 200 240', width: size, height: size * 1.2, class: 'lantern', focusable: 'false' }, ...elementy);
}

function describe(config) {
  const c = state.catalog;
  const nazwa = (lista, kod) => byId(c[lista])[kod]?.label ?? kod;
  const czesci = [
    `${nazwa('shapes', config.shape)} ${config.size}`,
    nazwa('materials', config.material),
    nazwa('colors', config.color),
  ];
  if (config.pattern !== 'brak') czesci.push(`wzór: ${nazwa('patterns', config.pattern).toLowerCase()}`);
  czesci.push(nazwa('lights', config.light));
  if (config.extras.length) czesci.push(config.extras.map(e => nazwa('extras', e)).join(', '));
  if (config.text) czesci.push(`napis „${config.text}”`);
  return czesci.join(' · ');
}

function renderPreview() {
  if (!state.config) return;
  const opis = describe(state.config);
  const rysunek = lanternSvg(state.config);
  rysunek.setAttribute('role', 'img');
  rysunek.setAttribute('aria-label', `Podgląd: ${opis}`);
  const podglad = $('#preview');
  podglad.dataset.light = state.config.light;
  podglad.style.setProperty('--glow', GLOW[state.config.light] ?? '#FFC46B');
  podglad.replaceChildren(rysunek);
  $('#preview-caption').textContent = opis;
}

// ---------------------------------------------------------------------------
// Koszyk (localStorage)
// ---------------------------------------------------------------------------

function saveCart() {
  localStorage.setItem('cart', JSON.stringify(state.cart));
  let sztuk = 0;
  for (const pozycja of state.cart) sztuk += pozycja.qty;
  $('#cart-count').textContent = sztuk;
}

function addToCart() {
  const pole = $('#add-qty');
  const ilosc = Math.min(500, Math.max(1, parseInt(pole.value, 10) || 1));
  const config = structuredClone(state.config);
  const klucz = JSON.stringify(config);
  const istniejaca = state.cart.find(p => JSON.stringify(p.config) === klucz);
  if (istniejaca) istniejaca.qty = Math.min(500, istniejaca.qty + ilosc);
  else state.cart.push({ config, qty: ilosc });
  saveCart();
  track('added_to_cart', { qty: ilosc, material: config.material, shape: config.shape });
  pole.value = 1;
  $('#add-status').replaceChildren('Dodano do koszyka. ',
    el('button', { type: 'button', class: 'link', text: 'Przejdź do zamówienia', onclick: () => goTo(3) }));
}

let cartTimer;
function renderCart() {
  const pusty = state.cart.length === 0;
  $('#cart-empty').hidden = !pusty;
  $('#order-form').hidden = pusty;
  $('#cart-summary').hidden = pusty;
  $('#discount-hint').textContent = '';
  $('#cart-error').textContent = '';

  $('#cart-list').replaceChildren(...state.cart.map((pozycja, nr) => {
    const id = `cart-qty-${nr}`;
    return el('li', { class: 'cart__item' },
      el('span', { class: 'cart__thumb', 'aria-hidden': 'true' }, lanternSvg(pozycja.config, 48)),
      el('span', { class: 'cart__desc', text: describe(pozycja.config) }),
      el('label', { class: 'cart__qty', for: id }, 'Ilość',
        el('input', {
          type: 'number', id, min: 1, max: 500, value: pozycja.qty, inputmode: 'numeric',
          onchange: event => {
            pozycja.qty = Math.min(500, Math.max(1, parseInt(event.target.value, 10) || 1));
            event.target.value = pozycja.qty;
            saveCart();
            clearTimeout(cartTimer);
            cartTimer = setTimeout(refreshCartQuote, 250);
          },
        })),
      el('span', { class: 'cart__value', id: `cart-value-${nr}` }),
      el('button', {
        type: 'button', class: 'btn btn--ghost btn--small',
        'aria-label': `Usuń pozycję ${nr + 1} z koszyka`, text: 'Usuń',
        onclick: () => { state.cart.splice(nr, 1); saveCart(); renderCart(); },
      }),
    );
  }));
  if (!pusty) refreshCartQuote();
}

async function refreshCartQuote() {
  try {
    const wycena = await api('/api/quote', { items: state.cart });
    wycena.items.forEach((pozycja, nr) => {
      const komorka = $(`#cart-value-${nr}`);
      if (komorka) komorka.textContent = `${pozycja.qty} × ${zl(pozycja.unit)} = ${zl(pozycja.value)}`;
    });
    $('#sum-gross').textContent = zl(wycena.gross);
    $('#sum-rate').textContent = wycena.discountRate ? `(${Math.round(wycena.discountRate * 100)}%)` : '';
    $('#sum-discount').textContent = wycena.discount ? `−${zl(wycena.discount)}` : zl(0);
    $('#sum-total').textContent = zl(wycena.total);
    $('#sum-net').textContent = zl(wycena.net);
    $('#sum-vat').textContent = zl(wycena.vat);
    const nastepny = [...state.catalog.quantityDiscounts].reverse().find(p => wycena.qty < p.minQty);
    $('#discount-hint').textContent = nastepny
      ? `Dodaj jeszcze ${nastepny.minQty - wycena.qty} szt., a rabat wyniesie ${Math.round(nastepny.rate * 100)}%.`
      : 'Masz najwyższy rabat ilościowy.';
  } catch (error) {
    $('#cart-error').textContent = 'Koszyk zawiera pozycję, której nie ma już w ofercie. Usuń ją i dodaj ponownie.';
  }
}

// ---------------------------------------------------------------------------
// Zamówienie i opinia
// ---------------------------------------------------------------------------

const CUSTOMER_FIELDS = ['name', 'email', 'phone', 'street', 'postalCode', 'city'];

function clearErrors() {
  for (const pole of [...CUSTOMER_FIELDS, 'acceptTerms']) {
    $(`#err-${pole}`).textContent = '';
    $(`#f-${pole}`).removeAttribute('aria-invalid');
  }
  $('#order-error').textContent = '';
}

const FIELD_MESSAGES = {
  name: 'Podaj imię i nazwisko (min. 3 znaki).',
  email: 'Podaj poprawny adres e-mail.',
  phone: 'Telefon: same cyfry, spacje i opcjonalny „+”, 9–19 znaków.',
  street: 'Podaj ulicę i numer.',
  postalCode: 'Kod pocztowy w formacie 00-000.',
  city: 'Podaj miasto.',
  acceptTerms: 'Zaakceptuj regulamin, aby złożyć zamówienie.',
};

async function submitOrder(event) {
  event.preventDefault();
  clearErrors();
  const form = event.target;
  const customer = Object.fromEntries(CUSTOMER_FIELDS.map(pole => [pole, form.elements[pole].value]));
  const przycisk = $('#order-submit');
  przycisk.disabled = true;
  try {
    const wynik = await api('/api/orders', {
      items: state.cart, customer, acceptTerms: form.elements.acceptTerms.checked, sessionId,
    });
    state.cart = [];
    saveCart();
    form.reset();
    $('#order-number').textContent = wynik.id;
    $('#order-total').textContent = zl(wynik.total);
    $('#confirmation').dataset.orderId = wynik.id;
    $('#confirmation').dataset.paymentToken = wynik.paymentToken;
    $('#order-status').textContent = 'Oczekuje na płatność';
    $('#payment-form').hidden = false;
    $('#checkout').hidden = true;
    $('#confirmation').hidden = false;
    $('#confirmation-title').focus();
  } catch (error) {
    let pierwsze = null;
    for (const detal of error.details ?? []) {
      const pole = detal.field.replace(/^customer\./, '');
      if (FIELD_MESSAGES[pole]) {
        $(`#err-${pole}`).textContent = FIELD_MESSAGES[pole];
        $(`#f-${pole}`).setAttribute('aria-invalid', 'true');
        pierwsze ??= $(`#f-${pole}`);
      } else if (detal.field.startsWith('items')) {
        $('#cart-error').textContent = 'Koszyk zawiera niepoprawną pozycję. Usuń ją i dodaj ponownie.';
      }
    }
    if (pierwsze) pierwsze.focus();
    else $('#order-error').textContent = error.message || 'Nie udało się złożyć zamówienia. Spróbuj ponownie.';
  } finally {
    przycisk.disabled = false;
  }
}

// Rozbudowa 9: symulowana płatność BLIK / przelew
async function submitPayment(event) {
  event.preventDefault();
  const form = event.target;
  const metoda = form.elements.method.value;
  const status = $('#payment-status');
  $('#err-blikCode').textContent = '';
  $('#f-blikCode').removeAttribute('aria-invalid');
  status.textContent = 'Łączenie z bankiem…';
  $('#pay-submit').disabled = true;
  const potwierdzenie = $('#confirmation').dataset;
  try {
    const wynik = await api(`/api/orders/${encodeURIComponent(potwierdzenie.orderId)}/pay`, {
      token: potwierdzenie.paymentToken, method: metoda,
      blikCode: metoda === 'blik' ? form.elements.blikCode.value.trim() : '',
    });
    $('#order-status').textContent = wynik.statusLabel;
    form.hidden = true;
    status.textContent = '';
    form.after(el('p', { class: 'status', role: 'status', text: 'Płatność przyjęta. Potwierdzenie wysłaliśmy e-mailem.' }));
  } catch (error) {
    status.textContent = '';
    if (error.status === 400) {
      $('#err-blikCode').textContent = 'Podaj 6-cyfrowy kod BLIK.';
      $('#f-blikCode').setAttribute('aria-invalid', 'true');
      $('#f-blikCode').focus();
    } else {
      status.textContent = error.message || 'Płatność nie powiodła się. Spróbuj ponownie.';
    }
  } finally {
    $('#pay-submit').disabled = false;
  }
}

function buildRating() {
  $('#rating').replaceChildren(...[1, 2, 3, 4, 5].map(n => el('label', { class: 'rating__opt', for: `rate-${n}` },
    el('input', { type: 'radio', name: 'rating', id: `rate-${n}`, value: n }),
    el('span', { text: `${n} ${'★'.repeat(n)}` }),
  )));
}

async function submitFeedback(event) {
  event.preventDefault();
  const form = event.target;
  const ocena = form.elements.rating.value;
  const status = $('#feedback-status');
  if (!ocena) { status.textContent = 'Wybierz ocenę od 1 do 5.'; return; }
  try {
    await api('/api/feedback', {
      orderId: $('#confirmation').dataset.orderId, rating: Number(ocena),
      comment: form.elements.comment.value,
    });
    form.hidden = true;
    status.textContent = '';
    form.after(el('p', { class: 'status', role: 'status', text: 'Dziękujemy za opinię!' }));
  } catch (error) {
    status.textContent = 'Nie udało się wysłać opinii. Spróbuj ponownie.';
  }
}

// ---------------------------------------------------------------------------
// Motyw i start
// ---------------------------------------------------------------------------

// Rozbudowa 2: tryb wieczorny – scena nocna, mocniejsza poświata, migotanie świecy
function setNight(wlaczony) {
  document.body.classList.toggle('night', wlaczony);
  $('#night-toggle').setAttribute('aria-pressed', String(wlaczony));
  $('#night-toggle').textContent = wlaczony ? 'Podgląd dzienny' : 'Podgląd wieczorny';
  localStorage.setItem('night', wlaczony ? '1' : '0');
}

function syncThemeButton() {
  const jasny = document.documentElement.dataset.theme === 'light';
  const przycisk = $('#theme-toggle');
  przycisk.setAttribute('aria-pressed', String(jasny));
  przycisk.textContent = jasny ? 'Tryb ciemny' : 'Tryb jasny';
}

async function init() {
  syncThemeButton();
  $('#theme-toggle').addEventListener('click', () => {
    const nowy = document.documentElement.dataset.theme === 'light' ? 'dark' : 'light';
    document.documentElement.dataset.theme = nowy;
    localStorage.setItem('theme', nowy);
    syncThemeButton();
  });

  setNight(localStorage.getItem('night') === '1');
  $('#night-toggle').addEventListener('click', () => {
    const wlaczony = !document.body.classList.contains('night');
    setNight(wlaczony);
    track('option_changed', { field: 'night', value: wlaczony });
  });

  document.addEventListener('click', event => {
    const cel = event.target.closest('[data-goto]');
    if (cel) goTo(Number(cel.dataset.goto));
  });
  $('#start-blank').addEventListener('click', () => { startConfig(state.catalog.defaultConfig); goTo(2); });
  $('#add-to-cart').addEventListener('click', addToCart);
  $('#order-form').addEventListener('submit', submitOrder);
  $('#feedback-form').addEventListener('submit', submitFeedback);
  $('#payment-form').addEventListener('submit', submitPayment);
  $('#payment-form').addEventListener('change', event => {
    if (event.target.name === 'method') $('#blik-field').hidden = event.target.value !== 'blik';
  });
  $('#new-order').addEventListener('click', () => {
    $('#confirmation').hidden = true;
    $('#checkout').hidden = false;
    const formularz = $('#feedback-form');
    formularz.hidden = false;
    formularz.reset();
    formularz.nextElementSibling?.matches('p.status') && formularz.nextElementSibling.remove();
    const platnosc = $('#payment-form');
    platnosc.reset();
    $('#blik-field').hidden = false;
    platnosc.nextElementSibling?.matches('p.status') && platnosc.nextElementSibling.remove();
    goTo(1);
  });

  try {
    state.catalog = await api('/api/catalog');
  } catch (error) {
    $('#presets').replaceChildren(el('li', { class: 'field-error', text: 'Nie udało się wczytać katalogu. Odśwież stronę.' }));
    return;
  }
  buildRating();
  renderPresets();
  saveCart();
  goTo(1, false);
  startConfigPreviewOnly();
}

function startConfigPreviewOnly() {
  // podgląd domyślnego lampionu w kolumnie bocznej, zanim użytkownik coś wybierze
  state.config = structuredClone(state.catalog.defaultConfig);
  renderPreview();
  refreshQuote();
  state.config = null;
}

init();
