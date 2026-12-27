"use strict";
// --- Export a pack (8 · Install): the project's built stages in one signed file, for others to install and drive
// (export/stage_pack.py, docs/acrmgpack.md) ---
const pack = { plan: null, job: null, timer: null, off: new Set() }; // off: the stages unticked, by id

// a problem in the app's language ({code, stage, values, text}); one without a code as it came
function packProblem(p) {
  if (!p.code) return p.text;
  const text = t(`pack.problem.${p.code}`, p.values);
  return p.stage ? `${p.stage}: ${text}` : text;
}

pack.open = async function () {
  if (anyEdits()) {
    if (!confirm(t("pack.save.confirm"))) return;
    await saveFile();
    if (anyEdits()) return; // not saved (cancelled or failed)
  }
  try {
    pack.plan = await api("pack_plan");
  } catch (e) {
    return reportError(e.message);
  }
  pack.job = null; // what an earlier export wrote is not this one's
  pack.off = new Set();
  $("pk-email").checked = false;
  pack.draw();
  if (!$("pack-dialog").open) $("pack-dialog").showModal();
};

pack.chosen = () => pack.plan.stages.filter((s) => !s.problem && !pack.off.has(s.id)).map((s) => s.id);

pack.draw = function () {
  const p = pack.plan;
  if (!p) return;
  const j = pack.job;
  const running = !!(j && j.running);
  $("pk-problem").hidden = !p.problem;
  $("pk-problem").textContent = p.problem ? packProblem(p.problem) : "";
  $("pk-stages").replaceChildren(
    ...p.stages.map((s) => {
      const box = el("input", { type: "checkbox", checked: !s.problem && !pack.off.has(s.id), disabled: running || !!s.problem });
      box.onchange = () => {
        pack.off[box.checked ? "delete" : "add"](s.id);
        pack.draw();
      };
      const note = s.problem ? packProblem(s.problem) : s.stale ? t("pack.stale") : "";
      const row = el("label", { className: s.problem ? "off" : "" }, box);
      row.append(
        el("span", { className: "pk-code", textContent: s.folder.toUpperCase() }),
        el("span", { className: "pk-name", textContent: s.name }),
        el("span", { className: `pk-note ${s.problem ? "error" : "warning"}`, textContent: note }),
      );
      return row;
    }),
  );
  $("pk-email-row").hidden = !p.email;
  $("pk-email").disabled = running;
  $("pk-progress").hidden = !running;
  if (running) {
    const [done, total] = j.progress || [0, 0];
    $("pk-bar").style.width = `${total ? ((100 * done) / total).toFixed(0) : 0}%`;
    $("pk-progress-text").textContent = total ? t("pack.writing", { done: fmtBytes(done), total: fmtBytes(total) }) : t("pack.reading");
  }
  const failed = j && j.state === "failed" ? packProblem(j.problem) : j && j.state === "cancelled" ? t("pack.cancelled") : "";
  $("pk-error").hidden = !failed;
  $("pk-error").textContent = failed;
  const r = j && j.result;
  $("pk-result").hidden = !r;
  if (r) {
    $("pk-done").textContent = t(r.same ? "pack.done.same" : "pack.done", { revision: r.revision, size: fmtBytes(r.bytes) });
    $("pk-path").textContent = r.path;
    $("pk-sha").textContent = r.sha256;
    $("pk-nologo").hidden = r.logo;
    $("pk-private").hidden = !r.private.length;
    $("pk-private").textContent = r.private.length ? t("pack.private", { files: r.private.join(", ") }) : "";
  }
  const k = p.key;
  drawKeyState("pk-key-state", k);
  $("pk-key").disabled = running;
  $("pk-stop").hidden = !running;
  $("pk-close").disabled = running;
  $("pk-export").disabled = anyJob() || !!p.problem || !!k.error || !pack.chosen().length;
};

pack.fail = function (e) {
  $("pk-error").textContent = e.message;
  $("pk-error").hidden = false;
  reportError(e.message);
};

pack.export = async function () {
  let j;
  try {
    j = await api("pack_export", pack.chosen(), $("pk-email").checked && !!pack.plan.email);
  } catch (e) {
    return pack.fail(e);
  }
  if (!j) return; // no folder chosen
  pack.job = j;
  setBusy(+1);
  pack.jobChanged();
  pack.timer = setInterval(pack.poll, 500);
};

pack.jobChanged = function () {
  pack.draw();
  updateInstallButtons();
  updateBuildButtons();
  updateFetchButtons();
};

pack.poll = async function () {
  let j;
  try {
    j = await window.pywebview.api.pack_status();
  } catch (_) {
    return;
  }
  if (!j || !pack.timer) return;
  pack.job = j;
  if (!j.running) {
    clearInterval(pack.timer);
    pack.timer = null;
    setBusy(-1);
    if (j.result) setStatus(t(j.result.same ? "pack.done.same" : "pack.done", { revision: j.result.revision, size: fmtBytes(j.result.bytes) }));
    try {
      pack.plan = await api("pack_plan"); // the key made now, whether it is backed up
    } catch (_) {}
  }
  pack.jobChanged();
};

// --- the author's key (Settings): made, backed up, taken from a backup (core/signing.py) ---
const authorKey = { state: null, asking: "" }; // asking: what the password asked for is for, "backup" or "restore"

// the key's state as a line, here and in Settings
function drawKeyState(id, k) {
  const state = k.fingerprint ? `${t("pack.key.state", { key: k.fingerprint })} · ${t(k.backed_up ? "pack.key.backedUp" : "pack.key.notBackedUp")}` : t("pack.key.none");
  $(id).textContent = k.error || state;
  $(id).className = `small ${k.error ? "error" : k.fingerprint && !k.backed_up ? "warning" : ""}`;
}

authorKey.show = async function () {
  authorKey.ask("");
  try {
    authorKey.draw(await api("key_state"));
  } catch (e) {
    authorKey.fail(e);
  }
};

authorKey.draw = function (k) {
  authorKey.state = k;
  $("st-key-error").hidden = true;
  drawKeyState("st-key-state", k);
  $("st-key-make").hidden = !!(k.fingerprint || k.error);
  $("st-key-backup").hidden = !k.fingerprint;
  if (pack.plan) {
    pack.plan.key = k; // the export dialog under Settings
    pack.draw();
  }
};

authorKey.fail = function (e) {
  $("st-key-error").textContent = e.message;
  $("st-key-error").hidden = false;
  reportError(e.message);
};

// the password: "backup" a new one (may be empty), "restore" the file's; "" closes it
authorKey.ask = function (what, file) {
  authorKey.asking = what;
  $("st-key-pass").value = "";
  $("st-key-pass-row").hidden = !what;
  if (!what) return;
  $("st-key-pass-what").textContent = what === "backup" ? t("pack.key.newPassword") : t("pack.key.password", { file });
  $("st-key-pass").focus();
};

authorKey.run = async function (says, call, ...args) {
  try {
    const r = await api(call, ...args);
    if (!r) return; // no file chosen
    if (r.password) return authorKey.ask("restore", r.file);
    authorKey.ask("");
    authorKey.draw(r);
    setStatus(t(says(r)));
  } catch (e) {
    authorKey.fail(e);
  }
};

authorKey.make = () => authorKey.run(() => "pack.key.made", "key_make");
authorKey.restore = (password) => authorKey.run((r) => (r.restored ? "pack.key.restored" : "pack.key.same"), "key_restore", password);
authorKey.answer = function () {
  const password = $("st-key-pass").value;
  if (authorKey.asking === "restore") return authorKey.restore(password);
  return authorKey.run(() => "pack.key.saved", "key_backup", password);
};

window.addEventListener("pywebviewready", () => {
  $("pack-open").onclick = () => pack.open();
  $("pk-export").onclick = () => pack.export();
  $("pk-stop").onclick = () => window.pywebview.api.pack_cancel();
  $("pk-show").onclick = () => api("pack_show").catch(pack.fail);
  $("pk-key").onclick = () => state.showSettings();
  $("st-key-make").onclick = () => authorKey.make();
  $("st-key-backup").onclick = () => authorKey.ask("backup");
  $("st-key-restore").onclick = () => authorKey.restore(null);
  $("st-key-pass-ok").onclick = () => authorKey.answer();
  $("st-key-pass").onkeydown = (e) => {
    if (e.key !== "Enter") return;
    e.preventDefault(); // not the dialog's own button
    authorKey.answer();
  };
  // Esc does not close it while a pack is written (its Cancel stops that first)
  $("pack-dialog").addEventListener("cancel", (e) => pack.job && pack.job.running && e.preventDefault());
});
