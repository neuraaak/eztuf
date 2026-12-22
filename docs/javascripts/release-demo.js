// Play the release demo: commands type themselves, then their results appear.
//
// The page already contains the whole transcript and every result. Characters
// not shown yet are painted transparent with the CSS Custom Highlight API, so
// assistive technologies always get the complete text. Everything on screen is
// a function of the elapsed time, which is what lets the reader scrub, jump to a
// chapter or move by result with the arrow keys.
// Browsers without that API, and visitors who prefer reduced motion, keep the
// static version.

const DEMO_TIMING = {
  command: 32, // per character
  typed: 45, // per character
  enter: 90, // per answer
  output: 45, // per line
  result: 1900, // pause once a command has produced its result
};

// Turn the transcript into steps, each made of spans of time that reveal text.
function demoSchedule(screen) {
  const steps = [];
  let time = 0;
  let offset = 0;
  for (const element of screen.children) {
    if (!element.dataset.label) {
      offset += element.textContent.length;
      continue;
    }
    const step = { element, start: time, spans: [] };
    for (const part of element.children) {
      const { length } = part.textContent;
      const kind = part.className.split(/[-_]/).at(-1);
      let duration = 0;
      if (kind === "output") {
        duration = part.textContent.split("\n").length * DEMO_TIMING.output;
      } else if (kind !== "prompt") {
        duration = length * DEMO_TIMING[kind] + DEMO_TIMING.enter;
      }
      step.spans.push({
        start: time,
        end: time + duration,
        from: offset,
        to: offset + length,
        typed: kind !== "output",
      });
      time += duration;
      offset += length;
    }
    step.done = time;
    time += DEMO_TIMING.result;
    step.end = time;
    steps.push(step);
  }
  return steps;
}

// Number of characters visible at a given time.
function demoOffset(step, elapsed) {
  const span = step.spans.find(({ end }) => elapsed < end);
  if (!span) return step.spans.at(-1).to;
  // Output appears at once, like the program prints it.
  if (!span.typed) return span.to;
  const share = (elapsed - span.start) / (span.end - span.start);
  return Math.floor(span.from + share * (span.to - span.from));
}

function demoButton(text) {
  const button = document.createElement("button");
  button.type = "button";
  button.textContent = text;
  return button;
}

function mountReleaseDemo(demo, pending, signal) {
  const screen = demo.querySelector("pre");
  const states = [...demo.querySelectorAll(".ez-state")];
  const steps = demoSchedule(screen);
  const duration = steps.at(-1).end;

  const walker = document.createTreeWalker(screen, NodeFilter.SHOW_TEXT);
  const nodes = [];
  let length = 0;
  while (walker.nextNode()) {
    nodes.push({ node: walker.currentNode, start: length });
    length += walker.currentNode.length;
  }
  const locate = (offset) => {
    const { node, start } = nodes.findLast((entry) => entry.start <= offset);
    return [node, offset - start];
  };
  const hidden = new Range();
  hidden.selectNodeContents(screen);

  const caret = document.createElement("i");
  caret.className = "ez-caret";
  screen.append(caret);

  const controls = document.createElement("div");
  controls.className = "ez-demo__controls";
  const toggle = demoButton("");
  toggle.className = "md-button";
  const progress = document.createElement("input");
  progress.type = "range";
  progress.max = duration;
  progress.setAttribute("aria-label", "Demo progress");
  const chapters = document.createElement("div");
  chapters.className = "ez-demo__chapters";
  const chapterButtons = steps.map((step) => {
    const button = demoButton(step.element.dataset.label);
    // Space the chapters like the steps on the slider above them.
    button.style.flexGrow = step.end - step.start;
    button.addEventListener("click", () => {
      elapsed = step.start;
      play();
    }, { signal });
    return button;
  });
  chapters.append(...chapterButtons);
  controls.append(toggle, progress, chapters);
  demo.append(controls);
  demo.classList.add("ez-demo--live");

  let elapsed = duration;
  let previous = null;
  let frame = 0;

  // Put the caret after the last visible character and keep it in view.
  function follow(offset) {
    const box = screen.getBoundingClientRect();
    const range = new Range();
    let position = Math.min(offset, length - 1);
    let spot;
    do {
      range.setStart(...locate(position));
      range.collapse(true);
      spot = range.getBoundingClientRect();
      position -= 1;
      // Next to a line break, a range can have no box: use the text before it.
    } while (!spot.height && position >= 0);
    const top = spot.top - box.top + screen.scrollTop;
    const left = spot.left - box.left + screen.scrollLeft;
    caret.style.transform = `translate(${left}px, ${top}px)`;
    screen.scrollTop = top - screen.clientHeight * 0.75;
  }

  function render() {
    const finished = elapsed >= duration;
    const index = finished
      ? steps.length - 1
      : steps.findIndex((step) => elapsed < step.end);
    const step = steps[index];
    const done = elapsed >= step.done;
    const offset = finished ? length : demoOffset(step, elapsed);

    if (offset < length) {
      hidden.setStart(...locate(offset));
      pending.add(hidden);
    } else {
      pending.delete(hidden);
    }
    caret.hidden = finished;
    if (!finished || frame) follow(offset);

    const state = done ? index + 1 : index;
    states.forEach((element, i) => {
      element.hidden = false;
      element.classList.toggle("ez-state--current", i === state);
    });
    steps.forEach(({ element }, i) => {
      const lit = !finished && i === index && done;
      element.classList.toggle("ez-step--lit", lit);
      chapterButtons[i].toggleAttribute("aria-current", i === index);
    });
    progress.value = elapsed;
    progress.setAttribute(
      "aria-valuetext",
      `Step ${index + 1} of ${steps.length}: ${step.element.dataset.label}`,
    );
    const idle = finished ? "Replay" : "Play";
    toggle.textContent = frame ? "Pause" : idle;
  }

  function pause() {
    cancelAnimationFrame(frame);
    frame = 0;
    render();
  }

  function tick(now) {
    // A frame can come late, after the tab was hidden: do not skip ahead.
    elapsed = Math.min(elapsed + Math.min(now - (previous ?? now), 100), duration);
    previous = now;
    frame = elapsed < duration ? requestAnimationFrame(tick) : 0;
    render();
  }

  function play() {
    cancelAnimationFrame(frame);
    if (elapsed >= duration) elapsed = 0;
    previous = null;
    frame = requestAnimationFrame(tick);
    render();
  }

  toggle.addEventListener("click", () => (frame ? pause() : play()), { signal });
  progress.addEventListener("input", () => {
    elapsed = Number(progress.value);
    pause();
  }, { signal });
  // An arrow key moves by one result: a millisecond would not be noticeable.
  progress.addEventListener("keydown", (event) => {
    const forward = ["ArrowRight", "ArrowUp"].includes(event.key);
    if (!forward && !["ArrowLeft", "ArrowDown"].includes(event.key)) return;
    event.preventDefault();
    elapsed = forward
      ? steps.find(({ done }) => done > elapsed)?.done ?? duration
      : steps.findLast(({ done }) => done < elapsed)?.done ?? 0;
    pause();
  }, { signal });

  // Start once, when the reader reaches the demo.
  const observer = new IntersectionObserver((entries) => {
    if (entries.some((entry) => entry.isIntersecting)) {
      observer.disconnect();
      if (!frame && elapsed >= duration) play();
    }
  }, { threshold: 0.35 });
  observer.observe(demo);
  render();

  // Back to the static version.
  signal.addEventListener("abort", () => {
    observer.disconnect();
    elapsed = duration;
    pause();
    controls.remove();
    caret.remove();
    demo.classList.remove("ez-demo--live");
    states.forEach((state, i) => {
      state.hidden = i < states.length - 1;
    });
  });
}

// document$ emits on every page load, including instant navigation. Each
// emission stops the demo of the page being left before mounting the new one.
let demoLifetime = new AbortController();

document$.subscribe(() => {
  demoLifetime.abort();
  demoLifetime = new AbortController();
  const demos = document.querySelectorAll(".ez-demo");
  const still = matchMedia("(prefers-reduced-motion: reduce)");
  if (!demos.length || still.matches || !("highlights" in CSS)) return;

  const pending = new Highlight();
  CSS.highlights.set("ez-demo-pending", pending);
  const { signal } = demoLifetime;
  demos.forEach((demo) => mountReleaseDemo(demo, pending, signal));
  still.addEventListener("change", () => demoLifetime.abort(), { signal });
});
