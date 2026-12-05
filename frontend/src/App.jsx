
import { useEffect, useState } from "react";

function App() {
  const [backendMessage, setBackendMessage] = useState("Connecting...");
  const [status, setStatus] = useState("Checking");

  useEffect(() => {
    fetch("http://127.0.0.1:8000/")
      .then((response) => response.json())
      .then((data) => {
        setBackendMessage(data.message);
        setStatus("Connected");
      })
      .catch(() => {
        setBackendMessage("Could not connect to backend.");
        setStatus("Disconnected");
      });
  }, []);

  return (
    <div style={{ padding: "40px", fontFamily: "Arial" }}>
      <h1>RAG Quality & Benchmarking Lab</h1>
      <h2>System Status: {status}</h2>
      <p>{backendMessage}</p>
    </div>
  );
}

export default App;
