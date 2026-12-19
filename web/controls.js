"use strict";
const fields = $("config").elements;
let rects,
  draw = "zone",
  anchor;
function drawEditor() {
  const rect = rects[draw];
  $("box").hidden = !rect;
  $("box").classList.toggle("mask", draw === "mask");
  if (rect) rectangle($("box"), rect);
  $("hint").textContent =
    draw === "zone"
      ? "拖动画面，框选需要关注的区域。"
      : "拖动绘制遮挡，保存后生效。";
  all("[data-draw]").forEach((b) =>
    b.classList.toggle("on", b.dataset.draw === draw),
  );
}
function percent() {
  $("thresholdValue").textContent =
    Math.round(fields.threshold.value * 100) + "%";
}
fields.threshold.oninput = percent;
function loadEditor() {
  const s = statusData,
    c = s.settings;
  for (const name of ["name", "linger", "threshold"])
    fields.namedItem(name).value = c[name];
  for (const name of ["pets", "motion", "enhance", "hd", "continuous"])
    fields[name].checked = c[name];
  for (const name of ["start", "end"])
    fields[name].value =
      pad(Math.floor(c[name] / 60)) + ":" + pad(c[name] % 60);
  $("hdRow").hidden = $("lightRow").hidden = s.source !== "native";
  $("privacyInfo").textContent = {
    bridge: "兼容模式仅在本项目遮挡画面，原门铃的取流、识别和录像不受影响。",
    native:
      "遮挡在板端推理与存储前生效。高清主码流与隐私遮挡互斥，录像使用 360P 副码流。",
    demo: "这是独立的离线演示。画面、识别框和初始事件均为模拟数据。",
  }[s.source];
  $("detail").textContent =
    $("source").textContent +
    (s.source === "demo" ? "" : " · " + (s.version || "版本未知"));
  rects = { zone: c.zone, mask: c.mask };
  draw = "zone";
  percent();
  drawEditor();
  if (frameUrl) $("editImg").src = frameUrl;
}
all("[data-draw]").forEach(
  (b) =>
    (b.onclick = () => {
      draw = b.dataset.draw;
      drawEditor();
    }),
);
bind("clear", () => {
  rects[draw] = draw === "zone" ? [0, 0, 1, 1] : null;
  drawEditor();
});
const editor = $("editor");
function point(e) {
  const r = editor.getBoundingClientRect(),
    clamp = (v) => Math.min(1, Math.max(0, v));
  return [
    clamp((e.clientX - r.left) / r.width),
    clamp((e.clientY - r.top) / r.height),
  ];
}
editor.onpointerdown = (e) => {
  if (!statusData?.ready) return;
  anchor = point(e);
  editor.setPointerCapture(e.pointerId);
};
editor.onpointermove = (e) => {
  if (!anchor) return;
  const [x, y] = point(e),
    [a, b] = anchor,
    w = Math.abs(a - x),
    h = Math.abs(b - y);
  if (w < 0.05 || h < 0.05) return;
  rects[draw] = [Math.min(x, a), Math.min(y, b), w, h];
  drawEditor();
};
editor.onpointerup = editor.onpointercancel = () => (anchor = null);
$("config").onsubmit = async (e) => {
  e.preventDefault();
  if (fields.hd.checked && rects.mask)
    return toast("请先关闭高清编码，或清除隐私遮挡");
  const patch = {
    ...rects,
    name: fields.namedItem("name").value.trim(),
    threshold: Number(fields.threshold.value),
    linger: Number(fields.linger.value),
    offset: -new Date().getTimezoneOffset(),
  };
  for (const k of ["pets", "motion", "continuous"])
    patch[k] = fields[k].checked;
  if (statusData.source === "native")
    for (const k of ["hd", "enhance"]) patch[k] = fields[k].checked;
  for (const k of ["start", "end"]) {
    const [h, m] = fields[k].value.split(":").map(Number);
    patch[k] = h * 60 + m;
  }
  try {
    await change(patch);
    show("live");
    toast("设备设置已保存");
  } catch (err) {
    toast(err.message);
  }
};
let ctx,
  ws,
  listen = false,
  holding = false,
  mic,
  worklet,
  until = 0,
  voiceId = 0;
function stopMic() {
  holding = false;
  voiceId++;
  $("talk").classList.remove("held");
  mic?.getTracks().forEach((t) => t.stop());
  mic = null;
  worklet?.disconnect();
  worklet = null;
}
function stopSound() {
  stopMic();
  listen = false;
  $("listen").innerHTML = icon("mute");
  $("listen").classList.remove("active");
  ws?.close();
  ws = null;
  ctx?.close().catch(() => {});
  ctx = null;
  until = 0;
}
function openSound() {
  if (ws) return;
  ctx = new AudioContext({ sampleRate: 16000 });
  ctx.resume().catch(() => {});
  const sock = new WebSocket("wss://" + location.host + "/api/audio");
  ws = sock;
  sock.binaryType = "arraybuffer";
  sock.onmessage = (e) => {
    if (!listen || holding || ws !== sock || !ctx) return;
    const raw = new Int16Array(e.data),
      buffer = ctx.createBuffer(1, raw.length, 16000);
    buffer.getChannelData(0).set(Float32Array.from(raw, (v) => v / 32768));
    const out = ctx.createBufferSource();
    out.buffer = buffer;
    out.connect(ctx.destination);
    until = Math.max(until, ctx.currentTime + 0.02);
    if (until > ctx.currentTime + 0.35) return;
    out.start(until);
    until += buffer.duration;
  };
  sock.onclose = () => {
    if (ws === sock) {
      stopSound();
      toast("音频已断开，请检查麦克风占用或重新连接");
    }
  };
}
bind("listen", () => {
  if (listen) return stopSound();
  openSound();
  listen = true;
  $("listen").innerHTML = icon("sound");
  $("listen").classList.add("active");
});
async function speak() {
  if (holding || $("talk").disabled) return;
  const token = ++voiceId;
  holding = true;
  $("talk").classList.add("held");
  try {
    openSound();
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: {
        channelCount: 1,
        echoCancellation: true,
        noiseSuppression: true,
      },
    });
    if (token !== voiceId) {
      stream.getTracks().forEach((t) => t.stop());
      return;
    }
    mic = stream;
    await ctx.audioWorklet.addModule("/mic.js");
    if (token !== voiceId) return;
    worklet = new AudioWorkletNode(ctx, "packets");
    ctx.createMediaStreamSource(mic).connect(worklet);
    worklet.connect(ctx.destination);
    worklet.port.onmessage = (e) => {
      if (
        token === voiceId &&
        holding &&
        ws?.readyState === 1 &&
        ws.bufferedAmount < 10240
      )
        ws.send(e.data);
    };
  } catch {
    if (token === voiceId) {
      stopSound();
      toast("请允许麦克风权限并检查音频设备");
    }
  }
}
function release() {
  if (!holding) return;
  if (listen) stopMic();
  else stopSound();
}
$("talk").onpointerdown = (e) => {
  e.preventDefault();
  $("talk").setPointerCapture(e.pointerId);
  speak();
};
$("talk").onlostpointercapture =
  $("talk").onpointercancel =
  $("talk").onpointerup =
    release;
$("talk").oncontextmenu = (e) => e.preventDefault();
$("talk").onkeydown = (e) => {
  if (e.key === " " || e.key === "Enter") {
    e.preventDefault();
    speak();
  }
};
$("talk").onkeyup = release;
window.addEventListener("blur", release);
document.addEventListener("visibilitychange", () => {
  if (document.hidden) {
    stopSound();
    stopHd();
  }
});

setInterval(() => {
  const d = new Date();
  $("clock").textContent = day(d) + "  " + clock(d);
  refresh();
}, 1000);
setInterval(() => {
  if (logged && (!document.hidden || notifying)) feed().catch(() => {});
}, 4500);
enter().catch((e) => {
  signout();
  $("loginError").textContent = e.message;
});
