document.querySelectorAll('form[data-save]').forEach(form => {
  form.addEventListener('submit', event => {
    const button = form.querySelector('[data-submit]');
    if (button.disabled) { event.preventDefault(); return; }
    button.disabled = true;
    button.textContent = 'Saving…';
  });
  window.addEventListener('pageshow', () => {
    const button = form.querySelector('[data-submit]');
    button.disabled = false;
    button.textContent = 'Save score';
  });
});
