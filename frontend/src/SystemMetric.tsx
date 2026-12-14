interface Props {
  label: string;
  percentage: number | null;
  color: string;
  detail?: string;
}

export default function SystemMetric({ label, percentage, color, detail }: Props) {
  const readableValue = percentage === null ? '—' : `${percentage}%`;
  return (
    <div className="metric-row">
      <div
        className="metric-icon"
        style={{ background: `conic-gradient(${color} ${percentage ?? 0}%, rgba(52, 105, 179, 0.3) 0)` }}
        aria-label={`${label} ${readableValue}`}
      >
        <span>{readableValue}</span>
      </div>
      <div className="metric-info">
        <div className="metric-label-row"><span className="metric-label">{label}</span><span className="metric-val">{readableValue}</span></div>
        <div className={`metric-bar-bg ${percentage === null ? 'unavailable' : ''}`}>
          <div className="metric-bar" style={{ width: `${percentage ?? 0}%`, backgroundColor: color }} />
        </div>
        {detail && <div className="charging-text">{detail}</div>}
      </div>
    </div>
  );
}
