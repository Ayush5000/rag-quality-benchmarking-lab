
import "./Sidebar.css";

function Sidebar() {
  return (
    <aside className="sidebar">
      <div className="sidebar-brand">
        <h2>RAG<span>LAB</span></h2>
        <p>Quality & Benchmarking</p>
      </div>

      <div className="sidebar-menu">
        <p className="menu-heading">WORKSPACE</p>

        <a className="menu-item active" href="#dashboard">
          <span>▦</span> Dashboard
        </a>

        <a className="menu-item" href="#documents">
          <span>▤</span> Documents
        </a>

        <a className="menu-item" href="#playground">
          <span>◈</span> RAG Playground
        </a>

        <p className="menu-heading">ANALYTICS</p>

        <a className="menu-item" href="#evaluation">
          <span>▥</span> Evaluation
        </a>

        <a className="menu-item" href="#experiments">
          <span>⌘</span> Experiments
        </a>

        <a className="menu-item" href="#reports">
          <span>▧</span> Reports
        </a>
      </div>

      <div className="sidebar-footer">
        <div className="status-dot"></div>
        <span>System Operational</span>
      </div>
    </aside>
  );
}

export default Sidebar;
