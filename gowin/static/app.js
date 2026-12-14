"use strict";

const el = (id) => document.getElementById(id);
const sideLabel = (side) => side === 1 ? "黑方" : "白方";
const coord = (row, col) => String.fromCharCode(65 + col) + (row + 1);

class BoardView {
  constructor(canvas, onPlay, onInvalid) {
    this.canvas = canvas;
    this.context = canvas.getContext("2d");
    this.onPlay = onPlay;
    this.onInvalid = onInvalid;
    this.state = null;
    this.hover = null;
    new ResizeObserver(() => this.draw()).observe(canvas);
    canvas.addEventListener("pointermove", (event) => {
      this.hover = this.pointAt(event);
      this.draw();
    });
    canvas.addEventListener("pointerleave", () => { this.hover = null; this.draw(); });
    canvas.addEventListener("blur", () => { this.hover = null; this.draw(); });
    canvas.addEventListener("click", (event) => {
      const point = this.pointAt(event);
      if (!point) return this.onInvalid("请点击棋盘内的落点。");
      this.onPlay(coord(...point));
    });
    canvas.addEventListener("keydown", (event) => this.key(event));
  }

  get size() {
    const value = el("size").valueAsNumber;
    return this.state?.size ?? (Number.isInteger(value) && value >= 8 && value <= 19 ? value : 8);
  }
  get reversi() { return (this.state?.kind ?? el("kind").value) === "reversi"; }

  update(state) {
    if (this.state?.size !== state?.size) this.hover = null;
    this.state = state;
    this.draw();
  }

  geometry() {
    const width = this.canvas.getBoundingClientRect().width;
    if (this.reversi) {
      const border = Math.max(22, width * 0.054);
      const step = (width - 2 * border) / this.size;
      return { width, margin: border + step / 2, step };
    }
    const margin = Math.max(25, width * 0.08, width * 0.84 / this.size);
    return { width, margin, step: (width - 2 * margin) / (this.size - 1) };
  }

  pointAt(event) {
    const { margin, step } = this.geometry();
    const rect = this.canvas.getBoundingClientRect();
    const row = Math.round((event.clientY - rect.top - margin) / step);
    const col = Math.round((event.clientX - rect.left - margin) / step);
    return row >= 0 && row < this.size && col >= 0 && col < this.size ? [row, col] : null;
  }

  key(event) {
    const arrows = { ArrowUp: [-1, 0], ArrowDown: [1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1] };
    if (event.key === "Enter" && this.hover) {
      event.preventDefault();
      this.onPlay(coord(...this.hover));
    } else if (arrows[event.key]) {
      event.preventDefault();
      const [dy, dx] = arrows[event.key];
      const [row, col] = this.hover ?? [Math.floor(this.size / 2), Math.floor(this.size / 2)];
      const clamp = (n) => Math.max(0, Math.min(this.size - 1, n));
      this.hover = [clamp(row + dy), clamp(col + dx)];
      this.draw();
    }
  }

  draw() {
    const { width, margin, step } = this.geometry();
    if (!width) return;
    const canvas = this.canvas;
    const pixels = Math.round(width * window.devicePixelRatio);
    if (canvas.width !== pixels || canvas.height !== pixels) canvas.width = canvas.height = pixels;
    const g = this.context;
    g.setTransform(pixels / width, 0, 0, pixels / width, 0, 0);
    if (this.reversi) this.drawSquares(g, width, margin, step);
    else this.drawBoard(g, width, margin, step);
    const radius = step * 0.43;
    this.state?.cells.forEach((stone, index) => {
      if (stone === 0) return;
      const x = margin + step * (index % this.size);
      const y = margin + step * Math.floor(index / this.size);
      this.drawStone(g, x, y, radius, stone);
      if (index === this.state.last) {
        g.strokeStyle = stone === 1 ? "#f0c88d" : "#956234";
        g.lineWidth = 1.6;
        g.beginPath();
        g.arc(x, y, Math.max(2, radius * 0.24), 0, 2 * Math.PI);
        g.stroke();
      }
    });
    if (!this.hover || !this.state || this.state.outcome || this.state.replay || this.state.ai_pending) return;
    const [row, col] = this.hover;
    const x = margin + step * col;
    const y = margin + step * row;
    if (!this.state.cells[row * this.size + col]) {
      g.save();
      g.globalAlpha = 0.45;
      this.drawStone(g, x, y, radius, this.state.side);
      g.restore();
    } else {
      g.strokeStyle = "#9e352d";
      g.lineWidth = 2;
      g.beginPath();
      g.arc(x, y, radius, 0, 2 * Math.PI);
      g.stroke();
    }
  }

  drawSquares(g, width, margin, step) {
    const edge = margin - step / 2;
    g.fillStyle = "#234d40";
    g.fillRect(0, 0, width, width);
    g.font = Math.min(15, step * .42) + "px system-ui";
    g.textAlign = "center";
    g.textBaseline = "middle";
    for (let r = 0; r < this.size; r++) {
      const center = margin + r * step;
      g.fillStyle = "#eee9d4";
      g.fillText(String(r+1), edge/2, center);
      g.fillText(String.fromCharCode(65+r), center, edge/2);
      for (let c = 0; c < this.size; c++) {
        g.fillStyle = (r+c)%2 ? "#4d896f" : "#528f75";
        g.fillRect(edge+c*step+.6, edge+r*step+.6, step-1.2, step-1.2);
      }
    }
    g.fillStyle = "#c5e2ce";
    for (const i of this.state?.legal ?? []) {
      g.beginPath();
      g.arc(margin+(i%this.size)*step, margin+Math.floor(i/this.size)*step, step*.085, 0, Math.PI*2);
      g.fill();
    }
  }

  drawBoard(g, width, margin, step) {
    const surface = g.createLinearGradient(0, 0, width, width);
    surface.addColorStop(0, "#efd3a3");
    surface.addColorStop(0.52, "#e5b97d");
    surface.addColorStop(1, "#d2a065");
    g.fillStyle = surface;
    g.fillRect(0, 0, width, width);
    g.lineWidth = 1;
    g.strokeStyle = "#784d2c12";
    g.beginPath();
    for (let y = 4; y < width; y += 5.1) {
      g.moveTo(0, y);
      g.bezierCurveTo(width * .32, y + Math.sin(y) * 6, width * .71, y - 3, width, y + 1);
    }
    g.stroke();

    g.strokeStyle = "#553b26a1";
    g.fillStyle = "#503923";
    g.textAlign = "center";
    g.textBaseline = "middle";
    g.font = Math.min(13, step * .43) + "px system-ui";
    const end = width - margin;
    g.beginPath();
    for (let i = 0; i < this.size; i += 1) {
      const p = margin + i * step;
      g.moveTo(margin, p);
      g.lineTo(end, p);
      g.moveTo(p, margin);
      g.lineTo(p, end);
      g.fillText(String.fromCharCode(65 + i), p, margin * .36);
      g.fillText(String(i + 1), margin * .36, p);
    }
    g.stroke();
    const stars = {
      9: [[2, 2], [2, 6], [4, 4], [6, 2], [6, 6]],
      13: [[3, 3], [3, 9], [6, 6], [9, 3], [9, 9]],
      19: [3, 9, 15].flatMap((row) => [3, 9, 15].map((col) => [row, col])),
    };
    for (const [row, col] of stars[this.size] ?? []) {
      g.beginPath();
      g.arc(margin + col * step, margin + row * step, Math.min(3, step * .12), 0, 2 * Math.PI);
      g.fill();
    }
  }

  drawStone(g, x, y, radius, stone) {
    g.fillStyle = "#2c1b1945";
    g.beginPath();
    g.arc(x + radius * .09, y + radius * .14, radius, 0, 2 * Math.PI);
    g.fill();
    const fill = g.createRadialGradient(x - radius * .34, y - radius * .42, 0, x, y, radius);
    fill.addColorStop(0, stone === 1 ? "#555e5c" : "#fffefa");
    fill.addColorStop(1, stone === 1 ? "#1a1e1d" : "#e5dcd0");
    g.beginPath();
    g.arc(x, y, radius, 0, 2 * Math.PI);
    g.fillStyle = fill;
    g.fill();
    g.lineWidth = 1;
    g.strokeStyle = stone === 1 ? "#171c1a" : "#b6a28b";
    g.stroke();
  }
}

class Gui {
  constructor() {
    this.state = null;
    this.busy = false;
    this.paused = false;
    this.logins = [null, null];
    this.timer = null;
    this.fileAction = "load";
    for (const color of ["black","white"]) {
      for (const [value, label] of [["human","玩家"],["ai1","AI 一级 · 随机"],["ai2","AI 二级 · 评分"]]) {
        el(color).add(new Option(label, value));
      }
    }
    this.board = new BoardView(el("board"),
      (coordinate) => {
        if (this.state?.replay) return this.feedback("正在观看录像。");
        this.act("play", { coordinate });
      },
      (message) => this.feedback(message, true));
    el("setup").addEventListener("submit", (event) => {
      event.preventDefault();
      this.paused = false;
      this.act("new", { kind: el("kind").value, size: el("size").valueAsNumber,
        black: el("black").value, white: el("white").value });
    });
    for (const action of ["restart", "undo", "pass", "resign"]) {
      el(action).addEventListener("click", () => this.act(action));
    }
    el("save").addEventListener("click", () => this.save());
    for (const [id, action] of [["load","load"],["open-record","replay"]]) {
      el(id).addEventListener("click", () => { this.fileAction = action; el("file").click(); });
    }
    el("kind").onchange = () => {
      if (el("kind").value === "reversi") el("size").value = 8;
      this.board.draw();
    };
    el("pause-ai").onclick = () => { this.paused = !this.paused; this.render(); };
    for (const id of ["replay","prev","next","exit"]) el(id).onclick = () => this.act(id);
    el("seek").onchange = () => this.act("seek", {position: Number(el("seek").value)});
    el("credentials").onsubmit = event => {
      event.preventDefault();
      const password = el("password").value;
      el("password").value = "";
      this.act(event.submitter?.value || "login", {seat:el("seat").value, name:el("name").value, password});
    };
    el("logout").onclick = () => this.act("logout", {seat:el("seat").value});
    el("library").onclick = () => this.request("/api/library", undefined, async response => {
      const data = await response.json();
      const list = el("recordings");
      list.replaceChildren();
      if (!data.library.length) list.textContent = "当前登录账号暂无录像。";
      for (const entry of data.library) {
        const button = document.createElement("button");
        button.textContent = entry.label + " · " + entry.id.slice(0,8) + " · 回放";
        button.onclick = () => this.act("watch", {id:entry.id});
        list.append(button);
      }
    });
    el("file").addEventListener("change", () => {
      const [file] = el("file").files;
      el("file").value = "";
      if (file) this.load(file);
    });
    el("tips-toggle").addEventListener("click", () => {
      const hidden = !el("tips").hidden;
      el("tips").hidden = hidden;
      el("tips-toggle").textContent = hidden ? "显示提示" : "隐藏提示";
      el("tips-toggle").setAttribute("aria-expanded", String(!hidden));
    });
    this.request("/api/state");
  }

  render() {
    const s = this.state;
    clearTimeout(this.timer);
    const replay = s?.replay;
    const active = Boolean(s && !s.outcome && !replay);
    const human = active && !s.ai_pending;
    el("playback").hidden = !replay;
    if (replay) {
      el("position").textContent = "录像 " + replay.step + " / " + replay.total + "　" + replay.message;
      el("seek").max = replay.total; el("seek").value = replay.step;
      el("prev").disabled = this.busy || replay.step === 0;
      el("next").disabled = this.busy || replay.step === replay.total;
    }
    const players = s?.players ?? [];
    el("seats").replaceChildren(...players.map((p, i) => {
      const tag = document.createElement("span");
      tag.className = active && s.side === i+1 ? "current" : "";
      tag.textContent = sideLabel(i+1) + " · " + p.label + (p.name ? "　" + p.games + " 场 / " + p.wins + " 胜" : "");
      return tag;
    }));
    el("signed").textContent = "黑方 " + (this.logins[0] || "游客") + "　白方 " + (this.logins[1] || "游客");
    for (const field of el("credentials").elements) field.disabled = this.busy || active || !!replay;
    el("logout").disabled = this.busy || active || !!replay;
    el("pause-ai").hidden = !active || players.every(p => p.role === "human");
    el("pause-ai").textContent = this.paused ? "继续 AI" : "暂停 AI";
    el("replay").disabled = this.busy || !s || !!replay;
    el("open-record").disabled = this.busy;
    if (s?.ai_pending && !this.busy && !this.paused) {
      this.timer = setTimeout(() => this.act("ai", {token:s.token}), 480);
    }
    el("board-title").textContent = s?.label ?? "棋盘";
    el("board-size").textContent = s ? s.size + " × " + s.size : "";
    const heading = document.createElement("div");
    heading.className = "turn";
    if (active) {
      const stone = document.createElement("span");
      stone.className = s.side === 1 ? "stone black" : "stone";
      heading.append(stone, "轮到 " + sideLabel(s.side));
    } else {
      heading.textContent = s?.outcome ?? (replay ? "录像回放" : "当前没有对局");
    }
    const details = document.createElement("div");
    if (s) {
      const captures = s.allows_pass ? " · 提子 黑 " + s.captures[0] + " / 白 " + s.captures[1] : "";
      details.textContent = "第 " + s.turns + " 步 · 剩余悔棋 " + s.undo_left + " 次" + captures;
      if (s.kind === "reversi") details.textContent += " · 黑 " + s.discs[0] + " / 白 " + s.discs[1];
      if (s.allows_pass && s.passes) details.textContent += " · 连续虚着 " + s.passes + " 次";
    }
    el("status").replaceChildren(heading, details);
    for (const id of ["kind", "size", "start", "black", "white"]) el(id).disabled = this.busy || active || !!replay;
    el("restart").disabled = this.busy || !active;
    el("undo").disabled = this.busy || !s || !!replay || !s.turns || !s.undo_left;
    el("pass").disabled = this.busy || !human || !s.allows_pass;
    el("resign").disabled = this.busy || !human;
    el("save").disabled = this.busy || !s || !!replay;
    el("load").disabled = this.busy || !!replay;
    this.board.update(s);
  }

  feedback(message, error = false) {
    el("feedback").textContent = message;
    el("feedback").classList.toggle("error", error);
  }

  async request(path, body, onResponse) {
    if (this.busy) return;
    this.busy = true;
    this.render();
    try {
      const response = await fetch(path, body === undefined ? {} : {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body,
      });
      if (response.ok && onResponse) {
        await onResponse(response);
      } else {
        const data = await response.json();
        if ("state" in data) this.state = data.state;
        if (data.logins) {
          if (JSON.stringify(this.logins) !== JSON.stringify(data.logins)) el("recordings").replaceChildren();
          this.logins = data.logins;
        }
        if (!response.ok && this.state?.ai_pending) this.paused = true;
        if (data.message) this.feedback(data.message, !response.ok);
      }
    } catch {
      if (this.state?.ai_pending) this.paused = true;
      this.feedback("与本机服务通信失败，请确认程序仍在运行。", true);
    } finally {
      this.busy = false;
      this.render();
    }
  }

  act(action, fields = {}) {
    return this.request("/api/action", JSON.stringify({ action, ...fields }));
  }

  load(file) {
    if (file.size > 1024 * 1024) return this.feedback("存档超过 1 MiB。", true);
    return this.request("/api/" + this.fileAction, file);
  }

  save() {
    return this.request("/api/archive", undefined, async (response) => {
      const url = URL.createObjectURL(await response.blob());
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = "go-win-" + this.state.kind + ".gowin.json";
      anchor.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      this.feedback("已导出存档，请在浏览器下载记录中查看。");
    });
  }
}

new Gui();
