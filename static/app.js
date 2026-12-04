/* =====================================================
   CHURNGUARD AI v4 — 3D WIREFRAME GLOBE & RETENTION ENGINE
===================================================== */

(function init3DCyberGlobe() {
    const canvas = document.getElementById("bg-3d-canvas");
    if (!canvas || typeof THREE === "undefined") return;

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(50, window.innerWidth / window.innerHeight, 0.1, 1000);
    camera.position.z = 34;

    const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true });
    renderer.setSize(window.innerWidth, window.innerHeight);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));

    const globeGroup = new THREE.Group();
    scene.add(globeGroup);

    // 3D Wireframe Subscriber Sphere (Cyan)
    const sphereGeo = new THREE.IcosahedronGeometry(11, 2);
    const sphereMat = new THREE.MeshBasicMaterial({
        color: 0x06b6d4,
        wireframe: true,
        transparent: true,
        opacity: 0.16,
    });
    const globe = new THREE.Mesh(sphereGeo, sphereMat);
    globeGroup.add(globe);

    // Outer Amber Revenue Orbit Ring
    const orbitGeo = new THREE.TorusGeometry(15.5, 0.05, 16, 140);
    const orbitMat = new THREE.MeshBasicMaterial({
        color: 0xf59e0b,
        transparent: true,
        opacity: 0.28,
    });
    const orbitRing = new THREE.Mesh(orbitGeo, orbitMat);
    orbitRing.rotation.x = Math.PI / 2.7;
    globeGroup.add(orbitRing);

    // Floating Telemetry Particles
    const count = 160;
    const positions = new Float32Array(count * 3);
    for (let i = 0; i < count * 3; i += 3) {
        positions[i] = (Math.random() - 0.5) * 90;
        positions[i + 1] = (Math.random() - 0.5) * 55;
        positions[i + 2] = (Math.random() - 0.5) * 40;
    }
    const pGeo = new THREE.BufferGeometry();
    pGeo.setAttribute("position", new THREE.BufferAttribute(positions, 3));
    const pMat = new THREE.PointsMaterial({ color: 0x22d3ee, size: 0.28, transparent: true, opacity: 0.55 });
    const particles = new THREE.Points(pGeo, pMat);
    scene.add(particles);

    let mx = 0, my = 0;
    window.addEventListener("mousemove", (e) => {
        mx = (e.clientX / window.innerWidth - 0.5) * 2;
        my = (e.clientY / window.innerHeight - 0.5) * 2;
    });

    window.addEventListener("resize", () => {
        camera.aspect = window.innerWidth / window.innerHeight;
        camera.updateProjectionMatrix();
        renderer.setSize(window.innerWidth, window.innerHeight);
    });

    function animate() {
        requestAnimationFrame(animate);
        globe.rotation.y += 0.0025;
        globe.rotation.x += 0.001;
        orbitRing.rotation.z -= 0.004;
        particles.rotation.y += 0.0007;

        globeGroup.rotation.y += (mx * 0.25 - globeGroup.rotation.y) * 0.05;
        globeGroup.rotation.x += (my * 0.2 - globeGroup.rotation.x) * 0.05;
        renderer.render(scene, camera);
    }
    animate();
})();

// 3D Tilt on Cyber Cards
document.querySelectorAll(".tilt-3d").forEach((card) => {
    card.addEventListener("mousemove", (e) => {
        const rect = card.getBoundingClientRect();
        const rx = ((e.clientY - rect.top - rect.height / 2) / (rect.height / 2)) * -3.5;
        const ry = ((e.clientX - rect.left - rect.width / 2) / (rect.width / 2)) * 3.5;
        card.style.transform = `perspective(1000px) rotateX(${rx}deg) rotateY(${ry}deg) translateZ(5px)`;
    });
    card.addEventListener("mouseleave", () => {
        card.style.transform = "perspective(1000px) rotateX(0deg) rotateY(0deg) translateZ(0px)";
    });
});

async function apiCall(url, data = null, method = "GET") {
    const opts = {
        method,
        headers: {
            "Content-Type": "application/json",
            "X-CSRF-Token": window.CSRF_TOKEN || "",
        },
        credentials: "same-origin",
    };
    if (data !== null) opts.body = JSON.stringify(data);
    const res = await fetch(url, opts);
    const json = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(json.detail || "Action failed");
    return json;
}

function setMsg(el, text, ok = false) {
    if (!el) return;
    el.textContent = text;
    el.style.color = ok ? "#34d399" : "#fb7185";
}

// Login
const loginForm = document.getElementById("loginForm");
if (loginForm) {
    loginForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const msg = document.getElementById("authMessage");
        const data = Object.fromEntries(new FormData(loginForm).entries());
        try {
            const res = await apiCall("/api/login", data, "POST");
            setMsg(msg, "Authenticated! Opening Revenue Command...", true);
            window.location.href = res.redirect;
        } catch (err) {
            setMsg(msg, err.message);
        }
    });
}

// Register
const registerForm = document.getElementById("registerForm");
if (registerForm) {
    registerForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const msg = document.getElementById("authMessage");
        const data = Object.fromEntries(new FormData(registerForm).entries());
        try {
            const res = await apiCall("/api/register", data, "POST");
            setMsg(msg, "Account created! Redirecting to Sign In...", true);
            setTimeout(() => (window.location.href = res.redirect), 700);
        } catch (err) {
            setMsg(msg, err.message);
        }
    });
}

// Logout
const logoutBtn = document.getElementById("logoutBtn");
if (logoutBtn) {
    logoutBtn.addEventListener("click", async () => {
        const res = await apiCall("/api/logout", {}, "POST");
        window.location.href = res.redirect;
    });
}

// Resync CSV
const resyncDataBtn = document.getElementById("resyncDataBtn");
if (resyncDataBtn) {
    resyncDataBtn.addEventListener("click", async () => {
        resyncDataBtn.disabled = true;
        resyncDataBtn.textContent = "Syncing CSV...";
        try {
            await apiCall("/api/sync-data-folder", {}, "POST");
            window.location.reload();
        } catch (err) {
            alert(err.message);
            resyncDataBtn.disabled = false;
        }
    });
}

// Presets for Telecom Churn Simulator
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
        PaymentMethod: "Electronic check", MonthlyCharges: 69.2, TotalCharges: 69.2,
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

// Predict Form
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
            document.getElementById("resultPrediction").textContent = res.prediction;
            document.getElementById("resultPrediction").style.color = res.predicted_class === 1 ? "#fb7185" : "#34d399";
            document.getElementById("resultScore").textContent = res.churn_probability.toFixed(2) + "%";
            document.getElementById("resultRevRisk").textContent = "$" + res.monthly_at_risk.toFixed(2) + "/mo ($" + res.annual_at_risk.toFixed(0) + "/yr)";
            document.getElementById("resultRecommendation").textContent = res.recommendation;
            document.getElementById("resultLink").href = "/customers/" + res.record_id;
            document.getElementById("predictionResult").hidden = false;
            setMsg(msg, "Scored & saved to Supabase!", true);
        } catch (err) {
            setMsg(msg, err.message);
        }
    });
}

// Quick Status Buttons (Offer Retention / Watch Manually)
async function setCustomerStatus(id, status, feedbackEl, badgeEl) {
    try {
        await apiCall(`/api/customers/${id}/status`, { case_status: status }, "PATCH");
        if (badgeEl) badgeEl.textContent = status;
        setMsg(feedbackEl, `Status updated to "${status}" in Supabase!`, true);
    } catch (err) {
        setMsg(feedbackEl, err.message);
    }
}

const btnTakeAction = document.getElementById("btnTakeAction");
if (btnTakeAction) {
    btnTakeAction.addEventListener("click", () => {
        if (currentRecordId) {
            setCustomerStatus(currentRecordId, "Action Taken (Retention Offer)", document.getElementById("decisionFeedback"), null);
        }
    });
}

const btnWatchManually = document.getElementById("btnWatchManually");
if (btnWatchManually) {
    btnWatchManually.addEventListener("click", () => {
        if (currentRecordId) {
            setCustomerStatus(currentRecordId, "Manual Watchlist", document.getElementById("decisionFeedback"), null);
        }
    });
}

document.querySelectorAll(".quick-status-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
        setCustomerStatus(
            btn.dataset.txId,
            btn.dataset.status,
            document.getElementById("statusUpdateMsg"),
            document.getElementById("currentCaseStatusBadge")
        );
    });
});

// Ledger Search & Filter
const searchInput = document.getElementById("transactionSearch");
const riskSelect = document.getElementById("riskFilter");
function filterRows() {
    const q = searchInput ? searchInput.value.toLowerCase() : "";
    const r = riskSelect ? riskSelect.value.toLowerCase() : "";
    document.querySelectorAll(".transaction-row").forEach((row) => {
        const okText = row.textContent.toLowerCase().includes(q);
        const okRisk = !r || row.dataset.risk === r;
        row.style.display = okText && okRisk ? "" : "none";
    });
}
if (searchInput) searchInput.addEventListener("input", filterRows);
if (riskSelect) riskSelect.addEventListener("change", filterRows);