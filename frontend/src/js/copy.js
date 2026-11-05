document.querySelectorAll(".copy").forEach(function (btn) {
  btn.addEventListener("click", function () {
    var el = document.getElementById(btn.dataset.copy);
    if (!el) {
      return;
    }
    var text = el.textContent.trim();
    var reset = function () {
      setTimeout(function () {
        btn.textContent = "Copy";
      }, 1600);
    };
    var fallback = function () {
      var range = document.createRange();
      range.selectNodeContents(el);
      var selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
      btn.textContent = "Selected";
      reset();
    };
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(function () {
          btn.textContent = "Copied";
          reset();
        }, fallback);
      } else {
        fallback();
      }
    } catch (error) {
      fallback();
    }
  });
});
