/* global markmap, agentlabMap */
(function () {
  const vscode = acquireVsCodeApi();
  let mm = null;

  function render(payload) {
    const tree = agentlabMap.toMarkmap(payload);
    const svg = document.getElementById('markmap');
    if (!mm) {
      mm = markmap.Markmap.create(
        svg,
        {
          autoFit: true,
          initialExpandLevel: 2,
          maxWidth: 360,
          duration: 250,
          color: () => 'var(--vscode-charts-blue)',
        },
        tree,
      );
    } else {
      mm.setData(tree);
      mm.fit();
    }
  }

  window.addEventListener('message', (event) => {
    const msg = event.data;
    if (msg && msg.type === 'data' && msg.payload) {
      render(msg.payload);
    }
  });

  document.getElementById('wrap').addEventListener(
    'click',
    (e) => {
      const el = e.target.closest('[data-cite]');
      if (!el) {
        return;
      }
      e.preventDefault();
      e.stopPropagation();
      const cite = el.getAttribute('data-cite');
      if (cite) {
        vscode.postMessage({ type: 'open', cite });
      }
    },
    true,
  );
})();
