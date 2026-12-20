// Обе формы используют функции el(), api() и petCard() из app.js.
function aiPanel(mode, petForm = null) {
  const match = mode === "match";
  const input = el("textarea", {
    rows: 3, minlength: "10", maxlength: match ? "1000" : "1400",
    placeholder: match
      ? "Живу в квартире, работаю дома. Хочу спокойную кошку, которая любит быть рядом."
      : "Мира, кошка, два года. Приучена к лотку, ищет дом без собак."
  });
  const submit = el("button", { type: "submit", class: "btn btn-pine" },
    [match ? "Подобрать питомца" : "Заполнить пустые поля"]);
  const status = el("p", { class: "ai-status", role: "status", "aria-live": "polite" });
  const results = el("div", { class: "ai-results" });
  const form = el("form", { class: "stack" }, [
    el("label", {}, [match ? "Ваш график, условия дома и пожелания" : "Что известно о питомце", input]),
    el("small", { class: "ai-privacy" }, [
      "Текст обрабатывает языковая модель. Не указывайте контакты и личные данные."
    ]),
    submit, status, results
  ]);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const text = input.value.trim();
    results.replaceChildren();
    if (text.length < 10) {
      status.textContent = "Напишите хотя бы 10 символов.";
      return;
    }
    submit.disabled = true;
    input.readOnly = true;
    status.textContent = match ? "Сопоставляем анкеты с вашим описанием…" : "Готовим черновик…";
    try {
      const data = await api(match ? "/api/match" : "/api/ai/pet-draft", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(match ? {profile: text} : {notes: text})
      });
      if (match) {
        const cards = await Promise.all(data.matches.map(async ({pet_id, reason}) => {
          const pet = await api("/api/pets/" + encodeURIComponent(pet_id));
          return el("div", {class: "ai-choice"}, [
            el("p", {class: "ai-why"}, [reason]), petCard(pet)
          ]);
        }));
        results.replaceChildren(...cards);
        status.textContent = cards.length
          ? "Рекомендации по анкетам. Уточните условия у приюта."
          : "Подходящих анкет пока нет. Попробуйте уточнить описание.";
      } else {
        let changed = 0;
        for (const key of ["name", "species", "age", "description"]) {
          const control = petForm.elements.namedItem(key);
          const value = data.draft[key];
          if (control && !control.value.trim() && value) {
            control.value = value;
            control.removeAttribute("aria-invalid");
            const error = petForm.querySelector(`[data-error-for="${key}"]`);
            if (error) error.textContent = "";
            changed++;
          }
        }
        status.textContent = changed
          ? "Проверьте заполненные поля и выберите приют. Анкета ещё не опубликована."
          : "Подходящих пустых полей нет. Введённые данные сохранены в форме.";
      }
    } catch (error) {
      status.textContent = error.message || "Сервис подбора пока недоступен.";
    } finally {
      submit.disabled = false;
      input.readOnly = false;
    }
  });
  const panel = el("details", {class: "ai-panel"}, [
    el("summary", {}, [match ? "Подобрать питомца с ИИ" : "Заполнить анкету с ИИ"]),
    form
  ]);
  panel.addEventListener("toggle", async () => {
    if (!panel.open || input.value || submit.disabled) return;
    try {
      const state = await api("/api/ai/status");
      if (!submit.disabled && !input.value) status.textContent = state.ready ? "" : state.message;
    } catch { /* Обычный каталог остаётся доступен. */ }
  });
  return panel;
}
