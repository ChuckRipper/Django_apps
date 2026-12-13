'use strict';

// Panel pracownika: token trzymany w sessionStorage (znika po zamknięciu karty),
// wysyłany w nagłówku Authorization: Bearer <token>.

const $ = sel => document.querySelector(sel);
const zl = grosze => (grosze / 100).toLocaleString('pl-PL', { style: 'currency', currency: 'PLN' });
const liczba = n => n.toLocaleString('pl-PL');

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === 'class') node.className = v;
    else if (k === 'text') node.textContent = v;
    else node.setAttribute(k, v);
  }
  node.append(...children);
  return node;
}

const FUNNEL_LABELS = {
  config_started: 'Rozpoczęli konfigurację',
  added_to_cart: 'Dodali do koszyka',
  order_placed: 'Złożyli zamówienie',
};

let etykiety = {};

async function loadLabels() {
  try {
    const katalog = await (await fetch('/api/catalog')).json();
    for (const klucz of ['materials', 'shapes']) {
      etykiety[klucz] = Object.fromEntries(katalog[klucz].map(o => [o.id, o.label]));
    }
  } catch { etykiety = {}; }
}

function showLogin(komunikat = '') {
  $('#dashboard').hidden = true;
  $('#logout').hidden = true;
  $('#login').hidden = false;
  $('#login-error').textContent = komunikat;
  $('#token').focus();
}

async function loadDashboard() {
  const token = sessionStorage.getItem('adminToken');
  if (!token) return showLogin();
  const dni = $('#days').value;
  $('#panel-status').textContent = 'Wczytywanie…';
  const res = await fetch(`/api/admin/dashboard?days=${dni}`, {
    headers: { Authorization: 'Bearer ' + token },
  });
  if (res.status === 401) {
    sessionStorage.removeItem('adminToken');
    return showLogin('Nieprawidłowy token.');
  }
  if (!res.ok) {
    $('#panel-status').textContent = 'Nie udało się wczytać danych.';
    return;
  }
  const dane = await res.json();
  $('#login').hidden = true;
  $('#logout').hidden = false;
  $('#dashboard').hidden = false;
  render(dane);
  $('#panel-status').textContent = `Dane z ostatnich ${dane.days} dni.`;
}

function render(d) {
  const karty = [
    ['Zamówienia', liczba(d.orders), 'bez anulowanych'],
    ['Przychód', zl(d.revenue), 'brutto, po rabatach'],
    ['Średnie zamówienie', zl(d.averageOrder), ''],
    ['Konwersja', `${(d.conversion * 100).toLocaleString('pl-PL', { maximumFractionDigits: 1 })}%`, 'sesje z zamówieniem / rozpoczęte'],
    ['Opłacone', liczba(d.paid), 'z zamówień w okresie'],
    ['Anulowane', liczba(d.cancelled), ''],
    ['Średnia ocena', d.feedback.average === null ? '–' : `${d.feedback.average.toLocaleString('pl-PL')} / 5`, `${d.feedback.count} opinii`],
  ];
  $('#cards').replaceChildren(...karty.map(([tytul, wartosc, opis]) => el('li', { class: 'stat' },
    el('span', { class: 'stat__label', text: tytul }),
    el('span', { class: 'stat__value', text: wartosc }),
    el('span', { class: 'stat__note', text: opis }),
  )));

  const start = d.funnel[0].sessions || 1;
  $('#funnel').replaceChildren(...d.funnel.map(krok => {
    const procent = Math.round((krok.sessions / start) * 100);
    return el('li', { class: 'funnel__step' },
      el('span', { class: 'funnel__label', text: `${FUNNEL_LABELS[krok.step] ?? krok.step}: ${liczba(krok.sessions)} (${procent}%)` }),
      el('span', { class: 'funnel__bar', 'aria-hidden': 'true' },
        el('span', { class: 'funnel__fill', style: `width:${procent}%` })),
    );
  }));

  const wiersze = (lista, klucz) => lista.length
    ? lista.map(r => el('tr', {}, el('td', { text: etykiety[klucz]?.[r.value] ?? r.value }),
                                  el('td', { class: 'num', text: liczba(r.qty) })))
    : [el('tr', {}, el('td', { colspan: '2', class: 'muted', text: 'Brak danych' }))];
  $('#top-materials').replaceChildren(...wiersze(d.topMaterials, 'materials'));
  $('#top-shapes').replaceChildren(...wiersze(d.topShapes, 'shapes'));

  let max = 1;
  for (const dzien of d.daily) if (dzien.revenue > max) max = dzien.revenue;
  $('#daily').replaceChildren(...[...d.daily].reverse().map(dzien => el('tr', {},
    el('td', { text: new Date(dzien.day).toLocaleDateString('pl-PL', { weekday: 'short', day: 'numeric', month: 'short' }) }),
    el('td', { class: 'num', text: liczba(dzien.orders) }),
    el('td', { class: 'num', text: zl(dzien.revenue) }),
    el('td', { class: 'daily__bar', 'aria-hidden': 'true' },
      el('span', { class: 'daily__fill', style: `width:${Math.round((dzien.revenue / max) * 100)}%` })),
  )));

  $('#reviews').replaceChildren(...(d.feedback.latest.length ? d.feedback.latest.map(o => el('li', { class: 'review' },
    el('span', { class: 'review__stars', 'aria-label': `Ocena ${o.rating} na 5`, text: '★'.repeat(o.rating) + '☆'.repeat(5 - o.rating) }),
    el('span', { class: 'review__text', text: o.comment || '(bez komentarza)' }),
    el('span', { class: 'review__meta muted', text: `${o.orderId ?? 'bez zamówienia'} · ${new Date(o.createdAt).toLocaleString('pl-PL')}` }),
  )) : [el('li', { class: 'muted', text: 'Brak opinii w tym okresie.' })]));
}

function syncThemeButton() {
  const jasny = document.documentElement.dataset.theme === 'light';
  $('#theme-toggle').setAttribute('aria-pressed', String(jasny));
  $('#theme-toggle').textContent = jasny ? 'Tryb ciemny' : 'Tryb jasny';
}

document.addEventListener('DOMContentLoaded', async () => {
  syncThemeButton();
  $('#theme-toggle').addEventListener('click', () => {
    const nowy = document.documentElement.dataset.theme === 'light' ? 'dark' : 'light';
    document.documentElement.dataset.theme = nowy;
    localStorage.setItem('theme', nowy);
    syncThemeButton();
  });
  $('#login').addEventListener('submit', event => {
    event.preventDefault();
    const token = $('#token').value.trim();
    if (!token) { $('#login-error').textContent = 'Podaj token.'; return; }
    sessionStorage.setItem('adminToken', token);
    $('#token').value = '';
    loadDashboard().then(() => { if (!$('#dashboard').hidden) $('#panel-title').focus(); });
  });
  $('#logout').addEventListener('click', () => { sessionStorage.removeItem('adminToken'); showLogin(); });
  $('#days').addEventListener('change', loadDashboard);
  await loadLabels();
  loadDashboard();
});
