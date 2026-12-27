/* 복붙 감별소 — 복사 버튼(+토스트)과 400ms 초과 지연 안내만 담당하는 작은 스크립트.
   복사·토스트가 없어도 질문 3줄·영수증 링크는 HTML에 그대로 보입니다. */
(function () {
  "use strict";

  let toastTimer = null;
  function toast(message) {
    const el = document.getElementById("toast");
    if (!el) return;
    el.textContent = message || "복사했습니다";
    el.classList.add("show");
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { el.classList.remove("show"); }, 2200);
  }

  function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(text).then(function () { return true; }).catch(function () { return legacyCopy(text); });
    }
    return Promise.resolve(legacyCopy(text));
  }

  function legacyCopy(text) {
    try {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.left = "-9999px";
      document.body.appendChild(ta);
      ta.select();
      const ok = document.execCommand("copy");
      document.body.removeChild(ta);
      return ok;
    } catch (e) {
      return false;
    }
  }

  document.addEventListener("click", function (ev) {
    const copyBtn = ev.target.closest("[data-copy]");
    if (copyBtn) {
      const src = document.getElementById(copyBtn.getAttribute("data-copy"));
      const text = src ? (src.value || src.textContent || "") : "";
      if (!text) { toast("복사할 내용이 없어요"); return; }
      copyText(text).then(function (ok) {
        toast(ok ? (copyBtn.getAttribute("data-toast") || "복사했습니다") : "복사에 실패했어요 — 질문을 길게 눌러 직접 복사해 주세요");
      });
      return;
    }
    const textBtn = ev.target.closest("[data-copy-text]");
    if (textBtn) {
      const text = textBtn.getAttribute("data-copy-text") || "";
      copyText(text).then(function (ok) {
        toast(ok ? (textBtn.getAttribute("data-toast") || "복사했습니다") : "복사에 실패했어요 — 주소를 길게 눌러 직접 복사해 주세요");
      });
    }
  });

  // 검거하기: 응답이 400ms를 넘으면 "저장본을 먼저 보여드립니다" 지연 안내를 띄운다.
  const form = document.getElementById("sleuth-form");
  if (form) {
    form.addEventListener("submit", function () {
      const note = document.getElementById("slow-note");
      const btn = document.getElementById("sleuth-submit");
      setTimeout(function () {
        if (note) note.hidden = false;
        if (btn) { btn.disabled = true; btn.textContent = "검거 중…"; }
      }, 400);
    });
  }
})();
