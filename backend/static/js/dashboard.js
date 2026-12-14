async function apiRequest(url, options = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (res.status === 401) {
    window.location.href = "/login";
    throw new Error("Unauthorized");
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.error || `HTTP ${res.status}`);
  }
  return data;
}

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = text ?? "";
  return div.innerHTML;
}

function updateToggleTile(btn, labelEl, active, isDanger = false) {
  btn.dataset.state = active ? "1" : "0";
  btn.classList.remove("active", "danger-active");
  if (active) {
    btn.classList.add(isDanger ? "danger-active" : "active");
  }
  labelEl.textContent = active ? "ON" : "OFF";
}

function statusTag(statusText) {
  const text = String(statusText || "");
  if (text.toUpperCase().includes("SIMULATED")) {
    return `<span class="tag tag-warn">${escapeHtml(text)}</span>`;
  }
  if (text.toUpperCase().includes("FAILED")) {
    return `<span class="tag tag-alert">${escapeHtml(text)}</span>`;
  }
  return `<span class="tag tag-ok">${escapeHtml(text)}</span>`;
}

function renderDashboard(data) {
  const state = data.device_state || {};
  const stats = data.stats || {};

  // KPIs
  document.getElementById("kpiTotalAlerts").textContent = stats.total_alerts ?? 0;
  document.getElementById("kpiUnreadAlerts").textContent = stats.unacknowledged_alerts ?? 0;
  document.getElementById("kpiFenceTriggers").textContent = stats.fence_triggers ?? 0;
  document.getElementById("kpiSmsSent").textContent = `${stats.sms_sent ?? 0} / ${stats.sms_simulated ?? 0}`;

  // Armed pill
  const armed = Boolean(state.system_armed);
  const armedPill = document.getElementById("armedPill");
  armedPill.textContent = armed ? "SYSTEM ARMED" : "SYSTEM DISARMED";
  armedPill.className = `status-pill ${armed ? "armed" : "disarmed"}`;

  // LCD Preview
  document.getElementById("lcdLine1").textContent = state.lcd_line1 || "System Active";
  document.getElementById("lcdLine2").textContent = state.lcd_line2 || "Monitoring Field";

  // Control tiles
  const armBtn = document.getElementById("btnToggleArm");
  armBtn.dataset.state = armed ? "1" : "0";
  armBtn.classList.toggle("active", armed);
  document.getElementById("lblArmed").textContent = armed ? "ARMED" : "DISARMED";

  updateToggleTile(
    document.getElementById("btnToggleHorn"),
    document.getElementById("lblHorn"),
    Boolean(state.horn_active),
    true
  );
  updateToggleTile(
    document.getElementById("btnToggleFence"),
    document.getElementById("lblFence"),
    Boolean(state.electric_fence_active),
    true
  );
  updateToggleTile(
    document.getElementById("btnToggleLight"),
    document.getElementById("lblLight"),
    Boolean(state.deterrent_light_active),
    false
  );

  // Heartbeats
  document.getElementById("hbPi").textContent = state.last_pi_heartbeat || "No signal yet";
  document.getElementById("hbEsp32").textContent = state.last_esp32_heartbeat || "No signal yet";

  // Species breakdown
  const breakdownEl = document.getElementById("speciesBreakdown");
  const breakdown = stats.animal_breakdown || [];
  if (breakdown.length === 0) {
    breakdownEl.innerHTML = '<span class="muted">No detections recorded yet.</span>';
  } else {
    breakdownEl.innerHTML = breakdown
      .map(
        (item) =>
          `<span class="species-chip">${escapeHtml(item.label)}: <strong>${item.count}</strong></span>`
      )
      .join("");
  }

  // Alerts table
  const alertsBody = document.getElementById("alertsBody");
  const alerts = data.alerts || [];
  if (alerts.length === 0) {
    alertsBody.innerHTML =
      '<tr><td colspan="8" class="muted center">No wildlife intrusions detected yet.</td></tr>';
  } else {
    alertsBody.innerHTML = alerts
      .map((a) => {
        const conf = a.confidence ? `${Math.round(a.confidence * 100)}%` : "—";
        const dist = a.distance_cm != null ? `${Math.round(a.distance_cm)} cm` : "—";
        const snap = a.image_filename
          ? `<a href="/captures/${encodeURIComponent(a.image_filename)}" target="_blank">
               <img class="snapshot-thumb" src="/captures/${encodeURIComponent(a.image_filename)}" alt="capture" />
             </a>`
          : '<span class="muted">—</span>';
        const ackBtn = a.acknowledged
          ? '<span class="tag tag-ok">Ack</span>'
          : `<button class="btn btn-success btn-sm" onclick="ackAlert(${a.id})">Acknowledge</button>`;
        return `
          <tr>
            <td>${escapeHtml(a.timestamp)}</td>
            <td><strong>${escapeHtml(a.animal_type)}</strong></td>
            <td><span class="tag tag-info">${escapeHtml(a.source)}</span></td>
            <td>${conf} / ${dist}</td>
            <td><span class="tag tag-alert">${escapeHtml(a.deterrent_triggered)}</span></td>
            <td>${escapeHtml(a.sms_status)}</td>
            <td>${snap}</td>
            <td>${ackBtn}</td>
          </tr>
        `;
      })
      .join("");
  }

  // Sensor logs table
  const sensorsBody = document.getElementById("sensorsBody");
  const sensors = data.sensor_logs || [];
  if (sensors.length === 0) {
    sensorsBody.innerHTML =
      '<tr><td colspan="5" class="muted center">Waiting for ESP32 telemetry...</td></tr>';
  } else {
    sensorsBody.innerHTML = sensors
      .map(
        (s) => `
          <tr>
            <td>${escapeHtml(s.timestamp)}</td>
            <td>${escapeHtml(s.node_id)}</td>
            <td>${s.pir_motion ? '<span class="tag tag-alert">MOTION</span>' : '<span class="tag tag-ok">CLEAR</span>'}</td>
            <td>${s.distance_cm != null ? `${Math.round(s.distance_cm)} cm` : "—"}</td>
            <td>${s.battery_voltage != null ? `${s.battery_voltage}V` : "—"} ${s.solar_charging ? "☀️" : ""}</td>
          </tr>
        `
      )
      .join("");
  }

  // SMS logs table
  const smsBody = document.getElementById("smsBody");
  const smsLogs = data.sms_logs || [];
  if (smsLogs.length === 0) {
    smsBody.innerHTML =
      '<tr><td colspan="5" class="muted center">No alerts dispatched yet.</td></tr>';
  } else {
    smsBody.innerHTML = smsLogs
      .map(
        (m) => `
          <tr>
            <td>${escapeHtml(m.timestamp)}</td>
            <td><span class="tag tag-info">${escapeHtml(m.channel)}</span></td>
            <td>${escapeHtml(m.recipient)}</td>
            <td>${escapeHtml(m.message)}</td>
            <td>${statusTag(m.status)}</td>
          </tr>
        `
      )
      .join("");
  }
}

async function refreshDashboard() {
  try {
    const data = await apiRequest("/api/dashboard");
    renderDashboard(data);
  } catch (err) {
    console.error("Dashboard refresh failed:", err);
  }
}

async function sendControl(payload) {
  try {
    await apiRequest("/api/control", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    await refreshDashboard();
  } catch (err) {
    alert(err.message);
  }
}

async function ackAlert(id) {
  await apiRequest(`/api/alerts/${id}/acknowledge`, { method: "POST" });
  await refreshDashboard();
}

document.getElementById("btnToggleArm").addEventListener("click", (e) => {
  const current = e.currentTarget.dataset.state === "1";
  sendControl({ system_armed: !current });
});

document.getElementById("btnToggleHorn").addEventListener("click", (e) => {
  const current = e.currentTarget.dataset.state === "1";
  sendControl({ horn_active: !current });
});

document.getElementById("btnToggleFence").addEventListener("click", (e) => {
  const current = e.currentTarget.dataset.state === "1";
  sendControl({ electric_fence_active: !current });
});

document.getElementById("btnToggleLight").addEventListener("click", (e) => {
  const current = e.currentTarget.dataset.state === "1";
  sendControl({ deterrent_light_active: !current });
});

document.getElementById("btnClearDeterrents").addEventListener("click", () => {
  sendControl({ clear_deterrents: true });
});

document.getElementById("btnAckAll").addEventListener("click", () => {
  sendControl({ acknowledge_all: true });
});

document.querySelectorAll(".sim-btn").forEach((btn) => {
  btn.addEventListener("click", async () => {
    const animal = btn.dataset.animal;
    const distance = Number(btn.dataset.dist || 90);
    await apiRequest("/api/simulate", {
      method: "POST",
      body: JSON.stringify({ animal, distance_cm: distance }),
    });
    await refreshDashboard();
  });
});

refreshDashboard();
setInterval(refreshDashboard, 2500);
