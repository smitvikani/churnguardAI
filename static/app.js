/* 1. 3D Glossy Pastel Spheres + Constellation Dots (Three.js) */
(function init3DPastelStage() {
    const container = document.getElementById("bg-3d-stage");
    if (!container || typeof THREE === "undefined") return;

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(50, window.innerWidth / window.innerHeight, 0.1, 1000);
    camera.position.z = 20;

    const renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true });
    renderer.setSize(window.innerWidth, window.innerHeight);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    container.appendChild(renderer.domElement);

    const keyLight = new THREE.DirectionalLight(0xffffff, 2.0);
    keyLight.position.set(8, 14, 12);
    scene.add(keyLight);
    scene.add(new THREE.AmbientLight(0xffffff, 0.75));

    const group = new THREE.Group();
    scene.add(group);

    const sphereSpecs = [
        { r: 2.3, x: -11, y: -3.5, z: -2, c: 0xc7d9ff },
        { r: 1.5, x: 10.5, y: 5.5, z: -3, c: 0xbfe8ff },
        { r: 0.95, x: -0.8, y: 7.2, z: -2, c: 0xd1e3ff },
        { r: 1.2, x: 9.5, y: -5.5, z: -4, c: 0xc4f5ec },
        { r: 0.75, x: -8.5, y: 6.2, z: -5, c: 0xd8d4ff },
    ];

    const spheres = sphereSpecs.map((s) => {
        const mesh = new THREE.Mesh(
            new THREE.SphereGeometry(s.r, 48, 48),
            new THREE.MeshPhysicalMaterial({ color: s.c, roughness: 0.14, metalness: 0.05, clearcoat: 0.9, transparent: true, opacity: 0.88 })
        );
        mesh.position.set(s.x, s.y, s.z);
        mesh.userData = { baseY: s.y, phase: Math.random() * 6.28 };
        group.add(mesh);
        return mesh;
    });

    let mx = 0, my = 0;
    window.addEventListener("mousemove", (e) => {
        mx = (e.clientX / window.innerWidth - 0.5) * 1.4;
        my = (e.clientY / window.innerHeight - 0.5) * 1.4;
    });

    window.addEventListener("resize", () => {
        camera.aspect = window.innerWidth / window.innerHeight;
        camera.updateProjectionMatrix();
        renderer.setSize(window.innerWidth, window.innerHeight);
    });

    let t = 0;
    function animate() {
        requestAnimationFrame(animate);
        t += 0.015;
        group.position.x += (mx - group.position.x) * 0.04;
        group.position.y += (-my - group.position.y) * 0.04;
        spheres.forEach((s) => { s.position.y = s.userData.baseY + Math.sin(t + s.userData.phase) * 0.45; });
        renderer.render(scene, camera);
    }
    animate();
})();

/* 2. 3D Tilt Effect */
document.querySelectorAll(".tilt-3d").forEach((card) => {
    card.addEventListener("mousemove", (e) => {
        const r = card.getBoundingClientRect();
        const rx = ((e.clientY - r.top - r.height / 2) / (r.height / 2)) * -3.5;
        const ry = ((e.clientX - r.left - r.width / 2) / (r.width / 2)) * 3.5;
        card.style.transform = `perspective(900px) rotateX(${rx}deg) rotateY(${ry}deg) translateZ(5px)`;
    });
    card.addEventListener("mouseleave", () => {
        card.style.transform = "perspective(900px) rotateX(0deg) rotateY(0deg) translateZ(0px)";
    });
});

/* 3. API Helper */
async function apiCall(url, data = null, method = "GET") {
    const opts = {
        method,
        headers: { "Content-Type": "application/json", "X-CSRF-Token": window.CSRF_TOKEN || "" },
        credentials: "same-origin",
    };
    if (data !== null) opts.body = JSON.stringify(data);
    const res = await fetch(url, opts);
    const json = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(json.detail || "Action failed");
    return json;
}

function showMsg(el, text, ok = false) {
    if (!el) return;
    el.textContent = text;
    el.style.color = ok ? "#059669" : "#e11d48";
}

/* 4. Auth & Sync */
const loginForm = document.getElementById("loginForm");
if (loginForm) {
    loginForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const msg = document.getElementById("authMessage");
        try {
            const res = await apiCall("/api/login", Object.fromEntries(new FormData(loginForm).entries()), "POST");
            showMsg(msg, "Logged in! Redirecting...", true);
            window.location.href = res.redirect;
        } catch (err) { showMsg(msg, err.message); }
    });
}

const registerForm = document.getElementById("registerForm");
if (registerForm) {
    registerForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const msg = document.getElementById("authMessage");
        try {
            const res = await apiCall("/api/register", Object.fromEntries(new FormData(registerForm).entries()), "POST");
            showMsg(msg, "Account created! Redirecting...", true);
            setTimeout(() => (window.location.href = res.redirect), 700);
        } catch (err) { showMsg(msg, err.message); }
    });
}

const logoutBtn = document.getElementById("logoutBtn");
if (logoutBtn) {
    logoutBtn.addEventListener("click", async () => {
        const res = await apiCall("/api/logout", {}, "POST");
        window.location.href = res.redirect;
    });
}

const resyncBtn = document.getElementById("resyncDataBtn");
if (resyncBtn) {
    resyncBtn.addEventListener("click", async () => {
        resyncBtn.disabled = true;
        resyncBtn.textContent = "Syncing...";
        try {
            await apiCall("/api/sync-data-folder", {}, "POST");
            window.location.reload();
        } catch (err) { alert(err.message); resyncBtn.disabled = false; }
    });
}

/* 5. Predict Page Presets & Live Scoring */
const PRESETS = {
    loyal: {
        customer_ref: "1171-TYKUR", gender: "Male", SeniorCitizen: "0", Partner: "Yes", Dependents: "Yes",
        tenure: 58, PhoneService: "Yes", MultipleLines: "Yes", InternetService: "DSL",
        OnlineSecurity: "Yes", OnlineBackup: "Yes", DeviceProtection: "Yes", TechSupport: "Yes",
        StreamingTV: "No", StreamingMovies: "No", Contract: "Two year", PaperlessBilling: "No",
        PaymentMethod: "Bank transfer (automatic)", MonthlyCharges: 54.65, TotalCharges: 3180.4,
    },
    churn_risk: {
        customer_ref: "7660-HDPJV", gender: "Female", SeniorCitizen: "0", Partner: "No", Dependents: "No",
        tenure: 1, PhoneService: "Yes", MultipleLines: "No", InternetService: "Fiber optic",
        OnlineSecurity: "No", OnlineBackup: "No", DeviceProtection: "No", TechSupport: "No",
        StreamingTV: "No", StreamingMovies: "No", Contract: "Month-to-month", PaperlessBilling: "Yes",
        PaymentMethod: "Electronic check", MonthlyCharges: 89.2, TotalCharges: 89.2,
    },
};

document.querySelectorAll("[data-fill-preset]").forEach((btn) => {
    btn.addEventListener("click", () => {
        const p = PRESETS[btn.dataset.fillPreset];
        if (!p) return;
        Object.entries(p).forEach(([k, v]) => {
            const el = document.getElementById(k);
            if (el) el.value = v;
        });
    });
});

let currentRecordId = null;
const churnForm = document.getElementById("churnPredictionForm");
if (churnForm) {
    churnForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const fd = new FormData(churnForm);
        const customer_ref = fd.get("customer_ref") || "MANUAL-ENTRY";
        const features = {};
        for (const [k, v] of fd.entries()) {
            if (k === "customer_ref") continue;
            if (k === "SeniorCitizen" || k === "tenure") features[k] = parseInt(v, 10);
            else if (k === "MonthlyCharges" || k === "TotalCharges") features[k] = parseFloat(v);
            else features[k] = String(v);
        }
        const msg = document.getElementById("predictionMessage");
        try {
            const res = await apiCall("/api/predict", { customer_ref, features }, "POST");
            currentRecordId = res.record_id;
            const predEl = document.getElementById("resultPrediction");
            predEl.textContent = res.prediction;
            predEl.style.color = res.predicted_class === 1 ? "#f45b69" : "#0d9488";
            document.getElementById("resultScore").textContent = res.churn_probability.toFixed(1) + "%";
            document.getElementById("resultRevRisk").textContent = "$" + res.monthly_at_risk.toFixed(0) + "/mo";
            document.getElementById("resultRecommendation").textContent = res.recommendation;
            document.getElementById("resultLink").href = "/customers/" + res.record_id;
            document.getElementById("predictionResult").hidden = false;
            showMsg(msg, "Scored & saved!", true);
        } catch (err) { showMsg(msg, err.message); }
    });
}

async function updateCaseStatus(id, status, fbEl) {
    try {
        await apiCall(`/api/customers/${id}/status`, { case_status: status }, "PATCH");
        showMsg(fbEl, `Status updated to "${status}"`, true);
    } catch (err) { showMsg(fbEl, err.message); }
}

const btnTakeAction = document.getElementById("btnTakeAction");
if (btnTakeAction) btnTakeAction.addEventListener("click", () => {
    if (currentRecordId) updateCaseStatus(currentRecordId, "Action Taken (Retention Offer)", document.getElementById("decisionFeedback"));
});

const btnWatchManually = document.getElementById("btnWatchManually");
if (btnWatchManually) btnWatchManually.addEventListener("click", () => {
    if (currentRecordId) updateCaseStatus(currentRecordId, "Manual Watchlist", document.getElementById("decisionFeedback"));
});

/* 6. Constellation Hover, Dashboard Pills & Playbook Ledger Search */
const tip = document.getElementById("bubbleTooltip");
document.querySelectorAll(".c-bubble").forEach((b) => {
    b.addEventListener("mouseenter", () => { if (tip) tip.textContent = b.dataset.info; });
});

document.querySelectorAll("[data-filter]").forEach((btn) => {
    btn.addEventListener("click", () => {
        document.querySelectorAll("[data-filter]").forEach((x) => x.classList.remove("active"));
        btn.classList.add("active");
        const f = btn.dataset.filter;
        document.querySelectorAll(".risk-row").forEach((row) => {
            row.style.display = f === "all" || row.dataset.risk === f ? "" : "none";
        });
    });
});

const searchInput = document.getElementById("transactionSearch");
const riskSelect = document.getElementById("riskFilter");
function filterLedger() {
    const q = searchInput ? searchInput.value.toLowerCase() : "";
    const r = riskSelect ? riskSelect.value.toLowerCase() : "";
    document.querySelectorAll(".transaction-row").forEach((row) => {
        const okText = row.textContent.toLowerCase().includes(q);
        const okRisk = !r || row.dataset.risk === r;
        row.style.display = okText && okRisk ? "" : "none";
    });
}
if (searchInput) searchInput.addEventListener("input", filterLedger);
if (riskSelect) riskSelect.addEventListener("change", filterLedger);

/* 7. Dashboard Charts */
function initRetainlyCharts(data) {
    if (typeof Chart === "undefined" || !data) return;

    const mixEl = document.getElementById("riskMixChart");
    if (mixEl) {
        new Chart(mixEl, {
            type: "doughnut",
            data: {
                labels: ["High", "Medium", "Low"],
                datasets: [{ data: data.risk_split || [1, 1, 1], backgroundColor: ["#f45b69", "#f59e0b", "#14b8a6"], borderWidth: 0 }],
            },
            options: { responsive: true, maintainAspectRatio: false, cutout: "66%", plugins: { legend: { display: false } } },
        });
    }

    const trendEl = document.getElementById("healthTrendChart");
    if (trendEl) {
        new Chart(trendEl, {
            type: "line",
            data: {
                labels: data.contracts || ["Month-to-month", "One year", "Two year"],
                datasets: [{
                    label: "Monthly Revenue at Risk ($)",
                    data: data.at_risk_mrr || [0, 0, 0],
                    borderColor: "#5b6ef5",
                    backgroundColor: "rgba(91, 110, 245, 0.12)",
                    borderWidth: 3.5,
                    tension: 0.25,
                    fill: true,
                    pointRadius: 4,
                }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: { legend: { display: false } },
                scales: { x: { grid: { display: false } }, y: { beginAtZero: true, grid: { color: "rgba(148,163,184,0.14)" } } },
            },
        });
    }
}

/* =====================================================
   CUSTOMERS SPLIT-VIEW INSPECTOR & 8-WEEK SPARKLINE
===================================================== */
(function initCustomerMasterDetail() {
    const rows = document.querySelectorAll(".cust-select-row");
    const sparkCanvas = document.getElementById("custHealthSparkline");
    if (!rows.length || !sparkCanvas) return;

    let sparkChart = null;

    function renderSparkline(healthScore, riskLower) {
        if (typeof Chart === "undefined") return;
        const color = riskLower === "high" ? "#f45b69" : riskLower === "medium" ? "#f59e0b" : "#10b981";
        const base = Number(healthScore) || 50;
        const points = [
            Math.min(98, base + 12),
            Math.min(98, base + 9),
            Math.min(98, base + 10),
            Math.min(98, base + 6),
            Math.min(98, base + 7),
            Math.min(98, base + 3),
            Math.min(98, base + 2),
            base,
        ];

        if (sparkChart) sparkChart.destroy();
        sparkChart = new Chart(sparkCanvas, {
            type: "line",
            data: {
                labels: ["W1", "W2", "W3", "W4", "W5", "W6", "W7", "W8"],
                datasets: [{
                    data: points,
                    borderColor: color,
                    borderWidth: 3.5,
                    tension: 0.35,
                    pointRadius: 0,
                    fill: false,
                }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: { legend: { display: false }, tooltip: { enabled: true } },
                scales: {
                    x: { display: false },
                    y: { display: false, min: 0, max: 100 },
                },
            },
        });
    }

    function selectRow(row) {
        rows.forEach((r) => r.classList.remove("active"));
        row.classList.add("active");

        const d = row.dataset;
        document.getElementById("detRef").textContent = d.ref;
        const badge = document.getElementById("detRiskBadge");
        badge.textContent = d.risk + " risk";
        badge.className = `risk-tag tag-${d.riskLower} mb-3`;

        document.getElementById("detPlanLine").innerHTML = `${d.contract} · <span id="detStatusText">${d.status}</span>`;
        document.getElementById("detAnnual").textContent = d.annual;
        document.getElementById("detMonthly").textContent = `${d.monthly} · Churn risk: ${d.prob}`;
        document.getElementById("detRec").textContent = d.rec;
        document.getElementById("detFullLink").href = `/customers/${d.id}`;

        const offerBtn = document.getElementById("quickApplyOfferBtn");
        if (offerBtn) offerBtn.dataset.recordId = d.id;
        const msg = document.getElementById("quickOfferMsg");
        if (msg) msg.textContent = "";

        renderSparkline(d.health, d.riskLower);
    }

    rows.forEach((row) => row.addEventListener("click", () => selectRow(row)));
    selectRow(rows[0]);

    // Search & Risk Filter
    const searchInp = document.getElementById("custSearchInput");
    const riskSel = document.getElementById("custRiskSelect");
    function filterCustList() {
        const q = searchInp ? searchInp.value.toLowerCase() : "";
        const r = riskSel ? riskSel.value.toLowerCase() : "";
        rows.forEach((row) => {
            const matchText = row.textContent.toLowerCase().includes(q);
            const matchRisk = !r || row.dataset.riskLower === r;
            row.style.display = matchText && matchRisk ? "" : "none";
        });
    }
    if (searchInp) searchInp.addEventListener("input", filterCustList);
    if (riskSel) riskSel.addEventListener("change", filterCustList);

    // Quick Apply Retention Offer button
    const offerBtn = document.getElementById("quickApplyOfferBtn");
    if (offerBtn) {
        offerBtn.addEventListener("click", async () => {
            const id = offerBtn.dataset.recordId;
            const msg = document.getElementById("quickOfferMsg");
            try {
                await apiCall(`/api/customers/${id}/status`, { case_status: "Action Taken (Retention Offer)" }, "PATCH");
                const st = document.getElementById("detStatusText");
                if (st) st.textContent = "Action Taken (Retention Offer)";
                showMsg(msg, "Retention offer applied & saved!", true);
            } catch (err) {
                showMsg(msg, err.message);
            }
        });
    }
})();

/* =====================================================
   PREDICT GAUGE + CUSTOMERS STATUS CHIPS + COPY OFFER
===================================================== */
// Update circular gauge & net saved when prediction completes
const origScoreEl = document.getElementById("resultScore");
if (origScoreEl) {
    const observer = new MutationObserver(() => {
        const pct = parseFloat(origScoreEl.textContent) || 0;
        const ring = document.getElementById("gaugeProgressRing");
        if (ring) {
            const offset = 264 - (264 * Math.min(100, Math.max(0, pct))) / 100;
            ring.style.strokeDashoffset = offset;
            ring.style.stroke = pct >= 70 ? "#f45b69" : pct >= 35 ? "#f59e0b" : "#10b981";
        }
        const revEl = document.getElementById("resultRevRisk");
        const netEl = document.getElementById("resultNetSaved");
        if (revEl && netEl) {
            const mo = parseFloat(revEl.textContent.replace(/[^0-9.]/g, "")) || 0;
            netEl.textContent = "$" + Math.round(mo * 12 * 0.85).toLocaleString() + "/yr";
        }
    });
    observer.observe(origScoreEl, { childList: true, characterData: true, subtree: true });
}

// Customers Page: Status Filter Chips + Watchlist + Copy Offer
let activeStatusFilter = "";
document.querySelectorAll("[data-status-filter]").forEach((btn) => {
    btn.addEventListener("click", () => {
        document.querySelectorAll("[data-status-filter]").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        activeStatusFilter = btn.dataset.statusFilter;
        document.querySelectorAll(".cust-select-row").forEach((row) => {
            const ok = !activeStatusFilter || (row.dataset.statusLower || "").includes(activeStatusFilter);
            row.style.display = ok ? "" : "none";
        });
    });
});

const quickWatchBtn = document.getElementById("quickWatchBtn");
if (quickWatchBtn) {
    quickWatchBtn.addEventListener("click", async () => {
        const offerBtn = document.getElementById("quickApplyOfferBtn");
        const id = offerBtn ? offerBtn.dataset.recordId : quickWatchBtn.dataset.recordId;
        const msg = document.getElementById("quickOfferMsg");
        try {
            await apiCall(`/api/customers/${id}/status`, { case_status: "Manual Watchlist" }, "PATCH");
            const st = document.getElementById("detStatusText");
            if (st) st.textContent = "Manual Watchlist";
            showMsg(msg, "Added to Manual Watchlist!", true);
        } catch (err) { showMsg(msg, err.message); }
    });
}

const copyOutreachBtn = document.getElementById("copyOutreachBtn");
if (copyOutreachBtn) {
    copyOutreachBtn.addEventListener("click", () => {
        const ref = document.getElementById("detRef")?.textContent || "Subscriber";
        const rec = document.getElementById("detRec")?.textContent || "";
        const text = `Hi ${ref}, we value your subscription! Based on your account, we'd like to offer: ${rec}`;
        navigator.clipboard?.writeText(text);
        const msg = document.getElementById("quickOfferMsg");
        showMsg(msg, "Retention offer message copied to clipboard!", true);
    });
}