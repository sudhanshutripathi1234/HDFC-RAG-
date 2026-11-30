"use client";

import { FormEvent, PointerEvent, useEffect, useRef, useState } from "react";
import {
  ChatPayload,
  EXAMPLES,
  FACTS,
  FactId,
  SCHEMES,
  SchemeId,
  buildPrompt,
  detectScheme,
  recoveryChips,
  refusalTitle,
  relatedQuestions,
  schemeById,
  stripAnswerNoise,
} from "@/lib/catalog";

type ThreadState =
  | { kind: "loading"; question: string; phase: number; askedAt: string }
  | { kind: "answer"; question: string; data: ChatPayload; relatedOpen: boolean; useful: "up" | "down" | null }
  | { kind: "refusal"; question: string; data: ChatPayload };

const LOADING_STEPS = [
  "Policy check — objective scheme fact query",
  "Matching clause in SID & Monthly Factsheet",
  "Attaching single source citation & verification date",
];

function Icon({ name, fill = false, className = "" }: { name: string; fill?: boolean; className?: string }) {
  return (
    <span className={`material-symbols-outlined${fill ? " fill" : ""}${className ? ` ${className}` : ""}`}>
      {name}
    </span>
  );
}

function MarketBackground() {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const node = ref.current;
    if (!node || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let frame = 0;
    const onMove = (event: PointerEvent | globalThis.PointerEvent) => {
      const x = (event.clientX / window.innerWidth - 0.5) * 18;
      const y = (event.clientY / window.innerHeight - 0.5) * 12;
      if (frame) cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        node.style.setProperty("--parallax-x", `${-x}px`);
        node.style.setProperty("--parallax-y", `${-y}px`);
      });
    };
    window.addEventListener("pointermove", onMove, { passive: true });
    return () => {
      window.removeEventListener("pointermove", onMove);
      if (frame) cancelAnimationFrame(frame);
    };
  }, []);

  return (
    <div className="market-bg" ref={ref} aria-hidden="true">
      <svg className="market-live" viewBox="0 0 1200 420" preserveAspectRatio="none">
        <defs>
          <linearGradient id="candleUp" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#7ef0ff" stopOpacity="0.95" />
            <stop offset="100%" stopColor="#2bb7ff" stopOpacity="0.55" />
          </linearGradient>
          <linearGradient id="candleDn" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#9ad8ff" stopOpacity="0.7" />
            <stop offset="100%" stopColor="#3d6a9a" stopOpacity="0.35" />
          </linearGradient>
          <linearGradient id="volGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#4cc3ff" stopOpacity="0.55" />
            <stop offset="100%" stopColor="#16304f" stopOpacity="0" />
          </linearGradient>
        </defs>
        <g className="vol">
          {[
            [40, 280, 120], [90, 250, 150], [140, 300, 100], [190, 230, 170], [240, 270, 130],
            [290, 210, 190], [340, 260, 140], [390, 240, 160], [440, 200, 200], [490, 255, 145],
            [540, 220, 180], [590, 245, 155], [640, 190, 210], [690, 230, 170], [740, 205, 195],
            [790, 250, 150], [840, 175, 225], [890, 215, 185], [940, 195, 205], [990, 235, 165],
            [1040, 180, 220], [1090, 210, 190],
          ].map(([x, y, height]) => (
            <rect key={`${x}-${y}`} className="vol-bar" x={x} y={y} width="28" height={height} fill="url(#volGrad)" rx="4" />
          ))}
        </g>
        <path className="trend-soft" d="M40 300 C 140 290, 220 270, 300 250 S 460 230, 560 200 S 740 170, 860 150 S 1040 120, 1160 95" fill="none" stroke="#7eb6ff" strokeWidth="2" strokeDasharray="4 6" opacity="0.55" />
        <path className="trend" d="M40 280 C 130 260, 210 245, 290 220 S 450 190, 560 165 S 730 140, 850 115 S 1020 90, 1160 70" fill="none" stroke="#e08a5a" strokeWidth="2.5" opacity="0.9" />
        <g fill="#e08a5a">
          <circle className="trend" cx="40" cy="280" r="3.5" />
          <circle className="trend" cx="290" cy="220" r="3.5" />
          <circle className="trend" cx="560" cy="165" r="3.5" />
          <circle className="trend" cx="850" cy="115" r="3.5" />
          <circle className="trend" cx="1160" cy="70" r="3.5" />
        </g>
        <g className="candles" stroke="#b8ecff" strokeWidth="1.5">
          {[
            [70, 210, 290, 230, 42, "url(#candleUp)"],
            [130, 195, 285, 215, 50, "url(#candleDn)"],
            [190, 180, 270, 205, 45, "url(#candleUp)"],
            [250, 170, 255, 190, 48, "url(#candleUp)"],
            [310, 160, 250, 185, 40, "url(#candleDn)"],
            [370, 150, 240, 170, 52, "url(#candleUp)"],
            [430, 145, 230, 165, 44, "url(#candleUp)"],
            [490, 135, 225, 155, 50, "url(#candleDn)"],
            [550, 120, 210, 140, 48, "url(#candleUp)"],
            [610, 115, 205, 135, 46, "url(#candleUp)"],
            [670, 105, 195, 125, 50, "url(#candleDn)"],
            [730, 95, 185, 115, 48, "url(#candleUp)"],
            [790, 90, 175, 110, 42, "url(#candleUp)"],
            [850, 80, 165, 100, 45, "url(#candleDn)"],
            [910, 70, 155, 90, 48, "url(#candleUp)"],
            [970, 65, 145, 85, 40, "url(#candleUp)"],
            [1030, 55, 140, 75, 46, "url(#candleDn)"],
            [1090, 50, 130, 70, 42, "url(#candleUp)"],
          ].map(([x, y1, y2, rectY, height, fill]) => (
            <g className="candle" key={String(x)}>
              <line x1={x} y1={y1} x2={x} y2={y2} />
              <rect x={Number(x) - 8} y={rectY} width="16" height={height} fill={String(fill)} rx="2" />
            </g>
          ))}
        </g>
      </svg>
    </div>
  );
}

function ScopePanel({
  id,
  title,
  icon,
  tone,
  children,
}: {
  id: string;
  title: string;
  icon: string;
  tone: "can" | "cant";
  children: React.ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const [ready, setReady] = useState(false);

  function toggle() {
    if (open) {
      setOpen(false);
      return;
    }
    setOpen(true);
    if (!ready) window.setTimeout(() => setReady(true), 280);
  }

  return (
    <section className={`scope-panel scope-${tone}${open ? " is-open" : ""}`} data-scope-panel>
      <button className="scope-toggle" type="button" aria-expanded={open} aria-controls={id} onClick={toggle}>
        <span className="scope-head">
          <Icon name={icon} />
          {title}
        </span>
        <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
          <span className="hint">Click to see</span>
          <Icon name="expand_more" className="chevron" />
        </span>
      </button>
      <div className={`scope-body${open && !ready ? " is-loading" : ""}`} id={id} hidden={!open}>
        {open && !ready ? <Icon name="progress_activity" className="spin" /> : children}
      </div>
    </section>
  );
}

export function FactsApp() {
  const [schemeId, setSchemeId] = useState<SchemeId | null>(null);
  const [factId, setFactId] = useState<FactId | null>(null);
  const [contextSchemeId, setContextSchemeId] = useState<SchemeId | null>(null);
  const [homeValue, setHomeValue] = useState("");
  const [dockValue, setDockValue] = useState("");
  const [thread, setThread] = useState<ThreadState | null>(null);
  const [loading, setLoading] = useState(false);
  const [dark, setDark] = useState(false);
  const [toast, setToast] = useState("");
  const [toastOn, setToastOn] = useState(false);
  const [nav, setNav] = useState("console");
  const [logoPulse, setLogoPulse] = useState(false);
  const [newSpin, setNewSpin] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const toastTimer = useRef<number | null>(null);
  const schemeRowRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const on = localStorage.getItem("hdfc-mf-theme") === "dark";
    setDark(on);
    document.documentElement.classList.toggle("dark", on);
  }, []);

  useEffect(() => {
    document.documentElement.classList.toggle("dock-has-context", Boolean(contextSchemeId) || Boolean(thread));
  }, [contextSchemeId, thread]);

  useEffect(() => {
    if (thread?.kind !== "loading") return;
    const timer = window.setInterval(() => {
      setThread((current) => {
        if (!current || current.kind !== "loading" || current.phase >= 3) return current;
        return { ...current, phase: current.phase + 1 };
      });
    }, 450);
    return () => window.clearInterval(timer);
  }, [thread?.kind, thread?.kind === "loading" ? thread.question : ""]);

  function showToast(message: string) {
    setToast(message);
    setToastOn(true);
    if (toastTimer.current) window.clearTimeout(toastTimer.current);
    toastTimer.current = window.setTimeout(() => setToastOn(false), 1400);
  }

  function applyTheme(nextDark: boolean) {
    setDark(nextDark);
    document.documentElement.classList.toggle("dark", nextDark);
    localStorage.setItem("hdfc-mf-theme", nextDark ? "dark" : "light");
  }

  function resetHome() {
    setSchemeId(null);
    setFactId(null);
    setContextSchemeId(null);
    setThread(null);
    setLoading(false);
    setDockValue("");
    setHomeValue("");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function selectScheme(id: SchemeId) {
    setSchemeId(id);
    setFactId(null);
    setContextSchemeId(id);
    setHomeValue("");
  }

  function selectFact(id: FactId) {
    if (!schemeId) return;
    setFactId(id);
    setHomeValue(buildPrompt(schemeId, id));
  }

  async function ask(question: string) {
    const q = question.trim();
    if (!q || loading) return;
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    const detected = detectScheme(q, contextSchemeId || schemeId);
    if (detected) setContextSchemeId(detected);
    setHomeValue("");
    setDockValue("Retrieving official filings...");
    setLoading(true);
    setThread({
      kind: "loading",
      question: q,
      phase: 1,
      askedAt: new Date().toLocaleTimeString("en-IN", { hour12: false }),
    });

    try {
      const response = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: q }),
        signal: controller.signal,
      });
      const data = (await response.json().catch(() => ({}))) as Partial<ChatPayload> & { detail?: string };
      if (!response.ok) {
        setThread({
          kind: "refusal",
          question: q,
          data: {
            answer: data.detail || "Request failed. Please try a factual scheme question.",
            refused: true,
            refusal_reason: "oos",
            citation: null,
            last_updated: null,
          },
        });
        return;
      }
      const payload: ChatPayload = {
        answer: data.answer || "",
        refused: Boolean(data.refused),
        refusal_reason: data.refusal_reason ?? null,
        citation: data.citation ?? null,
        last_updated: data.last_updated ?? null,
      };
      setThread(payload.refused
        ? { kind: "refusal", question: q, data: payload }
        : { kind: "answer", question: q, data: payload, relatedOpen: false, useful: null });
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") {
        setThread(null);
        showToast("Retrieval stopped");
        return;
      }
      setThread({
        kind: "refusal",
        question: q,
        data: {
          answer: "Network error. Please try again with a factual scheme question.",
          refused: true,
          refusal_reason: "oos",
          citation: null,
          last_updated: null,
        },
      });
    } finally {
      abortRef.current = null;
      setLoading(false);
      setDockValue("");
    }
  }

  function stopAsk() {
    abortRef.current?.abort();
  }

  function onHomeSubmit(event: FormEvent) {
    event.preventDefault();
    void ask(homeValue);
  }

  function onDockSubmit(event: FormEvent) {
    event.preventDefault();
    if (loading) return;
    void ask(dockValue);
  }

  const activeScheme = schemeById(thread ? detectScheme(thread.question, contextSchemeId) : contextSchemeId);

  return (
    <>
      <MarketBackground />
      <div className="app">
        <header className="topbar">
          <div className="topbar-inner">
            <div className="brand">
              <button
                className={`logo${logoPulse ? " is-pulse" : ""}`}
                type="button"
                aria-label="Go to home"
                title="HDFC MF Facts home"
                onClick={() => {
                  setLogoPulse(true);
                  window.setTimeout(() => setLogoPulse(false), 560);
                  resetHome();
                  showToast("Back to console");
                }}
              >
                HDFC
              </button>
              <div>
                <h1>HDFC MF Facts <span className="badge">Direct</span></h1>
                <p>Regulatory Registry · Growth</p>
              </div>
            </div>
            <div className="top-actions">
              <button className="icon-btn" type="button" aria-label="Toggle theme" onClick={() => applyTheme(!dark)}>
                <Icon name={dark ? "dark_mode" : "routine"} />
              </button>
              <button className="icon-btn" type="button" aria-label="Account placeholder" title="No login required">
                <Icon name="person" />
              </button>
            </div>
          </div>
          <div className="notice-strip" role="note">
            <Icon name="shield" />
            <span><strong>Disclaimer:</strong> Facts-only. No investment advice.</span>
          </div>
        </header>

        <main>
          <section id="view-home" className="view home-layout" aria-label="Guided starters" hidden={Boolean(thread)}>
            <div className="home-main">
              <div>
                <div className="section-label">
                  <span>1. Select Direct Scheme</span>
                  <span className="count-box">5 Active Funds</span>
                </div>
                <div className="scheme-row" ref={schemeRowRef} role="listbox" aria-label="Covered schemes">
                  {SCHEMES.map((scheme) => {
                    const selected = schemeId === scheme.id;
                    return (
                      <button
                        key={scheme.id}
                        className={`scheme-pill${selected ? " selected" : ""}`}
                        type="button"
                        role="option"
                        aria-selected={selected}
                        onClick={() => selectScheme(scheme.id)}
                      >
                        {selected ? <Icon name="check_circle" fill /> : null}
                        <span>{scheme.label}</span>
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="fact-panel" hidden={!schemeId}>
                <div className="section-label">
                  <span>{schemeId ? `2. Select Metric for ${schemeById(schemeId)?.short}` : "2. Select Metric"}</span>
                  <span>HDFC Direct Growth</span>
                </div>
                <div className="fact-chips">
                  {FACTS.map((fact) => {
                    const selected = factId === fact.id;
                    return (
                      <button
                        key={fact.id}
                        className={`fact-chip${selected ? " selected" : ""}`}
                        type="button"
                        onClick={() => selectFact(fact.id)}
                      >
                        {selected ? <Icon name="done" fill /> : null}
                        <span>{fact.label}</span>
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="card composer-card">
                <div className="composer-meta">
                  <label htmlFor="home-input">Active Query Prompt</label>
                </div>
                <form className="composer-field" onSubmit={onHomeSubmit}>
                  <textarea
                    id="home-input"
                    rows={2}
                    maxLength={500}
                    placeholder="Query scheme facts..."
                    aria-label="Ask a factual question about an HDFC Direct Growth scheme"
                    value={homeValue}
                    onChange={(event) => setHomeValue(event.target.value)}
                    onKeyDown={(event) => {
                      if (event.key === "Enter" && !event.shiftKey) {
                        event.preventDefault();
                        void ask(homeValue);
                      }
                    }}
                  />
                  <div className="composer-actions">
                    <button
                      className="clear-btn"
                      type="button"
                      aria-label="Clear input"
                      hidden={!homeValue.trim()}
                      onClick={() => setHomeValue("")}
                    >
                      <Icon name="close" />
                    </button>
                    <button className="send-btn" type="submit" aria-label="Ask">
                      <Icon name="arrow_upward" />
                    </button>
                  </div>
                </form>
                <p className="tip">
                  <Icon name="lightbulb" />
                  <span><strong>Tip:</strong> Ask one scheme + one fact (e.g. exit load of Small Cap).</span>
                </p>
                <div className="examples" aria-label="Example questions">
                  <p className="section-label" style={{ margin: "12px 0 8px" }}><span>Example questions</span></p>
                  <div className="fact-chips">
                    {EXAMPLES.map((example) => (
                      <button
                        key={example.question}
                        className="fact-chip example-q"
                        type="button"
                        onClick={() => void ask(example.question)}
                      >
                        {example.label}
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            </div>

            <aside className="home-side" aria-label="Answer scope">
              <ScopePanel id="scope-can-body" title="What I can answer" icon="check_circle" tone="can">
                <p>Supported Direct Facts</p>
                <ul>
                  <li>Expense ratio</li>
                  <li>Exit load timelines</li>
                  <li>Statutory riskometer</li>
                  <li>Minimum SIP / Lumpsum</li>
                  <li>Statutory lock-in periods</li>
                  <li>Benchmark indices</li>
                </ul>
              </ScopePanel>
              <ScopePanel id="scope-cant-body" title="What I can't answer" icon="block" tone="cant">
                <p>Refused Subjective Queries</p>
                <ul>
                  <li>Investment advice</li>
                  <li>Return forecasts</li>
                  <li>Target prices</li>
                  <li>Peer ranking opinions</li>
                  <li>Regular plan distributor commissions</li>
                </ul>
              </ScopePanel>
            </aside>
          </section>

          <section id="view-thread" className="view" hidden={!thread} aria-live="polite" aria-label="Conversation">
            {thread?.kind === "loading" ? (
              <>
                <div className="user-query">
                  <div className="eyebrow">
                    <Icon name="record_voice_over" />
                    Audit Request
                    <span className="pill-tag" style={{ marginLeft: "auto" }}>{thread.askedAt} IST</span>
                  </div>
                  <p>{thread.question}</p>
                </div>
                <article className="card loading-card" aria-label="Retrieving verified scheme facts">
                  <div className="phase">
                    <strong style={{ color: "var(--primary)", fontSize: 14 }}>Statutory Verification Engine</strong>
                    <span>Phase {thread.phase} / 3</span>
                  </div>
                  <div className="progress"><span style={{ width: `${thread.phase * 33}%` }} /></div>
                  <div className="steps">
                    {LOADING_STEPS.map((label, index) => {
                      const step = index + 1;
                      const state = step < thread.phase ? "done" : step === thread.phase ? "live" : "";
                      const icon = step < thread.phase ? "check_circle" : step === thread.phase ? "progress_activity" : "radio_button_unchecked";
                      const status = step < thread.phase ? "OK" : step === thread.phase ? "LIVE" : "QUEUED";
                      return (
                        <div className={`step${state ? ` ${state}` : ""}`} key={label}>
                          <Icon name={icon} fill={step < thread.phase} className={step === thread.phase ? "spin" : ""} />
                          <span>{label}</span>
                          <span className="status">{status}</span>
                        </div>
                      );
                    })}
                  </div>
                  <div className="skeleton" aria-hidden="true">
                    <i style={{ width: "92%" }} />
                    <i style={{ width: "78%" }} />
                    <i style={{ width: "44%" }} />
                  </div>
                </article>
              </>
            ) : null}

            {thread?.kind === "answer" ? (
              <>
                <div className="user-query">
                  <div className="eyebrow">
                    <Icon name="record_voice_over" />
                    Direct Query
                  </div>
                  <p>{thread.question}</p>
                </div>
                <article className="card answer-card">
                  <div className="answer-head">
                    <div className="left">
                      <Icon name="verified" fill />
                      SEBI Certified Fact
                    </div>
                    <span className="tag">{activeScheme?.short || "Direct Growth"}</span>
                  </div>
                  <div className="answer-body">
                    {activeScheme ? <h2 className="scheme-title">{activeScheme.queryName}</h2> : null}
                    <p className="answer-text">{stripAnswerNoise(thread.data.answer)}</p>
                    {thread.data.last_updated ? (
                      <div className="source-box">
                        <div className="stamp">
                          <Icon name="event_note" />
                          <span className="source-label">Updated</span>
                          <strong className="mono source-value">{thread.data.last_updated}</strong>
                        </div>
                      </div>
                    ) : null}
                  </div>
                  <div className="action-row">
                    <button
                      className="action-btn"
                      type="button"
                      onClick={() => {
                        void navigator.clipboard.writeText(stripAnswerNoise(thread.data.answer));
                        showToast("Copied!");
                      }}
                    >
                      <Icon name="content_copy" /> Fact
                    </button>
                    <button
                      className="action-btn"
                      type="button"
                      disabled={!thread.data.citation}
                      onClick={() => {
                        if (thread.data.citation) window.open(thread.data.citation, "_blank", "noopener,noreferrer");
                      }}
                    >
                      <Icon name="north_east" /> Source
                    </button>
                    <button
                      className={`action-btn${thread.relatedOpen ? " active" : ""}`}
                      type="button"
                      onClick={() => setThread({ ...thread, relatedOpen: !thread.relatedOpen })}
                    >
                      <Icon name="forum" /> Related
                    </button>
                    <div className="useful">
                      Useful?
                      <button
                        className={`icon-btn${thread.useful === "up" ? " picked" : ""}`}
                        type="button"
                        aria-label="Helpful"
                        onClick={() => {
                          setThread({ ...thread, useful: "up" });
                          showToast("Thanks for the feedback");
                        }}
                      >
                        <Icon name="thumb_up" />
                      </button>
                      <button
                        className={`icon-btn${thread.useful === "down" ? " picked" : ""}`}
                        type="button"
                        aria-label="Not helpful"
                        onClick={() => {
                          setThread({ ...thread, useful: "down" });
                          showToast("Feedback noted");
                        }}
                      >
                        <Icon name="thumb_down" />
                      </button>
                    </div>
                  </div>
                  <div className="related" hidden={!thread.relatedOpen}>
                    <h3><span>Relevant Scheme Inquiries</span><span style={{ color: "var(--secondary)" }}>Tap to query</span></h3>
                    {relatedQuestions(activeScheme?.id ?? null).map((item) => (
                      <button key={item.question} className="related-chip" type="button" onClick={() => void ask(item.question)}>
                        <span className="left">
                          <Icon name={item.icon} />
                          <span>{item.label}</span>
                        </span>
                        <Icon name="arrow_forward" />
                      </button>
                    ))}
                  </div>
                </article>
              </>
            ) : null}

            {thread?.kind === "refusal" ? (
              <>
                <div className="user-query">
                  <div className="eyebrow">
                    <Icon name="person_search" />
                    Incoming User Query
                    <span className="pill-tag warn" style={{ marginLeft: "auto" }}>Non-Compliant</span>
                  </div>
                  <p style={{ display: "flex", gap: 8, alignItems: "flex-start" }}>
                    <Icon name="do_not_disturb_on" />
                    <span>{thread.question}</span>
                  </p>
                </div>
                <article className={`refusal-card${thread.data.refusal_reason === "insufficient_evidence" || thread.data.refusal_reason === "oos" ? " error-state" : ""}`}>
                  <header>
                    <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                      <Icon name={thread.data.refusal_reason === "insufficient_evidence" || thread.data.refusal_reason === "oos" ? "search_off" : "gavel"} />
                      {refusalTitle(thread.data.refusal_reason)}
                    </span>
                  </header>
                  <p>{stripAnswerNoise(thread.data.answer)}</p>
                  {thread.data.citation ? (
                    <a href={thread.data.citation} target="_blank" rel="noopener noreferrer">
                      View education / source <Icon name="north_east" />
                    </a>
                  ) : null}
                  {thread.data.last_updated ? (
                    <div className="mono" style={{ fontSize: 11, opacity: 0.85 }}>
                      Last updated from sources: {thread.data.last_updated}
                    </div>
                  ) : null}
                </article>
                <div className="card recovery">
                  <h3><Icon name="swap_calls" /> Ask an objective fact instead</h3>
                  <p>Tap a verified statutory metric below to convert your query instantly.</p>
                  {recoveryChips(thread.question).map((chip) => (
                    <button key={chip.question} className="related-chip" type="button" onClick={() => void ask(chip.question)}>
                      <span className="left">
                        <Icon name={chip.icon} />
                        <span>{chip.label}</span>
                      </span>
                      <Icon name="arrow_forward" />
                    </button>
                  ))}
                  <div className="section-label" style={{ marginTop: 4 }}>
                    <span>Browse Registry Scheme Facts</span>
                    <span>5 Direct Plans</span>
                  </div>
                  <div className="scheme-row">
                    {SCHEMES.map((scheme) => (
                      <button
                        key={scheme.id}
                        className="scheme-pill"
                        type="button"
                        onClick={() => {
                          setSchemeId(scheme.id);
                          setFactId(null);
                          setContextSchemeId(scheme.id);
                          setThread(null);
                        }}
                      >
                        <span style={{ width: 6, height: 6, borderRadius: 999, background: "var(--secondary)", display: "inline-block" }} />
                        <span>{scheme.label}</span>
                      </button>
                    ))}
                  </div>
                  <div className="home-actions">
                    <button className="ghost-btn" type="button" onClick={resetHome}>
                      <Icon name="home" /> Reset to Home
                    </button>
                    <button className="ghost-btn" type="button" onClick={resetHome}>
                      <Icon name="refresh" /> New Query
                    </button>
                  </div>
                </div>
              </>
            ) : null}
          </section>
        </main>

        <div className="dock" id="dock">
          <div className="context-bar" hidden={!contextSchemeId && !thread}>
            <button
              className={`new-btn${newSpin ? " is-spinning" : ""}`}
              type="button"
              aria-label="Start a new question"
              onClick={() => {
                setNewSpin(true);
                window.setTimeout(() => setNewSpin(false), 480);
                resetHome();
              }}
            >
              <Icon name="restart_alt" className="new-btn-icon" />
              New
            </button>
          </div>
          <form className="dock-form" onSubmit={onDockSubmit}>
            <Icon name={loading ? "hourglass_top" : "search"} />
            <input
              type="text"
              maxLength={500}
              placeholder={thread && !loading ? "Query next factual metric..." : "Ask a factual metric (e.g. exit load)..."}
              autoComplete="off"
              value={dockValue}
              disabled={loading}
              onChange={(event) => setDockValue(event.target.value)}
            />
            <button className="stop-btn" type="button" hidden={!loading} onClick={stopAsk}>
              <Icon name="stop" fill />
              Stop
            </button>
            <button className="send-btn" type="submit" aria-label="Ask" hidden={loading}>
              <Icon name="arrow_upward" />
            </button>
          </form>
          <div className="dock-meta">
            <span><Icon name="verified_user" /> Factual query engine active</span>
            <span>Zero subjective profiling</span>
          </div>
        </div>

        <nav className="bottom-nav" aria-label="Primary">
          {[
            ["console", "query_stats", "Console"],
            ["schemes", "table_chart_view", "Schemes"],
            ["verify", "verified", "Verify"],
            ["filings", "description", "Filings"],
          ].map(([id, icon, label]) => (
            <button
              key={String(id)}
              className={`nav-item${nav === id ? " active" : ""}`}
              type="button"
              title={id === "schemes" ? "Jump to schemes" : id === "verify" ? "Facts-only mode" : id === "filings" ? "Source filings via answers" : undefined}
              onClick={() => {
                setNav(String(id));
                if (id === "schemes" || id === "console") {
                  setThread(null);
                  setLoading(false);
                  if (id === "schemes") schemeRowRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
                } else if (id === "verify") {
                  showToast("Facts-only mode is always on");
                } else if (id === "filings") {
                  showToast("Open a Source link from any answer");
                }
              }}
            >
              <Icon name={String(icon)} fill={id === "console"} />
              {label}
            </button>
          ))}
        </nav>
      </div>
      <div className={`toast${toastOn ? " show" : ""}`} role="status">{toast}</div>
    </>
  );
}
