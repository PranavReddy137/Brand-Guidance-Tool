'use strict';

const menu = document.querySelector('.menu-toggle');
const navigation = document.getElementById('site-nav');

function setMenu(open) {
  menu.setAttribute('aria-expanded', String(open));
}

if (menu && navigation) {
  menu.hidden = false;
  menu.addEventListener('click', () => setMenu(menu.getAttribute('aria-expanded') === 'false'));
  navigation.addEventListener('click', event => {
    if (event.target.closest('a')) setMenu(false);
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && menu.getAttribute('aria-expanded') === 'true') {
      setMenu(false);
      menu.focus();
    }
  });
}

document.addEventListener('click', async event => {
  const button = event.target.closest('[data-copy]');
  if (!button) return;
  const container = button.closest('[data-copy-group]');
  const source = container.querySelector('[data-copy-source]');
  const status = container.querySelector('.copy-status');

  try {
    await navigator.clipboard.writeText(source.textContent);
    status.textContent = 'Copied.';
  } catch {
    const selection = window.getSelection();
    const range = document.createRange();
    range.selectNodeContents(source);
    selection.removeAllRanges();
    selection.addRange(range);
    status.textContent = 'Text selected. Use your copy shortcut.';
  }
});

for (const block of document.querySelectorAll('.code-block')) {
  block.setAttribute('data-copy-group', '');
  block.querySelector('code').setAttribute('data-copy-source', '');
  block.querySelector('[data-copy]').classList.add('copy-button');
  block.querySelector('pre').tabIndex = 0;
}
