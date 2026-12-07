
import { useState } from "react";
import { uploadDocument } from "../services/api.js";
import "./FileUpload.css";

function FileUpload() {
  const [selectedFile, setSelectedFile] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);

  async function handleFileChange(event) {
    const file = event.target.files[0];
    event.target.value = "";

    if (!file) return;

    setSelectedFile(file);
    setLoading(true);
    setError("");
    setResult(null);

    try {
      const data = await uploadDocument(file);
      setResult(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="upload-card">
      <div className="upload-header">
        <div>
          <h3>Upload Documents</h3>
          <p>Documents are processed automatically after selection.</p>
        </div>
        <span className="upload-icon">☁</span>
      </div>

      <label className="upload-area">
        <input
          type="file"
          accept=".pdf,.txt"
          onChange={handleFileChange}
          disabled={loading}
        />

        <span className="upload-symbol">↑</span>
        <h4>Choose a document</h4>
        <p>PDF or TXT · Maximum 10 MB</p>
      </label>

      {selectedFile && (
        <div className="selected-file">
          <span>📄 {selectedFile.name}</span>
          {loading && <span>Processing...</span>}
        </div>
      )}

      {error && <p className="upload-error">{error}</p>}

      {result && (
        <div className="upload-result">
          <h4>Document Processed Successfully!</h4>
          <p>Filename: {result.filename}</p>
          <p>Characters Extracted: {result.characters_extracted}</p>
          <p>Total Chunks: {result.total_chunks}</p>
        </div>
      )}
    </div>
  );
}

export default FileUpload;
