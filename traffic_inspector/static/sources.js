import { $, SOURCE_TYPES, api, icon, make, showNotice, svg } from './common.js';

let state;
let activeGeometry;
let pointInputs = [];
let frameRequest;
let frameUrl;

function drawGeometry() {
  const overlay = $('geometry-overlay');
  const roi = activeGeometry.roi;
  const line = activeGeometry.counting_line;
  const polygon = svg('polygon', { points: roi.map(([x, y]) => `${x * 1000},${y * 1000}`).join(' ') });
  const lineMark = svg('line', { x1: line[0][0] * 1000, y1: line[0][1] * 1000, x2: line[1][0] * 1000, y2: line[1][1] * 1000 });
  const selected = Number($('geometry-tool').value);
  const image = $('geometry-image');
  const rx = 5000 / Math.max(250, image.clientWidth);
  const ry = 5000 / Math.max(140, image.clientHeight);
  const points = [...roi, ...line].map(([x, y], index) => svg('ellipse', { cx: x * 1000, cy: y * 1000, rx, ry, class: index === selected ? 'active-point' : '' }));
  overlay.replaceChildren(polygon, lineMark, ...points);
}

function fillCoordinates(containerId, group, points, offset) {
  const groups = points.map((point, index) => {
    const field = make('div', 'coordinate-point');
    const name = `${group} ${index + 1}`;
    field.append(make('strong', '', name));
    const inputs = point.map((value, coordinate) => {
      const axis = coordinate === 0 ? 'X' : 'Y';
      const label = make('label', '', axis);
      const input = make('input', 'coordinate-input');
      input.type = 'number';
      input.step = 'any';
      input.min = '0';
      input.max = '1';
      input.inputMode = 'decimal';
      input.required = true;
      input.value = String(value);
      input.setAttribute('aria-label', `${name} ${axis}`);
      input.addEventListener('input', () => {
        if (!input.validity.valid) return;
        point[coordinate] = input.valueAsNumber;
        $('geometry-tool').value = String(offset + index);
        drawGeometry();
      });
      label.append(input);
      field.append(label);
      return input;
    });
    pointInputs.push({ point, inputs });
    $('geometry-tool').add(new Option(name, String(offset + index)));
    return field;
  });
  $(containerId).replaceChildren(...groups);
}

function syncGeometry(camera) {
  const usable = camera?.roi?.length >= 3 && camera?.counting_line?.length === 2;
  $('geometry-form').hidden = !usable;
  $('geometry-unavailable').hidden = usable;
  if (!usable) return;
  activeGeometry = {
    source_id: camera.id,
    roi: camera.roi.map(point => [...point]),
    counting_line: camera.counting_line.map(point => [...point]),
    direction: camera.direction,
  };
  pointInputs = [];
  $('geometry-tool').replaceChildren();
  fillCoordinates('roi-points', 'Area', activeGeometry.roi, 0);
  fillCoordinates('line-points', 'Garis', activeGeometry.counting_line, activeGeometry.roi.length);
  $('geometry-direction').value = String(camera.direction);
  $('geometry-tool').value = '0';
  $('load-frame').disabled = state.active_source_id !== 'camera';
  if (state.active_source_id !== 'camera') {
    $('geometry-frame').hidden = true;
    setGeometryHelp('Aktifkan kamera untuk mengambil frame acuan. Koordinat juga bisa diubah langsung.');
  } else {
    setGeometryHelp('Pilih titik, lalu klik posisi pada frame atau isi koordinat 0 sampai 1. Arah 1 menghitung gerak ke bawah jika garis ditarik dari kiri ke kanan.');
  }
  drawGeometry();
}

function setGeometryHelp(message) { $('geometry-instructions').textContent = message; }

function sourceRow(source) {
  const row = make('div', 'source-list-row');
  const mark = make('span', `tile-icon ${source.demo ? 'amber' : 'green'}`);
  mark.append(icon(source.demo ? 'play' : source.kind === 'webcam' ? 'webcam' : 'camera'));
  const info = make('div', 'source-description');
  info.append(make('strong', '', source.name), make('small', '', SOURCE_TYPES[source.kind] || 'Sumber video'));
  const desired = state.desired_source_id === source.id;
  const active = state.active_source_id === source.id;
  row.append(mark, info);
  if (active || desired) {
    const pill = make('span', 'pill');
    pill.dataset.tone = active ? 'good' : 'warn';
    pill.append(make('i'), make('span', '', active ? 'Dipilih' : 'Menunggu'));
    row.append(pill);
  }
  if (desired && !source.demo) {
    const off = make('button', 'button compact', 'Matikan kamera');
    off.type = 'button';
    off.addEventListener('click', () => changeSource('none', off));
    row.append(off);
  } else {
    const button = make('button', `button compact${source.demo ? '' : ' primary'}`, source.demo ? 'Coba video contoh' : 'Aktifkan kamera');
    button.type = 'button';
    button.addEventListener('click', () => changeSource(source.id, button));
    row.append(button);
  }
  return row;
}

function renderSources() {
  const list = $('source-list');
  const camera = state.sources.find(item => item.id === 'camera');
  const rows = state.sources.map(sourceRow);
  if (!camera) {
    const row = make('div', 'source-list-row');
    const mark = make('span', 'tile-icon');
    mark.append(icon('webcam'));
    const info = make('div', 'source-description');
    info.append(make('strong', '', 'Kamera belum dipasang'), make('small', '', 'Atur TRAFFIC_SOURCE pada Raspberry Pi untuk memakai webcam atau kamera jaringan.'));
    row.append(mark, info);
    rows.unshift(row);
  }
  if (state.desired_source_id === 'demo') {
    const row = make('div', 'source-list-row');
    const button = make('button', 'button compact', 'Hentikan sumber');
    button.type = 'button';
    button.addEventListener('click', () => changeSource('none', button));
    row.append(button);
    rows.push(row);
  }
  list.replaceChildren(...rows);
  syncGeometry(camera);
}

async function readSources() {
  try {
    state = await api('/api/sources');
    renderSources();
    return true;
  } catch (error) {
    showNotice('source-notice', error.message);
    $('source-list').replaceChildren(make('p', 'empty-cell', 'Daftar sumber belum dapat dimuat.'));
    return false;
  }
}

async function changeSource(id, button) {
  button.disabled = true;
  try {
    await api('/api/source', { method: 'POST', data: { source_id: id } });
    if (id === 'demo') {
      location.assign('/monitor');
      return;
    }
    if (await readSources()) {
      const note = id === 'none' ? 'Kamera dimatikan.' : 'Kamera dipilih. Buka Monitor untuk mengecek sambungan.';
      showNotice('source-notice', note, 'good');
    }
  } catch (error) {
    showNotice('source-notice', error.message);
  } finally {
    button.disabled = false;
  }
}

async function loadFrame() {
  frameRequest?.abort();
  const controller = new AbortController();
  frameRequest = controller;
  const button = $('load-frame');
  button.disabled = true;
  try {
    const response = await fetch('/api/frame?annotations=false', { cache: 'no-store', signal: controller.signal });
    if (!response.ok) throw new Error('Frame kamera belum tersedia. Tunggu kamera tersambung dan coba lagi.');
    const blob = await response.blob();
    if (controller.signal.aborted) return;
    if (frameUrl) URL.revokeObjectURL(frameUrl);
    frameUrl = URL.createObjectURL(blob);
    const image = $('geometry-image');
    image.src = frameUrl;
    $('geometry-frame').hidden = false;
  } catch (error) {
    if (!controller.signal.aborted) showNotice('source-notice', error.message);
  } finally {
    if (!controller.signal.aborted) button.disabled = false;
  }
}

export function updateSourceStatus(status) {
  if (!state || !status || state.active_source_id === status.source_id) return;
  state.active_source_id = status.source_id;
  $('load-frame').disabled = status.source_id !== 'camera';
  if (status.source_id === 'camera') setGeometryHelp('Pilih titik, lalu klik posisi pada frame atau isi koordinat 0 sampai 1. Arah 1 menghitung gerak ke bawah jika garis ditarik dari kiri ke kanan.');
  else $('geometry-frame').hidden = true;
}

export function startSources() {
  readSources().then(success => {
    if (success && !state.worker_online) showNotice('source-notice', 'Layanan pemantauan belum aktif. Aktifkan layanan kamera pada Raspberry Pi sebelum membuka Monitor.', 'warn');
  });
  $('load-frame').addEventListener('click', loadFrame);
  $('geometry-tool').addEventListener('change', drawGeometry);
  $('geometry-image').addEventListener('load', drawGeometry);
  $('geometry-image').addEventListener('error', () => {
    $('geometry-frame').hidden = true;
    showNotice('source-notice', 'Frame kamera tidak dapat ditampilkan.');
  });
  $('geometry-frame').addEventListener('click', event => {
    const selected = pointInputs[Number($('geometry-tool').value)];
    if (!selected) return;
    const rect = $('geometry-image').getBoundingClientRect();
    const normalized = [(event.clientX - rect.left) / rect.width, (event.clientY - rect.top) / rect.height];
    normalized.forEach((value, index) => {
      selected.point[index] = Math.round(Math.max(0, Math.min(1, value)) * 10000) / 10000;
      selected.inputs[index].value = String(selected.point[index]);
    });
    drawGeometry();
  });
  $('geometry-form').addEventListener('submit', async event => {
    event.preventDefault();
    if (!activeGeometry) return;
    const submit = event.submitter;
    submit.disabled = true;
    try {
      activeGeometry.direction = Number($('geometry-direction').value);
      await api('/api/source/config', { method: 'POST', data: activeGeometry });
      showNotice('source-notice', 'Area penghitungan tersimpan. Kamera yang sedang berjalan akan memulai sesi baru.', 'good');
    } catch (error) {
      showNotice('source-notice', error.message);
    } finally {
      submit.disabled = false;
    }
  });
  window.addEventListener('pagehide', () => {
    frameRequest?.abort();
    if (frameUrl) URL.revokeObjectURL(frameUrl);
  });
}
