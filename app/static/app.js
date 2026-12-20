const appNode = document.getElementById("app");
const catalogState = { species: "", q: "" };
let toastTimer = 0;
let gridTicket = 0;
let searchTimer = 0;

const SPECIES = [
  { id: "", label: "Все" },
  { id: "dog", label: "Собаки" },
  { id: "cat", label: "Кошки" },
  { id: "other", label: "Другие" },
];

function el(tag, attrs, children) {
  const node = document.createElement(tag);
  Object.entries(attrs || {}).forEach(([key, value]) => {
    if (value == null) return;
    if (key === "class") node.className = value;
    else if (key.startsWith("on") && typeof value === "function") {
      node.addEventListener(key.slice(2).toLowerCase(), value);
    } else node.setAttribute(key, value);
  });
  (children || []).forEach((child) => {
    if (child == null) return;
    node.append(child.nodeType ? child : document.createTextNode(String(child)));
  });
  return node;
}

function money(value) {
  return `${new Intl.NumberFormat("ru-RU").format(value)} BYN`;
}

function formatWhen(iso) {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return new Intl.DateTimeFormat("ru-RU", {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
}

function percent(raised, goal) {
  if (!goal) return 0;
  return Math.max(0, Math.min(100, Math.round((raised / goal) * 100)));
}

function toast(text) {
  const node = document.getElementById("toast");
  node.textContent = text;
  node.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    node.hidden = true;
  }, 4200);
}

async function api(path, options = {}) {
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    const error = new Error("Нет связи с сервером. Проверьте, что он запущен.");
    error.fields = {};
    throw error;
  }
  let data = {};
  try {
    data = await response.json();
  } catch {
    data = { error: "Сервер вернул непонятный ответ" };
  }
  if (!response.ok) {
    const error = new Error(data.error || "Не получилось выполнить запрос");
    error.fields = data.fields || {};
    throw error;
  }
  return data;
}

async function refreshCollected() {
  try {
    const report = await api("/api/report");
    document.getElementById("collected").textContent = `Собрано ${money(report.collected)}`;
    return report;
  } catch {
    document.getElementById("collected").textContent = "Отчёт";
    return null;
  }
}

function route() {
  const hash = (location.hash || "#/").replace(/^#/, "");
  const pet = hash.match(/^\/pet\/(\d+)$/);
  if (pet) return { name: "pet", id: Number(pet[1]) };
  if (hash === "/add") return { name: "add" };
  if (hash === "/report") return { name: "report" };
  return { name: "catalog" };
}

function syncNav(name) {
  const current = name === "pet" ? "catalog" : name;
  document.querySelectorAll("#nav a").forEach((link) => {
    link.classList.toggle("is-active", link.dataset.route === current);
  });
}

function showFieldErrors(form, fields) {
  form.querySelectorAll("[data-error-for]").forEach((node) => {
    const key = node.dataset.errorFor;
    const message = fields[key] || "";
    node.textContent = message;
    const input = form.querySelector(`[name="${key}"]`);
    if (input) input.setAttribute("aria-invalid", message ? "true" : "false");
  });
}

function interested(id) {
  try { return localStorage.getItem(`daylapu-interest-${id}`) === "1"; } catch { return false; }
}

function progressBlock(raised, goal, withIds) {
  const label = goal ? `${money(raised)} из ${money(goal)}` : `Собрано ${money(raised)}`;
  const bar = goal
    ? el("div", { class: "progress" }, [
      el("span", { id: withIds ? "progress-bar" : null, style: `width:${percent(raised, goal)}%` }),
    ])
    : null;
  return el("div", {}, [
    bar,
    el("p", { class: "raised", id: withIds ? "raised-label" : null }, [label]),
  ]);
}

function donationFields(petId, pet = null) {
  const remaining = pet && pet.goal > 0 ? Math.max(0, pet.goal - pet.raised) : null;
  if (remaining === 0) {
    return el("section", { class: "stack", role:"status" }, [
      el("h2", {}, ["Цель достигнута"]),
      el("p", {}, ["Сбор для этого питомца закрыт. Спасибо за помощь!"]),
      el("a", {href:"#/report"}, ["Открыть отчёт и помочь общей копилке"])
    ]);
  }
  const title = petId ? "Помочь этому питомцу" : "Пожертвовать в общую копилку";
  const form = el("form", { class: "stack", novalidate: "true" }, [
    el("h2", {}, [title]),
    el("p", { class: "hint" }, [
      "Оплата учебная: деньги не списываются. Сумма сразу попадает в базу и в честный отчёт.",
    ]),
    remaining === null ? null : el("strong", {}, [`Осталось собрать ${money(remaining)}`]),
    el("div", { class: "amounts" }, [...new Set([20, 50, 100, 200].map(v =>
      remaining === null ? v : Math.min(v, remaining)))].map((value) =>
      el("button", {
        type: "button",
        class: "amount",
        onclick: () => {
          form.querySelector('[name="amount"]').value = String(value);
          form.querySelectorAll(".amount").forEach((button) => {
            button.classList.toggle("is-active", Number(button.textContent) === value);
          });
        },
      }, [String(value)])
    )),
    el("label", {}, [
      "Сумма, BYN",
      el("input", { name: "amount", inputmode: "numeric", placeholder: "Например, 25" }),
      el("small", { class: "field-error", "data-error-for": "amount" }),
    ]),
    el("label", {}, [
      "Имя",
      el("input", { name: "donor_name", maxlength: "40", placeholder: "Можно оставить пустым, если есть комментарий" }),
      el("small", { class: "field-error", "data-error-for": "donor_name" }),
    ]),
    el("label", {}, [
      "Комментарий",
      el("input", { name: "comment", maxlength: "280", placeholder: "На корм, на лечение…" }),
      el("small", { class: "field-error", "data-error-for": "comment" }),
    ]),
    el("button", { class: "btn btn-primary", type: "submit" }, ["Пожертвовать"]),
  ]);

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const donor = form.donor_name.value.trim();
    const comment = form.comment.value.trim();
    const amountText = form.amount.value.trim();
    const fields = {};
    if (donor && donor.length < 2) fields.donor_name = "Слишком короткое имя";
    if (!donor && comment.length < 2) fields.donor_name = "Напишите имя или комментарий";
    if (!/^\d+$/.test(amountText) || Number(amountText) < 1 || Number(amountText) > 100000) {
      fields.amount = "Укажите сумму от 1 до 100 000 BYN";
    }
    if (!fields.amount && remaining !== null && Number(amountText) > remaining) {
      fields.amount = `Можно внести до ${money(remaining)}.`;
    }
    showFieldErrors(form, fields);
    if (Object.keys(fields).length) return;

    const button = form.querySelector("button[type=submit]");
    button.disabled = true;
    try {
      const result = await api("/api/donations", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          donor_name: donor,
          comment,
          amount: Number(amountText),
          pet_id: petId,
        }),
      });
      form.reset();
      form.querySelectorAll(".amount").forEach((node) => node.classList.remove("is-active"));
      showFieldErrors(form, {});
      document.getElementById("collected").textContent = `Собрано ${money(result.collected)}`;
      const message = `Записано ${money(result.amount)}. Собрано ${money(result.collected)}, остаток ${money(result.balance)}.`;
      toast(message);
      if (form.isConnected) {
        if (petId) {
          const box = form.closest(".donate-card");
          try {
            const updated = await refreshPetNumbers(petId);
            if (box && box.isConnected) box.replaceChildren(
              el("p", {class:"payment-result", role:"status"}, [message]), donationFields(petId, updated)
            );
          } catch {
            toast("Пожертвование записано. Обновите страницу, чтобы увидеть итог.");
          }
        } else {
          await renderReport();
          const reportTop = document.querySelector(".stats");
          if (reportTop) reportTop.scrollIntoView({block: "center"});
        }
      }
    } catch (error) {
      if (error.fields && Object.keys(error.fields).length) showFieldErrors(form, error.fields);
      else toast(error.message);
    } finally {
      button.disabled = false;
    }
  });
  return form;
}

async function refreshPetNumbers(petId) {
  const pet = await api(`/api/pets/${petId}`);
  const label = document.getElementById("raised-label");
  const bar = document.getElementById("progress-bar");
  if (label) label.textContent = pet.goal ? `${money(pet.raised)} из ${money(pet.goal)}` : `Собрано ${money(pet.raised)}`;
  if (bar) bar.style.width = `${percent(pet.raised, pet.goal)}%`;
  return pet;
}

function renderCatalog() {
  const shell = el("section", {}, [
    el("div", { class: "page-head" }, [
      el("p", { class: "kicker" }, ["Сервис для приютов"]),
      el("h1", {}, ["Кто сейчас ищет дом"]),
      el("p", { class: "lede" }, [
        "Бездомным животным нужны дом, еда и лечение. Здесь видно питомцев и можно сразу помочь — сумма не останется на словах.",
      ]),
    ]),
    typeof aiPanel === "function" ? aiPanel("match") : null,
    el("div", { class: "toolbar" }, [
      el("div", { class: "chips", id: "chips" }, SPECIES.map((item) =>
        el("button", {
          type: "button",
          class: `chip${catalogState.species === item.id ? " is-active" : ""}`,
          onclick: () => {
            catalogState.species = item.id;
            renderCatalog();
          },
        }, [item.label])
      )),
      el("input", {
        class: "search",
        id: "search",
        type: "search",
        placeholder: "Кличка, описание или приют",
        value: catalogState.q,
        oninput: (event) => {
          catalogState.q = event.target.value;
          clearTimeout(searchTimer);
          searchTimer = setTimeout(loadGrid, 180);
        },
      }),
    ]),
    el("p", { class: "count", id: "count" }, ["Загружаем каталог…"]),
    el("div", { id: "grid" }),
  ]);
  appNode.replaceChildren(shell);
  const search = document.getElementById("search");
  if (catalogState.q) {
    search.focus();
    const end = search.value.length;
    search.setSelectionRange(end, end);
  }
  loadGrid();
}

async function loadGrid() {
  const grid = document.getElementById("grid");
  const count = document.getElementById("count");
  if (!grid) return;
  const ticket = ++gridTicket;
  const params = new URLSearchParams();
  if (catalogState.species) params.set("species", catalogState.species);
  if (catalogState.q.trim()) params.set("q", catalogState.q.trim());
  try {
    const pets = await api(`/api/pets?${params.toString()}`);
    if (ticket !== gridTicket) return;
    const noun = new Intl.PluralRules("ru").select(pets.length);
    count.textContent = `${pets.length} ${({one:"питомец", few:"питомца"})[noun] || "питомцев"}`;
    if (!pets.length) {
      grid.replaceChildren(el("p", { class: "empty" }, [
        "Никого не нашли. Измените фильтр или добавьте питомца.",
      ]));
      return;
    }
    grid.className = "grid";
    grid.replaceChildren(...pets.map(petCard));
  } catch (error) {
    count.textContent = "";
    grid.replaceChildren(el("p", { class: "banner" }, [error.message]));
  }
}

function petCard(pet) {
  const bits = [
    el("div", { class: "pet-photo" }, [
      el("img", { src: pet.photo_url, alt: `${pet.name}, ${pet.species_label.toLowerCase()}` }),
      el("span", { class: `badge ${pet.species}` }, [pet.species_label]),
    ]),
    el("div", { class: "pet-body" }, [
      el("h2", {}, [pet.name]),
      el("p", { class: "meta" }, [`${pet.age} · ${pet.shelter.name}`]),
      el("p", { class: "desc" }, [pet.description]),
      progressBlock(pet.raised, pet.goal),
      pet.interests
        ? el("p", { class: "wish" }, [`Хотят забрать: ${pet.interests}`])
        : null,
    ]),
  ];
  return el("a", { class: "pet-card", href: `#/pet/${pet.id}` }, bits);
}

async function renderPet(id) {
  appNode.replaceChildren(el("p", { class: "status" }, ["Открываем карточку…"]));
  let pet;
  try {
    pet = await api(`/api/pets/${id}`);
  } catch (error) {
    appNode.replaceChildren(
      el("p", { class: "banner" }, [error.message]),
      el("a", { href: "#/" }, ["Вернуться в каталог"])
    );
    return;
  }
  document.title = `${pet.name} — Дай Лапу`;
  const already = interested(pet.id);
  const interestButton = el("button", {
    class: "btn btn-pine",
    type: "button",
    disabled: already ? "true" : null,
  }, [already ? "Интерес отмечен" : "Забрать в семью"]);
  const interestNote = el("p", { class: "hint", id: "interest-note" }, [
    already
      ? "Вы уже отметили интерес. Это не бронь: приют видит, что питомец нужен."
      : "Кнопка только отмечает интерес. Семью она не бронирует.",
  ]);
  const interestCount = el("p", { id: "interest-count" }, [
    `Интерес к семье: ${pet.interests}`,
  ]);

  interestButton.addEventListener("click", async () => {
    interestButton.disabled = true;
    try {
      const result = await api(`/api/pets/${pet.id}/interest`, { method: "POST" });
      try { localStorage.setItem(`daylapu-interest-${pet.id}`, "1"); } catch { /* браузер без хранилища */ }
      interestButton.textContent = "Интерес отмечен";
      interestCount.textContent = `Интерес к семье: ${result.interests}`;
      interestNote.textContent = "Вы отметили интерес. Семью это не бронирует — приют увидит, что питомец нужен.";
      toast("Интерес записан");
    } catch (error) {
      interestButton.disabled = false;
      toast(error.message);
    }
  });

  appNode.replaceChildren(el("article", {}, [
    el("a", { class: "back", href: "#/" }, ["← Все питомцы"]),
    el("div", { class: "pet-layout" }, [
      el("div", {}, [
        el("img", {
          class: "hero-photo",
          src: pet.photo_url,
          alt: `${pet.name}, ${pet.species_label.toLowerCase()}`,
        }),
        el("p", { class: "kicker", style: "margin-top:16px" }, [pet.species_label]),
        el("h1", {}, [pet.name]),
        el("p", { class: "meta" }, [`${pet.age} · ${pet.shelter.name}, ${pet.shelter.city}`]),
        el("p", { class: "story" }, [pet.description]),
        progressBlock(pet.raised, pet.goal, true),
        el("div", { class: "stack", style: "margin-top:16px" }, [
          interestCount,
          interestButton,
          interestNote,
        ]),
      ]),
      el("aside", { class: "panel donate-card" }, [donationFields(pet.id, pet)]),
    ]),
  ]));
}

async function renderAdd() {
  appNode.replaceChildren(el("p", { class: "status" }, ["Готовим форму…"]));
  let shelters = [];
  try {
    shelters = await api("/api/shelters");
  } catch (error) {
    appNode.replaceChildren(el("p", { class: "banner" }, [error.message]));
    return;
  }
  const form = el("form", { class: "panel stack form-card", novalidate: "true" }, [
    el("p", { class: "kicker" }, ["Новая карточка"]),
    el("h1", {}, ["Добавить питомца"]),
    el("p", { class: "hint" }, ["Анкета сохранится в базе и сразу появится в каталоге."]),
    el("label", {}, [
      "Кличка",
      el("input", { name: "name", maxlength: "40", placeholder: "Например, Рыжик" }),
      el("small", { class: "field-error", "data-error-for": "name" }),
    ]),
    el("label", {}, [
      "Вид",
      el("select", { name: "species" }, [
        el("option", { value: "" }, ["Выберите"]),
        el("option", { value: "dog" }, ["Собака"]),
        el("option", { value: "cat" }, ["Кошка"]),
        el("option", { value: "other" }, ["Другое"]),
      ]),
      el("small", { class: "field-error", "data-error-for": "species" }),
    ]),
    el("label", {}, [
      "Возраст",
      el("input", { name: "age", maxlength: "30", placeholder: "2 года" }),
      el("small", { class: "field-error", "data-error-for": "age" }),
    ]),
    el("label", {}, [
      "Описание",
      el("textarea", { name: "description", maxlength: "800", placeholder: "Характер, здоровье, какой дом нужен" }),
      el("small", { class: "field-error", "data-error-for": "description" }),
    ]),
    el("label", {}, [
      "Приют",
      el("select", { name: "shelter_id" }, [
        el("option", { value: "" }, ["Выберите приют"]),
        ...shelters.map((shelter) => el("option", { value: String(shelter.id) }, [`${shelter.name}, ${shelter.city}`])),
      ]),
      el("small", { class: "field-error", "data-error-for": "shelter_id" }),
    ]),
    el("label", {}, [
      "Цель сбора, BYN",
      el("input", { name: "goal", inputmode: "numeric", value: "500" }),
      el("small", { class: "field-error", "data-error-for": "goal" }),
    ]),
    el("label", {}, [
      "Фото",
      el("input", { name: "photo", type: "file", accept: "image/jpeg,image/png,image/webp" }),
      el("small", { class: "hint" }, ["JPEG, PNG или WebP до 5 МБ. Если файла нет, оставим заглушку вида."]),
      el("small", { class: "field-error", "data-error-for": "photo" }),
    ]),
    el("button", { class: "btn btn-primary", type: "submit" }, ["Сохранить в каталог"]),
  ]);

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const fields = {};
    if (form.elements.namedItem("name").value.trim().length < 2) fields.name = "Введите кличку, хотя бы 2 символа";
    if (!form.species.value) fields.species = "Выберите вид";
    if (!form.age.value.trim()) fields.age = "Укажите возраст";
    if (form.description.value.trim().length < 10) fields.description = "Опишите питомца хотя бы одним предложением";
    if (!form.shelter_id.value) fields.shelter_id = "Выберите приют";
    if (form.goal.value.trim() && !/^\d+$/.test(form.goal.value.trim())) fields.goal = "Цель — целое число от 0 до 1 000 000";
    const file = form.photo.files[0];
    if (file && file.size > 5 * 1024 * 1024) fields.photo = "Файл больше 5 МБ";
    showFieldErrors(form, fields);
    if (Object.keys(fields).length) return;

    const button = form.querySelector("button[type=submit]");
    button.disabled = true;
    try {
      const saved = await api("/api/pets", { method: "POST", body: new FormData(form) });
      toast(`${saved.name} теперь в каталоге`);
      catalogState.q = "";
      catalogState.species = "";
      location.hash = `#/pet/${saved.id}`;
    } catch (error) {
      if (error.fields && Object.keys(error.fields).length) showFieldErrors(form, error.fields);
      else toast(error.message);
      button.disabled = false;
    }
  });

  const draft = typeof aiPanel === "function" ? aiPanel("draft", form) : null;
  appNode.replaceChildren(el("section", {}, [draft, form]));
}

function moneyRow(title, detail, amount) {
  return el("li", {}, [
    el("div", {}, [title, detail ? el("small", {}, [detail]) : null]),
    el("span", { class: "money" }, [money(amount)]),
  ]);
}

async function renderReport() {
  appNode.replaceChildren(el("p", { class: "status" }, ["Считаем отчёт…"]));
  let report;
  try {
    report = await api("/api/report");
  } catch (error) {
    appNode.replaceChildren(el("p", { class: "banner" }, [error.message]));
    return;
  }
  document.getElementById("collected").textContent = `Собрано ${money(report.collected)}`;
  const maxCategory = Math.max(...report.by_category.map((item) => item.amount), 1);
  const spentShare = report.collected ? Math.round((report.spent / report.collected) * 100) : 0;

  appNode.replaceChildren(el("section", {}, [
    el("div", { class: "page-head" }, [
      el("p", { class: "kicker" }, ["Прозрачность"]),
      el("h1", {}, ["Честный отчёт"]),
      el("p", { class: "lede" }, [
        "Сколько собрали и на что уже ушли деньги: корм, лечение, уход. Новое пожертвование увеличивает сбор сразу.",
      ]),
    ]),
    el("div", { class: "stats" }, [
      stat("Собрано", report.collected, false),
      stat("Потрачено", report.spent, false),
      stat("Остаток", report.balance, true),
    ]),
    el("p", { class: "note" }, [
      report.collected
        ? `Остаток — это собрано минус уже потраченное. Из собранных средств ${spentShare}% уже расписаны по статьям, остальное ждёт распределения.`
        : "Пожертвований пока нет.",
    ]),
    el("h2", {}, ["Расходы по категориям"]),
    el("p", {class:"hint"}, ["Пожертвования увеличивают сбор и остаток. Эти суммы меняются при регистрации расходов."]),
    el("div", { class: "bars" }, report.by_category.map((item) =>
      el("div", { class: "bar-row" }, [
        el("span", {}, [item.label]),
        el("div", { class: "bar-track" }, [
          el("span", {
            class: `bar-fill ${item.category}`,
            style: `width:${Math.round((item.amount / maxCategory) * 100)}%`,
          }),
        ]),
        el("strong", {}, [money(item.amount)]),
      ])
    )),
    el("div", { class: "split" }, [
      el("section", { class: "panel" }, [
        el("h2", {}, ["Куда ушли деньги"]),
        report.expenses.length
          ? el("ul", { class: "list" }, report.expenses.map((item) =>
            moneyRow(
              item.title,
              [item.category_label, item.pet_name, formatWhen(item.created_at)].filter(Boolean).join(" · "),
              item.amount
            )
          ))
          : el("p", { class: "hint" }, ["Расходов пока нет."]),
      ]),
      el("section", { class: "panel" }, [
        el("h2", {}, ["Кто помог"]),
        report.donations.length
          ? el("ul", { class: "list" }, report.donations.map((item) =>
            moneyRow(
              item.donor_name,
              [item.comment, item.pet_name ? `для ${item.pet_name}` : "общая копилка", formatWhen(item.created_at)].filter(Boolean).join(" · "),
              item.amount
            )
          ))
          : el("p", { class: "hint" }, ["Пожертвований пока нет."]),
      ]),
    ]),
    el("aside", { class: "panel", style: "margin-top:16px" }, [donationFields(null)]),
  ]));
}

function stat(label, value, dark) {
  return el("article", { class: dark ? "stat balance" : "stat" }, [
    el("span", {}, [label]),
    el("b", {}, [money(value)]),
  ]);
}

async function render() {
  const current = route();
  syncNav(current.name);
  document.title = "Дай Лапу — питомцы ищут дом";
  if (current.name !== "report") refreshCollected();
  if (current.name === "catalog") renderCatalog();
  else if (current.name === "pet") await renderPet(current.id);
  else if (current.name === "add") await renderAdd();
  else await renderReport();
}

window.addEventListener("hashchange", render);
window.addEventListener("DOMContentLoaded", render);
