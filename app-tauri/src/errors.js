// Lỗi JS phải HIỆN RA trên màn hình: giao diện trắng trơn không nói được gì.
(function () {
  function show(txt) {
    var d = document.getElementById("js-error");
    if (!d) return;
    d.classList.remove("hidden");
    d.textContent += txt + "\n";
  }
  window.addEventListener("error", function (e) {
    show("Lỗi: " + (e.message || e) +
         " [" + (e.filename || "") + ":" + (e.lineno || "") + "]");
  });
  window.addEventListener("unhandledrejection", function (e) {
    show("Lỗi: " + ((e.reason && e.reason.message) || e.reason));
  });
})();
