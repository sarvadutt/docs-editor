// Browser state and interactions for the document editor.
const el = id => document.getElementById(id)
const state = {
  user: null,
  users: [],
  docs: [],
  cur: null,
  tab: "all",
  term: "",
  dirty: false,
  timer: null,
  mode: "login"
}
let toastTimer = null
let savedRange = null
function saveRange() {
  const sel = window.getSelection()
  if (sel && sel.rangeCount > 0) {
    const r = sel.getRangeAt(0)
    if (el("paper").contains(r.commonAncestorContainer)) savedRange = r.cloneRange()
  }
}
function restoreRange() {
  if (!savedRange) return
  const sel = window.getSelection()
  sel.removeAllRanges()
  sel.addRange(savedRange)
}
function showMsg(msg, isErr) {
  const t = el("toast")
  t.textContent = msg
  t.className = isErr ? "toast err" : "toast"
  clearTimeout(toastTimer)
  toastTimer = setTimeout(() => t.classList.add("hidden"), 2800)
}
async function api(url, opts = {}) {
  const res = await fetch(url, opts)
  const data = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(data.error || "Request failed")
  return data
}
function timeAgo(ts) {
  const sec = Math.max(0, Math.floor(Date.now() / 1000) - ts)
  if (sec < 60) return "just now"
  if (sec < 3600) return Math.floor(sec / 60) + "m ago"
  if (sec < 86400) return Math.floor(sec / 3600) + "h ago"
  return Math.floor(sec / 86400) + "d ago"
}
function setAuthMode(mode) {
  state.mode = mode
  el("loginTab").classList.toggle("active", mode === "login")
  el("signupTab").classList.toggle("active", mode === "signup")
  el("nameGroup").classList.toggle("hidden", mode === "login")
  el("authSubmit").textContent = mode === "login" ? "Sign in" : "Create account"
}
function renderDemos() {
  const box = el("demoUsers")
  box.innerHTML = ""
  state.users.slice(0, 3).forEach(u => {
    const btn = document.createElement("button")
    btn.type = "button"
    btn.className = "demoBtn"
    btn.innerHTML = `<span><b>${esc(u.name)}</b> (${esc(u.email)})</span><span>Use</span>`
    btn.onclick = () => quickLogin(u.email)
    box.appendChild(btn)
  })
}
function esc(s) {
  return String(s || "").replace(/[&<>"']/g, c => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;"
  }[c]))
}
async function quickLogin(email) {
  try {
    const data = await api("/api/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password: "demo123" })
    })
    state.user = data.user
    await enterApp()
  } catch (e) {
    showMsg(e.message, true)
  }
}
async function init() {
  try {
    const data = await api("/api/me")
    state.users = data.users || []
    state.user = data.user
    renderDemos()
    if (state.user) {
      await enterApp()
    } else {
      el("authView").classList.remove("hidden")
      el("appView").classList.add("hidden")
    }
  } catch (e) {
    showMsg(e.message, true)
  }
}
async function enterApp() {
  el("authView").classList.add("hidden")
  el("appView").classList.remove("hidden")
  const u = state.user
  el("userChip").innerHTML = `<span class="dot" style="background:${esc(u.color)}">${esc(u.name[0])}</span><span>${esc(u.name)}</span>`
  await loadDocs()
  if (state.docs.length > 0) {
    await openDoc(state.docs[0].id)
  } else {
    showEmpty()
  }
}
function showEmpty() {
  state.cur = null
  el("emptyState").classList.remove("hidden")
  el("editorWrap").classList.add("hidden")
}
async function loadDocs() {
  const data = await api("/api/docs")
  state.docs = data.docs || []
  renderList()
}
function renderList() {
  const box = el("docList")
  box.innerHTML = ""
  const q = state.term.trim().toLowerCase()
  const rows = state.docs.filter(d => {
    if (state.tab === "owned" && d.access !== "owner") return false
    if (state.tab === "shared" && d.access === "owner") return false
    if (q && !d.title.toLowerCase().includes(q)) return false
    return true
  })
  if (rows.length === 0) {
    box.innerHTML = `<p class="muted" style="padding:12px">No matching documents.</p>`
    return
  }
  rows.forEach(d => {
    const btn = document.createElement("button")
    btn.type = "button"
    btn.className = "docItem" + (state.cur && state.cur.id === d.id ? " active" : "")
    const tag = d.access === "owner"
      ? `<span class="badge owner">${d.shareCount ? "Shared (" + d.shareCount + ")" : "Owned"}</span>`
      : `<span class="badge ${d.access}">${d.access === "edit" ? "Shared • Edit" : "Shared • View"}</span>`
    const sub = d.access === "owner" ? timeAgo(d.updated) : `By ${esc(d.ownerName)}`
    btn.innerHTML = `<div class="docItemTitle">${esc(d.title)}</div><div class="docItemMeta">${tag}<span>${sub}</span></div>`
    btn.onclick = () => openDoc(d.id)
    box.appendChild(btn)
  })
}
async function openDoc(id) {
  if (state.dirty && state.cur && state.cur.access !== "view") {
    await saveDoc()
  }
  try {
    const data = await api("/api/docs/" + id)
    state.cur = data.doc
    state.dirty = false
    el("emptyState").classList.add("hidden")
    el("editorWrap").classList.remove("hidden")
    el("titleInput").value = state.cur.title
    el("paper").innerHTML = state.cur.body || "<p></p>"
    applyAccessUi()
    renderList()
    updateToolState()
  } catch (e) {
    showMsg(e.message, true)
  }
}
function applyAccessUi() {
  const d = state.cur
  const canEdit = d.access === "owner" || d.access === "edit"
  const isOwner = d.access === "owner"
  const badge = el("accessBadge")
  badge.className = "badge " + d.access
  badge.textContent = isOwner ? "Owner" : (d.access === "edit" ? "Can edit" : "View only")
  el("titleInput").disabled = !canEdit
  el("paper").contentEditable = canEdit ? "true" : "false"
  el("saveBtn").disabled = !canEdit
  el("renameBtn").classList.toggle("hidden", !canEdit)
  el("shareBtn").classList.toggle("hidden", !isOwner)
  el("delBtn").classList.toggle("hidden", !isOwner)
  el("blockSelect").disabled = !canEdit
  document.querySelectorAll(".toolBtn").forEach(b => { b.disabled = !canEdit })
  const banner = el("readBanner")
  if (!canEdit) {
    banner.textContent = `View only — shared by ${d.ownerName}. Only the owner or editors can make changes.`
    banner.classList.remove("hidden")
  } else {
    banner.classList.add("hidden")
  }
  el("saveState").textContent = canEdit ? "Saved" : "Read only"
}
async function newDoc() {
  try {
    if (state.dirty && state.cur && state.cur.access !== "view") {
      await saveDoc()
    }
    const data = await api("/api/docs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title: "Untitled Document", body: "<p></p>" })
    })
    await loadDocs()
    await openDoc(data.doc.id)
    el("titleInput").focus()
    el("titleInput").select()
  } catch (e) {
    showMsg(e.message, true)
  }
}
async function saveDoc() {
  if (!state.cur || state.cur.access === "view") return
  clearTimeout(state.timer)
  const title = el("titleInput").value.trim() || "Untitled Document"
  const body = el("paper").innerHTML
  el("saveState").textContent = "Saving..."
  try {
    const data = await api("/api/docs/" + state.cur.id, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title, body })
    })
    state.cur = data.doc
    state.dirty = false
    el("titleInput").value = state.cur.title
    el("saveState").textContent = "Saved"
    await loadDocs()
  } catch (e) {
    el("saveState").textContent = "Save failed"
    showMsg(e.message, true)
  }
}
function markDirty() {
  if (!state.cur || state.cur.access === "view") return
  state.dirty = true
  el("saveState").textContent = "Unsaved changes"
  clearTimeout(state.timer)
  state.timer = setTimeout(saveDoc, 900)
}
async function delDoc() {
  if (!state.cur || state.cur.access !== "owner") return
  if (!confirm(`Delete "${state.cur.title}"?`)) return
  try {
    await api("/api/docs/" + state.cur.id, { method: "DELETE" })
    showMsg("Document deleted")
    await loadDocs()
    if (state.docs.length > 0) {
      await openDoc(state.docs[0].id)
    } else {
      showEmpty()
    }
  } catch (e) {
    showMsg(e.message, true)
  }
}
async function uploadFile(file) {
  if (!file) return
  const form = new FormData()
  form.append("file", file)
  try {
    const data = await api("/api/docs/import", { method: "POST", body: form })
    showMsg("Imported " + file.name)
    await loadDocs()
    await openDoc(data.doc.id)
  } catch (e) {
    showMsg(e.message, true)
  } finally {
    el("filePick").value = ""
  }
}
async function openShareModal() {
  if (!state.cur || state.cur.access !== "owner") return
  try {
    const me = await api("/api/me")
    if (me.users) state.users = me.users
  } catch (_) {}
  el("shareOwner").textContent = `Owner: ${state.cur.ownerName} (${state.cur.ownerEmail})`
  const sel = el("shareUser")
  sel.innerHTML = ""
  state.users.filter(u => u.id !== state.user.id).forEach(u => {
    const opt = document.createElement("option")
    opt.value = u.email
    opt.textContent = `${u.name} (${u.email})`
    sel.appendChild(opt)
  })
  renderShareList()
  el("shareModal").classList.remove("hidden")
}
function renderShareList() {
  const box = el("shareList")
  const shares = (state.cur && state.cur.shares) || []
  if (shares.length === 0) {
    box.innerHTML = `<p class="muted">Not shared with anyone yet.</p>`
    return
  }
  box.innerHTML = ""
  shares.forEach(s => {
    const row = document.createElement("div")
    row.className = "shareRow"
    row.innerHTML = `<div><b>${esc(s.name)}</b> <span class="muted">(${esc(s.email)})</span></div>`
    const right = document.createElement("div")
    right.style.display = "flex"
    right.style.alignItems = "center"
    right.style.gap = "8px"
    const tag = document.createElement("span")
    tag.className = "badge " + s.role
    tag.textContent = s.role === "edit" ? "Can edit" : "Can view"
    const rm = document.createElement("button")
    rm.type = "button"
    rm.className = "dangerBtn smallBtn"
    rm.textContent = "Remove"
    rm.onclick = () => unshare(s.uid)
    right.appendChild(tag)
    right.appendChild(rm)
    row.appendChild(right)
    box.appendChild(row)
  })
}
async function unshare(uid) {
  try {
    const data = await api(`/api/docs/${state.cur.id}/share/${uid}`, { method: "DELETE" })
    state.cur.shares = data.shares
    renderShareList()
    await loadDocs()
    showMsg("Access removed")
  } catch (e) {
    showMsg(e.message, true)
  }
}
function runCmd(cmd, val = null) {
  if (!state.cur || state.cur.access === "view") return
  el("paper").focus()
  restoreRange()
  document.execCommand(cmd, false, val)
  saveRange()
  markDirty()
  updateToolState()
}
function updateToolState() {
  document.querySelectorAll(".toolBtn[data-cmd]").forEach(btn => {
    const cmd = btn.dataset.cmd
    if (cmd === "removeFormat") return
    try {
      btn.classList.toggle("active", document.queryCommandState(cmd))
    } catch (_) {}
  })
  try {
    const blk = (document.queryCommandValue("formatBlock") || "p").toLowerCase().replace(/[<>]/g, "")
    el("blockSelect").value = ["p", "h1", "h2", "h3"].includes(blk) ? blk : "p"
  } catch (_) {}
}
function exportMd() {
  if (!state.cur) return
  const tmp = document.createElement("div")
  tmp.innerHTML = el("paper").innerHTML
  const lines = []
  tmp.childNodes.forEach(n => {
    const tag = (n.nodeName || "").toLowerCase()
    const txt = (n.textContent || "").trim()
    if (!txt) return
    if (tag === "h1") lines.push("# " + txt)
    else if (tag === "h2") lines.push("## " + txt)
    else if (tag === "h3") lines.push("### " + txt)
    else if (tag === "ul") {
      n.querySelectorAll("li").forEach(li => lines.push("- " + li.textContent.trim()))
    } else if (tag === "ol") {
      n.querySelectorAll("li").forEach((li, i) => lines.push(`${i + 1}. ` + li.textContent.trim()))
    } else {
      lines.push(txt)
    }
  })
  const blob = new Blob([lines.join("\n\n")], { type: "text/markdown;charset=utf-8" })
  const a = document.createElement("a")
  a.href = URL.createObjectURL(blob)
  a.download = (state.cur.title || "document").replace(/[^a-z0-9_-]+/gi, "_") + ".md"
  a.click()
}
el("loginTab").onclick = () => setAuthMode("login")
el("signupTab").onclick = () => setAuthMode("signup")
el("authForm").onsubmit = async e => {
  e.preventDefault()
  const url = state.mode === "login" ? "/api/login" : "/api/register"
  const payload = {
    name: el("nameInput").value.trim(),
    email: el("emailInput").value.trim(),
    password: el("pwInput").value
  }
  try {
    const data = await api(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    })
    state.user = data.user
    const me = await api("/api/me")
    state.users = me.users || []
    renderDemos()
    await enterApp()
  } catch (err) {
    showMsg(err.message, true)
  }
}
el("logoutBtn").onclick = async () => {
  clearTimeout(state.timer)
  state.dirty = false
  await api("/api/logout", { method: "POST" })
  state.user = null
  state.cur = null
  el("pwInput").value = ""
  el("appView").classList.add("hidden")
  el("authView").classList.remove("hidden")
}
el("newBtn").onclick = newDoc
el("saveBtn").onclick = saveDoc
el("delBtn").onclick = delDoc
el("exportBtn").onclick = exportMd
el("renameBtn").onclick = () => {
  el("titleInput").focus()
  el("titleInput").select()
}
el("filePick").onchange = e => uploadFile(e.target.files[0])
el("searchBox").oninput = e => {
  state.term = e.target.value
  renderList()
}
document.querySelectorAll(".pillTab").forEach(b => {
  b.onclick = () => {
    document.querySelectorAll(".pillTab").forEach(x => x.classList.remove("active"))
    b.classList.add("active")
    state.tab = b.dataset.tab
    renderList()
  }
})
el("titleInput").oninput = markDirty
el("titleInput").onkeydown = e => {
  if (e.key === "Enter") {
    e.preventDefault()
    saveDoc()
    el("paper").focus()
  }
}
el("paper").oninput = () => {
  saveRange()
  markDirty()
}
el("paper").onkeyup = () => {
  saveRange()
  updateToolState()
}
el("paper").onmouseup = () => {
  saveRange()
  updateToolState()
}
el("paper").onblur = saveRange
document.querySelectorAll(".toolBtn[data-cmd]").forEach(b => {
  b.onmousedown = e => {
    e.preventDefault()
    runCmd(b.dataset.cmd)
  }
})
el("blockSelect").onchange = e => runCmd("formatBlock", e.target.value)
el("shareBtn").onclick = openShareModal
el("closeShare").onclick = () => el("shareModal").classList.add("hidden")
el("shareForm").onsubmit = async e => {
  e.preventDefault()
  try {
    const data = await api(`/api/docs/${state.cur.id}/share`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        email: el("shareUser").value,
        role: el("shareRole").value
      })
    })
    state.cur.shares = data.shares
    renderShareList()
    await loadDocs()
    showMsg("Document shared")
  } catch (err) {
    showMsg(err.message, true)
  }
}
window.addEventListener("keydown", e => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
    e.preventDefault()
    saveDoc()
  }
})
init()
