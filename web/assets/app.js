const refreshButton = document.querySelector('#refresh-button');
const nodesGrid = document.querySelector('#nodes-grid');
const connection = document.querySelector('#connection');
const connectionLabel = document.querySelector('#connection-label');
const errorMessage = document.querySelector('#error-message');

function formatValue(value, suffix = '') {
  return value === null || value === undefined ? '--' : `${Number(value).toFixed(1)}${suffix}`;
}

function formatTime(value) {
  if (!value) return 'No timestamp';
  return new Date(value).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' });
}

function setConnection(connected, message) {
  connection.dataset.state = connected ? 'connected' : 'offline';
  connectionLabel.textContent = message;
}

function renderSummary(nodes, health) {
  const levels = nodes.map(node => node.water_level_cm).filter(value => value !== null && value !== undefined);
  const batteries = nodes.map(node => node.battery_v).filter(value => value !== null && value !== undefined);
  const average = levels.length ? levels.reduce((sum, value) => sum + value, 0) / levels.length : null;
  const lowest = batteries.length ? Math.min(...batteries) : null;

  document.querySelector('#node-count').textContent = nodes.length;
  document.querySelector('#average-level').textContent = formatValue(average, ' cm');
  document.querySelector('#lowest-battery').textContent = formatValue(lowest, ' V');
  document.querySelector('#radio-mode').textContent = health.radio_mode || '--';
  document.querySelector('#updated-at').textContent = `Updated ${new Date().toLocaleTimeString()}`;
}

function renderNodes(nodes) {
  if (!nodes.length) {
    nodesGrid.innerHTML = '<div class="empty-state">No sensor readings received yet.</div>';
    return;
  }

  nodesGrid.innerHTML = nodes.map(node => `
    <article class="node-card">
      <div class="node-header">
        <h3 class="node-id">${node.node_id}</h3>
        <span class="node-badge">Online</span>
      </div>
      <div class="metrics">
        <div class="metric"><span>Water level</span><strong>${formatValue(node.water_level_cm, ' cm')}</strong></div>
        <div class="metric"><span>Distance</span><strong>${formatValue(node.distance_cm, ' cm')}</strong></div>
        <div class="metric"><span>Battery</span><strong>${formatValue(node.battery_v, ' V')}</strong></div>
        <div class="metric"><span>Signal</span><strong>${formatValue(node.rssi, ' dBm')}</strong></div>
        <div class="metric"><span>SNR</span><strong>${formatValue(node.snr, ' dB')}</strong></div>
        <div class="metric"><span>Relay hops</span><strong>${node.relay_hops == null ? '--' : node.relay_hops}</strong></div>
      </div>
      <div class="node-footer">Last seen ${formatTime(node.last_seen)}</div>
    </article>
  `).join('');
}

async function refresh() {
  refreshButton.disabled = true;
  errorMessage.textContent = '';

  try {
    const [healthResponse, nodesResponse, latestResponse] = await Promise.all([
      fetch('/health'),
      fetch('/api/nodes'),
      fetch('/api/readings/latest')
    ]);
    if (!healthResponse.ok || !nodesResponse.ok || !latestResponse.ok) throw new Error('API request failed');

    const health = await healthResponse.json();
    const nodes = await nodesResponse.json();
    const latest = await latestResponse.json();
    const latestById = Object.fromEntries(latest.map(reading => [reading.node_id, reading]));
    const readings = nodes.map(node => ({ ...node, ...(latestById[node.node_id] || {}) }));
    renderSummary(readings, health);
    renderNodes(readings);
    setConnection(health.firebase_connected, health.firebase_connected ? 'Firebase connected' : 'Firebase unavailable');
  } catch (error) {
    setConnection(false, 'Connection unavailable');
    errorMessage.textContent = 'Could not load the latest readings.';
  } finally {
    refreshButton.disabled = false;
  }
}

refreshButton.addEventListener('click', refresh);
refresh();
setInterval(refresh, 5000);
