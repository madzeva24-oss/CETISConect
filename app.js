document.addEventListener("DOMContentLoaded", () => {
  const accountTypeInputs = document.querySelectorAll("[data-account-type]");
  const semesterGroupFields = document.querySelector("[data-semester-group-fields]");
  const semesterGroupHint = document.querySelector("[data-semester-group-hint]");
  const updateAccountTypeFields = () => {
    const staffSelected = document.querySelector('[data-account-type][value="staff"]')?.checked;
    if (semesterGroupFields) semesterGroupFields.hidden = Boolean(staffSelected);
    if (semesterGroupHint) semesterGroupHint.hidden = Boolean(staffSelected);
  };
  accountTypeInputs.forEach((input) => input.addEventListener("change", updateAccountTypeFields));
  updateAccountTypeFields();

  document.querySelectorAll("[data-character-count]").forEach((field) => {
    const output = document.querySelector(`[data-count-for="${field.id}"]`);
    if (!output) return;
    const update = () => {
      output.textContent = `${field.value.length} / ${field.maxLength}`;
      output.classList.toggle("count-limit", field.value.length >= field.maxLength);
      const submit = field.form?.querySelector("[data-enable-on-text]");
      if (submit) submit.disabled = field.value.trim().length === 0;
    };
    field.addEventListener("input", update);
    update();
  });

  document.querySelectorAll("[data-toggle-password]").forEach((button) => {
    button.addEventListener("click", () => {
      const input = document.getElementById(button.dataset.togglePassword);
      if (!input) return;
      const visible = input.type === "password";
      input.type = visible ? "text" : "password";
      button.textContent = visible ? "Ocultar" : "Mostrar";
      button.setAttribute("aria-pressed", String(visible));
      button.setAttribute("aria-label", `${visible ? "Ocultar" : "Mostrar"} contraseña`);
    });
  });
});
