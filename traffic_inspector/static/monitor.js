import {
  $, SOURCE_TYPES, api, clock, dateKey, decimal, integer, make, pathWithQuery, setPill, setText, showNotice,
  statusDisplay, vehicleCell,
} from './common.js';

const video = $('camera-image');
// In tests on the sample highway video, counts collapsed below about 10 analysed frames per second.
const LOW_FPS = 10;
let status;
let mediaKey = '';
let retries;
let mediaTimer;
let eventsRequest;
let eventsKey = '';

function emptyVideo(title, detail) {
  $('video-empty').hidden = false;
  video.hidden = true;
  setText('video-blank-title', title);
  setText('video-blank-description', detail);
}

function stopVideo() {
  clearTimeout(retries);
  clearTimeout(mediaTimer);
  mediaKey = '';
  video.removeAttribute('src');
}

function startVideo(reload = false) {
  const ended = status?.pipeline === 'ended';
  const available = status?.worker_online !== false && (status?.source === 'connected' && status?.frame_at || ended && status?.frame_at);
  if (document.hidden || !available) {
    stopVideo();
    const display = statusDisplay(status);
    emptyVideo(display.label, display.text);
    return;
  }
  const annotation = $('annotations').checked;
  const key = `${status.source_id}:${status.session_id}:${ended}:${annotation}`;
  if (mediaKey === key && !reload) return;
  mediaKey = key;
  clearTimeout(retries);
  clearTimeout(mediaTimer);
  emptyVideo('Memuat pratinjau', ended ? 'Mengambil frame terakhir.' : 'Menunggu frame dari kamera.');
  video.src = pathWithQuery(ended ? '/api/frame' : '/api/stream', { annotations: annotation, _: reload ? Date.now() : '' });
  mediaTimer = setTimeout(() => {
    if (video.hidden) emptyVideo('Pratinjau belum tersedia', 'Menunggu frame baru dari sumber.');
  }, 7000);
}

function eventList(events, text) {
  const list = $('monitor-events');
  if (!events.length) {
    list.replaceChildren(make('li', 'empty-cell', text || 'Belum ada kendaraan pada sesi ini.'));
    return;
  }
  const rows = events.map(event => {
    const row = make('li');
    const time = make('time', '', clock(event.timestamp));
    time.dateTime = event.timestamp;
    row.append(vehicleCell(event.vehicle_type), time);
    return row;
  });
  list.replaceChildren(...rows);
}

async function sessionEvents(sessionId, kind, total) {
  // Status refreshes every second; reload the list only when a vehicle has been counted.
  const key = `${sessionId}:${total}`;
  if (key === eventsKey) return;
  eventsKey = key;
  eventsRequest?.abort();
  if (!sessionId) {
    eventList([], 'Menunggu sesi kamera.');
    return;
  }
  const controller = new AbortController();
  eventsRequest = controller;
  try {
    const events = await api(pathWithQuery('/api/events', { session_id: sessionId, kind, limit: 5 }), { signal: controller.signal });
    if (!controller.signal.aborted) eventList(events.items);
  } catch {
    if (controller.signal.aborted) return;
    eventsKey = '';
    eventList([], 'Aktivitas sesi belum dapat dimuat.');
  }
}

export function renderMonitor(data) {
  const previousSession = status?.session_id;
  status = data;
  const display = statusDisplay(data);
  setPill('monitor-status', display.label, display.tone);
  setText('monitor-name', data?.source_name || 'Sumber kamera');
  setText('monitor-source-type', SOURCE_TYPES[data?.source_type] || 'Belum ada sumber');
  setText('monitor-session', data?.session_id ? `Sesi #${data.session_id}` : 'Belum ada sesi');
  setText('session-total', Number.isFinite(data?.session?.total) ? integer.format(data.session.total) : '—');
  setText('monitor-frame-at', data?.frame_at ? `Frame terakhir · ${clock(data.frame_at)} WIB` : 'Frame terakhir · —');
  setText('technical-model', { loading: 'Memuat', error: 'Gagal dimuat' }[data?.model] || data?.model || '—');
  const fps = data?.analysis_fps;
  setText('technical-fps', !Number.isFinite(fps) ? '—' : `${decimal.format(fps)} FPS${Number.isFinite(data.source_fps) ? ` dari ${decimal.format(data.source_fps)} FPS kamera` : ''}`);
  const live = data?.pipeline === 'running' && data.source === 'connected';
  $('fps-badge').hidden = !live;
  $('fps-badge').dataset.tone = Number.isFinite(fps) && fps < LOW_FPS ? 'warn' : '';
  setText('fps-value', Number.isFinite(fps) ? Math.round(fps) : '—');
  setText('fps-source', Number.isFinite(data?.source_fps) ? `dari ${Math.round(data.source_fps)}` : '');
  setText('technical-area', !data?.detection_area ? '—' : `${data.detection_area.join(' × ')} px${data.model_input ? ` → model ${data.model_input.join(' × ')}` : ''}`);
  setText('technical-calibration', { valid: 'Terukur', active: 'Terukur', estimated: 'Asumsi', missing: 'Belum dikalibrasi' }[data?.calibration] || '—');
  setText('technical-timestamp', { valid: 'Valid', invalid: 'Tidak valid', unavailable: 'Belum tersedia' }[data?.timestamp] || '—');
  setText('technical-storage', data?.database === 'error' ? 'Terganggu' : data?.worker_online ? 'Tersedia' : '—');
  $('replay').hidden = !(data?.source_id === 'demo' && data?.worker_online !== false && ['ended', 'error'].includes(data?.pipeline));
  const session = data?.session;
  $('session-history').href = pathWithQuery('/riwayat', {
    session_id: data?.session_id,
    kind: session?.kind,
    start_date: session?.started_at ? dateKey(session.started_at) : '',
    end_date: session ? dateKey(session.ended_at || new Date()) : '',
  });
  if (!data || data.pipeline === 'error' || data.database === 'error') {
    showNotice('monitor-notice', !data ? display.text : data.error || 'Penyimpanan data sedang terganggu.');
  } else if (data.pipeline === 'running' && Number.isFinite(fps) && fps < LOW_FPS) {
    showNotice('monitor-notice', `Analisis hanya ${decimal.format(fps)} FPS. Kendaraan yang melaju cepat bisa tidak terhitung.`, 'warn');
  } else {
    showNotice('monitor-notice', '');
  }
  if (previousSession !== data?.session_id && data?.session_id) eventList([], 'Memuat kendaraan sesi…');
  sessionEvents(data?.session_id, data?.session?.kind, data?.session?.total);
  startVideo();
}

export function startMonitor() {
  $('annotations').addEventListener('change', () => startVideo());
  video.addEventListener('load', () => {
    if (!video.hasAttribute('src')) return;
    clearTimeout(mediaTimer);
    video.hidden = false;
    $('video-empty').hidden = true;
  });
  video.addEventListener('error', () => {
    if (!video.hasAttribute('src')) return;
    emptyVideo('Pratinjau terputus', 'Mencoba mengambil frame kembali.');
    clearTimeout(retries);
    retries = setTimeout(() => startVideo(true), 3500);
  });
  document.addEventListener('visibilitychange', () => startVideo(!document.hidden));
  window.addEventListener('pagehide', stopVideo);
  const fullscreen = $('fullscreen');
  fullscreen.hidden = !document.fullscreenEnabled;
  fullscreen.addEventListener('click', async () => {
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await $('video-frame').requestFullscreen();
    } catch {
      showNotice('monitor-notice', 'Layar penuh tidak dapat dibuka pada browser ini.');
    }
  });
  $('replay').addEventListener('click', async () => {
    const button = $('replay');
    button.disabled = true;
    try {
      await api('/api/replay', { method: 'POST' });
      stopVideo();
      emptyVideo('Memulai ulang video', 'Menunggu frame pertama dari sesi baru.');
      button.hidden = true;
    } catch (error) {
      showNotice('monitor-notice', error.message);
    } finally {
      button.disabled = false;
    }
  });
}
