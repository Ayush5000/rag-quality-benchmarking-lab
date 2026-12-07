
import "./Navbar.css";

function Navbar() {
  return (
    <header className="navbar">
      <div className="navbar-title">
        <h2>Dashboard</h2>
        <p>Monitor your RAG system performance</p>
      </div>

      <div className="navbar-right">
        <input
          type="text"
          placeholder="Search..."
          className="navbar-search"
        />

        <div className="navbar-profile">
          <div className="profile-avatar">A</div>
          <div>
            <h4>Admin</h4>
            <p>Project Workspace</p>
          </div>
        </div>
      </div>
    </header>
  );
}

export default Navbar;
