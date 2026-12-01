const refreshButton = document.querySelector('#refresh-button');
const nodesGrid = document.querySelector('#nodes-grid');
const connection = document.querySelector('#connection');
const connectionLabel = document.querySelector('#connection-label');
const errorMessage = document.querySelector('#error-message');

function calculateWaterHeight(distance, calibration) {
    if (distance == null || calibration == null) {
        return null;
    }

    return Math.max(0, calibration - distance);
}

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

function renderSummary(nodes, health, readingCount) {
  const distances = nodes.map(node => node.water_height_cm).filter(value => value !== null && value !== undefined);
  const average = distances.length ? distances.reduce((sum, value) => sum + value, 0) / distances.length : null;

  document.querySelector('#node-count').textContent = nodes.length;
  document.querySelector('#average-distance').textContent = formatValue(average, ' cm');
  document.querySelector('#reading-count').textContent = readingCount;
  document.querySelector('#radio-mode').textContent = health.radio_mode || '--';
  document.querySelector('#updated-at').textContent = `Updated ${new Date().toLocaleTimeString()}`;
}

function buildChart(history) {
  const values = history.map(reading => Number(reading.distance_cm)).filter(Number.isFinite);
  if (!values.length) return '<div class="chart-empty">No distance history yet.</div>';

  const width = 520;
  const height = 150;
  const padding = 14;
  const min = Math.min(...values);
  const max = Math.max(...values);
  const range = max - min || 1;
  const points = values.map((value, index) => {
    const x = padding + (index / Math.max(values.length - 1, 1)) * (width - padding * 2);
    const y = height - padding - ((value - min) / range) * (height - padding * 2);
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  }).join(' ');

  return `<svg class="history-chart" viewBox="0 0 ${width} ${height}" role="img" aria-label="Distance over time">
    <line class="chart-axis" x1="${padding}" y1="${height - padding}" x2="${width - padding}" y2="${height - padding}"></line>
    <polyline class="chart-line" points="${points}"></polyline>
    <text class="chart-label" x="${padding}" y="${height - 2}">${formatValue(min, ' cm')}</text>
    <text class="chart-label chart-label-end" x="${width - padding}" y="${height - 2}">${formatValue(max, ' cm')}</text>
  </svg>`;
}

function renderNodes(nodes, histories) {
  if (!nodes.length) {
    nodesGrid.innerHTML = '<div class="empty-state">No sensor readings received yet.</div>';
    return;
  }

  nodesGrid.innerHTML = nodes.map(node => `
    <article class="node-card">
      <div class="node-header">
        <h3 class="node-id">${node.node_id}</h3>
        <button onclick="calibrateNode('${node.node_id}')">
          Calibrate
        </button>
        <span class="node-badge">${(histories[node.node_id] || []).length} readings</span>
      </div>
      <div class="metrics">
        <div class="metric"><span>Water Height</span><strong>${formatValue(node.water_height_cm, ' cm')}</strong></div>
        <div class="metric"><span>Latest sample</span><strong>${formatTime(node.last_seen)}</strong></div>
      </div>
      <div class="chart-wrap">${buildChart(histories[node.node_id] || [])}</div>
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
    const historyResponses = await Promise.all(nodes.map(node => fetch(`/api/readings/${encodeURIComponent(node.node_id)}?limit=100`)));
    if (historyResponses.some(response => !response.ok)) throw new Error('History request failed');
    const histories = Object.fromEntries(await Promise.all(nodes.map(async (node, index) => [
      node.node_id,
      await historyResponses[index].json()
    ])));
    const latestById = Object.fromEntries(latest.map(reading => [reading.node_id, reading]));
    const readings = nodes.map(node => ({ ...node, ...(latestById[node.node_id] || {}) }));
    const readingCount = Object.values(histories).reduce((total, rows) => total + rows.length, 0);
    renderSummary(readings, health, readingCount);
    renderNodes(readings, histories);
    setConnection(health.firebase_connected, health.firebase_connected ? 'Firebase connected' : 'Firebase unavailable');
  } catch (error) {
    setConnection(false, 'Connection unavailable');
    errorMessage.textContent = 'Could not load the latest readings.';
  } finally {
    refreshButton.disabled = false;
  }
}

async function calibrateNode(nodeId) {
    const response = await fetch(`/api/nodes/${nodeId}/calibrate`, {
        method: 'POST'
    });

    if (!response.ok) {
        alert('Calibration failed');
        return;
    }

    alert('Calibration successful');
    location.reload();
}

refreshButton.addEventListener('click', refresh);
refresh();
setInterval(refresh, 5000);
