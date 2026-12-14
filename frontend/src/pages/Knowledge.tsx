import { CompetitionDemo } from "../demo";
import { useContext, useState } from "react";
import { api } from "../api/client";
import { PageHeader } from "../components";
import { policySections, policyTakeaway } from "./policyReading";

const QUESTIONS = [
  ["Shipping approval", "Who approves using a faster shipping method?"],
  ["Customer updates", "What should a customer notice include?"],
  ["Missing order details", "When does an order need manual review?"],
  ["Disruption recovery", "What should a planner check before switching suppliers?"],
] as const;

function inline(text: string) {
  return text.split(/(\*\*[^*]+\*\*)/g).map((part, index) =>
    part.startsWith("**") && part.endsWith("**") ? <strong key={index}>{part.slice(2, -2)}</strong> : part);
}

function Answer({ text }: { text: string }) {
  const sections = text.split(/\r?\n/).filter((line) => line.trim());
  return <div className="knowledge-response">
    {sections.map((line, index) => {
      const heading = /^#{1,6}\s+(.+)$/.exec(line.trim());
      if (heading) return <h3 key={index}>{inline(heading[1])}</h3>;
      const bullet = /^([-*]|\d+\.)\s+(.+)$/.exec(line.trim());
      return <p key={index} className={bullet ? "knowledge-bullet" : undefined}>
        {bullet && <span aria-hidden="true">{/^\d/.test(bullet[1]) ? bullet[1] : "•"} </span>}
        {inline(bullet ? bullet[2] : line)}
      </p>;
    })}
  </div>;
}

interface Citation { chunk_id: string; document_name: string; document_version: string; excerpt?: string }
interface Exchange { question: string; answer?: string; citations?: Citation[]; status?: string; error?: string }

const STATUS_LABELS: Record<string, string> = {
  no_approved_knowledge: "There are no approved documents for this audience.",
  no_matching_knowledge: "No approved policy matched this question.",
  indexing_pending: "No matching approved policy was found. Some documents are still being prepared for search.",
  generation_unavailable: "AI generation is unavailable. Showing approved source excerpts.",
};

function KnowledgeAnswer({ message }: { message: Exchange }) {
  const sources = message.citations ?? [];
  const excerptAnswer = message.status === "lexical_match" || message.status === "generation_unavailable";
  const first = sources[0]?.excerpt;
  const takeaway = excerptAnswer && first ? policyTakeaway(first, message.question) : undefined;
  return <>
    {takeaway ? <div className="knowledge-response">
      <h3>{takeaway.label}</h3>
      <p>{takeaway.text}</p>
    </div> : <Answer text={message.answer ?? ""} />}
    {sources.length > 0 && <details className="policy-references" open={!excerptAnswer}>
      <summary>Sources and policy details ({sources.length})</summary>
      <ul aria-label="Sources">
        {sources.map(source => {
          const sections = source.excerpt ? policySections(source.excerpt) : [];
          return <li key={source.chunk_id}>
            <strong>{source.document_name.replace(/\.md$/i, "")}</strong>
            <span className="muted"> · version {source.document_version}</span>
            {sections.map((section, index) => <p key={index}><b>{section.label}:</b> {section.text}</p>)}
            {!sections.length && source.excerpt && <p>{source.excerpt}</p>}
          </li>;
        })}
      </ul>
    </details>}
  </>;
}

export default function Knowledge() {
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState<Exchange[]>([]);
  const [busy, setBusy] = useState(false);
  const demo = useContext(CompetitionDemo);
  const [adminToken, setAdminToken] = useState("");

  async function ask(event: React.FormEvent) {
    event.preventDefault();
    const text = question.trim();
    if (!text || busy) return;
    setBusy(true);
    setQuestion("");
    setMessages((previous) => [...previous, { question: text }]);
    let result: Exchange;
    try {
      const operational = adminToken.trim();
      const route = demo ? "/v1/knowledge/answer" : operational ? "/v1/knowledge/operations-chat" : "/v1/knowledge/chat";
      const response = await api<{ answer: string; citations?: Citation[]; status?: string }>(route, {
        method: "POST", json: demo ? { query: text } : { message: text }, headers: operational ? { "X-Admin-Token": operational } : undefined,
      });
      result = { question: text, answer: response.answer, citations: response.citations, status: response.status };
    } catch (problem) {
      result = { question: text, error: problem instanceof Error ? problem.message : "Could not reach the knowledge assistant." };
    } finally {
      setBusy(false);
    }
    setMessages((previous) => [...previous.slice(0, -1), result]);
  }


  return <>
    <PageHeader eyebrow="Knowledge" title="Knowledge assistant"
      sub="Ask about delivery policy and supply-chain procedures."
    />
    <div className="knowledge-layout">
      <section className="card stack">
        <div className="card-head"><h2>Ask the knowledge base</h2><span className="pill">Policy</span></div>
        <div className="knowledge-messages" aria-live="polite">
          {messages.map((message, index) => <article className="knowledge-exchange" key={index}>
            <strong>{message.question}</strong>
            {message.error ? <p className="state error" role="alert">{message.error}</p>
              : message.answer ? <KnowledgeAnswer message={message} /> : <p className="muted" role="status">Searching indexed documents…</p>}
            {message.status && STATUS_LABELS[message.status] && <p className="muted">{STATUS_LABELS[message.status]}</p>}
          </article>)}
        </div>
        <form onSubmit={ask} className="stack">
          <label className="field">Your question
            <textarea value={question} onChange={(event) => setQuestion(event.target.value)} rows={3} maxLength={2000}
              placeholder="What does the policy say about this order?" required />
          </label>
          {!demo && <details>
            <summary>Operational review access</summary>
            <label className="field">Administrator token
              <input type="password" value={adminToken} onChange={(event) => {
                setAdminToken(event.target.value);
                if (!event.target.value) setMessages([]);
              }} disabled={busy} autoComplete="off" />
            </label>
            <p className="muted small">Authorized reviewers can ask about recorded orders, supplier statistics, and final decisions.</p>
          </details>}
          <div><button className="btn" disabled={busy || !question.trim()}>{busy ? "Searching…" : "Ask"}</button></div>
        </form>
      </section>
      <aside className="card stack">
        <div><h2>Suggested questions</h2><p className="muted small">Choose a topic to fill in a question.</p></div>
        <div className="knowledge-topics">
          {adminToken.trim() && <button className="btn ghost" type="button"
            onClick={() => setQuestion("Summarize finalized human review decisions today.")}>Today's finalized decisions</button>}
          {QUESTIONS.map(([label, text]) => <button className="btn ghost" type="button" key={label} onClick={() => setQuestion(text)}>{label}</button>)}
        </div>
        <div><h3>Reading the answer</h3><p className="muted small">Look for the cited document or rule and the checks to complete before making a decision.</p></div>
      </aside>
    </div>
  </>;
}
