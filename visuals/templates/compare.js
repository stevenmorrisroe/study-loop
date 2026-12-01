/* compare.js: one comparison table with cover-and-recall; the toolbar stays in view while scrolling. */
function comparePage() {
  APP.classList.add('is-doc');
  put(APP, pageHead('Compare'), Matrix(DATA, { sticky: true }), pageFoot());
}

comparePage();
