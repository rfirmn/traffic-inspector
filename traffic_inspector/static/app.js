import { $, SOURCE_TYPES, api, clock, page, setPill, setText, showClock, statusDisplay } from './common.js';

const start = async () => {
  let renderStatus = () => {};
  if (['beranda', 'dashboard', 'riwayat'].includes(page)) {
    const analytics = await import('./analytics.js');
    analytics.startAnalytics();
  } else if (page === 'monitor') {
    const monitor = await import('./monitor.js');
    monitor.startMonitor();
    renderStatus = monitor.renderMonitor;
  } else if (page === 'sumber') {
    const sources = await import('./sources.js');
    sources.startSources();
    renderStatus = sources.updateSourceStatus;
  }
  let pending = false;
  const refreshStatus = async () => {
    if (pending || document.hidden) return;
    pending = true;
    let status = null;
    try {
      status = await api('/api/status');
    } catch {
      // The dashboard can keep rendering the last successful data response.
    } finally {
      pending = false;
    }
    const display = statusDisplay(status);
    setPill('global-status', display.label, display.tone);
    if (page === 'beranda') {
      setText('hero-title', status?.source_name || 'Belum ada sumber aktif');
      setText('hero-description', display.text);
      const sourceType = SOURCE_TYPES[status?.source_type] || '';
      setText('hero-type', sourceType);
      $('hero-type').hidden = !sourceType;
      setPill('hero-status', display.label, display.tone);
      setText('metric-camera', display.label);
      $('metric-camera').dataset.compact = 'true';
      setText('metric-last-frame', status?.frame_at ? clock(status.frame_at) : '—');
      const link = $('hero-action');
      const hasSource = status?.source_id && status.source_id !== 'none';
      link.href = hasSource ? '/monitor' : '/sumber';
      link.querySelector('span').textContent = hasSource ? 'Buka monitor' : 'Siapkan sumber';
    }
    renderStatus(status);
  };
  refreshStatus();
  setInterval(refreshStatus, page === 'monitor' ? 1000 : 4000);
  document.addEventListener('visibilitychange', refreshStatus);
};

showClock();
start();
