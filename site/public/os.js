// Which computer is this? Runs in <head> before anything paints, so the page
// never flickers between versions. Sets on <html>:
//   data-os      "mac" | "win"   the version shown (a choice in ?os= or a past click wins)
//   data-device  "desktop" | "mobile"   phones and tablets cannot install Dictum
(function () {
  var nav = navigator, ua = nav.userAgent || "";
  var plat = (nav.userAgentData && nav.userAgentData.platform) || nav.platform || "";
  var touchMac = /Mac/i.test(plat) && nav.maxTouchPoints > 1;          // iPadOS says "Macintosh"
  var mobile = /Android|iPhone|iPad|iPod|Mobile/i.test(ua) || touchMac;
  var detected = mobile ? "other" : /Win/i.test(plat) || /Windows/i.test(ua) ? "win" : /Mac/i.test(plat) ? "mac" : "other";
  var asked = new URLSearchParams(location.search).get("os"), saved = null;
  try { saved = localStorage.getItem("dictum-os"); } catch (e) {}
  var os = asked === "mac" || asked === "win" ? asked : saved === "mac" || saved === "win" ? saved : detected === "win" ? "win" : "mac";
  if (asked === "mac" || asked === "win") { try { localStorage.setItem("dictum-os", asked); } catch (e) {} }   // survives sign-in
  var root = document.documentElement;
  root.dataset.os = os;
  root.dataset.device = mobile ? "mobile" : "desktop";
  root.dataset.detected = detected;
  window.dictumSetOS = function (next) {
    root.dataset.os = next;
    try { localStorage.setItem("dictum-os", next); } catch (e) {}
    document.querySelectorAll("[data-set-os]").forEach(function (b) { b.classList.toggle("on", b.dataset.setOs === next); });
    document.dispatchEvent(new CustomEvent("dictum-os", { detail: next }));
  };
  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("[data-set-os]").forEach(function (b) {
      b.classList.toggle("on", b.dataset.setOs === root.dataset.os);
      b.addEventListener("click", function () { window.dictumSetOS(b.dataset.setOs); });
    });
    document.querySelectorAll("a[data-os-link]").forEach(function (a) {   // keep the choice on the next page
      a.addEventListener("click", function () { a.href = a.getAttribute("href").split("?")[0] + "?os=" + root.dataset.os + (a.hash || ""); });
    });
  });
})();
