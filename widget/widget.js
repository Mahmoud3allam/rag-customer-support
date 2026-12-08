/*
 * RAG Customer Support — embeddable chat widget.
 *
 * A client adds ONE line to their website:
 *   <script src="https://YOUR-API/widget/widget.js" data-key="pk_live_..." defer></script>
 *
 * Optional attributes: data-api (API base URL, default: where this script came from),
 * data-color (brand colour), data-greeting (first bot message), data-title (header,
 * default "<Company> Support"), data-subtitle (small header line).
 *
 * No framework, no build step. Everything lives inside a Shadow DOM: a sealed-off piece
 * of the page, so the client's CSS can't break the widget and ours can't break their site.
 * (iOS analogy: a self-contained child view controller with its own appearance.)
 */
(function () {
  "use strict";

  const script = document.currentScript;
  if (!script) return;
  const KEY = script.dataset.key;
  if (!KEY) { console.error("[support-widget] missing data-key"); return; }
  const API = (script.dataset.api || new URL(script.src).origin).replace(/\/$/, "");
  const COLOR = script.dataset.color || "#2f5bea";
  const GREETING = script.dataset.greeting || "Hi! Ask me anything about our products, orders or policies.";
  const TITLE = script.dataset.title || null;
  const SUBTITLE = script.dataset.subtitle || "AI assistant · answers from our help center";
  // Remember the conversation per key, so refreshing the page keeps the chat.
  const STORE = "support-widget:" + KEY.slice(0, 16);

  const STATUS_TEXT = {
    rewrite_query: "Understanding your question…",
    retrieve: "Searching the help center…",
    grade: "Checking what I found…",
    generate: "Writing an answer…",
  };

  // ------------------------------------------------------------------ DOM + styles
  const host = document.createElement("div");
  host.id = "support-widget";
  document.body.appendChild(host);
  const root = host.attachShadow({ mode: "open" });

  root.innerHTML = `
    <style>
      :host { all: initial; }
      * { box-sizing: border-box; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
      .launcher { position: fixed; right: 20px; bottom: 20px; width: 58px; height: 58px; border-radius: 50%;
        border: none; background: ${COLOR}; color: #fff; cursor: pointer; box-shadow: 0 8px 24px rgba(0,0,0,.22);
        display: grid; place-items: center; z-index: 2147483000; transition: transform .15s; }
      .launcher:hover { transform: scale(1.06); }
      .launcher svg { width: 26px; height: 26px; }
      .panel { position: fixed; right: 20px; bottom: 90px; width: min(380px, calc(100vw - 40px));
        height: min(580px, calc(100vh - 120px)); background: #fff; border-radius: 16px; overflow: hidden;
        box-shadow: 0 16px 48px rgba(0,0,0,.25); display: none; flex-direction: column; z-index: 2147483000; }
      .panel.open { display: flex; }
      header { background: ${COLOR}; color: #fff; padding: 14px 16px; display: flex; align-items: center; gap: 10px; }
      header .title { font-weight: 600; font-size: 15px; flex: 1; }
      header .sub { font-size: 12px; opacity: .85; font-weight: 400; display: block; }
      header button { background: none; border: none; color: #fff; font-size: 13px; cursor: pointer; opacity: .85; }
      header button:hover { opacity: 1; text-decoration: underline; }
      .messages { flex: 1; overflow-y: auto; padding: 16px; display: flex; flex-direction: column; gap: 10px;
        background: #f6f7f9; }
      .msg { max-width: 85%; padding: 10px 13px; border-radius: 14px; font-size: 14px; line-height: 1.45;
        color: #1d1f23; white-space: normal; overflow-wrap: anywhere; }
      .user { align-self: flex-end; background: ${COLOR}; color: #fff; border-bottom-right-radius: 4px; }
      .bot { align-self: flex-start; background: #fff; border: 1px solid #e4e6eb; border-bottom-left-radius: 4px; }
      .bot sup { color: ${COLOR}; font-weight: 600; font-size: 10px; margin-left: 1px; }
      .status { align-self: flex-start; font-size: 12px; color: #6b7280; font-style: italic; padding: 0 4px; }
      .sources { margin-top: 8px; padding-top: 8px; border-top: 1px solid #eef0f3; font-size: 12px; color: #6b7280; }
      .sources div { margin-top: 2px; }
      .tag { display: inline-block; margin-top: 8px; font-size: 11px; padding: 2px 8px; border-radius: 99px;
        background: #fff4e5; color: #9a5b00; }
      .error { background: #fdecec; border-color: #f5c2c2; }
      form { display: flex; gap: 8px; padding: 12px; border-top: 1px solid #e4e6eb; background: #fff; }
      textarea { flex: 1; resize: none; border: 1px solid #d5d8de; border-radius: 10px; padding: 9px 11px;
        font-size: 14px; max-height: 110px; outline: none; }
      textarea:focus { border-color: ${COLOR}; }
      form button { border: none; background: ${COLOR}; color: #fff; border-radius: 10px; padding: 0 14px;
        font-weight: 600; cursor: pointer; }
      form button:disabled { opacity: .5; cursor: default; }
      .footer { text-align: center; font-size: 10px; color: #9ca3af; padding: 0 0 8px; background: #fff; }
    </style>
    <button class="launcher" aria-label="Open support chat">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"
           stroke-linejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>
    </button>
    <section class="panel" role="dialog" aria-label="Support chat">
      <header>
        <div class="title"><span class="company">Support</span><span class="sub"></span></div>
        <button class="reset" title="Start a new conversation">New chat</button>
        <button class="close" aria-label="Close chat">✕</button>
      </header>
      <div class="messages" aria-live="polite"></div>
      <form>
        <textarea rows="1" placeholder="Type your question…" aria-label="Your question" maxlength="2000"></textarea>
        <button type="submit">Send</button>
      </form>
      <div class="footer">AI answers can be wrong. Sources are listed under each answer.</div>
    </section>`;

  const $ = (selector) => root.querySelector(selector);
  const panel = $(".panel"), messages = $(".messages"), input = $("textarea"), sendButton = $("form button");
  let busy = false;

  // ------------------------------------------------------------------ helpers
  class UserFacingError extends Error {
    constructor(message, status) { super(message); this.status = status; }
  }

  function escapeHtml(text) {
    return text.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  /** Tiny, safe formatter: escape everything first, then add **bold**, [n] citations, line breaks. */
  function format(text) {
    return escapeHtml(text)
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/\[(\d+)\]/g, "<sup>[$1]</sup>")
      .replace(/\n/g, "<br>");
  }

  function addMessage(kind, html) {
    const el = document.createElement("div");
    el.className = "msg " + kind;
    el.innerHTML = html;
    messages.appendChild(el);
    messages.scrollTop = messages.scrollHeight;
    return el;
  }

  function setStatus(text) {
    let el = $(".status");
    if (!text) { if (el) el.remove(); return; }
    if (!el) { el = document.createElement("div"); el.className = "status"; messages.appendChild(el); }
    el.textContent = text;
    messages.scrollTop = messages.scrollHeight;
  }

  function conversationId() { return localStorage.getItem(STORE) || null; }

  /**
   * Read Server-Sent Events from a fetch() response.
   * (EventSource can't send POST bodies or headers, so we parse the stream ourselves.)
   * Each event is "event: name\ndata: {json}\n\n". Like `for try await line in bytes.lines` in Swift.
   */
  async function* readEvents(response) {
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let boundary;
      while ((boundary = buffer.indexOf("\n\n")) !== -1) {
        const raw = buffer.slice(0, boundary);
        buffer = buffer.slice(boundary + 2);
        const dataLine = raw.split("\n").find((line) => line.startsWith("data: "));
        if (dataLine) yield JSON.parse(dataLine.slice(6));
      }
    }
  }

  // ------------------------------------------------------------------ chat
  async function send(question) {
    busy = true; sendButton.disabled = true;
    addMessage("user", escapeHtml(question));
    setStatus("Thinking…");
    let bubble = null, text = "";

    try {
      const response = await fetch(API + "/v1/chat", {
        method: "POST",
        headers: { "Authorization": "Bearer " + KEY, "Content-Type": "application/json" },
        body: JSON.stringify({ message: question, conversation_id: conversationId() }),
      });
      if (!response.ok) {
        // 429 = too fast or daily limit reached, 403 = wrong website: show the server's reason.
        const problem = await response.json().catch(() => ({}));
        throw new UserFacingError(problem.detail || "HTTP " + response.status, response.status);
      }

      for await (const event of readEvents(response)) {
        if (event.type === "start") {
          localStorage.setItem(STORE, event.conversation_id);
        } else if (event.type === "status") {
          if (STATUS_TEXT[event.step]) setStatus(STATUS_TEXT[event.step]);
        } else if (event.type === "token") {
          setStatus(null);
          if (!bubble) bubble = addMessage("bot", "");
          text += event.text;
          bubble.innerHTML = format(text);
          messages.scrollTop = messages.scrollHeight;
        } else if (event.type === "done") {
          setStatus(null);
          if (!bubble) bubble = addMessage("bot", "");
          let html = format(event.answer || text);
          if (event.citations && event.citations.length) {
            html += '<div class="sources">' + event.citations
              .map((c) => `<div>[${c.number}] ${escapeHtml(c.label)}</div>`).join("") + "</div>";
          }
          if (event.escalated) html += '<span class="tag">Passed to our support team</span>';
          bubble.innerHTML = html;
        } else if (event.type === "error") {
          throw new Error(event.message);
        }
      }
    } catch (error) {
      setStatus(null);
      const message = error instanceof UserFacingError && [403, 429].includes(error.status)
        ? escapeHtml(error.message)
        : "Sorry, I couldn't reach the assistant right now. Please try again in a moment.";
      addMessage("bot error", message);
      console.error("[support-widget]", error);
    } finally {
      busy = false; sendButton.disabled = false;
      messages.scrollTop = messages.scrollHeight;
      input.focus();
    }
  }

  // ------------------------------------------------------------------ wiring
  function open() { panel.classList.add("open"); input.focus(); }
  function close() { panel.classList.remove("open"); }

  $(".launcher").addEventListener("click", () => panel.classList.contains("open") ? close() : open());
  $(".close").addEventListener("click", close);
  $(".reset").addEventListener("click", () => {
    localStorage.removeItem(STORE);
    messages.innerHTML = "";
    addMessage("bot", format(GREETING));
  });
  root.addEventListener("keydown", (e) => { if (e.key === "Escape") close(); });

  $("form").addEventListener("submit", (e) => {
    e.preventDefault();
    const question = input.value.trim();
    if (!question || busy) return;
    input.value = "";
    input.style.height = "auto";
    send(question);
  });
  // Enter sends, Shift+Enter adds a new line; the box grows with its content.
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("form").requestSubmit(); }
  });
  input.addEventListener("input", () => {
    input.style.height = "auto";
    input.style.height = Math.min(input.scrollHeight, 110) + "px";
  });

  $(".sub").textContent = SUBTITLE;
  if (TITLE) $(".company").textContent = TITLE;
  addMessage("bot", format(GREETING));
  fetch(API + "/v1/config", { headers: { "Authorization": "Bearer " + KEY } })
    .then((r) => r.ok ? r.json() : null)
    .then((config) => { if (config && !TITLE) $(".company").textContent = config.company + " Support"; })
    .catch(() => {});
})();
