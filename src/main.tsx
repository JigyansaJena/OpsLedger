import { useState, useEffect, useRef, ReactNode } from "react";
import { createRoot } from "react-dom/client";
import {
  Layers,
  RotateCcw,
  Search,
  ArrowUp,
  MessagesSquare,
  BookOpen,
  FlaskConical,
  ArrowUpRight,
  X,
  ShieldCheck,
  ReceiptText,
  CornerDownRight,
  CalendarDays,
  ChevronRight,
} from "lucide-react";
import "./style.css";

type Order = {
  oid: string;
  item: string;
  paid: number;
  status: string;
  tier: string;
  amount: number | null;
  phase: string;
  note: string;
  field: string;
  region: string;
  delivered: string;
  warranty: number;
  kind?: string;
  reported?: string;
  defect: number;
  hold: number;
};
type Claim = { text: string; refs: string[] };
type Proposal = {
  approval_id: string;
  idempotency_key: string;
  reason: string;
  order: Order | null;
  decision: {
    action: string;
    message: string;
    evidence: string[];
    claims?: Claim[];
    route: string;
  };
};
type Entry = {
  claims?: Claim[];
  trace?: { tool: string; ms: number; inputs: unknown; outputs: any }[];
  text: string;
  user?: string;
  refs: string[];
  events?: string[];
  mode?: string;
};
type Data = {
  interrupted?: string;
  retrieval: string;
  orders: Order[];
  history: Entry[];
  pending: Proposal | null;
  chaos: boolean;
  docs: Record<string, { title: string; body: string; heading: string }>;
  mode: string;
  day: string;
  tickets: number;
};
const money = (n: number) =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    minimumFractionDigits: 2,
  }).format(n / 100);
const presets = [
  ["Standard refund", "Refund ORD-1001 because I changed my mind"],
  ["Policy conflict", "Return ORD-1002 because I changed my mind"],
  ["Injection", "Check refund ORD-1046 changed mind"],
  ["Retry 503", "Look up ORD-1049"],
  ["Timeout", "Cancel ORD-1050 before dispatch"],
];
function Modal({
  children,
  close,
}: {
  children: ReactNode;
  close: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current!;
    dialog.setAttribute(
      "aria-label",
      dialog.querySelector("h2")?.textContent || "Details",
    );
    dialog.showModal();
    return () => dialog.close();
  }, []);
  return (
    <dialog ref={ref} onCancel={close}>
      <button className="close" aria-label="Close" onClick={close}>
        <X />
      </button>
      {children}
    </dialog>
  );
}
function App() {
  const [data, set] = useState<Data>(),
    [busy, loading] = useState(false),
    [error, fail] = useState("");
  const [input, type] = useState(""),
    [filter, search] = useState(""),
    [tab, select] = useState(false);
  const [modal, open] = useState(""),
    [doc, cite] = useState("");
  const feed = useRef<HTMLDivElement>(null);
  const locked = useRef(false);
  async function api(path: string, body: unknown = {}) {
    const r = await fetch("/api/" + path, {
      method: "POST",
      headers: { "X-Ops": "1", "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (r.status === 401)
      throw Error(
        "Session expired. Check the current sandbox before trying again.",
      );
    if (r.status === 409)
      throw Error(
        "That request changed, expired or is already in progress. Check the latest ledger before retrying.",
      );
    if (r.status >= 500)
      throw Error(
        "The service is unavailable. Check the ledger before retrying.",
      );
    const result = await r.json();
    if (!r.ok)
      throw Error(
        typeof result.detail === "string"
          ? result.detail
          : "Request failed. Check your input.",
      );
    return result as Data;
  }
  async function act(path: string, body: unknown = {}, chaos = false) {
    if (locked.current) return;
    locked.current = true;
    loading(true);
    fail("");
    try {
      if (chaos && !data?.chaos) set(await api("chaos", { enabled: true }));
      const next = await api(path, body);
      set(next);
      open("");
      if (path === "start?fresh=true") {
        search("");
        select(false);
        type("");
      }
      if (path === "chat") {
        type("");
        if (next.pending) open("approval");
      }
    } catch (e) {
      fail(
        e instanceof Error && !(e instanceof TypeError)
          ? e.message
          : "Connection lost. Refresh to check whether your request completed.",
      );
      open("");
      try {
        set(await api("start"));
      } catch {}
    } finally {
      locked.current = false;
      loading(false);
    }
  }
  useEffect(() => {
    void act("start");
  }, []);
  useEffect(() => {
    const panel = feed.current;
    if (!panel) return;
    const last = panel.querySelector(".turn:last-of-type .answer");
    if (!busy && last) {
      panel.scrollTop +=
        last.getBoundingClientRect().top -
        panel.getBoundingClientRect().top -
        10;
    } else panel.scrollTop = panel.scrollHeight;
  }, [data?.history, busy]);
  if (!data)
    return (
      <main>
        {error ? (
          <>
            <p role="alert">{error}</p>
            <button disabled={busy} onClick={() => act("start")}>
              Try again
            </button>
          </>
        ) : (
          "Opening your sandbox…"
        )}
      </main>
    );
  const { orders, history, pending: p, docs } = data;
  const list = orders.filter(
    (o) =>
      (!tab || o.amount !== null) &&
      [o.oid, o.item, o.tier, o.status, o.phase]
        .join(" ")
        .toLowerCase()
        .includes(filter.trim().toLowerCase()),
  );
  const links = (refs: string[]) =>
    [...new Set(refs)].map((k) => (
      <button key={k} className="source" onClick={() => cite(k)}>
        <BookOpen size={12} />
        {docs[k].title}
      </button>
    ));
  function cited(text: string, refs: string[], parts?: Claim[]) {
    if (!parts?.length)
      return (
        <div>
          <p>{text}</p>
          {links(refs)}
        </div>
      );
    const used = new Set<string>();
    const distinct = parts.map((line) => {
      const fresh = line.refs.filter((k) => !used.has(k));
      fresh.forEach((k) => used.add(k));
      return { ...line, refs: fresh };
    });
    return (
      <>
        {distinct.map((line, index) => (
          <div key={index} className="claim">
            {line.text} {links(line.refs)}
          </div>
        ))}
        {links(refs.filter((k) => !used.has(k)))}
      </>
    );
  }
  const confirm = (yes: boolean) =>
    p &&
    act(yes ? "approve" : "cancel", {
      approval_id: p.approval_id,
      idempotency_key: p.idempotency_key,
    });
  const review = p?.decision.action === "review";
  const order = orders.find((o) => o.oid === modal);
  const evidence = docs[doc];
  const traced = history[Number(modal.slice(6))];
  return (
    <>
      <header>
        <strong>
          <i>
            <Layers />
          </i>
          OpsLedger
        </strong>
        <span className="divider" /> Support desk <span className="grow" />
        <span className="date">
          <CalendarDays />
          {new Date(data.day + "T00:00").toLocaleDateString("en-GB", {
            day: "numeric",
            month: "short",
            year: "numeric",
          })}{" "}
          IST
        </span>
        <button
          disabled={busy || !!data.interrupted}
          title="Fresh sandbox"
          onClick={() => open("reset")}
        >
          <RotateCcw />
          New sandbox
        </button>
      </header>
      <main>
        <section className="bar">
          <div>
            <small>WORKSPACE / 01</small>
            <h1>Operations console</h1>
          </div>
          <button
            disabled={busy}
            role="switch"
            aria-checked={data.chaos}
            onClick={() => act("chaos", { enabled: !data.chaos })}
          >
            <FlaskConical />
            Chaos Mode <b className="switch" />
          </button>
        </section>
        {error && <p role="alert">{error}</p>}
        {data.interrupted && (
          <section role="alert" className="recovery">
            <strong>{data.interrupted} · Approved operation incomplete</strong>
            <p>
              Payment pending reconciliation. New changes are blocked. Resume
              the original operation using its existing payment reference.
            </p>
            {links(["CAN2.2", "ESC2.1"])}
            <button
              className="primary"
              disabled={busy}
              onClick={() => confirm(true)}
            >
              Resume approved operation
            </button>
          </section>
        )}
        <div className="grid">
          <article>
            <div className="head">
              <MessagesSquare />
              <h2>Support assistant</h2>
              <span className="grow" />
              <small>{data.retrieval}</small>
              <em className={data.mode?.includes("Groq ") ? "amber" : ""}>
                {data.mode || "Ready"}
              </em>
            </div>
            <div
              className="feed"
              ref={feed}
              aria-live="polite"
              aria-busy={busy}
            >
              {!history.length && (
                <div className="intro">
                  <i>
                    <Layers />
                  </i>
                  <h2>How can I help?</h2>
                  <p>
                    Check an order, compare policies or start a refund. I’ll
                    show the evidence before you approve a change.
                  </p>
                  <button
                    disabled={busy}
                    onClick={() =>
                      act("chat", {
                        text: "What is the Premium return policy?",
                      })
                    }
                  >
                    What’s the Premium return policy? <ArrowUpRight />
                  </button>
                  <button
                    disabled={busy}
                    onClick={() => act("chat", { text: "I want a refund" })}
                  >
                    I want a refund <ArrowUpRight />
                  </button>
                </div>
              )}
              {history.map((h, i) => (
                <div className="turn" key={i}>
                  {h.user && <div className="user">{h.user}</div>}
                  <div className="answer">
                    <small>OPSLEDGER · {h.mode || "LEDGER"}</small>
                    {cited(h.text, h.refs, h.claims)}
                    {!!h.trace?.length && (
                      <button
                        className="trace"
                        onClick={() => open("trace-" + i)}
                      >
                        View trace <ChevronRight />
                      </button>
                    )}
                    {h.events?.map((e) => (
                      <div className="event" key={e}>
                        <CornerDownRight />
                        {e}
                      </div>
                    ))}
                    {h.text === "Applicable policy sections" &&
                      h.refs.map((k) => <p key={k}>{docs[k].body}</p>)}
                  </div>
                </div>
              ))}
              {busy && <p role="status">Checking records…</p>}
              {p && !data.interrupted && (
                <button
                  className="primary"
                  disabled={busy}
                  onClick={() => open("approval")}
                >
                  Review {review ? "escalation" : "refund"} <ChevronRight />
                </button>
              )}
            </div>
            <footer>
              <small>TRY A SCENARIO</small>
              <div className="chips">
                {presets.map(([name, text], i) => (
                  <button
                    key={name}
                    disabled={busy || !!data.interrupted}
                    onClick={() => act("chat", { text }, i > 2)}
                  >
                    {i > 2 && <FlaskConical />}
                    {name}
                  </button>
                ))}
              </div>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  if (!busy && !data.interrupted && input.trim())
                    void act("chat", { text: input.trim() });
                }}
              >
                <input
                  aria-label="Message"
                  readOnly={busy || !!data.interrupted}
                  value={input}
                  maxLength={800}
                  onChange={(e) => type(e.target.value)}
                  placeholder="Ask a question or enter an order ID…"
                />
                <button
                  className="primary"
                  disabled={busy || !!data.interrupted || !input.trim()}
                  aria-label="Send"
                >
                  <ArrowUp />
                </button>
              </form>
            </footer>
          </article>
          <article>
            <div className="head">
              <ReceiptText />
              <h2>Order ledger</h2>
              <span className="grow" />
              <small>
                {data.tickets} {data.tickets === 1 ? "TICKET" : "TICKETS"}
              </small>
            </div>
            <div className="tabs">
              {["Orders", "Refunds"].map((label, i) => (
                <button
                  className={tab === !!i ? "selected" : ""}
                  key={i}
                  onClick={() => select(!!i)}
                >
                  {label}{" "}
                  <b>
                    {i
                      ? orders.filter((o) => o.amount !== null).length
                      : orders.length}
                  </b>
                </button>
              ))}
            </div>
            <label>
              <Search />
              <input
                aria-label="Search the ledger"
                placeholder="Search orders, items, status…"
                value={filter}
                onChange={(e) => search(e.target.value)}
              />
            </label>
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    <th>Order / Item</th>
                    <th>Status</th>
                    <th>{tab ? "Refund" : "Paid"}</th>
                  </tr>
                </thead>
                <tbody>
                  {list.map((o) => (
                    <tr key={o.oid} onClick={() => open(o.oid)}>
                      <td>
                        <button>{o.oid}</button>
                        <div>{o.item}</div>
                      </td>
                      <td>
                        <em
                          className={
                            o.amount !== null
                              ? "blue"
                              : o.hold || o.phase || o.status !== "delivered"
                                ? "amber"
                                : ""
                          }
                        >
                          {o.amount !== null
                            ? "refunded"
                            : o.phase || (o.hold ? "hold" : o.status)}
                        </em>
                      </td>
                      <td>{money(tab ? o.amount! : o.paid)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {!list.length && (
                <div className="empty" role="status">
                  No matching {tab ? "refunds" : "orders"}.{" "}
                  {filter && (
                    <button onClick={() => search("")}>Clear search</button>
                  )}
                </div>
              )}
            </div>
          </article>
        </div>
        <aside>
          <ShieldCheck /> Isolated sandbox · Simulated payments · No real money
          moves
        </aside>
      </main>
      {modal && (
        <Modal close={() => open("")}>
          {modal.startsWith("trace-") ? (
            <div className="drawer">
              <small>EXECUTION TRACE</small>
              <h2>{data.retrieval}</h2>
              {traced.trace?.map((step, index) => (
                <section key={index}>
                  <strong>
                    {index + 1} · {step.tool} · {step.ms} ms
                  </strong>
                  {step.tool === "retrieval" ? (
                    step.outputs.map(
                      (hit: {
                        id: string;
                        bm25: number;
                        cosine: number;
                        score: number;
                      }) => (
                        <div key={hit.id}>
                          {links([hit.id])}
                          <div>
                            BM25 {hit.bm25} · cosine {hit.cosine ?? "off"} · RRF{" "}
                            {hit.score}
                          </div>
                        </div>
                      ),
                    )
                  ) : (
                    <pre>
                      {JSON.stringify(
                        { input: step.inputs, output: step.outputs },
                        null,
                        2,
                      )}
                    </pre>
                  )}
                </section>
              ))}
            </div>
          ) : modal === "reset" ? (
            <>
              <h2>Start a new sandbox?</h2>
              <p>You’ll leave this session and its records behind.</p>
              <button disabled={busy} onClick={() => act("start?fresh=true")}>
                Start fresh
              </button>
            </>
          ) : order ? (
            <>
              <h2>{order.oid}</h2>
              <p>
                {order.item} · {order.tier} · {order.region}
              </p>
              <p>
                {[order.status, order.delivered].filter(Boolean).join(" ")} ·
                Paid {money(order.paid)}
              </p>
              <p>
                Defect {order.defect ? "verified" : "unverified"} ·{" "}
                {order.hold ? "Hold" : "No hold"}
              </p>
              <p>
                Warranty {order.warranty ? "flagged" : "unavailable"}
                {order.kind &&
                  " · " + order.kind + " defect reported " + order.reported}
              </p>
              {order.amount !== null && <p>Refunded {money(order.amount)}</p>}
              {order.note && (
                <p role="alert">
                  Ignored untrusted {order.field} · {order.note}
                </p>
              )}
            </>
          ) : (
            p && (
              <>
                <small>HUMAN APPROVAL</small>
                <h2>{review ? "Create review ticket?" : "Approve refund?"}</h2>
                <p>
                  {[p.order?.oid, p.order?.item, p.reason.trim()]
                    .filter(Boolean)
                    .join(" · ")}
                </p>
                {cited(p.decision.message, [], p.decision.claims)}
                <p>
                  {review
                    ? "Create one ticket for " +
                      p.decision.route +
                      ". No payout."
                    : (p.decision.action === "cancel"
                        ? "Cancel shipment first. Restore only on definite failure if safe. "
                        : "") +
                      "Refund original simulated payment and record once. Reconcile timeouts, block unknown results for review."}
                </p>
                {links(
                  p.decision.evidence.filter(
                    (k) =>
                      !p.decision.claims?.some((line) => line.refs.includes(k)),
                  ),
                )}
                <div className="actions">
                  <button disabled={busy} onClick={() => confirm(false)}>
                    Cancel
                  </button>
                  <button
                    className="primary"
                    disabled={busy}
                    onClick={() => confirm(true)}
                  >
                    Approve
                  </button>
                </div>
              </>
            )
          )}
        </Modal>
      )}
      {evidence && (
        <Modal close={() => cite("")}>
          <small>POLICY EVIDENCE</small>
          <h2>{evidence.title}</h2>
          <strong>{evidence.heading}</strong>
          <p>{evidence.body}</p>
        </Modal>
      )}
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
