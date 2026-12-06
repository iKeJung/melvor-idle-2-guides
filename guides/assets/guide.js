const guideSections = document.querySelector('.guide-jump');
const phoneLayout = matchMedia('(max-width: 42rem)');

function setContentsLayout() {
  guideSections.open = !phoneLayout.matches;
}

setContentsLayout();
phoneLayout.addEventListener('change', setContentsLayout);

for (const button of document.querySelectorAll('.print-button')) {
  button.addEventListener('click', () => window.print());
}

for (const region of document.querySelectorAll('.table-wrap')) {
  const hint = document.createElement('p');
  hint.className = 'table-scroll-hint';
  hint.textContent = 'Scroll sideways to see more columns.';
  hint.hidden = true;
  region.before(hint);
  const observer = new ResizeObserver(() => {
    hint.hidden = region.clientWidth === 0 || region.scrollWidth <= region.clientWidth;
  });
  observer.observe(region);
  observer.observe(region.querySelector('table'));
}
