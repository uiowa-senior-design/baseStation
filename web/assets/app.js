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

function buildChart(history, calibratedDistance) {
  const readings = history.flatMap(reading => {
    if (reading.distance_cm == null) return [];

    const time = reading.timestamp_ms != null
      ? Number(reading.timestamp_ms)
      : Date.parse(reading.timestamp);
    const waterHeight = calculateWaterHeight(Number(reading.distance_cm), calibratedDistance);
    return Number.isFinite(time) && Number.isFinite(waterHeight)
      ? [{ time, waterHeight }]
      : [];
  }).sort((a, b) => a.time - b.time);

  if (!readings.length) {
    const message = calibratedDistance == null
      ? 'Calibrate node to see water height history.'
      : 'No height history yet.';
    return `<div class="chart-empty">${message}</div>`;
  }

  const width = 520;
  const height = 180;
  const plot = { left: 70, right: width - 14, top: 14, bottom: height - 38 };
  const firstTime = readings[0].time;
  const lastTime = readings[readings.length - 1].time;
  const timeRange = lastTime - firstTime;
  const maxWaterHeight = Math.max(...readings.map(reading => reading.waterHeight));
  const heightScale = maxWaterHeight || 1;
  const points = readings.map(reading => {
    const x = timeRange === 0
      ? (plot.left + plot.right) / 2
      : plot.left + ((reading.time - firstTime) / timeRange) * (plot.right - plot.left);
    const y = plot.bottom - (reading.waterHeight / heightScale) * (plot.bottom - plot.top);
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  }).join(' ');
  const firstTimeLabel = new Date(firstTime).toLocaleTimeString([], {
    hour: 'numeric',
    minute: '2-digit',
  });
  const lastTimeLabel = new Date(lastTime).toLocaleTimeString([], {
    hour: 'numeric',
    minute: '2-digit',
  });
  const timeLabels = firstTime === lastTime
    ? `<text class="chart-axis-value" x="${(plot.left + plot.right) / 2}" y="${plot.bottom + 16}" text-anchor="middle">${firstTimeLabel}</text>`
    : `<text class="chart-axis-value" x="${plot.left}" y="${plot.bottom + 16}">${firstTimeLabel}</text>
       <text class="chart-axis-value chart-axis-value-end" x="${plot.right}" y="${plot.bottom + 16}">${lastTimeLabel}</text>`;

  return `<svg class="history-chart" viewBox="0 0 ${width} ${height}" role="img" aria-label="Water height over time">
    <line class="chart-axis" x1="${plot.left}" y1="${plot.top}" x2="${plot.left}" y2="${plot.bottom}"></line>
    <line class="chart-axis" x1="${plot.left}" y1="${plot.bottom}" x2="${plot.right}" y2="${plot.bottom}"></line>
    <polyline class="chart-line" points="${points}"></polyline>
    <text class="chart-axis-value chart-axis-value-end" x="${plot.left - 6}" y="${plot.top + 3}">Max ${formatValue(maxWaterHeight, ' cm')}</text>
    <text class="chart-axis-value chart-axis-value-end" x="${plot.left - 6}" y="${plot.bottom + 3}">0 cm</text>
    ${timeLabels}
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
      <div class="chart-wrap">${buildChart(histories[node.node_id] || [], node.calibrated_distance_cm)}</div>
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
