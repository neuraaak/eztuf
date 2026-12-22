// Turn the static example tabs into a form that writes the example.
//
// Tasks, defaults and templates come from the JSON embedded in the page,
// generated from the eztuf sources by .scripts/dev/generate_docs_widgets.py.
// The functions down to renderFiles() apply the same rules as that script.

const PYTHON_CONSTANTS = new Map([[true, "True"], [false, "False"], [null, "None"]]);

function shellQuote(value) {
  const text = String(value);
  if (/^[\w@%+=:,./-]+$/.test(text)) return text;
  const escaped = text.replaceAll("'", "'\"'\"'");
  return `'${escaped}'`;
}

function toLiteral(value, language) {
  if (language === "bash") return [value].flat().map(shellQuote).join(" ");
  if (Array.isArray(value)) {
    return `[${value.map((item) => toLiteral(item, language)).join(", ")}]`;
  }
  if (language === "python" && PYTHON_CONSTANTS.has(value)) {
    return PYTHON_CONSTANTS.get(value);
  }
  // Every JSON string escape is valid in a Python string literal.
  return JSON.stringify(value);
}

function conditionsMet(item, values) {
  return Object.entries(item.when ?? {}).every(([name, allowed]) =>
    allowed.includes(values[name]),
  );
}

function exampleValues(task, answers = {}) {
  const values = {};
  for (const { name, value } of task.fields) {
    const answer = answers[name];
    const empty = answer === undefined || answer === "" || answer?.length === 0;
    values[name] = empty ? value : answer;
  }
  if (task.roles) {
    const keysOf = (role) => values[`keys_${role}`];
    const keys = task.roles.flatMap(keysOf);
    const encrypted = task.roles
      .filter((role) => values[`encrypt_${role}`])
      .flatMap(keysOf);
    values.encrypted_keys = [...new Set(encrypted)];
    values.has_encrypted = encrypted.length > 0;
    values.shared_key = new Set(keys).size < keys.length;
    values.unreachable = task.roles.some(
      (role) => values[`threshold_${role}`] > keysOf(role).length,
    );
  }
  return values;
}

function renderFiles(task, answers) {
  const values = exampleValues(task, answers);
  const defaults = exampleValues(task);
  const isDefault = (name) =>
    JSON.stringify(values[name]) === JSON.stringify(defaults[name]);
  return task.files.map(({ language, lines }) => {
    let source = "";
    for (const line of lines) {
      if (line.changed?.every(isDefault) || !conditionsMet(line, values)) continue;
      if (source && !line.inline) source += "\n";
      source += line.text.replace(/\{(\w+)\}/g, (placeholder, name) =>
        name in values ? toLiteral(values[name], language) : placeholder,
      );
    }
    return `${source}\n`;
  });
}

// ---- Code display ----

const KEYWORDS = new Set(
  ["def", "for", "from", "if", "import", "in", "lambda", "not", "or", "return"],
);

function tokenClass(token, next) {
  if (/^["']/.test(token)) return "s2";
  if (/^\d/.test(token)) return "mi";
  if (/^(True|False|None|true|false|null)$/.test(token)) return "kc";
  if (KEYWORDS.has(token)) return "k";
  return next === "(" ? "nf" : "n";
}

// Write the example into <code>, coloured with the Pygments classes the theme
// already styles. Tokens present before and after the change keep their element.
function writeCode(code, source) {
  const kept = new Map();
  for (const token of code.querySelectorAll("[data-token]")) {
    const same = kept.get(token.textContent) ?? [];
    same.push(token);
    kept.set(token.textContent, same);
  }
  const parts = [];
  let end = 0;
  for (const { 0: token, index } of source.matchAll(
    /"(?:[^"\\]|\\.)*"|'[^']*'|\w+/g,
  )) {
    const gap = source.slice(end, index);
    end = index + token.length;
    const span = kept.get(token)?.shift() ?? document.createElement("span");
    span.className = tokenClass(token, source[end]);
    span.dataset.token = "";
    span.textContent = token;
    parts.push(gap, span);
  }
  // The theme lays out the children of <code> as one grid row each.
  const block = document.createElement("span");
  block.append(...parts, source.slice(end));
  code.replaceChildren(block);
}

// Same, with the tokens gliding to their new place and the new ones lit up.
function morphCode(code, source) {
  const before = new Map();
  for (const token of code.querySelectorAll("[data-token]")) {
    before.set(token, token.getBoundingClientRect());
  }
  writeCode(code, source);
  if (!before.size || matchMedia("(prefers-reduced-motion: reduce)").matches) return;

  const moves = [...code.querySelectorAll("[data-token]")].map((token) => {
    const from = before.get(token);
    const to = token.getBoundingClientRect();
    return [token, from && [from.x - to.x, from.y - to.y]];
  });
  for (const [token, shift] of moves) {
    if (!shift) {
      token.animate(
        [{ opacity: 0, backgroundColor: "var(--ez-soft)" }, {}],
        { duration: 700, easing: "ease-out" },
      );
    } else if (shift[0] || shift[1]) {
      token.animate([{ transform: `translate(${shift[0]}px, ${shift[1]}px)` }, {}], {
        duration: 380,
        easing: "cubic-bezier(.2,.8,.2,1)",
      });
    }
  }
}

// ---- Form ----

function createElement(tag, className, ...children) {
  const element = document.createElement(tag);
  element.className = className;
  element.append(...children);
  return element;
}

function createChoices({ name, label, value, choices }) {
  const options = choices.map((choice, index) => {
    const radio = document.createElement("input");
    radio.type = "radio";
    radio.name = name;
    radio.value = index;
    radio.checked = choice.value === value;
    const text = createElement("span", "", choice.label);
    if (choice.detail) text.append(createElement("small", "", choice.detail));
    return createElement("label", "", radio, text);
  });
  return createElement(
    "fieldset",
    "",
    createElement("legend", "", label),
    createElement("div", "ez-choices", ...options),
  );
}

function createField(field) {
  const { kind, name, label, value } = field;
  if (kind === "choice") return createChoices(field);
  const input = document.createElement("input");
  input.name = name;
  const text = createElement("span", "", label);
  if (kind === "switch") {
    input.type = "checkbox";
    input.setAttribute("role", "switch");
    input.checked = value;
    return createElement("label", "ez-switch", text, input);
  }
  input.type = { color: "color", number: "number" }[kind] ?? "text";
  input.value = Array.isArray(value) ? value.join(", ") : (value ?? "");
  input.autocomplete = "off";
  input.spellcheck = false;
  if (kind === "number") {
    input.min = 1;
    input.max = 99999;
  }
  if (field.pattern) input.pattern = field.pattern;
  if (field.hint) input.placeholder = field.hint;
  return createElement("label", "ez-text", text, input);
}

// The value typed in a field. Invalid input counts as empty: the example keeps
// the default, and the field is outlined.
function readField({ kind, name, choices }, form) {
  const control = form.elements[name];
  if (kind === "choice") return choices[Number(control.value)].value;
  if (kind === "switch") return control.checked;
  if (!control.validity.valid) return "";
  const text = control.value.trim();
  if (kind === "number") return text && Number(text);
  if (kind === "color") return text.toUpperCase();
  if (kind === "list") {
    return [...new Set(text.split(",").map((item) => item.trim()).filter(Boolean))];
  }
  return text;
}

function createOptions(task) {
  const elements = new Map(task.fields.map((field) => [field, createField(field)]));
  const groups = Map.groupBy(task.fields, ({ group }) => group);
  const blocks = [];
  const sections = [];
  for (const [group, fields] of groups) {
    const inputs = fields.map((field) => elements.get(field));
    const options = createElement("div", "ez-generator__options", ...inputs);
    if (!group) {
      blocks.push(options);
      continue;
    }
    const section = createElement("details", "", createElement("summary", "", group), options);
    // Same name: the browser keeps a single group open, the first one to start.
    section.name = "ez-options";
    section.open = !sections.length;
    sections.push(section);
  }
  if (sections.length) blocks.push(createElement("div", "ez-generator__groups", ...sections));
  return { elements, blocks };
}

function mountExampleGenerator(generator) {
  // document$ may emit again for a page that is already set up.
  if (generator.querySelector("form")) return;

  const tasks = JSON.parse(generator.querySelector("script").textContent);
  const result = generator.querySelector(".ez-generator__result");
  const windows = [...result.querySelectorAll(".ez-window")];

  const picker = createChoices({
    name: "task",
    label: "What do you want to do?",
    value: tasks[0],
    choices: tasks.map((task) => ({
      value: task,
      label: task.label,
      detail: task.detail,
    })),
  });
  picker.className = "ez-generator__cases";
  const options = createElement("div", "");
  const form = createElement("form", "", picker, options);
  const notes = createElement("div", "");
  notes.setAttribute("role", "status");
  result.append(notes);

  let task;
  let elements;

  function update(write) {
    const answers = {};
    for (const field of task.fields) answers[field.name] = readField(field, form);
    const values = exampleValues(task, answers);
    for (const [field, element] of elements) {
      element.hidden = !conditionsMet(field, values);
    }
    const sources = renderFiles(task, answers);
    windows.forEach((frame, index) => {
      frame.hidden = index >= sources.length;
      if (frame.hidden) return;
      frame.querySelector(".filename").textContent = task.files[index].title;
      write(frame.querySelector("pre > code"), sources[index]);
    });
    const shown = task.notes.filter((note) => conditionsMet(note, values));
    // Announced by screen readers, so only touched when it changes.
    if (notes.textContent !== shown.map(({ text }) => text).join("")) {
      notes.replaceChildren(
        ...shown.map(({ text, level = "info" }) =>
          createElement("p", `ez-generator__notes ez-note--${level}`, text),
        ),
      );
    }
  }

  function selectTask(write) {
    task = tasks[Number(form.elements.task.value)];
    const created = createOptions(task);
    elements = created.elements;
    options.replaceChildren(...created.blocks);
    update(write);
  }

  picker.addEventListener("change", () => selectTask(morphCode));
  options.addEventListener("input", ({ target }) =>
    update(["checkbox", "radio"].includes(target.type) ? morphCode : writeCode),
  );
  form.addEventListener("submit", (event) => event.preventDefault());

  generator.prepend(form);
  selectTask(writeCode);
  generator.querySelector(".ez-generator__static").hidden = true;
  result.hidden = false;
}

document$.subscribe(() => {
  document.querySelectorAll(".ez-generator").forEach(mountExampleGenerator);
});
