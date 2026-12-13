export function fmtPct(value) {
  if (value === null || value === undefined) return 'N/A';
  return `${(Number(value) * 100).toFixed(1)}%`;
}

export function fmtNum(value, decimals = 3) {
  if (value === null || value === undefined) return 'N/A';
  return Number(value).toFixed(decimals);
}

export function fmtMs(value) {
  if (value === null || value === undefined) return '—';
  return `${Math.round(Number(value))} ms`;
}

export function fmtDate(value) {
  if (!value) return '—';
  const normalized = value.includes('T') ? value : value.replace(' ', 'T') + 'Z';
  const date = new Date(normalized);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}
