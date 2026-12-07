
import Sidebar from "./Components/Sidebar";
import Navbar from "./Components/Navbar";
import MetricsCard from "./Components/MetricsCard";
import FileUpload from "./Components/FileUpload";
import "./App.css";

function App() {
  return (
    <div className="app-layout">
      <Sidebar />

      <main className="main-content">
        <Navbar />

        <div className="dashboard-content">
          <div className="welcome-section">
            <h1>Welcome to RAG Quality & Benchmarking Lab</h1>
            <p>
              Monitor, test and evaluate your Retrieval-Augmented
              Generation system.
            </p>
          </div>

          <div className="metrics-grid">
            <MetricsCard
              title="Total Documents"
              value="0"
              description="Documents uploaded"
              icon="📄"
            />

            <MetricsCard
              title="Total Chunks"
              value="0"
              description="Text chunks created"
              icon="🧩"
            />

            <MetricsCard
              title="Evaluation Runs"
              value="0"
              description="Evaluation experiments"
              icon="📊"
            />

            <MetricsCard
              title="Retrieval Score"
              value="--"
              description="Awaiting evaluation"
              icon="🎯"
            />
          </div>

          <FileUpload />
        </div>
      </main>
    </div>
  );
}

export default App;
