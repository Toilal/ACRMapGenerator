"use strict";
// --- Export a pack (8 · Install): the project's built stages in one signed file, for others to install and drive
// (export/stage_pack.py, docs/acrmgpack.md) ---
const pack = { plan: null, job: null, timer: null, off: new Set(), asking: "" }; // off: the stages unticked, by id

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
  pack.ask("");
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
  const state = k.fingerprint ? `${t("pack.key.state", { key: k.fingerprint })} · ${t(k.backed_up ? "pack.key.backedUp" : "pack.key.notBackedUp")}` : t("pack.key.none");
  $("pk-key-state").textContent = k.error || state;
  $("pk-key-state").className = `small ${k.error ? "error" : k.fingerprint && !k.backed_up ? "warning" : ""}`;
  $("pk-backup").disabled = running || !!k.error;
  $("pk-restore").disabled = running;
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

// the key's password, asked in the dialog: "backup" (a new one, may be empty) or "restore" (the file's); "" closes it
pack.ask = function (what, file) {
  pack.asking = what;
  $("pk-pass").value = "";
  $("pk-pass-row").hidden = !what;
  if (!what) return;
  $("pk-pass-what").textContent = what === "backup" ? t("pack.key.newPassword") : t("pack.key.password", { file });
  $("pk-pass").focus();
};

pack.keyDone = function (r, says) {
  if (!r) return; // no file chosen
  if (r.password) return pack.ask("restore", r.file);
  pack.ask("");
  pack.plan.key = r;
  pack.draw();
  setStatus(says(r));
};

pack.answer = async function () {
  const password = $("pk-pass").value;
  try {
    if (pack.asking === "backup") pack.keyDone(await api("key_backup", password), () => t("pack.key.saved"));
    else pack.restore(password);
  } catch (e) {
    pack.fail(e);
  }
};

pack.restore = async function (password) {
  try {
    pack.keyDone(await api("key_restore", password), (r) => t(r.restored ? "pack.key.restored" : "pack.key.same"));
  } catch (e) {
    pack.fail(e);
  }
};

window.addEventListener("pywebviewready", () => {
  $("pack-open").onclick = () => pack.open();
  $("pk-export").onclick = () => pack.export();
  $("pk-stop").onclick = () => window.pywebview.api.pack_cancel();
  $("pk-show").onclick = () => api("pack_show").catch(pack.fail);
  $("pk-backup").onclick = () => pack.ask("backup");
  $("pk-restore").onclick = () => pack.restore(null);
  $("pk-pass-ok").onclick = () => pack.answer();
  $("pk-pass").onkeydown = (e) => {
    if (e.key !== "Enter") return;
    e.preventDefault(); // not the dialog's own button
    pack.answer();
  };
  // Esc does not close it while a pack is written (its Cancel stops that first)
  $("pack-dialog").addEventListener("cancel", (e) => pack.job && pack.job.running && e.preventDefault());
});
