(function () {
  "use strict";

  var PROVIDER_TOKEN = "129105815";
  var GHOSTLAB_APP_IDS = [
    "6791637317",
    "6814995715",
    "6814905065",
    "6829826059",
    "6829851073",
    "6832658935",
    "6841075846"
  ];

  // Coarse campaign slots keep App Store Connect Analytics above its 5-install privacy floor.
  var SLOT_MAP = {
    cta: { ct: "facebook-cta", medium: "cta", campaign: "" },
    pin: { ct: "facebook-pinned", medium: "page", campaign: "pinned" },
    pinned: { ct: "facebook-pinned", medium: "page", campaign: "pinned" },
    reel: { ct: "facebook-reel", medium: "reel", campaign: "" },
    dm: { ct: "facebook-dm", medium: "dm", campaign: "" },
    story: { ct: "facebook-story", medium: "story", campaign: "" },
    page: { ct: "facebook-page", medium: "page", campaign: "" }
  };

  function getSlot() {
    try {
      var params = new URLSearchParams(window.location.search || "");
      var raw = (params.get("c") || params.get("src") || params.get("utm_medium") || "page").toLowerCase().trim();
      return SLOT_MAP[raw] || SLOT_MAP.page;
    } catch (e) {
      return SLOT_MAP.page;
    }
  }

  function detectPlatform() {
    var ua = navigator.userAgent || "";
    if (/Android/i.test(ua)) return "android";
    if (/iPhone|iPad|iPod/i.test(ua)) return "ios";
    if (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1) return "ios";
    return "desktop";
  }

  var slot = getSlot();
  var platform = detectPlatform();

  // Tag all iOS App Store links on this page with pt + coarse Facebook ct.
  document.querySelectorAll("a[href*='apps.apple.com']").forEach(function (a) {
    try {
      var url = new URL(a.getAttribute("href"), window.location.href);
      var id = (url.pathname.match(/\/id(\d+)/) || [])[1];
      if (!id || GHOSTLAB_APP_IDS.indexOf(id) < 0) return;
      url.searchParams.set("pt", PROVIDER_TOKEN);
      url.searchParams.set("ct", slot.ct);
      url.searchParams.set("mt", "8");
      a.setAttribute("href", url.toString());
    } catch (e) { /* keep fallback href */ }
  });

  // Tag all Google Play links on this page with Play Store referrer UTM.
  var refParts = ["utm_source=facebook", "utm_medium=" + slot.medium];
  if (slot.campaign) refParts.push("utm_campaign=" + slot.campaign);
  var playReferrer = refParts.join("&");

  document.querySelectorAll("a[href*='play.google.com']").forEach(function (a) {
    try {
      var url = new URL(a.getAttribute("href"), window.location.href);
      var pkg = url.searchParams.get("id") || "";
      if (pkg.indexOf("com.adkcyber.ghostlab") !== 0) return;
      url.searchParams.set("referrer", playReferrer);
      a.setAttribute("href", url.toString());
    } catch (e) { /* keep fallback href */ }
  });

  // Promote the visitor's own phone store to the top primary button.
  var stack = document.getElementById("fbCtaStack");
  var iosBtn = document.getElementById("fbIosBtn");
  var androidBtn = document.getElementById("fbAndroidBtn");
  var hint = document.getElementById("fbDeviceHint");
  var qrBox = document.getElementById("fbQrBox");

  if (stack && iosBtn && androidBtn) {
    if (platform === "android") {
      androidBtn.classList.remove("is-secondary");
      androidBtn.classList.add("is-primary");
      iosBtn.classList.remove("is-primary");
      iosBtn.classList.add("is-secondary");
      stack.insertBefore(androidBtn, iosBtn);
      if (hint) hint.textContent = "Android detected. Tap Get it on Google Play above to open GhostLab directly.";
    } else if (platform === "ios") {
      if (hint) hint.textContent = "iPhone or iPad detected. Tap Download on the App Store above to open GhostLab directly.";
    } else {
      stack.classList.add("is-desktop");
      androidBtn.classList.remove("is-secondary");
      androidBtn.classList.add("is-primary");
      if (qrBox) qrBox.classList.add("is-desktop");
    }
  }
})();
