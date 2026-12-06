'use strict';
(() => {
  const diagram = document.getElementById('architecture-diagram');
  if (!diagram) return;
  const nodes = {
    gradio: [24, 12, ['Gradio'], 'Local draft entry, profile selection and readable audit results.', 'Draft and profile → shared audit engine → status, highlights and separate suggestion.', 'Bound to loopback.'],
    api: [518, 12, ['FastAPI'], 'Typed local HTTP interface for the same engine.', 'JSON audit request → shared engine → typed JSON response.', 'POST /audit. GET /health, /ready and /profiles.'],
    prep: [271, 83, ['Input','preprocessing'], 'Validates inputs and normalizes separators, pasted bullets and line wraps.', 'Raw draft → normalized text blocks.', 'Maximum draft length is 1,500 characters.'],
    segment: [271, 151, ['Sentence','segmentation'], 'Splits blocks into ordered sentences so the checks and suggestions refer to one sentence at a time.', 'Text blocks → sentence indices and text → initial checks.', 'spaCy en_core_web_sm, with a blank English sentencizer fallback.'],
    profile: [24, 151, ['Organizational', 'profiles'], 'Supplies the selected organization’s reference library, phrase rules and correction guidance.', 'Profile ID → phrase matcher, reference selection and generation prompt.', 'The application uses synthetic profiles.'],
    library: [518, 151, ['Reference embedding', 'library'], 'Loads the selected profile’s precomputed vectors and verifies matching source metadata.', 'Profile ID → normalized reference matrix → semantic check.', '384 dimensions per vector. No embedding API request.'],
    rule: [24, 250, ['Deterministic rules'], 'Checks organization-specific phrases and identifies scoped terminology edits where supported.', 'Sentence and profile rules → match or clear, including exact character spans for the terminology path.', 'spaCy PhraseMatcher. Context and quotation guards control whether an exact replacement is eligible.'],
    semantic: [271, 250, ['BGE-small semantic', 'filter'], 'Checks how closely a sentence matches the selected reference library.', 'Sentence plus reference vectors → alignment score and flag.', 'BAAI/bge-small-en-v1.5. 384-dimensional normalized vectors. Mean cosine similarity of the closest three references, or fewer if the library is smaller. Flag below 0.65.'],
    tone: [518, 250, ['DeBERTa tone', 'classification'], 'Separates potentially abusive language from a firm or passionate opinion.', 'Sentence → NLI scores and tone flag.', 'cross-encoder/nli-deberta-v3-small. Target label “an unconstructive attack, partisan insult, sarcastic statement, or abusive accusation”; comparison label “an urgent, firm, or passionate policy opinion, constructive critique, or authentic grievance”. Flag at 0.35 or above, or on a direct-insult rule match outside quoted text.'],
    gate: [271, 332, ['Aggregation gate'], 'Combines the three initial checks. Passing sentences skip correction.', 'Three check results → pass, flag or unavailable.', 'Any flagged check is enough to flag the sentence. An unavailable check blocks correction.'],
    pass: [24, 423, ['Passing sentence'], 'Retains the original wording when all configured checks clear.', 'Passing initial verdict → structured response.', 'Zero LLM calls on the ordinary passing path.'],
    dispatch: [271, 423, ['Conditional','correction'], 'Checks eligibility for scoped terminology replacement, local generation or human review.', 'Flagged sentence and reasons → exact edit, LLM prompt, or unresolved result.', 'Protected terminology goes to review. Suitable remaining flags can invoke Ollama.'],
    unresolved: [518, 423, ['Unresolved','/ review'], 'Keeps the original draft and withholds the unresolved candidate from suggestions.', 'Protected text, unavailable checks, or failed correction → review outcome.', 'Includes claim failures, terminal runtime errors and exhausted retries.'],
    direct: [24, 510, ['Scoped terminology', 'replacement'], 'Applies an authorized replacement to the matched span when its context supports the change.', 'Eligible spans and selected policy → deterministic candidate → verification.', 'This path needs no LLM call. Remaining suitable issues can still enter the bounded LLM loop.'],
    llama: [271, 510, ['Quantized','local Llama'], 'Returns a structured rewrite and an explanation using the original text, flagged issues and profile guidance.', 'Sentence and audit reasons → structured candidate or explicit failure.', 'Ollama, llama3.2:3b-instruct-q4_K_M (Q4_K_M). Temperature 0, context window 4,096, output cap 200 tokens.'],
    verify: [271, 596, ['Correction','verification'], 'Rechecks a candidate with the initial filters plus claim preservation before it can be suggested.', 'Original and candidate → validated suggestion, eligible retry or human review.', 'Claims and quoted wording are checked conservatively. Passing this gate is not a factual guarantee.'],
    retry: [518, 596, ['Bounded retry'], 'Makes another local attempt after a retryable response or unresolved style check, where the policy permits.', 'Retryable failure and available attempt → next local generation; otherwise → unresolved.', 'Default and maximum four LLM attempts per sentence. Claim guard failures stop for review.'],
    flagged: [271, 677, ['Flagged +','suggestion'], 'Shows the flag and a separate suggestion only after a candidate clears the configured checks.', 'Original, explanation and passing candidate → final structured response.', 'The user remains responsible for the wording and publication decision.'],
    response: [271, 765, ['Structured','response'], 'Serializes sentence outcomes and request measurements for the two interfaces.', 'Sentence audits → Gradio results or typed FastAPI JSON.', 'Serialization invokes no model. Original text and suggested wording are separate.']
  };

  const ns = 'http://www.w3.org/2000/svg';
  function svg(tag, props, text) {
    const element = document.createElementNS(ns, tag);
    for (const [key, value] of Object.entries(props)) element.setAttribute(key, value);
    if (text) element.textContent = text;
    return element;
  }
  const stages = [
    [0, 136, 82, 'INGEST DRAFT'],
    [136, 186, 210, 'PROFILE AND SENTENCE CHECKS'],
    [322, 77, 356, 'AGGREGATE'],
    [399, 350, 395, 'ROUTE AND REVALIDATE'],
    [749, 77, 770, 'RETURN RESULT']
  ];
  for (const [index, [y, height]] of stages.entries()) {
    diagram.append(svg('rect', {x:0, y, width:720, height, class:index % 2 ? 'stage-bg alt' : 'stage-bg', 'aria-hidden':'true'}));
    if (index) diagram.append(svg('path', {d:'M0 ' + y + ' H720', stroke:'#d3dcd8', 'aria-hidden':'true'}));
  }
  for (const [, , y, label] of stages) {
    diagram.append(svg('text', {x:32, y, class:'stage-label', 'aria-hidden':'true'}, label));
  }

  const definitions = svg('defs', {});
  for (const [name, color] of [['flow','#53747a'], ['skip','#276d56'], ['model','#9b6827'], ['review','#a34e3c']]) {
    const marker = svg('marker', {id:'arrow-'+name, viewBox:'0 0 10 10', refX:9, refY:5, markerWidth:6, markerHeight:6, orient:'auto'});
    marker.append(svg('path', {d:'M0 0 L10 5 L0 10 z', fill:color}));
    definitions.append(marker);
  }
  diagram.append(definitions);
  const arrows = [
    ['M113 60 V72 H342 V83'], ['M607 60 V72 H378 V83'], ['M360 131 V151'],
    ['M202 173 H225 V142 H607 V151'], ['M73 199 V250'],
    ['M360 199 V222 H113 V250'], ['M360 222 H585 V250'], ['M360 222 V250'],
    ['M607 199 V236 H405 V250'],
    ['M113 298 V315 H305 V332'], ['M360 298 V332'], ['M607 298 V315 H415 V332'],
    ['M303 380 V408 H113 V423','skip'], ['M360 380 V423','model'], ['M417 380 V408 H607 V423','review'],
    ['M303 471 V490 H113 V510','skip'], ['M360 471 V510','model'], ['M449 445 H518','review'],
    ['M113 558 V620 H271','skip'], ['M360 558 V596','model'],
    ['M449 626 H518','model'], ['M696 620 H706 V534 H449','model'],
    ['M607 596 V471','review'], ['M449 610 H478 V485 H552 V471','review'],
    ['M360 644 V677','skip'],
    ['M24 447 H12 V792 H271','skip'], ['M696 447 H716 V792 H449','review'],
    ['M360 725 V765','skip']
  ];
  for (const [d, kind = 'flow'] of arrows) {
    diagram.append(svg('path', {d, class:'edge edge-'+kind, 'marker-end':'url(#arrow-'+kind+')'}));
  }

  const panel = document.getElementById('component-info');
  const title = document.getElementById('component-title');
  const description = document.getElementById('component-description');
  const inputOutput = document.getElementById('component-io');
  const config = document.getElementById('component-config');
  const picker = document.getElementById('component-select');
  const compactLayout = matchMedia('(max-width: 930px)');
  let opener;
  let restoringFocus = false;

  function show(key, source) {
    diagram.querySelector('[aria-pressed="true"]')?.setAttribute('aria-pressed', 'false');
    diagram.querySelector('[data-node="' + key + '"]').setAttribute('aria-pressed', 'true');
    const [, , lines, body, io, settings] = nodes[key];
    title.textContent = lines.join(' ');
    description.textContent = body;
    inputOutput.textContent = io;
    config.textContent = settings;
    picker.value = key;
    if (source && !restoringFocus) {
      opener = source;
      panel.classList.add('component-open');
    }
  }
  for (const [key, [x, y, labels]] of Object.entries(nodes)) {
    const button = svg('g', {tabindex:0, role:'button', 'aria-pressed':'false', 'aria-label':labels.join(' '), 'data-node':key});
    button.append(svg('rect', {x, y, width:178, height:48, rx:4}));
    labels.forEach((label, index) => button.append(svg('text', {x:x+89, y:y+(labels.length === 1 ? 30 : 20+index*17), 'text-anchor':'middle'}, label)));
    button.addEventListener('pointerenter', event => { if (event.pointerType === 'mouse' && !compactLayout.matches) show(key); });
    button.addEventListener('focus', () => { if (!compactLayout.matches) show(key, button); });
    button.addEventListener('click', () => show(key, button));
    button.addEventListener('keydown', event => {
      if (['Enter', ' '].includes(event.key)) { event.preventDefault(); show(key, button); }
    });
    diagram.append(button);
    picker.add(new Option(labels.join(' '), key));
  }
  picker.addEventListener('change', () => show(picker.value, picker));
  picker.parentElement.hidden = false;

  function closeInspector() {
    panel.classList.remove('component-open');
    restoringFocus = true;
    opener?.focus({preventScroll:true});
    restoringFocus = false;
  }

  document.getElementById('close-component').addEventListener('click', closeInspector);
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && compactLayout.matches && panel.classList.contains('component-open')) {
      closeInspector();
    }
  });
  show('gate');
})();
