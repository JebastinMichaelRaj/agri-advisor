// Progressive enhancement only: every feature also works without JavaScript.
"use strict";

// Confirm destructive actions.
document.querySelectorAll("form[data-confirm]").forEach((form) => {
  form.addEventListener("submit", (event) => {
    if (!window.confirm(form.dataset.confirm)) event.preventDefault();
  });
});

const printButton = document.getElementById("print-button");
if (printButton) {
  printButton.hidden = false;
  printButton.addEventListener("click", () => window.print());
}

// Show a short description of the chosen soil.
const soil = document.getElementById("soil_type");
if (soil) {
  const help = document.getElementById("soil-help");
  const update = () => { help.textContent = soil.selectedOptions[0]?.dataset.help || ""; };
  soil.addEventListener("change", update);
  update();
}

// Block invalid submissions in the browser and prevent double submits.
const adviceForm = document.getElementById("advice-form");
if (adviceForm) {
  const button = adviceForm.querySelector("button[type=submit]");
  adviceForm.addEventListener("submit", (event) => {
    if (!adviceForm.checkValidity()) {
      event.preventDefault();
      adviceForm.reportValidity();
      return;
    }
    button.disabled = true;
    button.textContent = "Working…";
  });
  // Restore the button if the user comes back with the Back button.
  window.addEventListener("pageshow", () => {
    button.disabled = false;
    button.textContent = "Get recommendations";
  });
}

// Live weather preview on the dashboard, using the public JSON API.
const preview = document.getElementById("preview");
if (preview) {
  const input = document.getElementById("location");
  const status = document.getElementById("preview-status");
  const body = document.getElementById("preview-body");
  let latest = 0; // ignore responses that arrive out of order

  const element = (tag, text, className) => {
    const node = document.createElement(tag);
    node.textContent = text; // textContent, never innerHTML, to avoid XSS
    if (className) node.className = className;
    return node;
  };

  const load = async () => {
    const location = input.value.trim();
    const ticket = ++latest;
    body.replaceChildren();
    if (location.length < 2) {
      status.textContent = "Enter a location to see current advice.";
      return;
    }
    status.textContent = "Loading…";
    try {
      const url = `${preview.dataset.endpoint}?location=${encodeURIComponent(location)}&days=3`;
      const response = await fetch(url);
      const data = await response.json();
      if (ticket !== latest) return;
      if (!response.ok) {
        status.textContent = data.error.message;
        return;
      }
      status.textContent = `${data.location}, next ${data.days.length} days` +
        (data.is_sample ? " (sample data, not real weather)" : "");
      const list = element("ul", "", "recent");
      data.days.forEach((day) => {
        const row = element("li", "");
        row.append(
          element("span", `${day.date.slice(5)} ${day.condition}`),
          element("span", `${Math.round(day.temp_max_c)}°C, ${day.rainfall_mm} mm`, "muted"),
        );
        list.append(row);
      });
      body.append(list);
      data.suggestions.slice(0, 2).forEach((s) => {
        body.append(element("p", `${s.title}: ${s.message}`, "notice"));
      });
    } catch {
      if (ticket === latest) status.textContent = "Could not load the weather preview.";
    }
  };

  input.addEventListener("change", load);
  if (input.value) load();
}
