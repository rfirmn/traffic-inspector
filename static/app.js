const $ = id => document.getElementById(id);
const labels = { car: "Mobil", motorcycle: "Motor", bus: "Bus", truck: "Truk" };
const clock = new Intl.DateTimeFormat("id-ID", { timeZone: "Asia/Jakarta", hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false });
let query = "";
let videoConnected = false;
let retryVideo;

function tick() { $("clock").textContent = clock.format(new Date()).replaceAll(".", ":"); }
tick();
setInterval(tick, 1000);

function state(id, text, className) {
  const el = $(id);
  el.className = (id === "connection" ? "status-pill " : "camera-state ") + className;
  el.replaceChildren(document.createElement("i"), document.createTextNode(" " + text));
}

function showVideoMessage(title, detail) {
  const message = $("video-message");
  message.hidden = false;
  message.querySelector("strong").textContent = title;
  message.querySelector("small").textContent = detail;
}

$("video").addEventListener("load", () => { videoConnected = true; $("video-message").hidden = true; });
$("video").addEventListener("error", () => {
  videoConnected = false;
  showVideoMessage("Video tidak tersedia", "Mencoba menyambungkan kembali…");
  clearTimeout(retryVideo);
  retryVideo = setTimeout(() => { $("video").src = "/api/stream?t=" + Date.now(); }, 5000);
});

async function get(path) {
  const response = await fetch(path, { cache: "no-store" });
  if (!response.ok) throw new Error("HTTP " + response.status);
  return response.json();
}

async function refreshStatus() {
  try {
    const data = await get("/api/status");
    const connected = data.source === "connected";
    const ended = data.pipeline === "ended";
    $("replay").hidden = !ended;
    state("connection", connected ? "Sumber terhubung" : ended ? "Video selesai" : "Sumber terputus", connected ? "connected" : "disconnected");
    state("camera-state", connected ? "Terhubung" : ended ? "Video selesai" : "Menunggu sumber", connected ? "connected" : "disconnected");
    $("calibration").textContent = data.calibration === "estimated" ? "Asumsi prototipe" : data.calibration === "valid" || data.calibration === "active" ? "Aktif" : "Belum dikalibrasi";
    $("timestamp").textContent = data.timestamp === "valid" ? "Valid" : data.timestamp === "invalid" ? "Tidak valid" : "Belum tersedia";
    $("model").textContent = data.model || "Belum tersedia";
    $("system-error").textContent = data.pipeline === "error" ? "Pipeline gagal: " + (data.error || "periksa konfigurasi model.") : data.database === "error" ? "Penyimpanan gagal: " + (data.database_error || "periksa database.") : "";
    if (ended && videoConnected) $("video-message").hidden = true;
    else if (ended) showVideoMessage("Video selesai", "Mulai ulang aplikasi untuk memutar ulang.");
    else if (!connected) showVideoMessage("Sumber tidak tersedia", "Menunggu sambungan sumber video…");
    else if (videoConnected) $("video-message").hidden = true;
  } catch {
    $("replay").hidden = true;
    state("connection", "Server terputus", "disconnected");
    state("camera-state", "Tidak tersedia", "disconnected");
    showVideoMessage("Server tidak tersedia", "Mencoba menyambungkan kembali…");
  }
}

function renderEvents(events) {
  const container = $("events");
  container.replaceChildren();
  if (!events.length) {
    const empty = document.createElement("p");
    empty.className = "empty";
    empty.textContent = "Belum ada kendaraan yang tercatat pada periode ini.";
    container.append(empty);
    return;
  }
  for (const event of events) {
    const row = document.createElement("div");
    row.className = "event";
    const time = document.createElement("time");
    const date = new Date(event.timestamp);
    time.textContent = Number.isNaN(date.valueOf()) ? "—" : clock.format(date).replaceAll(".", ":");
    const name = document.createElement("strong");
    name.textContent = labels[event.vehicle_type] || event.vehicle_type || "Kendaraan";
    const id = document.createElement("span");
    id.className = "event-id";
    id.textContent = "Sesi #" + event.session_id + " · ID #" + event.track_id;
    const speed = document.createElement("span");
    speed.className = "event-speed";
    speed.textContent = event.speed_km_h == null ? "—" : (event.speed_status === "estimated" ? "Est. " : "") + Number(event.speed_km_h).toFixed(1) + " km/jam";
    row.append(time, name, id, speed);
    container.append(row);
  }
}

async function refreshData() {
  try {
    const [data, events] = await Promise.all([get("/api/dashboard" + query), get("/api/events" + query)]);
    $("total").textContent = data.total;
    for (const key of Object.keys(labels)) $(key).textContent = data.counts[key] || 0;
    $("average-speed").replaceChildren(document.createTextNode(data.average_speed == null ? "— " : Number(data.average_speed).toFixed(1) + " "), Object.assign(document.createElement("small"), { textContent: "km/jam" }));
    $("valid-speed-count").textContent = data.valid_speed_count;
    $("estimated-average-speed").replaceChildren(document.createTextNode(data.latest_session_estimated_average_speed == null ? "— " : Number(data.latest_session_estimated_average_speed).toFixed(1) + " "), Object.assign(document.createElement("small"), { textContent: "km/jam" }));
    $("estimated-speed-count").textContent = data.latest_session_estimated_speed_count;
    renderEvents(events);
    $("updated").textContent = "Diperbarui " + clock.format(new Date()).replaceAll(".", ":") + " WIB";
  } catch {
    $("updated").textContent = "Data tidak dapat diperbarui";
  }
}

$("replay").addEventListener("click", async () => {
  const button = $("replay");
  button.disabled = true;
  try {
    const response = await fetch("/api/replay", { method: "POST" });
    if (!response.ok) throw new Error("HTTP " + response.status);
    button.hidden = true;
    showVideoMessage("Memulai ulang video", "Memuat sumber video…");
    await refreshStatus();
  } catch {
    $("system-error").textContent = "Video tidak dapat diputar ulang. Coba lagi.";
  } finally {
    button.disabled = false;
  }
});

$("period").addEventListener("change", () => {
  const range = $("period").value === "range";
  $("date-fields").hidden = !range;
  $("period-error").textContent = "";
  if (!range) { query = ""; refreshData(); }
});
$("period-form").addEventListener("submit", event => {
  event.preventDefault();
  const start = $("start-date").value, end = $("end-date").value;
  if (!start || !end || start > end) {
    $("period-error").textContent = "Pilih tanggal awal dan akhir yang valid.";
    return;
  }
  $("period-error").textContent = "";
  query = "?" + new URLSearchParams({ start_date: start, end_date: end });
  refreshData();
});
refreshStatus();
refreshData();
setInterval(() => { if (!document.hidden) { refreshStatus(); refreshData(); } }, 5000);
document.addEventListener("visibilitychange", () => { if (!document.hidden) { refreshStatus(); refreshData(); } });
