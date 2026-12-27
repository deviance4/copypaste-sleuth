/* Weekly Flip Radio — 60-second player with timestamp-synced captions.
   Uses the <audio> element when a TTS track exists; otherwise runs a 60-second
   timer so the script can be followed in reading mode. No dependencies. */
(function () {
  "use strict";

  function ready(fn) {
    if (document.readyState !== "loading") fn();
    else document.addEventListener("DOMContentLoaded", fn);
  }

  function pad(n) { return (n < 10 ? "0" : "") + n; }
  function mmss(sec) {
    sec = Math.max(0, Math.floor(sec));
    return pad(Math.floor(sec / 60)) + ":" + pad(sec % 60);
  }

  ready(function () {
    var root = document.getElementById("player");
    if (!root) return;

    var duration = parseFloat(root.getAttribute("data-duration")) || 60;
    var hasAudio = root.getAttribute("data-has-audio") === "1";
    var audio = document.getElementById("wfr-audio");
    var playBtn = document.getElementById("play");
    var needle = document.getElementById("needle");
    var nowLine = document.getElementById("now-line");
    var clockNow = document.getElementById("clock-now");
    var cues = Array.prototype.slice.call(document.querySelectorAll(".cue[data-start]"));
    var label = playBtn ? playBtn.querySelector(".play-label") : null;

    var t = 0;                 // current time in seconds
    var running = false;
    var startedAt = 0;         // performance.now() when the timer started
    var startOffset = 0;       // t when the timer started
    var raf = null;
    var activeIndex = -1;

    // The scale SVG spans x=6..594 of a 600-wide viewBox in the HTML.
    function needlePercent(sec) {
      var frac = Math.max(0, Math.min(1, sec / duration));
      return ((6 + frac * 588) / 600) * 100;
    }

    function currentCue(sec) {
      for (var i = 0; i < cues.length; i++) {
        var s = parseFloat(cues[i].getAttribute("data-start"));
        var e = parseFloat(cues[i].getAttribute("data-end"));
        if (sec >= s && sec < e) return i;
      }
      return cues.length ? cues.length - 1 : -1;
    }

    function paint() {
      if (needle) needle.style.left = needlePercent(t) + "%";
      if (clockNow) clockNow.textContent = mmss(t);
      var idx = currentCue(t);
      if (idx !== activeIndex) {
        if (activeIndex >= 0 && cues[activeIndex]) cues[activeIndex].classList.remove("active");
        activeIndex = idx;
        if (idx >= 0 && cues[idx]) {
          cues[idx].classList.add("active");
          var textEl = cues[idx].querySelector(".cue-text");
          if (nowLine && textEl) nowLine.textContent = textEl.textContent;
        }
      }
    }

    function setButton(state) {
      if (!playBtn) return;
      playBtn.setAttribute("data-state", state);
      playBtn.setAttribute("aria-label", state === "running" ? "일시정지" : "재생");
      if (label) label.textContent = state === "running" ? "일시정지" : "재생";
    }

    function stopClock() {
      if (raf) { cancelAnimationFrame(raf); raf = null; }
    }

    function tick() {
      if (!running) return;
      if (audio) {
        t = audio.currentTime;
      } else {
        t = startOffset + (performance.now() - startedAt) / 1000;
      }
      if (t >= duration) {
        t = duration;
        paint();
        finish();
        return;
      }
      paint();
      raf = requestAnimationFrame(tick);
    }

    function start() {
      if (running) return;
      if (t >= duration) t = 0;
      running = true;
      setButton("running");
      if (audio) {
        try { audio.currentTime = t; } catch (e) {}
        var p = audio.play();
        if (p && p.catch) {
          p.catch(function () {
            // audio unavailable: fall back to timer mode
            audio = null;
            root.setAttribute("data-has-audio", "0");
            startOffset = t;
            startedAt = performance.now();
          });
        }
      } else {
        startOffset = t;
        startedAt = performance.now();
      }
      stopClock();
      raf = requestAnimationFrame(tick);
    }

    function pause() {
      if (!running) return;
      running = false;
      if (audio) audio.pause();
      stopClock();
      setButton("paused");
      paint();
    }

    function finish() {
      running = false;
      if (audio) audio.pause();
      stopClock();
      setButton("paused");
      // stay on the closing line until the next play
    }

    function seek(sec) {
      t = Math.max(0, Math.min(duration, sec));
      if (audio) { try { audio.currentTime = t; } catch (e) {} }
      if (running && !audio) { startOffset = t; startedAt = performance.now(); }
      paint();
    }

    if (playBtn) {
      playBtn.addEventListener("click", function () {
        if (running) pause(); else start();
      });
    }

    cues.forEach(function (li) {
      var btn = li.querySelector(".cue-seek");
      if (!btn) return;
      btn.addEventListener("click", function () {
        seek(parseFloat(li.getAttribute("data-start")));
        if (!running) start();
      });
    });

    if (audio) {
      audio.addEventListener("ended", finish);
      audio.addEventListener("pause", function () {
        if (running && !audio.ended) { running = false; stopClock(); setButton("paused"); }
      });
    }

    document.addEventListener("keydown", function (ev) {
      if (ev.code === "Space" && (ev.target === document.body || ev.target === root)) {
        ev.preventDefault();
        if (running) pause(); else start();
      }
    });

    paint();
  });

  // "3줄 브리핑 복사" buttons (progressive enhancement; the text is visible without JS)
  function fallbackCopy(text, done) {
    var ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.left = "-9999px";
    document.body.appendChild(ta);
    ta.select();
    try { document.execCommand("copy"); } catch (e) {}
    document.body.removeChild(ta);
    done();
  }

  document.addEventListener("click", function (ev) {
    var btn = ev.target && ev.target.closest ? ev.target.closest("[data-copy-brief]") : null;
    if (!btn) return;
    var box = btn.closest(".brief");
    var textEl = box ? box.querySelector("[data-brief]") : null;
    if (!textEl) return;
    var text = textEl.textContent;
    var done = function () {
      btn.textContent = "복사됨";
      setTimeout(function () { btn.textContent = "복사"; }, 1600);
    };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done, function () { fallbackCopy(text, done); });
    } else {
      fallbackCopy(text, done);
    }
  });
})();
