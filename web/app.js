"use strict";
const $ = (id) => document.getElementById(id),
  all = (q) => [...document.querySelectorAll(q)];
const paths = {
  eye: "M2 12Q12 -3 22 12Q12 27 2 12ZM15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0",
  right: "M4 12h16m-6-6 6 6-6 6",
  next: "m9 6 6 6-6 6",
  cam: "M4 5h10a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2ZM16 10l6-4v12l-6-4",
  clock: "M21.5 12A9.5 9.5 0 1 1 2.5 12a9.5 9.5 0 1 1 19 0M12 6.5V12l4 2.5",
  tune: "M3 7h3m5 0h10M3 17h10m5 0h3M11 7a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0M18 17a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0",
  bell: "M18.5 9a6.5 6.5 0 0 0-13 0C5.5 15 3 15 3 17h18c0-2-2.5-2-2.5-8M10 20q2 3 4 0",
  exit: "M11 3H5Q3 3 3 5v14q0 2 2 2h6m5-14 5 5-5 5m5-5H9",
  home: "m3 10 9-8 9 8v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1Z",
  shield: "M12 2Q8 5 4 5v7q0 6 8 10 8-4 8-10V5q-4 0-8-3Zm-4 10 3 3 5-6",
  moon: "M20.8 14A9 9 0 0 1 10 3.2 9.3 9.3 0 1 0 20.8 14Z",
  mute: "M3 9h4l5-5v16l-5-5H3Zm13 1 5 5m0-5-5 5",
  sound: "M3 9h4l5-5v16l-5-5H3Zm13-1q4 4 0 8m3-11q6 7 0 14",
  scan: "M3 8V4h5m8 0h5v4M3 16v4h5m8 0h5v-4M8 9h8v6H8Z",
  zoom: "M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0m-2 5 6 6M7 10h6m-3-3v6",
  full: "M3 9V4h5m8 0h5v5M3 15v5h5m8 0h5v-5",
  shot: "M3 7h4l2-3h6l2 3h4a1 1 0 0 1 1 1v11a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1V8a1 1 0 0 1 1-1ZM16 13a4 4 0 1 1-8 0 4 4 0 1 1 8 0",
  rec: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0",
  mic: "M9 5a3 3 0 1 1 6 0v7a3 3 0 1 1-6 0ZM5 11v1a7 7 0 0 0 14 0v-1M12 19v3",
  off: "M3 3l18 18M9 5q7-2 13 7l-3 4M6 7l-4 5q6 9 14 6M9 10a3 3 0 0 0 4 5",
  zone: "M3 3h5v5H3ZM16 16h5v5h-5ZM8 5h3m3 0h2m3 0v3m0 3v5M5 8v4m0 3v4h3m4 0h4",
  disk: "M3 13 6 4h12l3 9M3 13h18v7H3Zm4 3.5h.1m3.5 0h.1",
  lock: "M5 10h14v11H5Zm3 0V7a4 4 0 1 1 8 0v3m-4 4v3",
  close: "M5 5l14 14M5 19 19 5",
  star: "m12 2 3 6.5 7 1-5 5 1.2 7L12 18l-6.2 3.5 1.2-7-5-5 7-1Z",
  save: "M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5",
  trash: "M3 6h18m-12 0V3h6v3M6 6l1 15h10l1-15M10 10v6m4-6v6",
};
function icon(name) {
  return (
    '<svg aria-hidden="true" viewBox="0 0 24 24" stroke="currentColor" fill="none" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="' +
    paths[name] +
    '"/></svg>'
  );
}
all("[data-i]").forEach((e) => (e.innerHTML = icon(e.dataset.i)));
const kinds = {
  pet: "宠物活动",
  person: "人形出现",
  motion: "画面移动",
  linger: "区域逗留",
  cover: "疑似遮挡",
  manual: "手动录像",
  continuous: "连续录像",
};
let revision = 0,
  statusData,
  logged = false,
  tab = "live",
  chip = "alerts",
  seen,
  toastTimer,
  scale = 1,
  boxes = false,
  hd = false,
  frameUrl = "",
  notifying = false,
  lastData = 0,
  epoch = 0,
  selected;
const pad = (n) => String(n).padStart(2, "0"),
  day = (d) =>
    [d.getFullYear(), pad(d.getMonth() + 1), pad(d.getDate())].join("-"),
  clock = (d) =>
    [d.getHours(), d.getMinutes(), d.getSeconds()].map(pad).join(":");
function moment(t) {
  const d = new Date(t * 1000);
  return (
    (day(new Date()) === day(d) ? "今天" : day(d).slice(5)) + " " + clock(d)
  );
}
function toast(t) {
  $("toast").textContent = t;
  $("toast").hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => ($("toast").hidden = true), 3200);
}
function bind(id, fn) {
  $(id).onclick = async (e) => {
    try {
      await fn(e);
    } catch (err) {
      toast(err.message);
    }
  };
}
async function api(path, data) {
  const res = await fetch(
    "/api/" + path,
    data === undefined
      ? { signal: AbortSignal.timeout(5000) }
      : {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(data),
        },
  );
  if (res.status === 401 && path !== "login") {
    signout();
    throw Error("登录已过期");
  }
  if (!res.ok)
    throw Error(
      {
        400: "设置无效，请检查时间和遮挡区域",
        401: "访问密码不正确",
        409: "设备忙，请稍后重试",
        429: "尝试次数过多，请稍后再试",
        503: "暂时无法连接摄像机",
      }[res.status] || "操作失败，请刷新后重试",
    );
  return res.json();
}
function signout() {
  logged = false;
  epoch++;
  seen = undefined;
  stopSound();
  clearFrame();
  $("app").hidden = true;
  $("entry").hidden = false;
  $("password").value = "";
  $("playback").close();
  $("editImg").removeAttribute("src");
  $("recent").replaceChildren();
  $("library").replaceChildren();
}
async function enter() {
  const who = await api("session");
  $("intro").textContent = who.demo
    ? "演示环境使用合成静态图片和模拟事件。"
    : "登录家庭网关，查看摄像机和本地录像。";
  if (!who.authenticated) {
    signout();
    return;
  }
  logged = true;
  epoch++;
  $("entry").hidden = true;
  $("app").hidden = false;
  await refresh();
  show("live");
  preview(epoch);
}
$("login").onsubmit = async (e) => {
  e.preventDefault();
  try {
    await api("login", { password: $("password").value });
    $("password").value = "";
    $("loginError").textContent = "";
    await enter();
  } catch (err) {
    $("loginError").textContent = err.message;
  }
};
bind("reveal", () => {
  $("password").type = $("password").type === "password" ? "text" : "password";
});
bind("exit", async () => {
  await api("logout", {});
  signout();
});
bind("notify", async () => {
  if (!("Notification" in window)) return toast("此浏览器不支持桌面通知");
  notifying =
    !notifying && (await Notification.requestPermission()) === "granted";
  $("notify").classList.toggle("active", notifying);
  toast(notifying ? "已开启本页事件通知，需保持页面运行" : "本页通知未开启");
});
async function change(patch) {
  if (patch.privacy || "mask" in patch) {
    stopSound();
    clearFrame();
  }
  await api("settings", patch);
  await refresh(true);
}
function show(key) {
  tab = key;
  for (const k of ["live", "settings", "history"]) $(k).hidden = k !== tab;
  all("[data-tab]").forEach((e) =>
    e.classList.toggle("on", e.dataset.tab === tab),
  );
  stopSound();
  stopHd();
  if (tab === "history") library().catch((e) => toast(e.message));
  if (tab === "settings" && statusData) loadEditor();
  if (tab === "live") feed().catch((e) => toast(e.message));
  window.scrollTo(0, 0);
}
all("[data-tab],[data-open]").forEach(
  (b) => (b.onclick = () => show(b.dataset.tab || b.dataset.open)),
);
all("[data-mode]").forEach(
  (b) =>
    (b.onclick = async () => {
      try {
        await change({ mode: b.dataset.mode });
        toast(
          {
            home: "已关闭自动事件录像",
            away: "离家布防已开启",
            schedule: "将按设置时间自动布防",
          }[b.dataset.mode],
        );
      } catch (err) {
        toast(err.message);
      }
    }),
);
function stopHd() {
  if (hd) {
    hd = false;
    $("hdPlayer").pause();
    $("hdPlayer").removeAttribute("src");
    $("hdPlayer").load();
    $("hdPlayer").hidden = true;
    $("frame").hidden = false;
  }
}
function clearFrame() {
  revision++;
  stopHd();
  $("frame").removeAttribute("src");
  $("editImg").removeAttribute("src");
  URL.revokeObjectURL(frameUrl);
  frameUrl = "";
  $("targets").replaceChildren();
  $("placeholder").hidden = false;
}
function rectangle(el, [x, y, w, h]) {
  Object.assign(el.style, {
    left: x * 100 + "%",
    top: y * 100 + "%",
    width: w * 100 + "%",
    height: h * 100 + "%",
  });
}
function drawTargets() {
  $("targets").replaceChildren();
  if (!boxes || !statusData.ready || hd) return;
  for (const d of statusData.targets) {
    const el = document.createElement("div"),
      tag = document.createElement("span");
    el.className = "target";
    tag.textContent =
      { cat: "猫", dog: "狗", person: "人形" }[d.label] +
      " " +
      Math.round(d.score * 100) +
      "%";
    el.append(tag);
    rectangle(
      el,
      d.box.map((v, i) => v / (i % 2 ? 360 : 640)),
    );
    $("targets").append(el);
  }
}
function render(s) {
  const c = s.settings,
    native = s.source === "native",
    demo = s.source === "demo",
    bridge = s.source === "bridge";
  $("name").textContent = c.name;
  $("network").textContent = !s.online
    ? "离线"
    : s.paused
      ? "已暂停"
      : demo
        ? "演示模式"
        : s.armed
          ? "已布防"
          : "在线";
  $("network").classList.toggle("gray", !s.online || s.paused);
  $("source").textContent = demo
    ? "合成示例画面 · 模拟事件"
    : (bridge ? "K230 · 门铃兼容模式" : "K230 · GC2093") +
      "  ·  " +
      (s.online ? "本地连接" : "正在重连") +
      (s.enhanced ? "  ·  弱光提亮" : "");
  $("warning").hidden = !s.error && !s.hdFault;
  $("warning").textContent =
    s.error || (s.hdFault ? "高清编码启动失败，已回到标准预览" : "");
  $("stream").textContent = s.recording
    ? "录制中"
    : c.continuous
      ? "连续录像"
      : demo
        ? "演示"
        : "实时";
  $("topline").classList.toggle("recording", s.recording || c.continuous);
  $("res").textContent = hd
    ? "720P · H.264"
    : demo
      ? "360P"
      : "360P · " + s.fps + " FPS";
  $("privacy").querySelector("span").textContent = c.privacy
    ? "恢复预览"
    : native
      ? "隐私模式"
      : "暂停取流";
  $("privacy").title = native
    ? "关闭板端相机与收听"
    : "仅暂停本控制台取流，原设备继续运行";
  $("resume").hidden = !c.privacy;
  $("reason").textContent = !s.online
    ? "设备离线，正在重连…"
    : s.paused
      ? c.privacy
        ? native
          ? "已开启隐私模式"
          : "本控制台已暂停取流"
        : "原设备处于隐私模式"
      : "正在连接摄像机…";
  if (!s.ready) {
    clearFrame();
    stopSound();
  }
  $("placeholder").hidden = s.ready && Boolean(frameUrl || hd);
  for (const id of [
    "shot",
    "record",
    "listen",
    "talk",
    "zoom",
    "detect",
    "full",
  ])
    $(id).disabled =
      !s.ready ||
      (demo && ["talk", "listen"].includes(id)) ||
      (id === "record" && s.recording);
  $("record").classList.toggle("active", s.recording);
  $("record").querySelector("span").textContent = s.recording
    ? "录制中"
    : "保存片段";
  all("[data-mode]").forEach((b) => {
    b.classList.toggle("on", b.dataset.mode === c.mode);
    b.disabled = s.paused;
  });
  $("usage").textContent =
    "已用 " +
    (s.size / 1024 ** 2).toFixed(1) +
    " MB / " +
    s.quota / 1024 ** 3 +
    " GB";
  $("location").textContent = $("usage").textContent;
  document.querySelector("progress").value = s.size / s.quota;
  if (!s.hd) stopHd();
  drawTargets();
}
let updating;
async function refresh(force = false) {
  if (!logged) return;
  if (updating) {
    if (!force) return;
    await updating;
  }
  updating = fetchStatus();
  try {
    await updating;
  } finally {
    updating = null;
  }
}
async function fetchStatus() {
  try {
    const s = await api("status");
    if (!logged) return;
    if (
      JSON.stringify(statusData?.settings.mask) !==
      JSON.stringify(s.settings.mask)
    )
      clearFrame();
    statusData = s;
    lastData = Date.now();
    render(s);
  } catch {
    if (logged) {
      statusData = null;
      clearFrame();
      stopSound();
      $("reason").textContent = "家庭网关连接中断";
      $("network").textContent = "离线";
    }
  }
}
const sleep = (ms) => new Promise((ok) => setTimeout(ok, ms));
async function preview(session) {
  let hdRetry = 0;
  while (logged && session === epoch) {
    const s = statusData;
    if (
      !s?.ready ||
      tab === "history" ||
      document.hidden ||
      Date.now() - lastData > 3500
    ) {
      if (Date.now() - lastData > 3500) clearFrame();
      await sleep(250);
      continue;
    }
    if (s.hd && tab === "live" && !hd && Date.now() > hdRetry) {
      hd = true;
      $("hdPlayer").hidden = false;
      $("frame").hidden = true;
      const fail = () => {
        if (!hd) return;
        hdRetry = Date.now() + 30000;
        stopHd();
        toast("高清流暂不可用，已切换到标准画质");
      };
      $("hdPlayer").onerror = fail;
      $("hdPlayer").onended = fail;
      $("hdPlayer").src = "/api/hd";
      $("hdPlayer").play().catch(fail);
    }
    if (hd) {
      await sleep(250);
      continue;
    }
    try {
      const prev = revision;
      const res = await fetch("/api/live", {
        signal: AbortSignal.timeout(2500),
      });
      if (res.status === 200) {
        const blob = await res.blob();
        if (
          prev !== revision ||
          !logged ||
          session !== epoch ||
          !statusData?.ready ||
          s.settings.privacy !== statusData.settings.privacy
        )
          continue;
        const old = frameUrl;
        frameUrl = URL.createObjectURL(blob);
        $("frame").src = frameUrl;
        if (tab === "settings") $("editImg").src = frameUrl;
        $("placeholder").hidden = true;
        URL.revokeObjectURL(old);
      } else clearFrame();
    } catch {
      clearFrame();
    }
    await sleep(tab === "settings" ? 240 : 93);
  }
}
bind("detect", () => {
  boxes = !boxes;
  $("detect").classList.toggle("active", boxes);
  drawTargets();
  if (boxes)
    toast(
      hd
        ? "高清流未叠加识别框"
        : statusData.settings.mask
          ? "遮挡开启时隐藏识别框"
          : "已显示识别框",
    );
});
bind("zoom", () => {
  scale = scale === 1 ? 1.5 : scale === 1.5 ? 2 : 1;
  $("scale").style.transform = "scale(" + scale + ")";
  $("zoom").classList.toggle("active", scale !== 1);
  toast(scale + "× 数码变焦");
});
bind("full", async () => {
  if (document.fullscreenElement) return document.exitFullscreen();
  if (!$("player").requestFullscreen) return toast("当前浏览器不支持全屏");
  await $("player").requestFullscreen();
});
bind("shot", () => {
  const c = document.createElement("canvas"),
    im = hd ? $("hdPlayer") : $("frame");
  c.width = hd ? im.videoWidth : im.naturalWidth;
  c.height = hd ? im.videoHeight : im.naturalHeight;
  if (!c.width) return;
  c.getContext("2d").drawImage(im, 0, 0);
  const a = document.createElement("a");
  a.download = "IPC-" + Date.now() + ".jpg";
  a.href = c.toDataURL("image/jpeg", 0.94);
  a.click();
});
bind("record", async () => {
  await api("record", {});
  $("record").disabled = true;
  toast("将保存此前最多 3 秒和接下来 5 秒的画面");
});
async function privacy() {
  const s = statusData;
  const next = !s.settings.privacy;
  if (
    next &&
    s.source === "bridge" &&
    !confirm("仅暂停本控制台的音视频和新录像，原门铃仍会继续工作。确认暂停？")
  )
    return;
  await change({ privacy: next });
}
bind("privacy", privacy);
bind("resume", privacy);
bind("area", () => show("settings"));
bind("more", () => show("history"));
function textNode(tag, cls, value) {
  const el = document.createElement(tag);
  el.className = cls;
  el.textContent = value;
  return el;
}
function card(ev, large = false) {
  const b = document.createElement("button");
  b.className = large ? "card" : "item";
  b.onclick = () => play(ev);
  const image = new Image();
  image.alt = "";
  image.loading = "lazy";
  image.src = "/api/cover/" + ev.id;
  const thumb = textNode("span", "thumb", "");
  thumb.append(
    image,
    textNode(
      "em",
      "",
      pad(Math.floor(ev.duration / 60)) +
        ":" +
        pad(Math.floor(ev.duration % 60)),
    ),
  );
  const cap = textNode("span", "caption", kinds[ev.kind]);
  cap.append(
    textNode("small", "", moment(ev.ts) + (ev.estimated ? " · 补传" : "")),
  );
  if (ev.star) cap.insertAdjacentHTML("beforeend", icon("star"));
  b.append(thumb, cap);
  if (!large) b.insertAdjacentHTML("beforeend", icon("next"));
  return b;
}
function empty(history) {
  const el = textNode("div", "empty", "");
  el.innerHTML = icon("clock");
  el.append(
    textNode("h3", "", history ? "未找到录像" : "暂无动态"),
    textNode(
      "p",
      "",
      history
        ? "更换筛选条件，或保存一个片段。"
        : statusData?.armed
          ? "新的看护事件会显示在这里。"
          : "离家布防后会自动记录事件。",
    ),
  );
  return el;
}
async function feed() {
  const filter = chip;
  const events = await api("events?kind=" + filter);
  if (!logged || filter !== chip) return;
  if (filter === "alerts" || notifying) {
    const newest =
      filter === "alerts" ? events[0] : (await api("events?kind=alerts"))[0];
    if (
      newest &&
      seen &&
      seen !== newest.id &&
      newest.ts > Date.now() / 1000 - 60 &&
      notifying &&
      Notification.permission === "granted"
    )
      new Notification("栖望 · " + statusData.settings.name, {
        body: kinds[newest.kind],
      });
    seen = newest?.id || "none";
  }
  const list = events.slice(0, 4);
  if (!list.length) $("recent").replaceChildren(empty(false));
  else $("recent").replaceChildren(...list.map((ev) => card(ev)));
  const start = new Date();
  start.setHours(0, 0, 0, 0);
  const seconds = start.getTime() / 1000;
  const marks = await api("timeline?from=" + seconds);
  if (!logged) return;
  $("track").replaceChildren();
  for (const ev of marks) {
    const marker = document.createElement("button");
    marker.className = ev.kind === "continuous" ? "segment" : "event";
    marker.style.left = Math.min(99.4, (100 * (ev.ts - seconds)) / 86400) + "%";
    marker.style.width =
      Math.min(86400 + seconds - ev.ts, ev.duration) / 864 + "%";
    marker.title = moment(ev.ts) + " " + kinds[ev.kind];
    marker.setAttribute("aria-label", marker.title);
    marker.onclick = () => play(ev);
    $("track").append(marker);
  }
  const needle = document.createElement("div");
  needle.style.left = (Date.now() / 1000 - seconds) / 864 + "%";
  $("track").append(needle);
}
all("[data-kind]").forEach(
  (b) =>
    (b.onclick = () => {
      chip = b.dataset.kind;
      all("[data-kind]").forEach((el) => el.classList.toggle("on", el === b));
      feed().catch((e) => toast(e.message));
    }),
);
let page = 0;
async function library(more = false) {
  if (!more) {
    page = 0;
    $("library").replaceChildren();
  }
  const dayStr = $("date").value;
  const q = new URLSearchParams({ kind: $("filter").value, offset: page });
  if (dayStr) {
    const a = new Date(dayStr + "T00:00:00");
    q.set("from", a.getTime() / 1000);
    a.setDate(a.getDate() + 1);
    q.set("to", a.getTime() / 1000);
  }
  const data = await api("events?" + q);
  if (!logged) return;
  if (!more) $("library").replaceChildren();
  $("library").append(...data.map((ev) => card(ev, true)));
  page += data.length;
  if (!page) $("library").append(empty(true));
  $("nextPage").hidden = data.length < 48;
}
$("date").onchange = $("filter").onchange = () =>
  library().catch((e) => toast(e.message));
bind("allDays", () => {
  $("date").value = "";
  return library();
});
bind("nextPage", () => library(true));
function star() {
  $("star").classList.toggle("active", !!selected.star);
  $("star").querySelector("span").textContent = selected.star
    ? "取消收藏"
    : "收藏";
}
function play(ev) {
  selected = ev;
  stopSound();
  star();
  $("kind").textContent = kinds[ev.kind];
  $("when").textContent =
    moment(ev.ts) +
    (ev.estimated ? " · 补传时间" : "") +
    " · " +
    ev.duration +
    " 秒";
  $("movie").src = "/api/movie/" + ev.id;
  $("download").href = $("movie").src + "?download=1";
  $("playback").showModal();
  $("movie")
    .play()
    .catch(() => {});
}
bind("close", () => $("playback").close());
$("playback").onclose = () => {
  $("movie").pause();
  $("movie").removeAttribute("src");
  $("movie").load();
  if (logged) (tab === "history" ? library() : feed()).catch(() => {});
};
bind("star", async () => {
  await api("star/" + selected.id, {});
  selected.star = !selected.star;
  star();
});
bind("delete", async () => {
  if (confirm("永久删除这段录像？")) {
    await api("delete/" + selected.id, {});
    $("playback").close();
  }
});
