document.addEventListener("DOMContentLoaded", () => {
  const form = document.querySelector("#ticket-form");
  if (!form) return;

  const passSelect = form.querySelector('[name="passType"]');
  const nameInput = form.querySelector('[name="name"]');
  const ageInput = form.querySelector('[name="age"]');
  const dayInputs = [...form.querySelectorAll('[name="days"]')];
  const preview = document.querySelector("#ticket-preview");
  const passTypePreview = document.querySelector("#preview-pass-type");
  const ticketOverline = preview?.querySelector(".ticket-overline");
  const namePreview = document.querySelector("#preview-name");
  const agePreview = document.querySelector("#preview-age");
  const affiliation = document.querySelector("#preview-affiliation");
  const affiliationLabel = document.querySelector("#preview-affiliation-label");
  const affiliationName = document.querySelector("#preview-affiliation-name");
  const daysPreview = document.querySelector("#preview-days");
  const passIdPreview = document.querySelector("#preview-pass-id");
  const downloadButton = document.querySelector("#download-ticket");
  const message = document.querySelector("#form-message");
  const daysError = document.querySelector("#days-error");

  const passColors = {
    Attendee: "#e45b35",
    Media: "#d6336c",
    Partner: "#6c4cf1",
    Exhibitor: "#0f8b7d",
    Volunteers: "#26333c",
  };

  let passId = "";

  function createPassId() {
    const bytes = new Uint8Array(16);
    if (window.crypto?.getRandomValues) {
      window.crypto.getRandomValues(bytes);
    } else {
      for (let index = 0; index < bytes.length; index += 1) {
        bytes[index] = Math.floor(Math.random() * 256);
      }
    }
    return `BF26-${Array.from(bytes, byte => byte.toString(16).padStart(2, "0")).join("").toUpperCase()}`;
  }

  function selectedDays() {
    return dayInputs
      .filter(input => input.checked)
      .map(input => `DAY ${input.dataset.number} · ${input.dataset.title} · ${input.dataset.weekday}, ${input.dataset.date}`);
  }

  function updateExtraFields() {
    const passType = passSelect.value;
    document.querySelectorAll("[data-pass-field]").forEach(field => {
      const active = field.dataset.passField === passType;
      field.hidden = !active;
      field.querySelectorAll("input").forEach(input => {
        input.required = active;
        input.disabled = !active;
      });
    });

    const organization = {
      Media: ["OUTLET", form.querySelector('[name="outletName"]')?.value.trim()],
      Partner: ["PARTNER", form.querySelector('[name="partnerName"]')?.value.trim()],
      Exhibitor: ["COMPANY", form.querySelector('[name="companyName"]')?.value.trim()],
    }[passType];

    if (organization && organization[1]) {
      affiliation.hidden = false;
      affiliationLabel.textContent = organization[0];
      affiliationName.textContent = organization[1];
    } else {
      affiliation.hidden = true;
      affiliationLabel.textContent = "";
      affiliationName.textContent = "";
    }

    preview.style.setProperty("--pass-accent", passColors[passType]);
    passTypePreview.textContent = passType === "Attendee" ? "DAY PASS" : `${passType.toUpperCase()} PASS`;
    ticketOverline.textContent = passType === "Volunteers" ? "VOLUNTEER" : passType.toUpperCase();
  }

  function updatePreview() {
    namePreview.textContent = nameInput.value.trim() || "Your name goes here";
    agePreview.textContent = ageInput.value.trim() || "—";
    updateExtraFields();

    const days = selectedDays();
    daysPreview.replaceChildren();
    if (days.length) {
      days.forEach(day => {
        const item = document.createElement("li");
        item.textContent = day;
        daysPreview.appendChild(item);
      });
    } else {
      const item = document.createElement("li");
      item.textContent = "Select at least one event day";
      daysPreview.appendChild(item);
    }
  }

  passId = createPassId();
  passIdPreview.textContent = passId;
  form.addEventListener("input", updatePreview);
  form.addEventListener("change", updatePreview);
  passSelect.addEventListener("change", updatePreview);
  updatePreview();

  function drawPassImage(details, callback) {
    const canvas = document.createElement("canvas");
    canvas.width = 1200;
    canvas.height = 760;
    const context = canvas.getContext("2d");
    const passType = details.get("passType");
    const accent = passColors[passType] || passColors.Attendee;
    const organizationName = {
      Media: details.get("outletName"),
      Partner: details.get("partnerName"),
      Exhibitor: details.get("companyName"),
    }[passType] || "";

    context.fillStyle = "#f8f2e7";
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.fillStyle = accent;
    context.fillRect(0, 0, canvas.width, 220);

    context.fillStyle = "#ffffff";
    context.font = "bold 72px Arial";
    context.fillText("BONFIRE 2026", 70, 125);
    context.font = "30px monospace";
    context.fillText(`${passType.toUpperCase()} PASS`, 930, 125);

    context.fillStyle = "#26333c";
    context.font = "bold 58px Arial";
    context.fillText(details.get("name"), 70, 330);
    context.font = "32px Arial";
    context.fillText(`AGE ${details.get("age")}`, 70, 390);

    if (organizationName) {
      const labels = { Media: "OUTLET", Partner: "PARTNER", Exhibitor: "COMPANY" };
      context.fillStyle = accent;
      context.font = "bold 26px monospace";
      context.fillText(labels[passType], 70, 455);
      context.fillStyle = "#26333c";
      context.font = "bold 38px Arial";
      context.fillText(organizationName, 70, 510);
    }

    context.fillStyle = "#26333c";
    context.font = "28px monospace";
    context.fillText(passId, 70, 650);

    canvas.toBlob(blob => {
      if (blob) callback(new File([blob], "bonfire-2026-pass.png", { type: "image/png" }));
    }, "image/png");
  }

  downloadButton.addEventListener("click", () => {
    const details = new FormData(form);
    details.set("passId", passId);
    drawPassImage(details, file => {
      const link = document.createElement("a");
      link.href = URL.createObjectURL(file);
      link.download = "bonfire-2026-pass.png";
      link.click();
      URL.revokeObjectURL(link.href);
    });
  });

  form.addEventListener("submit", event => {
    event.preventDefault();
    const selected = dayInputs.filter(input => input.checked);
    if (!selected.length) {
      daysError.textContent = "Please select at least one event day.";
      return;
    }
    daysError.textContent = "";

    if (!form.reportValidity()) return;

    const submitButton = form.querySelector('[type="submit"]');
    submitButton.disabled = true;
    const details = new FormData(form);
    details.set("passId", passId);

    drawPassImage(details, file => {
      const payload = new FormData();
      for (const [key, value] of details.entries()) {
        if (!(value instanceof File)) payload.append(key, value);
      }
      payload.set("passImage", file);

      fetch(form.action || "/create-pass", {
        method: "POST",
        body: payload,
      })
        .then(async response => {
          const data = await response.json();
          if (!response.ok) throw new Error(data.error || "Could not create your pass.");
          message.textContent = data.message;
          downloadButton.disabled = false;
        })
        .catch(error => {
          message.textContent = error.message;
        })
        .finally(() => {
          submitButton.disabled = false;
        });
    });
  });

  updatePreview();
});
