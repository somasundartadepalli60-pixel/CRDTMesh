const $ = id => document.getElementById(id);
let dirty = 0, timer = null;
const docName = () => $("doc").value.trim() || "main";
const post = (p, b) => fetch(p, {method: "POST", body: JSON.stringify({doc: docName(), ...b})});
const esc = s => String(s).replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));

$("text").addEventListener("input", () => {
  dirty++; clearTimeout(timer);
  timer = setTimeout(async () => { await post("/api/text", {field: "body", value: $("text").value}); dirty = Math.max(0, dirty - 1); }, 150);
});
$("inc").onclick = () => post("/api/inc", {field: "n", n: 1});
$("dec").onclick = () => post("/api/inc", {field: "n", n: -1});
$("fset").onclick = () => { if ($("fk").value) post("/api/set", {field: $("fk").value, value: $("fv").value}); };
$("sadd").onclick = () => { if ($("sv").value) { post("/api/sadd", {field: "tags", value: $("sv").value}); $("sv").value = ""; } };
$("padd").onclick = () => { if ($("pu").value) { post("/api/peers", {url: $("pu").value}); $("pu").value = ""; } };
window.rm = v => post("/api/srem", {field: "tags", value: v});

async function refresh() {
  try {
    const [s, st] = await Promise.all([
      fetch("/api/state?doc=" + encodeURIComponent(docName())).then(r => r.json()),
      fetch("/api/status").then(r => r.json())]);
    const d = s.state, ta = $("text");
    const remote = d.texts.body || "";
    if (!dirty && ta.value !== remote) {
      const pos = ta.selectionStart, old = ta.value;
      let p = 0; while (p < old.length && p < remote.length && old[p] === remote[p]) p++;
      ta.value = remote;
      const np = pos <= p ? pos : Math.max(p, pos + remote.length - old.length);
      ta.setSelectionRange(np, np);
    }
    $("count").textContent = d.counters.n || 0;
    $("fields").innerHTML = Object.entries(d.fields).map(([k, v]) => `<li><b>${esc(k)}</b>: ${esc(v)}</li>`).join("");
    $("tags").innerHTML = (d.sets.tags || []).map(t => `<li>${esc(t.value)}<button onclick='rm(${JSON.stringify(t.value)})'>×</button></li>`).join("");
    $("peers").innerHTML = st.peers.map(p => `<li>${esc(p)}</li>`).join("") || "<li>none (working offline)</li>";
    $("vv").textContent = "replica " + st.replica + "\nversion vector " + JSON.stringify(st.vv);
    $("status").textContent = st.peers.length + " peer(s) · " + st.replica; $("status").className = "pill ok";
  } catch (e) { $("status").textContent = "node offline"; $("status").className = "pill"; }
}
setInterval(refresh, 800); refresh();
