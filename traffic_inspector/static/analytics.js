import {
  $, DATA_KINDS, VEHICLES, api, clock, compactDate, dateAndTime, dateKey, dateOf, decimal, duration,
  icon, integer, make, page, pathWithQuery, setPill, setText, showEventRows, showNotice, svg,
} from './common.js';

const chart = $('volume-chart');
const perPage = 25;
const windowDate = new Date();
const today = dateKey(windowDate);
const weekStart = dateKey(new Date(windowDate.valueOf() - 6 * 86400000));
let lastChart = null;
let reportAbort;

function filterFromUrl() {
  const query = new URLSearchParams(location.search);
  const requestedKind = query.get('kind');
  const date = value => /^\d{4}-\d{2}-\d{2}$/.test(value || '') && dateOf(value) ? value : today;
  const session = query.get('session_id');
  const offset = Number(query.get('offset'));
  return {
    start_date: date(query.get('start_date')),
    end_date: date(query.get('end_date') || query.get('start_date')),
    kind: Object.hasOwn(DATA_KINDS, requestedKind) ? requestedKind : 'live',
    vehicle_type: Object.hasOwn(VEHICLES, query.get('vehicle_type')) ? query.get('vehicle_type') : '',
    session_id: session && /^[1-9]\d*$/.test(session) ? session : '',
    start_at: dateOf(query.get('start_at'))?.toISOString() || '',
    end_at: dateOf(query.get('end_at'))?.toISOString() || '',
    offset: Number.isSafeInteger(offset) && offset >= 0 ? Math.floor(offset / perPage) * perPage : 0,
  };
}

function drawChart(trend, range, granularity) {
  if (!chart) return;
  const details = $('chart-details');
  const trendBody = $('chart-data');
  chart.setAttribute('aria-busy', 'false');
  const hasCoverage = trend.some(item => item.total != null);
  details.hidden = !trend.length;
  $('chart-gap-key').hidden = !hasCoverage || !trend.some(item => item.total == null);
  setText('chart-subtitle', granularity === 'hour' ? 'Jumlah kendaraan per jam · WIB' : 'Jumlah kendaraan per hari · WIB');
  const fullLabel = item => {
    if (granularity === 'hour') return `${compactDate(item.start)} · ${clock(item.start).slice(0, 5)}–${clock(item.end).slice(0, 5)} WIB`;
    return compactDate(item.start);
  };
  const fullRows = trend.map(item => {
    const row = make('tr');
    row.append(make('td', '', fullLabel(item)), make('td', '', item.total == null ? 'Tidak terpantau' : integer.format(item.total)), make('td', '', duration(item.coverage_seconds)));
    return row;
  });
  trendBody.replaceChildren(...fullRows);
  if (!hasCoverage) {
    const empty = make('div', 'chart-no-data');
    empty.append(icon('chart'), make('strong', '', 'Belum ada volume yang dapat ditampilkan'), make('span', '', 'Coba periode lain atau mulai pemantauan dari halaman Sumber.'));
    chart.replaceChildren(empty);
    return;
  }
  const width = Math.max(250, chart.clientWidth - 28);
  const maxBars = Math.max(8, Math.floor((width - 35) / 11));
  const groupSize = Math.ceil(trend.length / maxBars);
  const grouped = [];
  for (let i = 0; i < trend.length; i += groupSize) {
    const group = trend.slice(i, i + groupSize);
    const known = group.filter(item => item.total != null);
    grouped.push({ start: group[0].start, end: group.at(-1).end, total: known.length ? known.reduce((sum, item) => sum + item.total, 0) : null, size: group.length });
  }
  if (groupSize > 1) setText('chart-subtitle', `Dikelompokkan per ${groupSize} ${granularity === 'hour' ? 'jam' : 'hari'} · WIB`);
  const peak = Math.max(1, ...grouped.map(item => item.total ?? 0));
  const magnitude = 10 ** Math.floor(Math.log10(peak));
  const max = Math.ceil(peak / magnitude) * magnitude;
  const left = Math.max(31, integer.format(max).length * 7 + 10);
  const bottom = 176;
  const right = width - 4;
  const unit = (right - left) / grouped.length;
  // Dot-matrix columns: each interval is a stack of square cells on a fixed pitch.
  const cell = Math.max(3, Math.min(11, Math.floor(unit * .62)));
  const pitch = cell + Math.max(2, Math.round(cell * .32));
  const rows = Math.max(6, Math.floor((bottom - 8) / pitch));
  const top = bottom - rows * pitch;
  const height = bottom - top;
  const bars = svg('svg', { viewBox: `0 0 ${width} 205`, role: 'group', 'aria-label': 'Grafik volume kendaraan. Pilih kolom untuk melihat Riwayat.' });
  const unobservedTitle = svg('desc');
  unobservedTitle.textContent = 'Setiap kolom titik adalah satu interval. Kolom berarsir menandai interval yang tidak terpantau.';
  const defs = svg('defs');
  const hatch = svg('pattern', { id: 'chart-hatch', width: 6, height: 6, patternUnits: 'userSpaceOnUse', patternTransform: 'rotate(45)' });
  hatch.append(svg('rect', { width: 6, height: 6, class: 'chart-hatch-bg' }), svg('line', { x1: 0, y1: 0, x2: 0, y2: 6, class: 'chart-hatch-line' }));
  defs.append(hatch);
  bars.append(unobservedTitle, defs);
  const intervals = [4, 3, 5, 2].find(count => max % count === 0) || 1;
  for (let index = 0; index <= intervals; index++) {
    const count = Math.ceil(max * index / intervals);
    const y = bottom - count / max * height;
    const label = svg('text', { x: left - 10, y: Math.min(bottom, y + 4), 'text-anchor': 'end', class: 'chart-label' });
    label.textContent = integer.format(count);
    bars.append(label);
  }
  const labelStep = Math.ceil(grouped.length / Math.max(2, Math.floor((width - left) / 62)));
  grouped.forEach((item, index) => {
    const x = left + unit * index;
    const midpoint = x + unit / 2;
    const cellX = midpoint - cell / 2;
    const lastDay = dateKey(new Date(dateOf(item.end).valueOf() - 1));
    const linkRange = { start_date: dateKey(item.start), end_date: lastDay, kind: range.kind };
    if (granularity === 'hour') Object.assign(linkRange, { start_at: item.start, end_at: item.end });
    const label = item.size === 1 ? fullLabel(item) : `${compactDate(item.start)}–${compactDate(new Date(dateOf(item.end).valueOf() - 1))}`;
    const a = svg('a', { href: pathWithQuery('/riwayat', linkRange), class: 'chart-mark', 'aria-label': `${label}, ${item.total == null ? 'tidak terpantau' : `${integer.format(item.total)} kendaraan`}. Buka riwayat interval ini.` });
    const title = svg('title');
    title.textContent = `${label} · ${item.total == null ? 'Tidak terpantau' : `${integer.format(item.total)} kendaraan`}`;
    a.append(title, svg('rect', { x: x + 1, y: top - 4, width: Math.max(1, unit - 2), height: height + 8, rx: 4, class: 'chart-hit-area' }));
    if (item.total == null) {
      a.append(svg('rect', { x: cellX, y: top + pitch - cell, width: cell, height: height - pitch + cell, rx: Math.min(2, cell / 3), class: 'chart-unobserved' }));
    } else {
      const filled = item.total > 0 ? Math.max(1, Math.round(item.total / max * rows)) : 0;
      const tone = item.total === peak ? 'chart-cell chart-cell-peak' : 'chart-cell chart-cell-on';
      for (let row = 0; row < rows; row++) {
        const y = bottom - (row + 1) * pitch + (pitch - cell);
        a.append(svg('rect', { x: cellX, y, width: cell, height: cell, rx: Math.min(2, cell / 4), class: row < filled ? tone : 'chart-cell' }));
      }
    }
    bars.append(a);
    if (index % labelStep === 0) {
      const labelNode = svg('text', { x: midpoint, y: bottom + 21, 'text-anchor': 'middle', class: 'chart-label' });
      labelNode.textContent = granularity === 'hour' ? clock(item.start).slice(0, 5) : compactDate(item.start);
      bars.append(labelNode);
    }
  });
  chart.replaceChildren(bars);
}

function renderReport(data, filters) {
  const counts = data.counts || {};
  const total = typeof data.total === 'number' ? data.total : 0;
  const trend = Array.isArray(data.trend) ? data.trend : [];
  const hasData = data.coverage_seconds > 0 || total > 0;
  const highest = Math.max(0, ...trend.map(item => item.total ?? 0));
  const best = Object.keys(VEHICLES).reduce((winner, kind) => (counts[kind] || 0) > (counts[winner] || 0) ? kind : winner, 'car');
  setText('metric-total', hasData ? integer.format(total) : '—');
  setText('metric-coverage', data.coverage_seconds > 0 ? duration(data.coverage_seconds) : '—');
  setText('metric-peak', trend.some(item => item.total !== null) ? integer.format(highest) : '—');
  setText('metric-top-type', total > 0 ? VEHICLES[best].label : '—');
  const segments = [];
  for (const key of Object.keys(VEHICLES)) {
    const count = counts[key] || 0;
    const share = total > 0 ? count / total * 100 : 0;
    setText(`count-${key}`, hasData ? integer.format(count) : '—');
    setText(`share-${key}`, hasData ? `${decimal.format(share)}%` : '—');
    if (share > 0) {
      const segment = make('span', key);
      segment.style.width = `${share}%`;
      segments.push(segment);
    }
  }
  $('composition-bar').replaceChildren(...segments);
  lastChart = { trend, filters, granularity: data.granularity };
  drawChart(trend, filters, data.granularity);
}

function readForm() {
  const fields = Object.fromEntries(new FormData($('filters')));
  return { ...fields, offset: 0 };
}

function updateHistoryLinks(filters) {
  const { offset, ...query } = filters;
  if ($('dashboard-history')) $('dashboard-history').href = pathWithQuery('/riwayat', query);
  if ($('export-csv')) $('export-csv').href = pathWithQuery('/api/events.csv', query);
}

function updateUrl(filters) {
  history.pushState(null, '', pathWithQuery(location.pathname, { ...filters, offset: filters.offset || '' }));
}

async function refreshReport(filters = filterFromUrl()) {
  reportAbort?.abort();
  const controller = new AbortController();
  reportAbort = controller;
  const { start_date, end_date, kind } = filters;
  const query = { start_date, end_date, kind };
  updateHistoryLinks(query);
  chart?.setAttribute('aria-busy', 'true');
  try {
    const [dashboard, events] = await Promise.all([
      api(pathWithQuery('/api/dashboard', query), { signal: controller.signal }),
      api(pathWithQuery('/api/events', { ...query, limit: 5 }), { signal: controller.signal }),
    ]);
    if (controller.signal.aborted) return;
    renderReport(dashboard, query);
    showEventRows(events.items);
    showNotice('data-notice', '');
  } catch (error) {
    if (controller.signal.aborted) return;
    if (!lastChart) {
      const empty = make('div', 'chart-no-data');
      empty.append(icon('chart'), make('strong', '', 'Grafik tidak dapat dimuat'));
      chart.replaceChildren(empty);
      showEventRows([], 'events-body', { message: 'Aktivitas belum dapat dimuat. Coba lagi.' });
    }
    showNotice('data-notice', lastChart ? `Data terakhir masih ditampilkan. ${error.message}` : error.message);
  } finally {
    if (!controller.signal.aborted) chart?.setAttribute('aria-busy', 'false');
  }
}

function setHistorySession(session) {
  const panel = $('session-summary');
  panel.hidden = !session;
  if (!session) return;
  setText('history-session-title', `Sesi #${session.id}`);
  setText('history-session-label', `${session.source_name || 'Sumber lama'} · ${DATA_KINDS[session.kind] || 'Data lama'}`);
  const state = session.ended_at ? 'Selesai' : session.kind === 'legacy' ? 'Status tidak tersedia' : 'Berjalan';
  setPill('history-session-status', state, state === 'Berjalan' ? 'good' : 'neutral');
  setText('session-start', dateAndTime(session.started_at));
  setText('session-end', dateAndTime(session.ended_at));
  setText('session-coverage', duration(session.coverage_seconds));
  setText('session-count', Number.isFinite(session.total) ? integer.format(session.total) : '—');
}

async function listSessions(filters, signal) {
  const select = $('session-select');
  const sessions = await api(pathWithQuery('/api/sessions', { kind: filters.kind }), { signal });
  if (signal.aborted) return;
  const options = [new Option('Semua sesi', '')];
  for (const session of sessions) {
    if (session.kind !== filters.kind) continue;
    options.push(new Option(`#${session.id} · ${session.source_name || 'Sumber lama'}`, String(session.id)));
  }
  if (filters.session_id && !options.some(option => option.value === filters.session_id)) {
    options.push(new Option(`Sesi #${filters.session_id}`, filters.session_id));
  }
  select.replaceChildren(...options);
  select.value = filters.session_id;
}

async function loadHistory(filters = filterFromUrl()) {
  reportAbort?.abort();
  const controller = new AbortController();
  reportAbort = controller;
  const signal = controller.signal;
  const note = $('interval-note');
  note.hidden = !(filters.start_at && filters.end_at);
  if (!note.hidden) setText('interval-label', `Interval grafik · ${dateAndTime(filters.start_at)} sampai ${clock(filters.end_at).slice(0, 5)} WIB`);
  updateHistoryLinks(filters);
  const { offset, ...query } = filters;
  const sessionRequest = filters.session_id ? api(`/api/sessions/${filters.session_id}`, { signal }).catch(() => null) : Promise.resolve(null);
  listSessions(filters, signal).catch(() => {});
  try {
    const [events, session] = await Promise.all([
      api(pathWithQuery('/api/events', { ...query, limit: perPage, offset }), { signal }), sessionRequest,
    ]);
    if (signal.aborted) return;
    setHistorySession(session);
    showEventRows(events.items, 'events-body', { full: true });
    setText('results-total', `${integer.format(events.total)} kendaraan sesuai filter`);
    setText('page-indicator', `Halaman ${integer.format(Math.floor(offset / perPage) + 1)}`);
    $('previous-page').disabled = offset === 0;
    $('next-page').disabled = offset + perPage >= events.total;
    showNotice('data-notice', filters.session_id && !session ? 'Detail sesi belum dapat dimuat.' : '', 'warn');
  } catch (error) {
    if (signal.aborted) return;
    setHistorySession(null);
    showEventRows([], 'events-body', { full: true, message: 'Riwayat belum dapat dimuat.' });
    setText('results-total', 'Gagal memuat riwayat');
    $('previous-page').disabled = true;
    $('next-page').disabled = true;
    showNotice('data-notice', error.message);
  }
}

function syncFilterUI(filters) {
  $('start-date').value = filters.start_date;
  $('end-date').value = filters.end_date;
  $('data-kind').value = filters.kind;
  if ($('period')) $('period').value = filters.end_date === today && filters.start_date === today ? 'today' : filters.end_date === today && filters.start_date === weekStart ? 'week' : 'custom';
  if ($('vehicle-type')) $('vehicle-type').value = filters.vehicle_type;
  if ($('session-select')) {
    if (filters.session_id && !Array.from($('session-select').options).some(option => option.value === filters.session_id)) {
      $('session-select').add(new Option(`Sesi #${filters.session_id}`, filters.session_id));
    }
    $('session-select').value = filters.session_id;
  }
}

export function startAnalytics() {
  if (chart && typeof ResizeObserver !== 'undefined') {
    let lastWidth = 0;
    new ResizeObserver(() => {
      if (lastChart && lastWidth !== chart.clientWidth) {
        lastWidth = chart.clientWidth;
        drawChart(lastChart.trend, lastChart.filters, lastChart.granularity);
      }
    }).observe(chart);
  }
  if (page === 'beranda') {
    refreshReport({ start_date: today, end_date: today, kind: 'live' });
    setInterval(() => {
      if (!document.hidden) {
        const day = dateKey();
        refreshReport({ start_date: day, end_date: day, kind: 'live' });
      }
    }, 12000);
    return;
  }
  const load = page === 'riwayat' ? loadHistory : refreshReport;
  const restore = () => {
    const filters = filterFromUrl();
    syncFilterUI(filters);
    load(filters);
  };
  const dates = [$('start-date'), $('end-date')];
  $('period')?.addEventListener('change', event => {
    if (event.target.value === 'custom') {
      dates[0].focus();
      return;
    }
    dates[0].value = event.target.value === 'week' ? weekStart : today;
    dates[1].value = today;
    $('filters').requestSubmit();
  });
  dates.forEach(input => input.addEventListener('change', () => {
    if ($('period')) $('period').value = 'custom';
  }));
  $('data-kind').addEventListener('change', () => {
    const select = $('session-select');
    if (!select) return;
    select.value = '';
    if (reportAbort) listSessions(readForm(), reportAbort.signal).catch(() => {});
  });
  $('filters').addEventListener('submit', event => {
    event.preventDefault();
    const filters = readForm();
    if (filters.start_date > filters.end_date) {
      showNotice('data-notice', 'Tanggal awal harus sama dengan atau sebelum tanggal akhir.');
      return;
    }
    updateUrl(filters);
    load(filters);
  });
  $('clear-interval')?.addEventListener('click', () => {
    const filters = filterFromUrl();
    filters.start_at = '';
    filters.end_at = '';
    filters.offset = 0;
    updateUrl(filters);
    load(filters);
  });
  for (const [id, sign] of [['previous-page', -1], ['next-page', 1]]) {
    $(id)?.addEventListener('click', () => {
      const filters = filterFromUrl();
      filters.offset = Math.max(0, filters.offset + sign * perPage);
      updateUrl(filters);
      load(filters);
    });
  }
  window.addEventListener('popstate', restore);
  restore();
}
