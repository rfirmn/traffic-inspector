const artboard = document.getElementById('lp-artboard');
const toggle = document.getElementById('lp-toggle-overlay');
const caption = document.getElementById('lp-stage-caption');

if (artboard && toggle) {
  const syncOverlay = () => {
    const active = toggle.checked;
    artboard.dataset.annotations = active ? 'on' : 'off';
    if (caption) {
      caption.textContent = active
        ? 'Anotasi aktif · poligon ROI, garis hitung, dan ID ByteTrack ditampilkan'
        : 'Video mentah · penghitungan tetap berjalan di latar belakang tanpa overlay';
    }
  };
  toggle.addEventListener('change', syncOverlay);
  syncOverlay();
}

const copyButton = document.getElementById('lp-copy-cli');
const cliText = document.getElementById('lp-cli-command');
if (copyButton && cliText && navigator.clipboard) {
  copyButton.addEventListener('click', async () => {
    const label = copyButton.querySelector('span');
    try {
      await navigator.clipboard.writeText(cliText.dataset.copy || cliText.textContent.trim());
      if (label) label.textContent = 'Tersalin';
      setTimeout(() => {
        if (label) label.textContent = 'Salin perintah';
      }, 1800);
    } catch {
      if (label) label.textContent = 'Salin manual';
    }
  });
}
