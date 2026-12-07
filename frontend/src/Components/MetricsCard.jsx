
import "./MetricsCard.css";

function MetricsCard({ title, value, description, icon }) {
  return (
    <div className="metric-card">
      <div className="metric-top">
        <span className="metric-icon">{icon}</span>
      </div>

      <h3>{title}</h3>
      <h2>{value}</h2>
      <p>{description}</p>
    </div>
  );
}

export default MetricsCard;
