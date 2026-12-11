import { BrandMark, Icon } from "../components";
import "./control-tower.css";

const paths = [
  { name: "Control Tower", href: "/operator", icon: Icon.overview, text: "Sort exceptions by urgency, update shipment records, and see which orders need a decision." },
  { name: "Recovery & simulation", href: "/scenarios", icon: Icon.scenarios, text: "Compare cost, time and service impact before reviewing a recovery action." },
  { name: "Track a delivery", href: "/track", icon: Icon.queue, text: "Open a shipment with its private code to see its journey, delivery estimate, and messages." },
];

export default function Landing() {
  return <div className="product-home" data-theme="dark">
    <header className="product-nav"><a className="brand" href="/welcome"><BrandMark/><b>AutoraX</b></a>
      <nav aria-label="AutoraX"><a href="/track">Track a delivery</a><a className="btn" href="/operator">Operator sign-in {Icon.arrow}</a></nav>
    </header>
    <main className="product-content">
      <section className="product-hero">
        <div className="product-intro">
          <p className="hero-label">Supply chain operations</p>
          <h1>See the delay.<br/><span>Coordinate the recovery.</span></h1>
          <p>AutoraX connects shipment records, priority decisions and customer updates so teams can respond before delays spread.</p>
          <div className="btns"><a className="btn" href="/operator">Open Control Tower {Icon.arrow}</a><a className="subtle-link" href="/track">Find my shipment</a></div>
        </div>
        <aside className="product-route" aria-label="Operational shipment flow">
          <p className="hero-label">Shipment recovery flow</p>
          <ol>
            <li><b>Record the checkpoint</b><span>Factory, warehouse, carrier or market</span></li>
            <li><b>Prioritize the exception</b><span>Commitment and current operational evidence</span></li>
            <li><b>Review and approve</b><span>Human decision and documented recovery action</span></li>
            <li><b>Keep customers informed</b><span>Private timeline, messages and order questions</span></li>
          </ol>
        </aside>
      </section>
      <div className="product-paths">{paths.map(path=><a key={path.href} href={path.href}>
        <span className="product-icon">{path.icon}</span><h2>{path.name}</h2><p>{path.text}</p><span className="product-path-arrow">{Icon.arrow}</span>
      </a>)}</div>
    </main>
  </div>;
}
