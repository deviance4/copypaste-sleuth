/* 복붙 감별소 — 복사·토스트, 400ms 지연 안내, 내 검거함(localStorage),
   후속 답장 대조 메모 관찰 기록, /chat 카톡 단톡방 .txt 로컬 검거(FileReader).
   /chat 파싱·매칭·렌더는 모두 브라우저 안에서 실행되며 파일 내용을 서버로 보내지 않는다(0B). */
(function () {
  "use strict";

  var toastTimer = null;
  function toast(message) {
    var el = document.getElementById("toast");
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
      var ta = document.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.left = "-9999px";
      document.body.appendChild(ta);
      ta.select();
      var ok = document.execCommand("copy");
      document.body.removeChild(ta);
      return ok;
    } catch (e) {
      return false;
    }
  }

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  /* ------------------------------------------------------------ vault (S2, localStorage) */
  var VAULT_KEY = "cps_sleuth_vault_v1";
  var VAULT_SKIP_KEY = "cps_sleuth_vault_skip_v1";
  var MEMO_KEY = "cps_sleuth_followup_v1";
  var MEMO_LABELS = { seen: "후속 답장 등장", other: "다른 브랜드 언급", unchecked: "확인 전" };

  function readStore(key, fallback) {
    try {
      var v = JSON.parse(localStorage.getItem(key) || "null");
      return v == null ? fallback : v;
    } catch (e) { return fallback; }
  }
  function writeStore(key, value) {
    try { localStorage.setItem(key, JSON.stringify(value)); return true; } catch (e) { return false; }
  }
  function readVault() {
    var a = readStore(VAULT_KEY, []);
    return Object.prototype.toString.call(a) === "[object Array]" ? a : [];
  }
  function saveToVault(entry) {
    var list = readVault();
    list = list.filter(function (x) { return x && x.token !== entry.token; });
    list.unshift(entry);
    if (list.length > 50) list = list.slice(0, 50);
    return writeStore(VAULT_KEY, list);
  }
  function readSkip() {
    var a = readStore(VAULT_SKIP_KEY, []);
    return Object.prototype.toString.call(a) === "[object Array]" ? a : [];
  }
  function skipToken(token) {
    var s = readSkip();
    if (s.indexOf(token) < 0) s.push(token);
    writeStore(VAULT_SKIP_KEY, s);
  }
  function unskipToken(token) {
    writeStore(VAULT_SKIP_KEY, readSkip().filter(function (t) { return t !== token; }));
  }
  function autoVault() {
    /* v4 (S2): /r/{id}·답장 확인 영수증을 열면 이 기기 검거함에 자동 보관(샘플 제외, 서버 전송 0) */
    var el = document.querySelector("[data-auto-vault]");
    if (!el) return;
    var payload = null;
    try { payload = JSON.parse(el.getAttribute("data-auto-vault") || "null"); } catch (e) {}
    if (!payload || !payload.token) return;
    var note = document.getElementById("auto-vault-note");
    var skip = readSkip();
    if (skip.indexOf(payload.token) >= 0) {
      if (note) note.textContent = "· 보관 안 함";
      return;
    }
    var exists = readVault().some(function (x) { return x && x.token === payload.token; });
    if (!exists) {
      payload.saved_at = new Date().toISOString();
      saveToVault(payload);
    }
    if (note) note.textContent = exists ? "· 이미 있음" : "· 저장됨";
  }

  var DICT = null;
  var DICT_PROMISE = null;
  function loadDict() {
    if (DICT) return Promise.resolve(DICT);
    if (!DICT_PROMISE) {
      DICT_PROMISE = fetch("/static/brand_dict.json", { cache: "force-cache" })
        .then(function (r) { if (!r.ok) throw new Error("brand_dict " + r.status); return r.json(); })
        .then(function (j) { DICT = j; return j; });
    }
    return DICT_PROMISE;
  }

  function fmt2(x) {
    var n = Number(x);
    return isFinite(n) ? n.toFixed(2) : "—";
  }

  function pct1(k, n) {
    var kk = Number(k), nn = Number(n);
    if (!nn) return "—";
    return (Math.round(kk / nn * 1000) / 10) + "%";
  }

  function entryItems(entry) {
    if (entry.items && entry.items.length) return entry.items;
    return (entry.brand_snapshot || []).map(function (x) {
      return { name: x.brand, cat_key: x.cat, cat_name: "", rank: x.rank, score: x.score };
    });
  }

  /* ------------------------------------------- v5 (S4) 검거함 개인 기준선 (localStorage만, 서버 전송 0) */
  var BASELINE_MIN = 3;
  function vaultBaseline(list) {
    var n = (list || []).length;
    if (!n) return null;
    var stamped = 0, replyN = 0, counts = {}, order = [];
    list.forEach(function (entry) {
      if (!entry) return;
      var tier = entry.origin_tier || "";
      if (tier === "hard" || tier === "complex") stamped++;
      if (entry.reply_checked === true) replyN++;
      entryItems(entry).forEach(function (it) {
        var name = it && it.name;
        if (!name) return;
        if (!(name in counts)) { counts[name] = 0; order.push(name); }
        counts[name]++;
      });
    });
    var topBrand = null, topCount = 0;
    order.forEach(function (b) {
      if (counts[b] > topCount) { topBrand = b; topCount = counts[b]; }
    });
    return {
      n: n, stamped: stamped, stampedPct: Math.round(stamped / n * 100),
      topBrand: topBrand, topCount: topCount, replyN: replyN,
      remaining: Math.max(0, BASELINE_MIN - n), ready: n >= BASELINE_MIN
    };
  }
  function baselineText(b) {
    if (!b) return "";
    if (!b.ready) {
      return "내 검거함 " + b.n + "건 · 기준선까지 " + b.remaining +
        "건 남음 — 받은 추천을 검거할수록 내 기준선이 자랍니다.";
    }
    var parts = ["내 검거함 " + b.n + "건", "AI 지문 확정/유력 " + b.stamped + "건(" + b.stampedPct + "%)"];
    if (b.topBrand && b.topCount > 0) parts.push("가장 자주 온 브랜드: " + b.topBrand + " " + b.topCount + "번");
    parts.push("답장 보강 확인 " + b.replyN + "건");
    return parts.join(" · ");
  }

  function recheckSummary(list, dict) {
    if (!dict || !dict.week) return "";
    var entries = 0, moved = 0, top1lost = 0;
    list.forEach(function (entry) {
      if (!entry || !entry.saved_week || entry.saved_week === dict.week) return;
      var items = entryItems(entry);
      if (!items.length) return;
      entries++;
      items.forEach(function (it) {
        var cur = dict.brands ? dict.brands[it.name] : null;
        if (!cur || cur.rank == null || it.rank == null) return;
        if (Number(cur.rank) !== Number(it.rank)) moved++;
        if (Number(it.rank) === 1 && Number(cur.rank) > 1) top1lost++;
      });
    });
    if (!entries) return "";
    return "지난주 검거 " + entries + "건 중 " + moved + "건 순위 변동" +
      (top1lost ? " · " + top1lost + "건 1위 밀림" : "") + " (측정 주 " + dict.week + " 대조)";
  }

  function diffHtml(entry, dict) {
    var vault = document.getElementById("vault");
    var nextKo = vault ? (vault.getAttribute("data-next-week-ko") || "") : "";
    var items = entryItems(entry);
    if (!items.length) return "순위 기록 없이 보관된 항목입니다 (측정 주 " + esc(entry.saved_week || "") + ").";
    var it = items[0];
    var cur = dict && dict.brands ? dict.brands[it.name] : null;
    var more = items.length > 1 ? " · 외 " + (items.length - 1) + "곳" : "";
    var head = "<strong>" + esc(it.name) + "</strong> — ";
    if (dict && entry.saved_week === dict.week) {
      return head + "이번 주(" + esc(dict.week) + ") 저장 — 다음 측정 주 " + esc(nextKo) +
        "에 다시 열면 달라진 점을 여기서 보여드립니다" + more;
    }
    if (cur && cur.rank != null) {
      var same = Number(cur.rank) === Number(it.rank) && Math.abs(Number(cur.score) - Number(it.score)) < 0.005;
      if (same) return head + "달라진 점 없음(측정 주 " + esc(dict.week) + ") · " + esc(it.rank) + "위 " + fmt2(it.score) + more;
      var up = Number(cur.rank) < Number(it.rank);
      var d = Math.abs(Number(it.rank) - Number(cur.rank));
      var arrow = up
        ? ' <span class="up">▲' + d + "</span>"
        : ' <span class="down">▼' + d + " — 추천 유통기한 지남</span>";
      return head + "저장할 땐 " + esc(it.rank) + "위(" + fmt2(it.score) + ") → 지금 " + esc(cur.rank) + "위(" +
        fmt2(cur.score) + ")" + arrow + more;
    }
    return head + "저장할 땐 " + esc(it.rank) + "위(" + fmt2(it.score) + ") — 지금 측정 주(" + esc(dict ? dict.week : "") +
      ")에서 이 브랜드 순위를 찾을 수 없어요" + more;
  }

  function renderVault() {
    var list = readVault();
    var badgeEl = document.getElementById("vault-badge-count");
    if (badgeEl) badgeEl.textContent = String(list.length);
    var vaultEl = document.getElementById("vault");
    if (vaultEl) {
      // 저장 0건이면 빈 점선 박스를 숨기고 헤더 배지(검거함 (0))로만 표시한다. 1건 이상이면 목록 박스 노출.
      if (list.length > 0) vaultEl.hidden = false;
      else if (vaultEl.getAttribute("data-force-open") !== "1") vaultEl.hidden = true;
    }
    var baseEl = document.getElementById("vault-baseline");
    if (baseEl) {
      var bl = vaultBaseline(list);
      if (bl) {
        baseEl.textContent = baselineText(bl);
        baseEl.className = "vault-baseline" + (bl.ready ? " ready" : "");
        baseEl.hidden = false;
      } else {
        baseEl.textContent = "";
        baseEl.hidden = true;
      }
    }
    var listEl = document.getElementById("vault-list");
    if (!listEl) return;
    var countEl = document.getElementById("vault-count");
    var emptyEl = document.getElementById("vault-empty");
    if (countEl) countEl.textContent = String(list.length);
    if (emptyEl) emptyEl.hidden = list.length > 0;
    if (!list.length) { listEl.innerHTML = ""; return; }
    loadDict().then(function (dict) {
      var recheck = document.getElementById("vault-recheck");
      if (recheck) {
        var summary = recheckSummary(list, dict);
        recheck.textContent = summary;
        recheck.hidden = !summary;
      }
      var html = "";
      list.forEach(function (entry, i) {
        var token = entry.token || ("v" + i);
        var url = entry.url || ("/r/" + token);
        var ics = String(token).indexOf("chat-") === 0 ? "" :
          '<a class="btn btn-sm" href="/watch/' + encodeURIComponent(token) + '.ics" download="copypaste-sleuth-weekly.ics">매주 일요일 재검거 알림(.ics)</a>';
        html += '<li class="vault-item" data-token="' + esc(token) + '">' +
          '<p class="vault-preview">' + esc(entry.preview || "(미리보기 없음)") + "</p>" +
          '<p class="vault-diff">' + diffHtml(entry, dict) + "</p>" +
          '<div class="vault-btns">' +
          '<a class="btn btn-sm" href="' + esc(url) + '">다시 열기</a>' + ics +
          '<button type="button" class="btn btn-sm" data-vault-remove="' + esc(token) + '">지우기</button>' +
          "</div></li>";
      });
      listEl.innerHTML = html;
    }).catch(function () {
      listEl.innerHTML = '<li class="vault-item"><p class="vault-diff">저장 목록은 있지만 현재 순위표를 불러오지 못했어요. 잠시 뒤 다시 열어 주세요.</p></li>';
    });
  }

  function markSavedButtons() {
    var list = readVault();
    var tokens = {};
    list.forEach(function (x) { if (x && x.token) tokens[x.token] = true; });
    document.querySelectorAll("[data-vault-save]").forEach(function (btn) {
      var p = null;
      try { p = JSON.parse(btn.getAttribute("data-vault") || "null"); } catch (e) {}
      if (p && p.token && tokens[p.token]) btn.textContent = "검거함에 보관됨";
    });
  }

  /* ------------------------------------------------------- memo (S2-D) */
  function applyMemoState(container, choice) {
    container.querySelectorAll("[data-memo-choice]").forEach(function (b) {
      b.setAttribute("aria-pressed", b.getAttribute("data-memo-choice") === choice ? "true" : "false");
    });
    var st = container.querySelector("[data-memo-state]");
    if (st) st.textContent = "기록: " + (MEMO_LABELS[choice] || MEMO_LABELS.unchecked) + " (이 기기에만 저장)";
  }
  function restoreMemos() {
    var all = readStore(MEMO_KEY, {}) || {};
    document.querySelectorAll(".memo[data-memo-token]").forEach(function (box) {
      var token = box.getAttribute("data-memo-token");
      applyMemoState(box, all[token] || "unchecked");
    });
  }

  /* ------------------------------------------------------- document clicks */
  document.addEventListener("click", function (ev) {
    var badgeBtn = ev.target.closest("#vault-badge");
    if (badgeBtn) {
      var vbox = document.getElementById("vault");
      if (vbox && vbox.hidden) {
        ev.preventDefault();
        vbox.setAttribute("data-force-open", "1");
        vbox.hidden = false;
        if (vbox.scrollIntoView) vbox.scrollIntoView({ behavior: "smooth", block: "start" });
      }
      return;
    }
    var copyBtn = ev.target.closest("[data-copy]");
    if (copyBtn) {
      var src = document.getElementById(copyBtn.getAttribute("data-copy"));
      var text = src ? (src.value || src.textContent || "") : "";
      if (!text) { toast("복사할 내용이 없어요"); return; }
      copyText(text).then(function (ok) {
        toast(ok ? (copyBtn.getAttribute("data-toast") || "복사했습니다") : "복사에 실패했어요 — 질문을 길게 눌러 직접 복사해 주세요");
        if (ok && copyBtn.getAttribute("data-open-reply") === "1") {
          var loop = copyBtn.closest(".next-loop, .fold-actions");
          var det = loop ? loop.querySelector("details.reply-check") : null;
          if (det) {
            det.open = true;
            if (det.scrollIntoView) det.scrollIntoView({ behavior: "smooth", block: "nearest" });
          }
        }
      });
      return;
    }
    var shareBtn = ev.target.closest("[data-share]");
    if (shareBtn) {
      var ssrc = document.getElementById(shareBtn.getAttribute("data-share"));
      var stext = ssrc ? (ssrc.value || ssrc.textContent || "") : "";
      if (!stext) { toast("공유할 내용이 없어요"); return; }
      var stitle = shareBtn.getAttribute("data-share-title") || "복붙 감별소 — AI 맹점 되묻기 3줄";
      var shareFallback = function () {
        copyText(stext).then(function (ok) {
          toast(ok ? "공유 시트를 지원하지 않아 3줄을 복사했습니다" : "복사에 실패했어요 — 질문을 길게 눌러 직접 복사해 주세요");
        });
      };
      if (navigator.share) {
        navigator.share({ title: stitle, text: stext }).then(function () {
          toast(shareBtn.getAttribute("data-toast") || "카톡 공유 시트로 보냈습니다");
        }).catch(function (err) {
          if (err && err.name === "AbortError") { toast("공유를 취소했습니다"); return; }
          shareFallback();
        });
      } else {
        shareFallback();
      }
      return;
    }
    var textBtn = ev.target.closest("[data-copy-text]");
    if (textBtn) {
      var t2 = textBtn.getAttribute("data-copy-text") || "";
      copyText(t2).then(function (ok) {
        toast(ok ? (textBtn.getAttribute("data-toast") || "복사했습니다") : "복사에 실패했어요 — 주소를 길게 눌러 직접 복사해 주세요");
      });
      return;
    }
    var saveBtn = ev.target.closest("[data-vault-save]");
    if (saveBtn) {
      var payload = null;
      try { payload = JSON.parse(saveBtn.getAttribute("data-vault") || "null"); } catch (e) {}
      if (!payload || !payload.token) { toast("보관할 내용이 없어요"); return; }
      payload.saved_at = new Date().toISOString();
      if (saveToVault(payload)) {
        unskipToken(payload.token);
        saveBtn.textContent = "검거함에 보관됨";
        toast(saveBtn.getAttribute("data-toast") || "검거함에 보관했습니다");
        if (document.getElementById("vault")) renderVault();
      } else {
        toast("이 브라우저에서는 저장소를 쓸 수 없어요 (시크릿 모드일 수 있어요)");
      }
      return;
    }
    var removeBtn = ev.target.closest("[data-vault-remove]");
    if (removeBtn) {
      var token = removeBtn.getAttribute("data-vault-remove");
      var left = readVault().filter(function (x) { return x && x.token !== token; });
      writeStore(VAULT_KEY, left);
      var autoEl = document.querySelector("[data-auto-vault]");
      if (autoEl && (autoEl.getAttribute("data-auto-vault") || "").indexOf('"token":"' + token + '"') >= 0) {
        skipToken(token);
        var note2 = document.getElementById("auto-vault-note");
        if (note2) note2.textContent = "· 보관 뺌";
      }
      renderVault();
      markSavedButtons();
      toast("검거함에서 지웠습니다");
      return;
    }
    var memoBtn = ev.target.closest("[data-memo-choice]");
    if (memoBtn) {
      var box = memoBtn.closest(".memo[data-memo-token]");
      if (!box) return;
      var mt = box.getAttribute("data-memo-token");
      var choice = memoBtn.getAttribute("data-memo-choice");
      var memos = readStore(MEMO_KEY, {}) || {};
      memos[mt] = choice;
      writeStore(MEMO_KEY, memos);
      applyMemoState(box, choice);
      toast("후속 답장 관찰을 기록했습니다: " + (MEMO_LABELS[choice] || choice));
      return;
    }
  });

  /* ------------------------------------------------- 검거하기 400ms 지연 안내 + 글자 수 표시 */
  var form = document.getElementById("sleuth-form");
  var textBox = document.getElementById("text");
  var charCount = document.getElementById("char-count");
  if (textBox && charCount) {
    var updateCount = function () { charCount.textContent = textBox.value.length + "/600 · 서버 저장 안 함"; };
    textBox.addEventListener("input", updateCount);
    updateCount();
  }
  if (form) {
    form.addEventListener("submit", function () {
      var note = document.getElementById("slow-note");
      var btn = document.getElementById("sleuth-submit");
      setTimeout(function () {
        if (note) note.hidden = false;
        if (btn) { btn.disabled = true; btn.textContent = "검거 중…"; }
      }, 400);
    });
  }

  /* ================================================================ /chat (S3)
     카톡 대화방 내보내기 .txt — 파싱·매칭·분석·렌더 모두 로컬. 서버 전송 0B.
     규칙은 server/chatroom.py(레퍼런스, 테스트 검증)와 같다. */
  var PC_DATE = /^-{3,}\s*(\d{4})년\s*(\d{1,2})월\s*(\d{1,2})일.*-{3,}$/;
  var MAC_DATE = /^(\d{4})년 (\d{1,2})월 (\d{1,2})일 [월화수목금토일]요일$/;
  var PC_MSG = /^\[(.+?)\] \[(오전|오후) (\d{1,2}):(\d{2})\] ?(.*)$/;
  var ANDROID = /^(\d{4})년 (\d{1,2})월 (\d{1,2})일 (오전|오후) (\d{1,2}):(\d{2}), (.+?) : (.*)$/;
  var IPHONE = /^(\d{4})\. (\d{1,2})\. (\d{1,2})\. (오전|오후) (\d{1,2}):(\d{2}), (.+?) : (.*)$/;
  var CSV = /^(\d{4})-(\d{2})-(\d{2}) (\d{2}):(\d{2}):(\d{2}),(.+?),(.*)$/;
  var SYSTEM_LINE = /^(?:.{1,30}님이 (?:들어왔습니다|나갔습니다)\.?|.{1,30}님을 초대했습니다\.?|사진|동영상|이모티콘|파일:.*|삭제된 메시지입니다\.)$/;
  var SYSTEM_CONTENT = /^(?:사진|동영상|이모티콘|파일:.*|삭제된 메시지입니다\.)$/;
  var URL_RE = /https?:\/\/[^\s<>"']+/g;
  var TRACKING_RE = /(utm_[a-z]+|coupa\.ng|link\.coupang\.com|[?&]ref=)/ig;
  var QUESTION_WORDS = ["추천", "골라", "뭐가", "어때", "좋은"];
  var SQUEEZE_RE = /[^0-9a-z가-힣]+/g;

  function to24(ampm, h) { if (ampm === "오전") return h === 12 ? 0 : h; return h === 12 ? 12 : h + 12; }
  function dayOrd(y, m, d) { return Math.round(Date.UTC(y, m - 1, d) / 86400000); }

  function parseRoom(text) {
    var lines = String(text || "").replace(/^\ufeff/, "").replace(/\r\n/g, "\n").replace(/\r/g, "\n").split("\n");
    var messages = [];
    var curDate = null;
    var fmt = "lines";
    var skipped = 0;
    for (var i = 0; i < lines.length; i++) {
      var line = lines[i].trim();
      if (!line) continue;
      var m = PC_DATE.exec(line) || MAC_DATE.exec(line);
      if (m) {
        curDate = [parseInt(m[1], 10), parseInt(m[2], 10), parseInt(m[3], 10)];
        fmt = "pc";
        continue;
      }
      var msg = null;
      m = PC_MSG.exec(line);
      if (m) {
        var y = curDate ? curDate[0] : 0, mo = curDate ? curDate[1] : 0, d = curDate ? curDate[2] : 0;
        msg = { speaker: m[1], y: y, m: mo, d: d,
                absMin: curDate ? dayOrd(y, mo, d) * 1440 + to24(m[2], parseInt(m[3], 10)) * 60 + parseInt(m[4], 10) : null,
                text: m[5] };
        if (fmt === "lines") fmt = "pc";
      }
      if (!msg) {
        m = ANDROID.exec(line);
        if (m) {
          var y2 = parseInt(m[1], 10), mo2 = parseInt(m[2], 10), d2 = parseInt(m[3], 10);
          msg = { speaker: m[7], y: y2, m: mo2, d: d2,
                  absMin: dayOrd(y2, mo2, d2) * 1440 + to24(m[4], parseInt(m[5], 10)) * 60 + parseInt(m[6], 10), text: m[8] };
          fmt = "android";
        }
      }
      if (!msg) {
        m = IPHONE.exec(line);
        if (m) {
          var y3 = parseInt(m[1], 10), mo3 = parseInt(m[2], 10), d3 = parseInt(m[3], 10);
          msg = { speaker: m[7], y: y3, m: mo3, d: d3,
                  absMin: dayOrd(y3, mo3, d3) * 1440 + to24(m[4], parseInt(m[5], 10)) * 60 + parseInt(m[6], 10), text: m[8] };
          fmt = "iphone";
        }
      }
      if (!msg) {
        m = CSV.exec(line);
        if (m) {
          var y4 = parseInt(m[1], 10), mo4 = parseInt(m[2], 10), d4 = parseInt(m[3], 10);
          msg = { speaker: m[7], y: y4, m: mo4, d: d4,
                  absMin: dayOrd(y4, mo4, d4) * 1440 + parseInt(m[4], 10) * 60 + parseInt(m[5], 10), text: m[8] };
          fmt = "csv";
        }
      }
      if (msg) {
        if (SYSTEM_CONTENT.test(msg.text.trim())) { skipped++; continue; }
        messages.push(msg);
        continue;
      }
      if (SYSTEM_LINE.test(line)) { skipped++; continue; }
      if (messages.length) messages[messages.length - 1].text += "\n" + line;
    }
    if (!messages.length) {
      for (var j = 0; j < lines.length; j++) {
        var l2 = lines[j].trim();
        if (l2 && !SYSTEM_LINE.test(l2)) messages.push({ speaker: "", y: 0, m: 0, d: 0, absMin: null, text: l2 });
      }
      fmt = "lines";
    }
    return { format: fmt, messages: messages, skipped: skipped };
  }

  function isAsciiAlnum(c) { return !!c && /[0-9A-Za-z]/.test(c); }
  function boundaryOk(text, start, end) {
    if (start > 0 && isAsciiAlnum(text[start - 1]) && isAsciiAlnum(text[start])) return false;
    if (end < text.length && isAsciiAlnum(text[end]) && isAsciiAlnum(text[end - 1])) return false;
    return true;
  }
  function squeezeWithMap(text) {
    var chars = [], pos = [];
    for (var i = 0; i < text.length; i++) {
      var c = text[i].toLowerCase();
      if ((c >= "0" && c <= "9") || (c >= "a" && c <= "z") || (c >= "가" && c <= "힣")) { chars.push(c); pos.push(i); }
    }
    return { sq: chars.join(""), pos: pos };
  }
  function squeeze(text) { return squeezeWithMap(String(text || "")).sq; }

  function presentVariants(roomSq, variants) {
    var out = [];
    for (var v in variants) {
      if (Object.prototype.hasOwnProperty.call(variants, v) && roomSq.indexOf(v) >= 0) out.push([v, variants[v]]);
    }
    out.sort(function (a, b) { return (b[0].length - a[0].length) || (a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0); });
    return out;
  }

  function matchBrands(text, cands) {
    var sm = squeezeWithMap(text);
    var sq = sm.sq, pos = sm.pos;
    if (!sq) return [];
    var found = [];
    for (var k = 0; k < cands.length; k++) {
      var v = cands[k][0], name = cands[k][1];
      var start = 0;
      while (true) {
        var i = sq.indexOf(v, start);
        if (i < 0) break;
        var j = i + v.length;
        var ostart = pos[i], oend = pos[j - 1] + 1;
        if (boundaryOk(text, ostart, oend)) {
          while (oend < text.length && ")]）".indexOf(text[oend]) >= 0) oend++;
          found.push([i, j, name, ostart, oend]);
        }
        start = i + 1;
      }
    }
    found.sort(function (a, b) { return (a[0] - b[0]) || ((b[1] - b[0]) - (a[1] - a[0])); });
    var chosen = [], lastEnd = -1;
    for (var f = 0; f < found.length; f++) {
      var x = found[f];
      if (x[0] < lastEnd) continue;
      chosen.push({ brand: x[2], start: x[3], end: x[4], surface: text.slice(x[3], x[4]) });
      lastEnd = x[1];
    }
    return chosen;
  }

  function catRuns(matches, brands) {
    var perCat = {}, order = [], seen = {};
    for (var i = 0; i < matches.length; i++) {
      var name = matches[i].brand;
      var meta = brands[name];
      if (!meta || !meta.cat || meta.rank == null || seen[name]) continue;
      seen[name] = true;
      if (!perCat[meta.cat]) { perCat[meta.cat] = []; order.push(meta.cat); }
      perCat[meta.cat].push(meta);
    }
    var runs = [];
    order.forEach(function (catKey) {
      var items = perCat[catKey];
      if (items.length < 2) return;
      var best = [], cur = [items[0]];
      for (var t = 1; t < items.length; t++) {
        if (items[t].rank === items[t - 1].rank + 1) cur.push(items[t]); else cur = [items[t]];
        if (cur.length > best.length) best = cur.slice();
      }
      if (best.length >= 2) {
        runs.push({ cat: catKey, cat_name: best[0].cat_name || catKey,
                    brands: best.map(function (b) { return b.name; }),
                    ranks: best.map(function (b) { return b.rank; }),
                    scores: best.map(function (b) { return b.score; }) });
      }
    });
    runs.sort(function (a, b) { return (b.brands.length - a.brands.length) || (a.ranks[0] - b.ranks[0]); });
    return runs;
  }

  function analyzeRoom(text, dict) {
    var parsed = parseRoom(text);
    var messages = parsed.messages;
    var variants = dict.variants || {}, brands = dict.brands || {};
    var citeSet = {};
    (dict.citation_domains || []).forEach(function (d) {
      d = String(d).toLowerCase(); if (d.indexOf("www.") === 0) d = d.slice(4); citeSet[d] = true;
    });
    var roomSq = squeeze(messages.map(function (m) { return m.text; }).join("\n"));
    var cands = presentVariants(roomSq, variants);
    var order = [], perMsg = [];
    messages.forEach(function (m, idx) {
      var sp = m.speaker || ("줄" + (idx + 1));
      if (order.indexOf(sp) < 0) order.push(sp);
      var ms = matchBrands(m.text, cands);
      var runs = ms.length ? catRuns(ms, brands) : [];
      perMsg.push({ idx: idx, speaker: sp, text: m.text, matches: ms, runs: runs, absMin: m.absMin,
                    date: [m.y, m.m, m.d] });
    });
    var anon = {};
    order.forEach(function (sp, i) { anon[sp] = i < 26 ? "ABCDEFGHIJKLMNOPQRSTUVWXYZ"[i] : ("S" + (i + 1)); });

    var runEvents = [];
    perMsg.forEach(function (pm) {
      if (pm.runs.length) {
        var r = pm.runs[0];
        runEvents.push({ idx: pm.idx, speaker: anon[pm.speaker], text: pm.text, run: r, matches: pm.matches });
      }
    });
    var bySpeaker = {};
    order.forEach(function (sp) { bySpeaker[anon[sp]] = 0; });
    runEvents.forEach(function (e) { bySpeaker[e.speaker]++; });
    var rep = null;
    runEvents.forEach(function (e) {
      if (!rep || e.run.brands.length > rep.run.brands.length ||
          (e.run.brands.length === rep.run.brands.length && e.run.ranks[0] < rep.run.ranks[0])) rep = e;
    });

    var qa = [];
    for (var i = 1; i < perMsg.length; i++) {
      var pm = perMsg[i];
      if (!pm.runs.length) continue;
      var prev = perMsg[i - 1];
      if (prev.speaker === pm.speaker) continue;
      var ptext = prev.text;
      var isQ = ptext.indexOf("?") >= 0 || QUESTION_WORDS.some(function (w) { return ptext.indexOf(w) >= 0; });
      if (!isQ || pm.absMin == null || prev.absMin == null) continue;
      var diff = pm.absMin - prev.absMin;
      if (diff < 0 || diff > 2) continue;
      var body = pm.text.replace(/https?:\/\/\S+/g, "").trim();
      if (body.length < 80) continue;
      qa.push({ ask: anon[prev.speaker], reply: anon[pm.speaker], diff: diff,
                diffLabel: diff === 0 ? "같은 분" : (diff + "분 뒤"), chars: body.length,
                run: pm.runs[0], askText: ptext, replyText: pm.text, matches: pm.matches, idx: pm.idx });
    }

    var cited = [], tracking = [], other = [];
    perMsg.forEach(function (pm) {
      var urls = pm.text.match(URL_RE) || [];
      urls.forEach(function (url) {
        url = url.replace(/[.,;:!?)〉」'"]+$/g, "");
        var m = /^https?:\/\/([^\/?#]+)/i.exec(url);
        var host = m ? m[1].toLowerCase().replace(/:\d+$/, "") : "";
        var base = host.indexOf("www.") === 0 ? host.slice(4) : host;
        var pats = [], mm;
        TRACKING_RE.lastIndex = 0;
        while ((mm = TRACKING_RE.exec(url)) !== null) {
          var p = mm[1];
          if (/^utm_/i.test(p)) p = "utm_";
          if (pats.indexOf(p) < 0) pats.push(p);
        }
        if (pats.length) {
          tracking.push({ url: url, domain: base, pattern: pats.join(" · ") });
        } else {
          var hit = citeSet[base] || Object.keys(citeSet).some(function (d) { return base.length > d.length && base.slice(-(d.length + 1)) === "." + d; });
          if (hit) cited.push({ url: url, domain: base }); else other.push({ url: url, domain: base });
        }
      });
    });

    var counts = {}, cOrder = [];
    perMsg.forEach(function (pm) {
      pm.matches.forEach(function (m) {
        if (!(m.brand in counts)) { counts[m.brand] = 0; cOrder.push(m.brand); }
        counts[m.brand]++;
      });
    });
    var top = cOrder.slice().sort(function (a, b) {
      return (counts[b] - counts[a]) || (a < b ? -1 : a > b ? 1 : 0);
    }).slice(0, 3).map(function (name) {
      var meta = brands[name] || {};
      return { name: name, count: counts[name], rank: meta.rank, score: meta.score, cat: meta.cat,
               cat_name: meta.cat_name, slug: meta.slug };
    });

    var dates = perMsg.filter(function (p) { return p.date[0]; }).map(function (p) { return p.date; });
    dates.sort(function (a, b) { return (a[0] - b[0]) || (a[1] - b[1]) || (a[2] - b[2]); });
    return {
      format: parsed.format, messages: messages.length, speakers: order.length,
      skipped: parsed.skipped, anon: anon,
      dateFrom: dates.length ? dates[0] : null, dateTo: dates.length ? dates[dates.length - 1] : null,
      present: cands.length,
      runs: { total: runEvents.length, bySpeaker: bySpeaker, events: runEvents, rep: rep },
      qa: qa, links: { cited: cited, tracking: tracking, other: other }, top: top,
      material: dict.material || null,
      week: dict.week
    };
  }

  function fmtDate(d) { return d ? (d[0] + "." + d[1] + "." + d[2]) : "날짜 없음"; }
  function highlightChat(text, matches) {
    var out = "", cur = 0;
    var ms = (matches || []).slice().sort(function (a, b) { return a.start - b.start; });
    ms.forEach(function (m) {
      if (m.start < cur) return;
      out += esc(text.slice(cur, m.start)) + '<mark class="hl" title="' + esc(m.brand) + '">' + esc(text.slice(m.start, m.end)) + "</mark>";
      cur = m.end;
    });
    return out + esc(text.slice(cur));
  }
  function runRange(run) {
    var first = run.ranks[0], last = run.ranks[run.ranks.length - 1];
    return run.ranks.length === 1 ? (first + "위") : (first + "~" + last + "위 순서 일치");
  }
  function runLabel(run) {
    return "<strong>" + esc(run.cat_name) + " " + esc(runRange(run)) + "</strong>";
  }
  function runChain(run, useHl) {
    return run.brands.map(function (b) {
      return useHl ? '<mark class="hl">' + esc(b) + "</mark>" : "<strong>" + esc(b) + "</strong>";
    }).join(" → ");
  }
  function runScoreList(run) {
    return "<ol class=\"run-score-list mono\">" + run.brands.map(function (b, i) {
      return "<li>" + esc(run.ranks[i]) + "위 " + esc(b) + " — " + fmt2(run.scores[i]) + "점</li>";
    }).join("") + "</ol>";
  }
  function runEvidenceDetails(run) {
    return '<details class="run-evidence"><summary>순위표 근거 보기 (GenRank 점수)</summary>' + runScoreList(run) + "</details>";
  }
  function simpleHash(s) {
    var h = 5381;
    for (var i = 0; i < s.length; i++) h = ((h * 33) + s.charCodeAt(i)) >>> 0;
    return h.toString(36);
  }

  function chatQuestions(res) {
    var qs = [];
    var t = res.top[0], t2 = res.top[1];
    if (t) qs.push("‘" + t.name + "’ 추천하시는 이유를 실제 사용 기간·용도·아쉬운 점 한 가지로 말씀해 주세요.");
    qs.push("그 추천은 직접 검색해서 찾으신 건가요, AI한테 물어본 건가요?");
    if (t2) qs.push("함께 거론된 " + t2.name + "도 써보셨나요?");
    else qs.push("직접 써보신 기간은 얼마나 되나요?");
    return qs.slice(0, 3);
  }

  function renderChatReceipt(res, meta) {
    var week = res.week || "";
    var citedDomains = [];
    res.links.cited.forEach(function (c) { if (citedDomains.indexOf(c.domain) < 0) citedDomains.push(c.domain); });
    var patterns = [];
    res.links.tracking.forEach(function (c) { c.pattern.split(" · ").forEach(function (p) { if (patterns.indexOf(p) < 0) patterns.push(p); }); });
    var bySp = Object.keys(res.runs.bySpeaker).map(function (k) {
      return "화자 " + esc(k) + " " + res.runs.bySpeaker[k] + "건";
    }).join(" · ");
    var repHtml = "";
    if (res.runs.rep) {
      var otherRuns = (res.runs.events || []).filter(function (e) { return e.idx !== res.runs.rep.idx; });
      var otherHtml = "";
      if (otherRuns.length) {
        var otherCounts = {};
        otherRuns.forEach(function (e) { otherCounts[e.speaker] = (otherCounts[e.speaker] || 0) + 1; });
        var otherBy = Object.keys(otherCounts).map(function (k) { return "화자 " + esc(k) + " " + otherCounts[k] + "건"; }).join(" · ");
        otherHtml = '<details class="run-evidence"><summary>나머지 ' + otherRuns.length + '건 모두 보기 (' + otherBy + ')</summary>' +
          otherRuns.map(function (e) {
            return '<div class="chat-run-item"><p class="chat-quote-line">' + highlightChat(e.text, e.matches) + "</p>" +
              '<p class="chat-evidence">' + runLabel(e.run) + " — " + runChain(e.run, false) + " · 화자 " + esc(e.speaker) + "</p>" +
              runScoreList(e.run) + "</div>";
          }).join("") + "</details>";
      }
      repHtml = '<p class="chat-quote-line">' + highlightChat(res.runs.rep.text, res.runs.rep.matches) + "</p>" +
        '<p class="chat-evidence">' + runLabel(res.runs.rep.run) + " — " + runChain(res.runs.rep.run, false) + " · 화자 " + esc(res.runs.rep.speaker) + "</p>" +
        runEvidenceDetails(res.runs.rep.run) + otherHtml;
    } else {
      repHtml = '<p class="chat-evidence">같은 카테고리 브랜드 2곳 이상이 GenRank 순위 순서 그대로 나온 메시지가 없어요.</p>';
    }
    var qaHtml = res.qa.length ? '<ul class="chat-list chat-qa-list">' + res.qa.map(function (q) {
      return "<li><p class=\"chat-qa-head\"><strong>화자 " + esc(q.ask) + " 질문 → 화자 " + esc(q.reply) + "</strong> · " + esc(q.diffLabel) + " · " + q.chars + "자</p>" +
        '<p class="chat-evidence muted">질문: ' + esc(q.askText.slice(0, 60)) + "</p>" +
        '<p class="chat-evidence">' + runLabel(q.run) + " — " + runChain(q.run, true) + "</p>" +
        '<details class="run-evidence"><summary>답장 원문·순위표 근거 보기 (GenRank 점수)</summary>' +
        '<p class="chat-quote-line">' + highlightChat(q.replyText, q.matches) + "</p>" + runScoreList(q.run) + "</details></li>";
    }).join("") + "</ul>" : '<p class="chat-evidence">2분 안에 80자 이상으로 순위대로 답장한 경우가 없어요.</p>';

    var suspicion = {};
    Object.keys(res.runs.bySpeaker).forEach(function (k) { suspicion[k] = res.runs.bySpeaker[k]; });
    res.qa.forEach(function (q) { suspicion[q.reply] = (suspicion[q.reply] || 0) + 1; });
    var topSpeaker = null, topScore = 0;
    Object.keys(suspicion).forEach(function (k) {
      if (suspicion[k] > topScore) { topScore = suspicion[k]; topSpeaker = k; }
    });
    var stampHtml = "";
    if (topSpeaker && topScore > 0) {
      var stampParts = [];
      var runsN = res.runs.bySpeaker[topSpeaker] || 0;
      var qaN = res.qa.filter(function (q) { return q.reply === topSpeaker; }).length;
      if (runsN) stampParts.push("순위 일치 " + runsN + "건");
      if (qaN) stampParts.push("질문→답장 2분 내 " + qaN + "건");
      stampHtml = '<div class="stamp-row chat-stamp-row"><div class="stamp stamp-suspect chat-stamp" role="img" aria-label="판정 도장: 최다 의심 화자 ' + esc(topSpeaker) + ' — ' + esc(stampParts.join(" · ")) + '">' +
        '<span class="stamp-label">최다 의심: 화자 ' + esc(topSpeaker) + '</span>' +
        '<span class="stamp-sub">' + esc(stampParts.join(" · ")) + '</span></div></div>';
    } else {
      stampHtml = '<div class="stamp-row chat-stamp-row"><div class="stamp stamp-none chat-stamp" role="img" aria-label="판정 도장: 의심 정황 없음">' +
        '<span class="stamp-label">의심 정황 없음</span><span class="stamp-sub">순위 일치 0건</span></div></div>';
    }

    var linkItems = "";
    res.links.cited.forEach(function (c) {
      linkItems += '<li><span class="chat-tag chat-tag-cite">AI 인용 도메인</span> <span class="mono">' + esc(c.domain) + "</span> — " + esc(c.url.slice(0, 80)) + "</li>";
    });
    res.links.tracking.forEach(function (c) {
      linkItems += '<li><span class="chat-tag chat-tag-track">' + esc(c.pattern) + '</span> <span class="mono">' + esc(c.domain) + "</span> — " + esc(c.url.slice(0, 80)) + "</li>";
    });
    res.links.other.forEach(function (c) {
      linkItems += '<li><span class="chat-tag chat-tag-other">기타 링크</span> <span class="mono">' + esc(c.domain) + "</span> — " + esc(c.url.slice(0, 80)) + "</li>";
    });

    var topHtml = res.top.length ? '<ol class="chat-list">' + res.top.map(function (b, i) {
      var entLink = "https://www.genrank.com/ko-kr/e/" + encodeURIComponent(b.slug || "");
      var catLink = "/category/" + encodeURIComponent(b.cat || "");
      return "<li><strong>" + (i + 1) + ". " + esc(b.name) + "</strong> " + b.count + "회 — " +
        '<a href="' + catLink + '">' + esc(b.cat_name || b.cat || "") + "</a> " + esc(b.rank) + "위 " + fmt2(b.score) + "점" +
        ' <a href="/brand/' + encodeURIComponent(b.slug || "") + '">브랜드 기록 →</a>' +
        ' <a class="ext" href="' + entLink + '" target="_blank" rel="noopener">GenRank.com 브랜드 ↗</a></li>';
    }).join("") + "</ol>" : '<p class="chat-evidence">GenRank.com 순위에 기록된 브랜드가 이 대화에서 발견되지 않았어요.</p>';

    var qs = chatQuestions(res);
    var askPlain = qs.map(function (q, i) { return (i + 1) + ". " + q; }).join("\n");
    var mat = res.material || {};
    var matHtml = "";
    if (mat.total) {
      var matTotal = Number(mat.total).toLocaleString("en-US");
      matHtml = '<section class="block chat-material" aria-label="근거 원재료 기준선"><h3 class="chat-h2">근거 원재료 — 이 방의 추천을 가른 AI 근거 출처</h3>' +
        '<p class="origin-mix-line">이 방의 추천을 가른 AI 근거 출처 ' + esc(matTotal) + '건 중 순위·추천글 ' + esc(pct1(mat.listicle, mat.total)) +
        ' · 네이버 계열 ' + esc(pct1(mat.naver, mat.total)) + ' · 공공기관 ' + esc(pct1(mat.public, mat.total)) + '(' + esc(mat.public || 0) + '건)</p>' +
        '<p class="origin-mix-note">질문이 특정되지 않는 대화방이라 전체 기준선(600개 AI 응답 · 인용 ' + esc(matTotal) +
        '행)으로 표시합니다. 분류 기준: 제목에 best·top·추천·순위·비교가 든 글 / domain에 naver.com / citation type public.</p></section><hr class="dash">';
    }
    var vaultItems = res.top.map(function (b) {
      return { name: b.name, cat_key: b.cat, cat_name: b.cat_name, rank: b.rank, score: Number(fmt2(b.score)) };
    });
    var vault = { token: "chat-" + simpleHash(meta.text || ""),
                  preview: ("단톡방 " + res.messages + "개 대화 · 화자 " + res.speakers + "명").slice(0, 40),
                  saved_week: week, items: vaultItems, url: "/chat" };
    var vaultAttr = esc(JSON.stringify(vault));
    var srcNote = meta.sample ? "예시 대화(가상) · " : (meta.name ? ("파일: " + esc(meta.name.slice(0, 40)) + " · ") : "");

    return '' +
      '<article class="receipt chat-receipt" id="chat-receipt" aria-label="단톡방 검거 영수증">' +
      '<div class="receipt-tear" aria-hidden="true"></div>' +
      '<header class="receipt-top">' +
      '<p class="receipt-brand">복붙 감별소 <span>단톡방 검거 영수증</span></p>' +
      '<p class="receipt-meta mono">NO. CHAT · 측정 주 ' + esc(week) + ' · 출처: GenRank.com · [로컬 처리 완료 · 서버 전송 0B]</p>' +
      '</header><hr class="dash">' +
      '<section class="receipt-quote"><p class="receipt-label">대화 요약 <span class="label-sub">' + srcNote + '화자는 A/B/C 익명</span></p>' +
      '<p class="quote-text">대화 ' + res.messages + '개 · 화자 ' + res.speakers + '명 · ' + fmtDate(res.dateFrom) + (res.dateTo && (res.dateFrom && res.dateFrom.join() !== res.dateTo.join()) ? "~" + fmtDate(res.dateTo) : "") + '</p>' +
      '<details class="chat-debug"><summary>로컬 파싱 상세 보기</summary>' +
      '<p class="quote-count mono">형식 ' + esc(res.format) + ' · 시스템 줄 ' + res.skipped + '개 제외 · 매칭 변형 ' + res.present + '개 · 시각은 분 단위</p></details></section>' +
      stampHtml +
      '<hr class="dash">' +
      '<section class="block" aria-label="순위 그대로 나열"><h3 class="chat-h2">① 순위 그대로 나열 <span class="chat-count">' + res.runs.total + '건</span></h3>' +
      '<p class="chat-metrics mono">' + (bySp || "화자 없음") + '</p>' + repHtml + '</section>' +
      '<hr class="dash">' +
      '<section class="block" aria-label="질문 답장"><h3 class="chat-h2">② 질문 → 답장 2분 이내 장문 <span class="chat-count">' + res.qa.length + '건</span></h3>' + qaHtml + '</section>' +
      '<hr class="dash">' +
      '<section class="block" aria-label="링크 교차"><h3 class="chat-h2">③ 링크 교차</h3>' +
      '<p class="chat-metrics"><span><span class="chat-tag chat-tag-cite">AI가 인용한 도메인</span> ' + res.links.cited.length + '건 (' + esc(citedDomains.join("·") || "없음") + ')</span>' +
      '<span><span class="chat-tag chat-tag-track">제휴·추적 패턴</span> ' + res.links.tracking.length + '건 (' + esc(patterns.join("·") || "없음") + ')</span></p>' +
      (linkItems ? '<ul class="chat-list">' + linkItems + '</ul>' : '<p class="chat-evidence">메시지에 링크가 없어요.</p>') + '</section>' +
      '<hr class="dash">' +
      '<section class="block" aria-label="최다 언급 브랜드"><h3 class="chat-h2">④ 이 방에서 가장 많이 언급된 브랜드 TOP3</h3>' + topHtml + '</section>' +
      '<hr class="dash">' +
      matHtml +
      '<section class="block actions" aria-label="바로 할 일"><h3 class="block-title">바로 할 일</h3>' +
      '<div class="ask"><p class="action-title">① 되묻기 질문 3줄 <span class="action-sub">카톡 답장용 — 진짜 써봤는지 찔러보기</span></p>' +
      '<ol class="ask-list">' + qs.map(function (q) { return "<li>" + esc(q) + "</li>"; }).join("") + '</ol>' +
      '<textarea id="chat-ask" class="copy-src" readonly hidden>' + esc(askPlain) + '</textarea>' +
      '<button type="button" class="btn btn-primary" data-copy="chat-ask" data-toast="되묻기 질문 3줄을 복사했습니다">되묻기 질문 3줄 복사</button></div>' +
      '<div class="keep"><p class="action-title">② 보관 · 다시 검거 <span class="action-sub">무로그인 · 이 기기 브라우저(localStorage)에만 저장 · 서버 전송 0B</span></p>' +
      '<div class="share-btns">' +
      '<button type="button" class="btn btn-primary" data-vault-save data-vault="' + vaultAttr + '" data-toast="검거함에 보관했습니다 — 첫 화면 내 검거함에서 다시 볼 수 있어요">이 결과 검거함에 보관</button>' +
      '<button type="button" class="btn" id="chat-again">다시 붙여넣기 (.txt 고르기)</button>' +
      '</div></div></section>' +
      '<details class="fineprint"><summary>\u24d8 판정 기준 및 유의사항</summary>' +
      '<p>겹침 신호 소견이며 AI 복붙 여부를 판정하지 않습니다. 화자 이름은 표시하지 않습니다.</p></details>' +
      '<footer class="receipt-foot"><p class="mono">복붙 감별소 · 로컬 처리 · 서버 전송 0B · 출처: GenRank.com · 측정 주 ' + esc(week) + '</p></footer>' +
      '</article>';
  }

  function initChat() {
    var fileInput = document.getElementById("chat-file");
    if (!fileInput) return;
    var statusEl = document.getElementById("chat-status");
    var resultEl = document.getElementById("chat-result");
    var sampleBtn = document.getElementById("chat-sample-btn");
    var pickBtn = document.getElementById("chat-pick-btn");
    function setStatus(t) { if (statusEl) statusEl.textContent = t; }
    function runText(text, meta) {
      if (!text || !text.trim()) {
        setStatus("빈 파일이에요 — 내용이 있는 카톡 내보내기 .txt를 골라 주세요.");
        resultEl.innerHTML = '<p class="notice notice-empty" role="status"><strong>빈 파일</strong> — 읽을 내용이 없어요. .txt 파일을 다시 골라 주세요.</p>';
        return;
      }
      setStatus("브라우저에서만 처리 중… (서버 전송 0B)");
      loadDict().then(function (dict) {
        var res = analyzeRoom(text, dict);
        resultEl.innerHTML = renderChatReceipt(res, meta);
        setStatus("[로컬 처리 완료 · 서버 전송 0B] 대화 " + res.messages + "개 · 화자 " + res.speakers + "명 · " +
          (res.format === "lines" ? "메시지 형식을 못 읽어 줄 단위로 분석했어요." : ("형식 " + res.format)) +
          " · 측정 주 " + dict.week);
        markSavedButtons();
        var el = document.getElementById("chat-receipt");
        if (el && el.scrollIntoView) el.scrollIntoView({ behavior: "smooth", block: "start" });
      }).catch(function () {
        setStatus("브랜드 사전(brand_dict.json)을 불러오지 못했어요 — 잠시 뒤 다시 시도해 주세요.");
      });
    }
    function readFile(file) {
      var reader = new FileReader();
      reader.onload = function () { runText(String(reader.result || ""), { name: file.name }); };
      reader.onerror = function () { setStatus("파일을 읽지 못했어요 — 다른 .txt 파일로 다시 시도해 주세요."); };
      reader.readAsText(file, "utf-8");
    }
    fileInput.addEventListener("change", function () {
      var f = fileInput.files && fileInput.files[0];
      if (f) readFile(f);
    });
    if (pickBtn) pickBtn.addEventListener("click", function () { fileInput.click(); });
    if (sampleBtn) sampleBtn.addEventListener("click", function () {
      setStatus("샘플 단톡방(.txt)을 브라우저에서만 불러오는 중…");
      fetch("/static/sample-room.txt", { cache: "no-cache" }).then(function (r) {
        if (!r.ok) throw new Error("sample " + r.status); return r.text();
      }).then(function (t) { runText(t, { sample: true, name: "sample-room.txt" }); })
        .catch(function () { setStatus("샘플 파일을 불러오지 못했어요 — .txt 파일을 직접 골라 주세요."); });
    });
    document.addEventListener("click", function (ev) {
      if (ev.target && ev.target.id === "chat-again") { fileInput.value = ""; fileInput.click(); }
    });
    // home "샘플 단톡방 .txt 1초 체험" → /chat#sample
    if (location.hash === "#sample" && sampleBtn) sampleBtn.click();
    else loadDict().catch(function () {});
  }

  /* ------------------------------------------------------------ boot */
  function boot() {
    autoVault();
    renderVault();
    markSavedButtons();
    restoreMemos();
    initChat();
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
