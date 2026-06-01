// Shared Plotly layout — dark theme matching the site CSS
window.PLOT_LAYOUT = {
  paper_bgcolor: 'rgba(0,0,0,0)',
  plot_bgcolor:  'rgba(0,0,0,0)',
  font: { family: 'ui-monospace, SF Mono, Menlo, monospace', color: '#e5e7eb', size: 12 },
  margin: { l: 56, r: 20, t: 30, b: 48 },
  xaxis: {
    gridcolor: 'rgba(255,255,255,0.05)',
    zerolinecolor: 'rgba(255,255,255,0.15)',
    linecolor: 'rgba(255,255,255,0.15)',
    tickcolor: 'rgba(255,255,255,0.15)',
  },
  yaxis: {
    gridcolor: 'rgba(255,255,255,0.05)',
    zerolinecolor: 'rgba(255,255,255,0.15)',
    linecolor: 'rgba(255,255,255,0.15)',
    tickcolor: 'rgba(255,255,255,0.15)',
  },
  legend: { font: { size: 11 }, bgcolor: 'rgba(0,0,0,0)' },
  hoverlabel: { bgcolor: '#161d2b', bordercolor: '#374151', font: { family: 'ui-monospace, monospace' } },
};

window.PLOT_CONFIG = {
  responsive: true,
  displayModeBar: false,
};

// Color palette
window.PALETTE = {
  pos: '#22c55e', neg: '#ef4444', neut: '#9ca3af',
  accent: '#f59e0b', accent2: '#fbbf24',
  blue: '#60a5fa', purple: '#a78bfa', pink: '#f472b6',
  cyan: '#22d3ee', green: '#34d399',
};

window.fmtSig = function(t) {
  const abs = Math.abs(t || 0);
  if (abs >= 3) return 'sig-3';
  if (abs >= 2) return 'sig-2';
  if (abs >= 1) return 'sig-1';
  return 'sig-0';
};
