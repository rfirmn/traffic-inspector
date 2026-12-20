export const page = document.body.dataset.page;
export const $ = id => document.getElementById(id);
export const integer = new Intl.NumberFormat('id-ID');
export const decimal = new Intl.NumberFormat('id-ID', { maximumFractionDigits: 1 });
const zone = 'Asia/Jakarta';
const timeFormat = new Intl.DateTimeFormat('id-ID', { timeZone: zone, hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23' });
const dateFormat = new Intl.DateTimeFormat('id-ID', { timeZone: zone, day: 'numeric', month: 'short', year: 'numeric' });
const longDateFormat = new Intl.DateTimeFormat('id-ID', { timeZone: zone, weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' });
const dateParts = new Intl.DateTimeFormat('en', { timeZone: zone, year: 'numeric', month: '2-digit', day: '2-digit' });
export const VEHICLES = {
  car: { label: 'Mobil', icon: 'car' },
  motorcycle: { label: 'Motor', icon: 'bike' },
  bus: { label: 'Bus', icon: 'bus' },
  truck: { label: 'Truk', icon: 'truck' },
};
export const SOURCE_TYPES = { webcam: 'Webcam', rtsp: 'Kamera RTSP', stream: 'Kamera jaringan', video: 'Video contoh', demo: 'Video contoh', camera: 'Kamera' };
export const DATA_KINDS = { live: 'Operasional', demo: 'Video contoh', legacy: 'Data lama' };
export const svgNS = 'http://www.w3.org/2000/svg';

export function dateOf(value) {
  if (value == null || value === '') return null;
  const date = new Date(value);
  return Number.isNaN(date.valueOf()) ? null : date;
}

export function clock(value) {
  const date = dateOf(value);
  return date ? timeFormat.format(date).replaceAll('.', ':') : '—';
}

export function dateAndTime(value) {
  const date = dateOf(value);
  return date ? `${dateFormat.format(date)} · ${clock(date)} WIB` : '—';
}

export function compactDate(value) {
  const date = dateOf(value);
  if (!date) return '—';
  return new Intl.DateTimeFormat('id-ID', { timeZone: zone, day: 'numeric', month: 'short' }).format(date);
}

export function dateKey(value = new Date()) {
  const date = dateOf(value);
  if (!date) return '';
  const parts = Object.fromEntries(dateParts.formatToParts(date).map(({ type, value }) => [type, value]));
  return `${parts.year}-${parts.month}-${parts.day}`;
}

export function duration(value) {
  if (!Number.isFinite(value)) return '—';
  const seconds = Math.max(0, Math.floor(value));
  if (seconds < 60) return `${integer.format(seconds)} dtk`;
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  return hours ? `${integer.format(hours)} j ${minutes} mnt` : `${minutes} mnt`;
}

export function setText(id, content) {
  const node = $(id);
  if (node) node.textContent = content;
}

export function make(tag, className = '', content = '') {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (content !== '') node.textContent = content;
  return node;
}

export function svg(tag, attrs = {}) {
  const node = document.createElementNS(svgNS, tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, String(value));
  return node;
}

export function icon(name) {
  const node = svg('svg', { class: 'icon', width: 20, height: 20, 'aria-hidden': true });
  node.append(svg('use', { href: `/static/icons.svg#${name}` }));
  return node;
}

export function pathWithQuery(path, params) {
  const query = new URLSearchParams();
  for (const [key, val] of Object.entries(params)) {
    if (val !== null && val !== undefined && val !== '') query.set(key, val);
  }
  return query.size ? `${path}?${query}` : path;
}

export async function api(path, { method = 'GET', data, signal } = {}) {
  const headers = new Headers({ Accept: 'application/json' });
  if (method !== 'GET') headers.set('X-CSRF-Token', document.querySelector('meta[name="csrf-token"]').content);
  if (data !== undefined) headers.set('Content-Type', 'application/json');
  const response = await fetch(path, { method, headers, signal, body: data === undefined ? undefined : JSON.stringify(data), cache: 'no-store' });
  if (response.status === 401) {
    location.assign(pathWithQuery('/masuk', { next: `${location.pathname}${location.search}` }));
    throw new Error('Sesi masuk berakhir.');
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(typeof body.detail === 'string' ? body.detail : 'Permintaan gagal. Periksa filter atau coba lagi.');
  }
  return response.json();
}

export function showNotice(id, message, tone = 'danger') {
  const node = $(id);
  if (!node) return;
  node.hidden = !message;
  node.textContent = message;
  node.dataset.tone = tone;
}

export function setPill(id, label, tone = 'neutral') {
  const node = $(id);
  if (node) {
    node.dataset.tone = tone;
    node.querySelector('span').textContent = label;
  }
}

export function statusDisplay(status) {
  if (!status) return { label: 'Server tidak tersedia', tone: 'bad', text: 'Sambungan ke server terputus.' };
  if (status.pipeline === 'offline') return { label: 'Layanan berhenti', tone: 'bad', text: 'Layanan pemantauan di perangkat belum berjalan.' };
  if (status.pipeline === 'error') return { label: 'Terjadi gangguan', tone: 'bad', text: 'Pemantauan terhenti. Periksa sumber atau layanan pemantauan.' };
  if (status.pipeline === 'ended') return { label: 'Video selesai', tone: 'neutral', text: 'Video selesai diproses. Putar ulang untuk memulai sesi baru.' };
  if (status.pipeline === 'stale') return { label: 'Frame tertunda', tone: 'warn', text: 'Kamera tidak mengirim frame baru. Menunggu pemulihan koneksi.' };
  if (status.source === 'connected' && status.frame_at) {
    const demo = status.source_id === 'demo' || status.session?.kind === 'demo';
    return { label: demo ? 'Video contoh diputar' : 'Kamera aktif', tone: 'good', text: `Frame terakhir ${clock(status.frame_at)} WIB.` };
  }
  if (status.pipeline === 'starting' || (status.source === 'connected' && !status.frame_at)) {
    return { label: 'Memuat video', tone: 'warn', text: 'Menyiapkan sumber dan menunggu frame pertama.' };
  }
  if (status.pipeline === 'reconnecting' || (status.source_id && status.source_id !== 'none' && status.pipeline === 'running')) {
    return { label: 'Menyambung ulang', tone: 'warn', text: 'Menunggu sambungan ke sumber video.' };
  }
  if (status.source_id && status.source_id !== 'none' && status.pipeline !== 'stopped') {
    return { label: 'Sumber terputus', tone: 'warn', text: 'Belum ada frame baru dari sumber video.' };
  }
  return { label: 'Belum terhubung', tone: 'neutral', text: 'Pilih kamera atau coba video contoh dari halaman Sumber.' };
}

export function vehicleType(value) {
  const key = Object.keys(VEHICLES).find(name => name === value || VEHICLES[name].label === value);
  return key ? { ...VEHICLES[key], key } : { label: value || 'Kendaraan', key: '', icon: 'car' };
}

export function vehicleCell(value) {
  const type = vehicleType(value);
  const wrapper = make('span', 'table-vehicle');
  const mark = make('span', `type-mark ${type.key}`);
  mark.append(icon(type.icon));
  wrapper.append(mark, make('span', '', type.label));
  return wrapper;
}

export function speedLabel(event) {
  if (event.speed_km_h == null) return '—';
  const speed = `${decimal.format(event.speed_km_h)} km/jam`;
  return event.speed_status === 'estimated' ? `${speed} · Estimasi` : speed;
}

export function showEventRows(events, id = 'events-body', { full = false, message } = {}) {
  const body = $(id);
  if (!body) return;
  if (!events.length) {
    const row = make('tr');
    const cell = make('td', 'empty-cell', message || 'Belum ada kendaraan tercatat pada periode ini.');
    cell.colSpan = full ? 6 : 4;
    row.append(cell);
    body.replaceChildren(row);
    return;
  }
  const rows = events.map(event => {
    const row = make('tr');
    const recorded = make('td', '', dateAndTime(event.timestamp));
    if (event.video_position_seconds != null && event.kind === 'demo') {
      recorded.append(make('small', 'event-video-position', `Video +${duration(event.video_position_seconds)}`));
    }
    const vehicle = make('td');
    vehicle.append(vehicleCell(event.vehicle_type));
    const session = make('td');
    const href = pathWithQuery('/riwayat', { session_id: event.session_id, kind: event.kind, start_date: dateKey(event.timestamp), end_date: dateKey(event.timestamp) });
    const link = make('a', 'table-link', `Sesi #${event.session_id}`);
    link.href = href;
    session.append(link);
    row.append(recorded, vehicle, make('td', '', `#${event.track_id}`), session);
    if (full) row.append(make('td', '', event.source_name || '—'), make('td', '', speedLabel(event)));
    return row;
  });
  body.replaceChildren(...rows);
}

export function showClock() {
  const update = () => setText('clock', `${clock(new Date())} WIB`);
  update();
  setText('today-label', longDateFormat.format(new Date()));
  if ($('clock')) setInterval(update, 1000);
}
