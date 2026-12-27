"use strict";
const $ = id => document.getElementById(id);
const icon = name => `<svg aria-hidden="true"><use href="#${name}"/></svg>`;
const escapeHTML = value => String(value).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
const percent = n => (n * 100).toFixed(1).replace(".", ",") + "%";
const number = n => typeof n === "number" ? Number(n.toPrecision(6)).toLocaleString("ru-RU", {maximumFractionDigits: 7}) : n;
const titles = ["Формула Байеса", "Дисперсия случайной величины", "Центральная предельная теорема", "Оценка максимального правдоподобия", "Доверительный интервал", "Проверка гипотез"];
let state, busy = false;

function status(text = "", error = false) {
  $("status").textContent = text;
  $("status").classList.toggle("error", error);
}

async function request(path, values) {
  if (busy) return;
  busy = true;
  const post = values !== undefined;
  const controls = ["new", "demo", "submit", "answer"];
  controls.forEach(id => $(id).disabled = true);
  const timer = setTimeout(() => {
    if (path === "/answer") {
      status("Наставник выбирает подсказку. Первый запуск модели может занять несколько секунд…");
      $("submit").textContent = "Проверяем…";
    }
  }, 350);
  try {
    const response = await fetch(path, post ? {
      method:"POST", headers:{"Content-Type":"application/json"},
      body:JSON.stringify({...values, revision:state.revision})
    } : {});
    const payload = await response.json();
    if (response.status === 409) {
      state = await (await fetch("/state")).json();
      render();
    }
    if (!response.ok) {
      status(payload.error || "Не удалось выполнить запрос.", true);
      return;
    }
    state = payload;
    render();
  } catch (error) {
    console.error(error);
    status("Не удалось обновить страницу. Проверьте, что приложение запущено, и перезагрузите вкладку.", true);
  } finally {
    clearTimeout(timer);
    busy = false;
    controls.forEach(id => $(id).disabled = false);
    $("submit").innerHTML = (state?.demo ? "Проверить шаг" : "Проверить") + icon("arrow");
  }
}

function render() {
  const {variant, demo, points, index, tasks, turns, done, errors} = state;
  const last = turns.at(-1);
  document.body.dataset.turns = turns.length;
  $("page-title").textContent = done ? "Результаты экзамена" : "Пробный экзамен";
  $("variant").textContent = (demo ? "Демо · " : "") + "Вариант " + variant;
  $("points").textContent = points;
  $("demo").innerHTML = demo && !done ? icon("close")+"Выйти из демо" : icon("play")+"Демо";
  $("progress").innerHTML = tasks.map(({topic}, i) => {
    const failed = errors[topic] === 2;
    const cls = i === index ? "current" : i < index ? (failed ? "miss" : "solved") : "";
    const mark = i < index ? icon(failed ? "close" : "check") : i + 1;
    return `<li class="${cls}" ${i === index ? 'aria-current="step"' : ""} aria-label="${i+1}. ${topic}"><b>${mark}</b><span>${topic}</span></li>`;
  }).join("");
  $("exam").hidden = $("rules").hidden = done;
  $("results").hidden = !done;
  $("journal").disabled = !last;
  status();
  if (done) renderResults();
  else {
    if (last && last.report.action !== "hint") {
      status(tasks[last.before.index].topic + " · " + last.reply);
    } else if (demo && !last) {
      status("Демо по шагам. Ответы подставляются автоматически. Нажмите «Проверить шаг», чтобы показать первую ошибку.");
    }
    renderTask(last);
  }
  renderAgents(last);
}

function renderTask(last) {
  const {index, tasks, errors, demo, suggested} = state;
  const {topic, question} = tasks[index];
  const retry = errors[topic] === 1;
  $("step").textContent = `Задание ${index + 1} из ${tasks.length} · Попытка ${retry ? 2 : 1} из 2`;
  $("topic").textContent = titles[index];
  const [text, ...choices] = question.split(/ [ABC]\) /);
  if (index === 0) {
    const p = Number(text.match(/(\d+)%/)[1]);
    const [context, ask] = text.split("Деталь бракованная.");
    $("question").innerHTML = `<p>${context}</p>
      <div class="diagram" aria-label="Доли выпуска">
        <div class="barline"><i style="width:${p}%"></i><i></i></div>
        <span class="legend">Линия I · ${p}%</span><span class="legend">Линия II · ${100-p}%</span>
      </div>
      <strong>Деталь бракованная.${ask.replace(" Ответ в долях.", "")}</strong>`;
  } else {
    $("question").textContent = text;
  }
  $("hint").innerHTML = retry ? `<div class="hint"><b>Подсказка наставника</b>${last.reply.replace("Подсказка. ", "")}</div>` : "";
  $("solve").hidden = false;
  $("answer").value = suggested || "";
  $("answer").readOnly = demo;
  $("answer").hidden = $("label").hidden = choices.length > 0;
  $("label").textContent = demo ? "Ответ из демо" : (retry ? "Исправленный ответ" : "Ваш ответ");
  $("options").innerHTML = choices.map((choice, i) => {
    const letter = "ABC"[i];
    return `<button class="choice" type="button" value="${letter}" aria-pressed="${suggested === letter}" ${demo ? "disabled" : ""}><b>${letter}</b>${choice.trim()}</button>`;
  }).join("");
  $("note").textContent = choices.length ? "Один вариант ответа" :
    (index === 0 ? "Ответ в долях. " : "") + "Допуск ±0,001. Подойдут точка и запятая.";
}

function memoryText(errors) {
  return Object.entries(errors).map(([name,n]) => name+" · "+n+(n === 1 ? " ошибка" : " ошибки")).join(", ") || "Ошибок пока нет.";
}

function weights(llm) {
  return `<div class="prob">${llm.probabilities.map((p,i) => {
    const tag = "AB"[i] === llm.choice ? "b" : "span";
    return `<${tag}>${"AB"[i]} · ${percent(p)}</${tag}>`;
  }).join("")}</div>`;
}

function renderAgents(last) {
  const {tasks, turns, errors, done} = state;
  const hint = [...turns].reverse().find(t => t.llm);
  const title = last ? tasks[last.before.index].topic : "";
  let check = "Жду ваш ответ. Сверю его с эталоном и определю, нужна ли подсказка.";
  if (last) {
    const answer = escapeHTML(last.user);
    check = `<p>${title} · Ответ «${answer}»</p>`;
    if (last.report.action === "hint") {
      check += `<p>→ Наставнику</p>${last.report.message}`;
    } else {
      check += last.reply;
    }
  }
  let tutor = "При первой ошибке выберу одну из двух подсказок к заданию.";
  if (hint) {
    const topic = tasks[hint.before.index].topic;
    tutor = `${topic} · Выбрана подсказка ${hint.llm.choice}.${weights(hint.llm)}`;
    if (hint !== last) tutor += '<small>Последний вызов модели</small>';
  } else if (done) tutor = "Подсказки не понадобились.";
  $("agents").innerHTML = `
    <div class="agent"><span class="avatar">${icon("teacher")}</span><div>
      <h3>Экзаменатор</h3><div>${check}</div>
      <span class="badge ${last && !last.report.correct ? "wrong" : "ready"}">${last ? "check() · " + (last.report.correct ? "верно" : "ошибка") : "Готов к проверке"}</span></div></div>
    <div class="agent mentor"><span class="avatar">${icon("star")}</span><div>
      <h3>Наставник</h3><div>${tutor}</div>
      <span class="badge ${hint ? "ready" : ""}">SmolLM2 · 360M Instruct</span></div></div>`;
  const used = last && last.before.errors[title] === 1;
  $("memory").innerHTML = `<h3>${icon("database")}Память сеанса</h3>
    <p>${memoryText(errors)}</p>${used ? "<p>Учтена вторая попытка. " + (last.report.correct ? "Начислен 1 балл вместо 2." : "Задание завершено без баллов.") + "</p>" : ""}`;
}

function renderResults() {
  const {points, tasks, errors, turns} = state;
  const weak = tasks.filter(t => errors[t.topic]);
  $("results").innerHTML = `
    <div class="eyebrow">Выполнено 6 из 6 заданий</div>
    <h2>Ваш результат — ${points} из 12</h2>
    <div class="notice ${weak.length ? "warn" : ""}">${weak.length ?
      "<b>Что повторить</b>" + weak.map(t => `<p>${t.topic} · ${t.review}</p>`).join("") : "Все задания решены с первой попытки."}</div>
    <h3>Ответы и решения</h3>
    ${tasks.map((t,i) => {
      const answers = turns.filter(turn => turn.before.index === i).map(turn => escapeHTML(turn.user));
      return `<details><summary>${i+1}. ${t.topic}<span>${2-(errors[t.topic]||0)} / 2</span></summary>
        <p>${t.question}</p><p>Ваши ответы — ${answers.join(" → ")}</p>
        <p>${t.solution} <b>Ответ — ${number(t.target)}</b></p></details>`;
    }).join("")}
    <a class="primary" id="download" href="/session.json" download>${icon("down")} Скачать журнал JSON</a>`;
}

function showJournal() {
  $("records").innerHTML = state.turns.map((t, i) => {
    const llm = t.llm;
    const topic = state.tasks[t.before.index].topic;
    return `<div><h3>Шаг ${i+1} · ${topic}</h3>
      <p>Ответ «${escapeHTML(t.user)}» · check() → ${t.report.correct ? "верно" : "неверно"}</p>
      ${llm ? `<p><b>Экзаменатор → Наставник</b><br>«${t.report.message}»</p>
        <p>Модель ${llm.model} выбрала подсказку ${llm.choice}. Веса нормированы только по двум вариантам.</p>
        ${t.hints.map((text,k) => `<p><b>${"AB"[k]} · ${percent(llm.probabilities[k])}</b> — ${text}</p>`).join("")}` : ""}
      <p>${t.reply}</p>
      <p>Ошибок по теме — ${t.before.errors[topic] || 0} → ${t.after.errors[topic] || 0}. Баллы — ${t.before.points} → ${t.after.points}.</p></div>`;
  }).reverse().join("");
  $("history").showModal();
  $("history").scrollTop = 0;
}

$("options").onclick = event => {
  const button = event.target.closest("button");
  if (!button || state.demo || busy) return;
  $("answer").value = button.value;
  for (const option of $("options").children) option.setAttribute("aria-pressed", option === button);
};
$("solve").onsubmit = event => {
  event.preventDefault();
  request("/answer", {answer:$("answer").value.trim()});
};
$("demo").onclick = () => {
  if (!state.done && state.turns.length && !confirm("Начать заново? Текущий журнал будет сброшен.")) return;
  request("/start", {variant:10, demo:!state.demo || state.done});
};
$("new").onclick = () => {
  $("number").value = state.variant;
  $("settings").showModal();
  $("number").select();
};
$("start").onsubmit = event => {
  event.preventDefault();
  $("settings").close();
  request("/start", {variant:Number($("number").value), demo:false});
};
$("journal").onclick = showJournal;
document.querySelectorAll(".x").forEach(button => button.onclick = () => button.closest("dialog").close());
request("/state");
