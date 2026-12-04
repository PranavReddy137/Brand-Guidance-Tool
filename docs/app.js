'use strict';
(() => {
  const cases = window.BGT_RECORDED_AUDITS;
  if (!Array.isArray(cases) || !cases.length) return;

  const byId = id => document.getElementById(id);
  const selector = byId('scenario');
  const result = byId('result-cards');
  const make = (tag, words, className) => {
    const el = document.createElement(tag);
    if (words) el.textContent = words;
    if (className) el.className = className;
    return el;
  };

  function highlighted(row) {
    const original = make('p');
    let cursor = 0;
    for (const edit of row.spans) {
      if (edit.start < cursor || row.text.slice(edit.start, edit.end) !== edit.original) continue;
      original.append(document.createTextNode(row.text.slice(cursor, edit.start)), make('mark', edit.original));
      cursor = edit.end;
    }
    original.append(document.createTextNode(row.text.slice(cursor)));
    return original;
  }

  function render() {
    const row = cases[Number(selector.value)];
    byId('draft').textContent = row.text;
    const banner = byId('result-banner');
    banner.dataset.state = {'Draft Passed':'pass','Changes Recommended':'changes','Review Required':'review'}[row.outcome];
    banner.querySelector('h3').textContent = row.outcome;
    banner.querySelector('p')?.remove();
    if (row.summary) banner.append(make('p', row.summary));
    result.replaceChildren();
    for (const item of row.findings) {
      const section = make('article', '', 'sentence');
      section.append(make('h3', 'Sentence ' + (item.index+1)), highlighted(item));
      if (item.correction) {
        const suggestion = make('div', '', 'suggestion');
        suggestion.append(make('strong', 'Suggestion for review'), make('p', item.correction));
        section.append(suggestion);
      } else {
        section.append(make('p', 'No validated suggestion is available.'));
      }
      if (item.explanations.length) section.append(make('strong', 'Why this was flagged'));
      for (const explanation of item.explanations) section.append(make('p', explanation));
      result.append(section);
    }
    const metrics = row.metrics;
    byId('audit-metrics').textContent =
      'LLM calls ' + metrics.calls + ' · retries ' + metrics.retries + ' · audit time ' + metrics.seconds.toFixed(2) + ' s';
    byId('audit-checks').replaceChildren(...row.checks.map(check => make('li', check)));
    document.querySelector('.technical').open = false;
  }

  cases.forEach((row, index) => selector.add(new Option(row.name, index)));
  selector.addEventListener('change', render);
  render();
  byId('audit-grid').hidden = false;

  const video = byId('recording');
  const chapters = byId('recording-chapter');
  chapters.add(new Option('Choose a chapter', ''));
  cases.forEach((row, index) => {
    const seconds = Math.floor(row.chapter_seconds);
    const time = Math.floor(seconds/60) + ':' + String(seconds%60).padStart(2,'0');
    chapters.add(new Option(time + ' · ' + row.name, index));
  });
  chapters.addEventListener('change', () => {
    if (chapters.value !== '') video.currentTime = cases[Number(chapters.value)].chapter_seconds;
  });
  chapters.parentElement.hidden = false;
})();
