/* Abuja Campus Connect — Tickets page: my tickets + organiser sales */
const fmtDate = (iso) => (iso ? new Date(iso).toLocaleDateString("en-NG", { day: "numeric", month: "short", year: "numeric" }) : "");

function switchTab(name) {
  document.querySelectorAll("#ticketTabs .tab").forEach((t) => t.classList.toggle("active", t.dataset.tab === name));
  document.getElementById("tab-mine").hidden = name !== "mine";
  document.getElementById("tab-sales").hidden = name !== "sales";
  history.replaceState(null, "", name === "sales" ? "#sales" : location.pathname + location.search);
}
document.querySelectorAll("#ticketTabs .tab").forEach((t) => t.addEventListener("click", () => switchTab(t.dataset.tab)));

async function loadMine() {
  const box = document.getElementById("ticketList");
  try {
    const d = await (await fetch("/api/tickets/mine")).json();
    const items = d.tickets || [];
    document.getElementById("mineCount").textContent = items.length || "";
    box.innerHTML = items.length ? items.map((t) => `
      <a class="ticket-row ${t.checked_in_at ? "used" : ""}" href="/tickets/${esc(t.code)}">
        <span class="ticket-row-icon" aria-hidden="true">🎟</span>
        <span class="ticket-row-main">
          <strong>${esc(t.title)}</strong>
          <span>${esc(t.date)} · ${esc(t.location)}</span>
        </span>
        <span class="ticket-row-side">
          <strong>${esc(t.amount_label)}</strong>
          <span class="status-pill ${t.checked_in_at ? "used" : "valid"}">${t.checked_in_at ? "Used" : "Valid"}</span>
        </span>
      </a>`).join("") : `<div class="empty"><strong>No tickets yet</strong><p>Paid events on the <a class="link-btn" href="/dashboard">dashboard</a> show a “Get ticket” button. Your QR tickets land here.</p></div>`;
  } catch { box.innerHTML = `<div class="empty"><strong>You're offline</strong><p>Reconnect to load your tickets securely.</p></div>`; }
}

async function loadSales() {
  const d = await (await fetch("/api/tickets/sales")).json();
  const events = d.events || [];
  const sold = events.reduce((a, e) => a + e.sold, 0);
  const checked = events.reduce((a, e) => a + e.checked_in, 0);
  document.getElementById("salesCount").textContent = sold || "";
  document.getElementById("salesKpis").innerHTML = events.length ? `
    <div class="kpi"><span>Revenue</span><strong>${esc(d.total_label)}</strong><small>${d.mode === "demo" ? "Test mode" : "Paystack · live"}</small></div>
    <div class="kpi"><span>Tickets sold</span><strong>${sold}</strong><small>${events.length} ticketed event${events.length === 1 ? "" : "s"}</small></div>
    <div class="kpi"><span>Checked in</span><strong>${checked}</strong><small>${sold ? Math.round((checked / sold) * 100) : 0}% attendance</small></div>` : "";
  document.getElementById("salesList").innerHTML = events.length ? events.map((e) => {
    const pct = e.capacity ? Math.min(100, Math.round((e.sold / e.capacity) * 100)) : 0;
    return `
    <section class="lb-card sales-card">
      <div class="lb-head">
        <div><h3>${esc(e.title)}</h3><span class="muted-note">${esc(e.date)} · ₦${Number(e.price).toLocaleString("en-NG")} per ticket</span></div>
        <strong class="sales-rev">${esc(e.revenue_label)}</strong>
      </div>
      <div class="sales-meter">
        <div class="xp-bar"><span style="width:${e.capacity ? pct : Math.min(100, e.sold * 5)}%"></span></div>
        <span>${e.sold}${e.capacity ? " / " + e.capacity : ""} sold · ${e.checked_in} checked in</span>
      </div>
      ${e.buyers.length ? `<div class="table-wrap"><table class="admin-table">
        <thead><tr><th>Attendee</th><th>University</th><th>Paid</th><th>Status</th><th></th></tr></thead>
        <tbody>${e.buyers.map((b) => `<tr>
          <td><a href="/profile/${b.user_id}">${esc(b.name)}</a></td>
          <td>${esc(b.university || "—")}</td>
          <td>${fmtDate(b.paid_at)}</td>
          <td><span class="status-pill ${b.checked_in_at ? "used" : "valid"}">${b.checked_in_at ? "Checked in" : "Not yet"}</span></td>
          <td><a class="link-btn" href="/tickets/${esc(b.code)}">Open</a></td></tr>`).join("")}</tbody></table></div>`
        : `<p class="muted-note">No sales yet. Share the event so students can find it.</p>`}
    </section>`;
  }).join("") : `<div class="empty"><strong>No ticketed events</strong><p>Publish an event with a ticket price on the <a class="link-btn" href="/dashboard">dashboard</a> to sell tickets. Sales and check-ins appear here.</p></div>`;
}

loadMine();
loadSales();
if (location.hash === "#sales") switchTab("sales");
