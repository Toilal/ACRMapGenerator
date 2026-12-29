// Settings, The game on another PC (remote/): the PC to install on, found on the network or by its address, and paired with
// by the key it shows. On the PC with the game: the apps paired with it and the copies of their projects.
"use strict";

const remote = {
  s: null, // settings().remote: {on, name, where}
  found: [], // remote_find()
  picked: null, // the one chosen in the list
  copies: null, // remote_copies()
  state: {}, // remote_state()
  turn: 0, // of remote.watch: the last one started goes on
};

const REMOTE_WATCH_MS = 5000; // between two looks at the PC with the game

// the PC with the game in the status bar, all the time: whether it answers
remote.drawState = () => {
  const { name, where, state: now } = remote.state;
  const b = $("rm-state");
  b.hidden = !name;
  if (!name) return;
  b.className = now === "ok" || now === "wait" ? now : "";
  b.textContent = t(`settings.remote.state.${now}`, { name });
  b.title = t("settings.remote.state.title", { name, where });
};

remote.watch = async () => {
  const turn = ++remote.turn;
  let got;
  try {
    got = await api("remote_state");
  } catch (e) {
    got = remote.state.name ? { ...remote.state, state: "down" } : {};
  }
  if (turn !== remote.turn) return;
  const back = got.state === "ok" && remote.state.name === got.name && !["ok", "wait"].includes(remote.state.state);
  remote.state = got;
  remote.drawState();
  if (back && state.stepNo === STEP.install) inst.refresh(); // what it said was missing is there again
  setTimeout(() => turn === remote.turn && remote.watch(), REMOTE_WATCH_MS);
};
onLanguage(() => remote.drawState());

remote.fail = (message) => {
  $("rm-error").textContent = message || "";
  $("rm-error").hidden = !message;
};

remote.draw = (s) => {
  remote.s = s;
  $("rm-on-row").hidden = $("rm-forget").hidden = !s.name;
  $("rm-on").checked = s.on;
  $("rm-on-text").textContent = s.name ? t("settings.remote.use", { name: s.name, where: s.where }) : "";
  remote.drawFound();
  remote.drawCopies();
};

// Settings opened
remote.open = async () => {
  remote.fail("");
  $("rm-pair").hidden = true;
  try {
    remote.copies = await api("remote_copies");
  } catch (e) {
    remote.copies = null;
  }
  remote.drawCopies();
};

remote.drawFound = () => {
  const n = remote.found.length;
  $("rm-found").textContent = t(remote.looking ? "settings.remote.looking" : n ? "settings.remote.found" : "settings.remote.none", { count: n });
  $("rm-list").replaceChildren(
    ...remote.found.map((pc) => {
      const pick = el("input", { type: "radio", name: "rm-pc", checked: pc === remote.picked });
      pick.onchange = () => {
        remote.picked = pc;
        $("rm-address").value = "";
      };
      return el("label", {}, pick, ` ${pc.name} `, el("span", { className: "muted", textContent: `${pc.addresses[0]}:${pc.port} · ${pc.version}` }));
    }),
  );
};

remote.find = async () => {
  remote.fail("");
  $("rm-pair").hidden = false;
  remote.found = [];
  remote.picked = null;
  remote.looking = true;
  $("rm-find").disabled = true;
  remote.drawFound();
  try {
    remote.found = await api("remote_find");
    remote.picked = remote.found[0] || null;
  } catch (e) {
    remote.fail(e.message); // its address can be typed
  }
  remote.looking = false;
  $("rm-find").disabled = false;
  remote.drawFound();
};

// a call that changes the settings: they are shown again, and 8 · Install with them
remote.change = async (call, ...args) => {
  remote.fail("");
  try {
    remote.draw((await api(call, ...args)).remote);
    remote.state = remote.s.on ? { name: remote.s.name, where: remote.s.where, state: "wait" } : {};
    remote.drawState();
    remote.watch();
    if (state.stepNo === STEP.install) inst.refresh();
    return true;
  } catch (e) {
    remote.fail(e.message);
    remote.draw(remote.s);
    return false;
  }
};

remote.pair = async () => {
  const typed = $("rm-address").value.trim();
  const pc = remote.picked;
  if (!typed && !pc) return remote.fail(t("settings.remote.pick"));
  $("rm-go").disabled = true;
  const done = await (typed ? remote.change("remote_pair", typed, null, $("rm-key").value) : remote.change("remote_pair", pc.addresses, pc.port, $("rm-key").value));
  $("rm-go").disabled = false;
  if (!done) return;
  $("rm-key").value = $("rm-address").value = "";
  $("rm-pair").hidden = true;
  setStatus(t("settings.remote.paired", { name: remote.s.name }));
};

remote.drawCopies = () => {
  const c = remote.copies;
  const row = (text, title, ...buttons) => el("div", { className: "rm-row", title }, el("span", { textContent: text }), ...buttons);
  const button = (key, run) => {
    const b = el("button", { type: "button", textContent: t(key) });
    b.onclick = async () => {
      remote.fail("");
      try {
        const r = await run();
        if (r) remote.copies = r;
      } catch (e) {
        remote.fail(e.message);
      }
      remote.drawCopies();
    };
    return b;
  };
  const out = [];
  if (c && c.apps.length) {
    out.push(el("p", { className: "small", textContent: t("settings.remote.apps") }));
    for (const a of c.apps)
      out.push(row(a.name, "", button("settings.remote.unpair", async () => confirm(t("settings.remote.unpair.confirm", { name: a.name })) && api("remote_unpair", a.app))));
  }
  if (c && c.copies.length) {
    out.push(el("p", { className: "small", textContent: t("settings.remote.copies") }));
    for (const p of c.copies) {
      const inGame = p.installed.length;
      const text = `${p.machine}: ${p.project} (${fmtBytes(p.bytes)})` + (inGame ? ` · ${t("settings.remote.inGame", { count: inGame })}` : "");
      const name = { project: p.project, name: p.machine };
      const act = inGame
        ? button("install.lost.button", async () => {
            if (!confirm(t("settings.remote.takeOut.confirm", { ...name, stages: p.installed.join(", ") }))) return;
            $("settings-dialog").close(); // the job shows in the status bar and in 8 · Install
            await startInstallJob("uninstall_copy", p.app, p.project);
          })
        : button("settings.remote.delete", async () => confirm(t("settings.remote.delete.confirm", name)) && api("remote_delete_copy", p.app, p.project));
      out.push(row(text, p.installed.join(", "), act));
    }
  }
  $("rm-copies").replaceChildren(...out);
};

window.addEventListener("pywebviewready", () => {
  $("rm-state").onclick = () => state.showSettings();
  remote.watch();
  $("rm-find").onclick = remote.find;
  $("rm-go").onclick = remote.pair;
  $("rm-key").onkeydown = (e) => {
    if (e.key !== "Enter") return;
    e.preventDefault(); // it would close Settings
    remote.pair();
  };
  $("rm-address").onkeydown = (e) => {
    if (e.key === "Enter") e.preventDefault();
  };
  $("rm-on").onchange = (e) => remote.change("remote_use", e.target.checked);
  $("rm-forget").onclick = () => confirm(t("settings.remote.forget.confirm", { name: remote.s.name })) && remote.change("remote_forget");
});
