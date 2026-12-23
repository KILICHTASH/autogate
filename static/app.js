const $ = id => document.getElementById(id);
let scan = null, run = 0;

async function api(url, options) {
  const res = await fetch(url, options);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Ошибка сервера");
  return data;
}
const say = text => $("status").textContent = text;
const ready = () => $("save").disabled = !(scan?.result?.sure || $("checked").checked) || !$("plate").value.trim();

async function recognize(files) {
  if (!files.length) return;
  const id = ++run, body = new FormData();
  [...files].forEach(f => body.append("files", f));
  $("card").hidden = true;
  $("previews").replaceChildren();
  say("Распознаю номер…");
  try {
    const data = await api("/api/recognize", {method: "POST", body});
    if (id !== run) return;
    scan = data;
    const r = data.result;
    $("previews").append(...data.previews.map(src => Object.assign(new Image(), {src, alt: "Загруженное фото"})));
    $("card").hidden = false;
    $("crop").hidden = !r;
    if (r) $("crop").src = r.crop;
    $("plate").value = r ? r.text : "";
    $("checked").checked = false;
    for (const k of ["make", "model", "color"]) $(k).value = data.car?.[k] || "";
    $("conf").textContent = r ? `Уверенность ${Math.round(r.conf * 100)}%` +
      (r.sure ? "" : ". Сверьте номер с фото" + (r.weak.length ? `, позиции ${r.weak.join(", ")}` : "")) : "Номер не найден. Введите вручную";
    $("conf").className = r?.sure ? "" : "low";
    ready();
    say("");
    refresh();
  } catch (e) { if (id === run) say(e.message); }
}

async function loadJournal() {
  const data = await api("/api/journal?q=" + encodeURIComponent($("search").value.trim()));
  $("inside").textContent = data.inside;
  $("rows").replaceChildren(...data.rows.map(r => {
    const tr = document.createElement("tr");
    [r.plate, r.direction, r.time.replace("T", " "), Math.round(r.confidence * 100) + "%"]
      .forEach(v => tr.insertCell().textContent = v);
    return tr;
  }));
}

$("files").onchange = e => { recognize(e.target.files); };
$("drop").ondragover = e => { e.preventDefault(); $("drop").classList.add("over"); };
$("drop").ondragleave = () => $("drop").classList.remove("over");
$("drop").ondrop = e => { e.preventDefault(); $("drop").classList.remove("over"); recognize(e.dataTransfer.files); };
$("checked").onchange = ready;
$("plate").oninput = () => { if (scan?.result) scan.result.sure = false; ready(); };
$("save").onclick = async () => {
  $("save").disabled = true;
  try {
    const data = await api("/api/events", {method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({token: scan.token, plate: $("plate").value, direction: $("direction").value, checked: $("checked").checked,
        make: $("make").value, model: $("model").value, color: $("color").value})});
    say(data.message);
    await refresh();
  } catch (e) { say(e.message); }
  ready();
};
const el = (tag, text) => Object.assign(document.createElement(tag), {textContent: text});
const when = t => t.replace("T", " ");

async function remove(url, question) {
  if (!confirm(question)) return;
  try { say((await api(url, {method: "DELETE"})).message); await refresh(); }
  catch (e) { say(e.message); }
}

async function loadCars() {
  const list = await api("/api/cars"), q = $("search").value.trim().toUpperCase();
  const found = list.filter(c => [c.plate, c.make, c.model, c.color].join(" ").toUpperCase().includes(q));
  $("cars").replaceChildren(...found.map(c => {
    const box = el("article", ""), history = el("details", "");
    const img = Object.assign(new Image(), {src: "/api/photos/" + c.photo, alt: c.plate, loading: "lazy"});
    history.append(el("summary", `Визитов и проездов: ${c.history.length}`),
      ...c.history.map(h => el("div", `${h.direction}, ${when(h.time)}`)));
    const del = Object.assign(el("button", "Удалить"), {className: "danger",
      onclick: () => remove("/api/cars/" + encodeURIComponent(c.plate), `Удалить все данные о ${c.plate}?`)});
    box.append(img, el("strong", c.plate),
      el("p", c.status === "Въезд" ? "На территории" : "Уехала"), history, del);
    return box;
  }));
  if (!found.length) $("cars").append(el("p", "Машин нет. Распознайте фото и запишите в журнал."));
}

const refresh = () => Promise.all([loadJournal(), loadCars()]);
$("search").oninput = () => { loadJournal(); loadCars(); };
$("print").onclick = () => window.print();
$("wipe").onclick = () => remove("/api/cars", "Удалить журнал, фото и все машины без возможности восстановления?");
refresh();
