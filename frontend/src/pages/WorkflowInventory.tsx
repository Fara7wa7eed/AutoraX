import { useState } from "react";
import inventory from "../workflow-inventory.json";

export default function WorkflowInventory() {
  const [id, setId] = useState("WF-21");
  const workflow = inventory.find((item) => item.id === id)!;
  const [selected, setSelected] = useState("");
  const current = workflow.nodes.find((item) => item.name === selected) ?? workflow.nodes[0];
  return <section className="card stack" aria-label="Workflow definitions">
    <div className="card-head"><h2>Workflow definitions</h2><span className="card-note">{inventory.length} local exports</span></div>
    <label className="field">Workflow<select value={id} onChange={(e) => { setId(e.target.value); setSelected(""); }}>
      {inventory.map((w) => <option key={w.id} value={w.id}>{w.id} · {w.name}</option>)}
    </select></label>
    <label className="field">Step<select value={current.name} onChange={(e) => setSelected(e.target.value)}>
      {workflow.nodes.map((n) => <option key={n.name}>{n.name}</option>)}
    </select></label>
    <div><strong>{current.name}</strong> <span className="muted small">{current.kind}</span></div>
    <div className="btns">{current.next.length ? [...new Set(current.next)].map((name) =>
      <button className="btn" key={name} onClick={() => setSelected(name)}>→ {name}</button>)
      : <span className="muted small">End of this branch</span>}</div>
  </section>;
}
