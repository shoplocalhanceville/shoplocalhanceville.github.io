/* Load listing data after the first paint so the homepage hero can become
   the largest contentful paint before the directory scripts run. */
(function () {
  function boot() {
    if (window.__hesHomeBoot) return;
    window.__hesHomeBoot = true;
    var data = document.createElement("script");
    data.src = "data.js";
    data.onload = function () {
      var home = document.createElement("script");
      home.src = "home.js?v=8";
      document.body.appendChild(home);
    };
    document.body.appendChild(data);
  }
  function afterPaint() {
    if ("requestIdleCallback" in window) requestIdleCallback(boot, { timeout: 1800 });
    else setTimeout(boot, 1);
  }
  if (document.readyState === "complete") afterPaint();
  else window.addEventListener("load", afterPaint);
})();
