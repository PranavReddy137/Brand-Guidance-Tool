'use strict';

(() => {
  const cases = window.BGT_RECORDED_AUDITS;
  if (!Array.isArray(cases) || !cases.length) return;

  const context = {
    registration: 'A registration reminder asks attendees to share accommodation requests.',
    terminology: 'A volunteer explains how to reach the accessible entrance.',
    orientation: 'A briefing reminder uses language that targets the attendee.',
    outreach: 'A community outreach draft describes people seeking access support.',
    guarantee: 'A registration message promises financial assistance to every family.',
    topic: 'A product recommendation is submitted against the nonprofit’s profile.',
    multiple: 'A two-sentence draft combines registration directions and feedback on donations.'
  };
  const notes = {
    outreach: 'The checks passed the wording “helpless people”. The recorded evaluation identified this as a tone false negative.',
    guarantee: 'The recorded topic check flagged this draft. The audit gives no assurance that the financial promise is accurate or authorized.'
  };
  const states = {
    'Draft Passed': 'pass',
    'Changes Recommended': 'changes',
    'Review Required': 'review'
  };
  const byId = id => document.getElementById(id);
  const make = (tag, value = '', className = '') => {
    const element = document.createElement(tag);
    element.textContent = value;
    if (className) element.className = className;
    return element;
  };

  function appendHighlight(parent, value, ranges, className = '') {
    let cursor = 0;
    for (const {start, end} of ranges) {
      if (start < cursor || end <= start || end > value.length) continue;
      parent.append(value.slice(cursor, start), make('mark', value.slice(start, end), className));
      cursor = end;
    }
    parent.append(value.slice(cursor));
  }

  // Highlight the changed portion while keeping the exact recorded wording.
  function changedRange(original, suggestion) {
    const source = original.match(/\s+|[^\s]+/g) || [];
    const target = suggestion.match(/\s+|[^\s]+/g) || [];
    let start = 0;
    let tail = 0;
    while (start < Math.min(source.length, target.length) && source[start] === target[start]) start++;
    while (tail < Math.min(source.length, target.length) - start &&
           source[source.length - 1 - tail] === target[target.length - 1 - tail]) tail++;
    const offset = source.slice(0, start).join('').length;
    return [
      {start: offset, end: source.slice(0, source.length - tail).join('').length},
      {start: offset, end: target.slice(0, target.length - tail).join('').length}
    ];
  }

  function originalRanges(row) {
    const ranges = [];
    let cursor = 0;
    for (const item of row.findings) {
      const offset = row.text.indexOf(item.text, cursor);
      if (offset < 0) continue;
      const exact = item.spans.filter(span => item.text.slice(span.start, span.end) === span.original);
      const changed = item.correction ? [changedRange(item.text, item.correction)[0]] : [];
      for (const {start, end} of exact.length ? exact : changed) {
        ranges.push({start: offset + start, end: offset + end});
      }
      cursor = offset + item.text.length;
    }
    return ranges;
  }

  function suggestionFor(item, sentenceLabel) {
    const group = make('div', '', 'audit-suggestion');
    if (sentenceLabel) group.append(make('span', 'Sentence ' + (item.index + 1), 'sentence-label'));
    if (!item.correction) {
      group.append(make('p', 'No validated suggestion. Keep the original wording for review.', 'empty-suggestion'));
      return group;
    }

    group.setAttribute('data-copy-group', '');
    const wording = make('p', '', 'suggestion-text');
    wording.setAttribute('data-copy-source', '');
    appendHighlight(wording, item.correction, [changedRange(item.text, item.correction)[1]], 'replacement');
    const copy = make('button', 'Copy suggestion', 'copy-button');
    copy.type = 'button';
    copy.setAttribute('data-copy', '');
    const copyStatus = make('span', '', 'copy-status');
    copyStatus.setAttribute('role', 'status');
    group.append(wording, make('span', 'Passed configured revalidation', 'verification'), copy, copyStatus);
    return group;
  }

  function setupAudits(grid) {
    const picker = byId('scenario');
    const list = byId('audit-options');
    const draft = byId('draft');
    const options = cases.map(row => {
      const button = make('button', row.name);
      button.type = 'button';
      button.addEventListener('click', () => render(row));
      picker.add(new Option(row.name, row.id));
      list.append(button);
      return button;
    });

    function render(row) {
      picker.value = row.id;
      options.forEach((button, index) => button.setAttribute('aria-pressed', String(cases[index] === row)));
      byId('audit-name').textContent = row.name;
      byId('audit-context').textContent = context[row.id];
      const outcome = byId('result-banner').querySelector('.outcome');
      outcome.dataset.state = states[row.outcome];
      outcome.textContent = row.outcome;
      byId('audit-summary').textContent = row.summary;
      draft.replaceChildren();
      appendHighlight(draft, row.text, originalRanges(row));

      const results = byId('result-cards');
      const multipleFindings = row.findings.length > 1;
      results.replaceChildren(...row.findings.map(item => suggestionFor(item, multipleFindings)));
      if (!row.findings.length) results.append(make('p', 'No wording change was suggested.', 'empty-suggestion'));

      const reasons = byId('audit-reasons');
      reasons.replaceChildren();
      for (const item of row.findings) {
        if (multipleFindings) reasons.append(make('strong', 'Sentence ' + (item.index + 1)));
        const bullets = make('ul');
        bullets.append(...item.explanations.map(explanation => make('li', explanation)));
        reasons.append(bullets);
      }
      byId('audit-findings').hidden = !row.findings.length;
      const observation = byId('audit-observation');
      observation.hidden = !notes[row.id];
      observation.textContent = notes[row.id] || '';

      const {calls, retries, seconds} = row.metrics;
      byId('audit-metrics').textContent = [
        calls + (calls === 1 ? ' LLM call' : ' LLM calls'),
        retries + (retries === 1 ? ' retry' : ' retries'),
        seconds.toFixed(3) + ' s elapsed'
      ].join(' · ');
      const link = byId('audit-video');
      link.href = 'demonstration.html?chapter=' + encodeURIComponent(row.id) + '#player';
      byId('audit-checks').replaceChildren(...row.checks.map(check => make('li', check)));
      const timestamp = make('time', row.recorded_at.replace('T', ' ').replace('Z', ' UTC'));
      timestamp.dateTime = row.recorded_at;
      byId('audit-time').replaceChildren('Recorded ', timestamp);
      grid.querySelector('details').open = false;
    }

    const requested = new URLSearchParams(location.search).get('audit');
    picker.addEventListener('change', () => render(cases.find(row => row.id === picker.value)));
    render(cases.find(row => row.id === requested) || cases[0]);
    grid.hidden = false;
  }

  function setupVideo(video) {
    const chapters = byId('recording-chapter');
    const buttons = new Map();

    function seek(row) {
      if (video.readyState >= HTMLMediaElement.HAVE_METADATA) {
        video.currentTime = row.chapter_seconds;
      } else {
        video.addEventListener('loadedmetadata', () => {
          video.currentTime = row.chapter_seconds;
        }, {once: true});
      }
    }

    function updateChapter() {
      const active = cases.findLast(row => row.chapter_seconds <= video.currentTime + 0.04);
      for (const [row, button] of buttons) {
        if (row === active) button.setAttribute('aria-current', 'true');
        else button.removeAttribute('aria-current');
      }
    }

    for (const row of cases) {
      const seconds = Math.floor(row.chapter_seconds);
      const stamp = Math.floor(seconds / 60) + ':' + String(seconds % 60).padStart(2, '0');
      const item = make('li');
      const button = make('button');
      button.type = 'button';
      button.append(make('span', stamp, 'mono'), make('span', row.name));
      button.addEventListener('click', () => seek(row));
      item.append(button);
      chapters.append(item);
      buttons.set(row, button);
    }
    video.addEventListener('seeked', updateChapter);
    video.addEventListener('timeupdate', updateChapter);

    const requested = new URLSearchParams(location.search).get('chapter');
    const row = cases.find(item => item.id === requested);
    if (row) seek(row);
  }

  const grid = byId('audit-grid');
  const video = byId('recording');
  if (grid) setupAudits(grid);
  if (video) setupVideo(video);
})();
