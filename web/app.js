"use strict";

const byId = (id) => document.getElementById(id);
const format = (value) => new Intl.NumberFormat("fr-FR").format(value).replace(/[\s\u202f]/g, " ");
const money = (value) => format(value) + " so‘m";
const normalize = (text) => text.toLowerCase().replace(/[‘’ʻʼ`']/g, "").trim();
const launchData = new URLSearchParams(location.hash.slice(1)).get("tgWebAppData");
const expenses = {
  transport: "Yo‘l haqi", food: "Ovqat", entry: "Kirish haqi",
  stay: "Turar joy", other: "Boshqa xarajatlar",
};
let telegram = window.Telegram?.WebApp;
let page = "explore";
let historyStack = [];
let places = [];
let myReviews = [];
let wallet;
let rewards;
let purchases = 1;
let place;
let report;
let category = "";
let currentRequest = 0;
let writingStep = 0;
let submitting = false;
let draft = { media: [] };

function node(tag, text, className) {
  const item = document.createElement(tag);
  item.textContent = text;
  if (className) item.className = className;
  return item;
}

function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  const use = document.createElementNS(svg.namespaceURI, "use");
  use.setAttribute("href", "#" + name);
  svg.setAttribute("aria-hidden", "true");
  svg.append(use);
  return svg;
}

function setupTelegram() {
  telegram = window.Telegram?.WebApp;
  if (!telegram) return;
  telegram.ready();
  telegram.expand();
  if (telegram.isVersionAtLeast?.("6.1")) telegram.BackButton.onClick(back);
  updateBackButton();
}

// Local previews have no Telegram client. They work offline without loading the SDK.
if (telegram) {
  setupTelegram();
} else if (launchData || window.TelegramWebviewProxy) {
  const sdk = document.createElement("script");
  sdk.src = "https://telegram.org/js/telegram-web-app.js";
  sdk.onload = setupTelegram;
  document.head.append(sdk);
}

async function smallJpeg(file) {
  if (!file.type.startsWith("image/")) throw new Error("Foto fayl tanlang.");
  const source = URL.createObjectURL(file);
  try {
    const image = new Image();
    image.src = source;
    await image.decode();
    const scale = Math.min(1, 1280 / Math.max(image.naturalWidth, image.naturalHeight));
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(image.naturalWidth * scale));
    canvas.height = Math.max(1, Math.round(image.naturalHeight * scale));
    const context = canvas.getContext("2d");
    context.fillStyle = "#fff";
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.drawImage(image, 0, 0, canvas.width, canvas.height);
    for (const quality of [.84, .68, .5]) {
      const data = canvas.toDataURL("image/jpeg", quality);
      if (data.startsWith("data:image/jpeg;base64,") && data.length < 1_950_000) return data;
    }
    throw new Error();
  } catch {
    throw new Error("Rasmni ochib bo‘lmadi. JPG yoki PNG formatidagi surat tanlang.");
  } finally {
    URL.revokeObjectURL(source);
  }
}

async function request(path, payload, media = false) {
  const init = telegram?.initData || launchData;
  const headers = init ? { "X-Telegram-Init-Data": init } : {};
  const options = { headers, cache: "no-store" };
  if (payload !== undefined) {
    headers["Content-Type"] = "application/json";
    options.method = "POST";
    options.body = JSON.stringify(payload);
  }
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), media || payload?.media?.length ? 120000 : 20000);
  try {
    const response = await fetch("/api/" + path, { ...options, signal: controller.signal });
    if (response.ok && media) return await response.blob();
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "So‘rov bajarilmadi.");
    return data;
  } catch (error) {
    if (error.name === "AbortError" || error instanceof TypeError || error instanceof SyntaxError) {
      throw new Error("Aloqa uzildi. Internetni tekshirib, qayta urinib ko‘ring.");
    }
    throw error;
  } finally {
    clearTimeout(timer);
  }
}

function setError(id, error) {
  byId(id).hidden = !error;
  byId(id).textContent = error?.message || error || "";
}

function notice(error) {
  byId("error").textContent = error.message;
  byId("notice").hidden = false;
  byId("notice").scrollIntoView({ block: "nearest" });
}

function updateBackButton() {
  const visible = page !== "explore" || Boolean(document.querySelector("dialog[open]"));
  byId("go-back").hidden = page === "explore";
  if (!telegram?.isVersionAtLeast?.("6.1")) return;
  if (visible) telegram.BackButton.show();
  else telegram.BackButton.hide();
}

function showPage(target, replace = false, scroll = 0) {
  if (target === "wallet") byId("receipt").hidden = true;
  if (target === "explore") historyStack = [];
  else if (!replace && target !== page) historyStack.push({ page, scroll: window.scrollY });
  if (target !== page) currentRequest++;
  byId("notice").hidden = true;
  byId("review-saved").hidden = true;
  byId("payout-status").hidden = true;
  page = target;
  if (target === "place") refreshAccess();
  for (const screen of document.querySelectorAll(".screen")) screen.hidden = screen.id !== target;
  const nav = ["place", "report", "chat", "plan"].includes(target) ? "explore" : target;
  for (const button of document.querySelectorAll(".dock button")) {
    if (button.dataset.page === nav) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  }
  if (target === "write") setStep(writingStep);
  updateBackButton();
  window.scrollTo(0, scroll);
}

function back() {
  const modal = document.querySelector("dialog[open]");
  if (modal) {
    if (!modal.querySelector("button:disabled")) modal.close();
  } else if (page === "write" && writingStep > 0) {
    if (!submitting) setStep(writingStep - 1);
  } else {
    const previous = historyStack.pop();
    showPage(previous?.page || "explore", true, previous?.scroll);
  }
}

byId("go-back").addEventListener("click", back);
document.querySelectorAll("[data-page]").forEach((button) => {
  button.addEventListener("click", () => {
    const target = button.dataset.page;
    if (target === "write" && !draft.ticket && !byId("name").value && place && ["place", "report"].includes(page)) {
      chooseVenue(place);
    }
    showPage(target);
    if (["mine", "wallet", "explore"].includes(target)) refresh();
  });
});
document.querySelectorAll("[data-close]").forEach((button) => {
  button.addEventListener("click", () => button.closest("dialog").close());
});
document.querySelectorAll("dialog").forEach((modal) => {
  modal.addEventListener("close", updateBackButton);
  modal.addEventListener("cancel", (event) => {
    if (modal.querySelector("button:disabled")) event.preventDefault();
  });
  modal.addEventListener("click", (event) => {
    if (event.target === modal && !modal.querySelector("button:disabled")) modal.close();
  });
});

function button(text, fn, className) {
  const result = node("button", text, className);
  result.type = "button";
  result.addEventListener("click", fn);
  return result;
}

function pills(id, values, selected, onChange) {
  const list = byId(id);
  list.replaceChildren(...values.map((value) => {
    const choice = button(value || "Barchasi", () => {
      for (const item of list.children) item.setAttribute("aria-pressed", String(item === choice));
      onChange(value);
    });
    choice.setAttribute("aria-pressed", String(value === selected));
    return choice;
  }));
}

function setPhoto(img, path, alt) {
  img.alt = alt;
  img.hidden = !path;
  img.onerror = () => { img.hidden = true; };
  if (path) img.src = path;
  else img.removeAttribute("src");
}

function badge(text, symbol) {
  const tag = node("span", text, "rating");
  tag.prepend(icon(symbol));
  return tag;
}

function placeCard(item, first) {
  const tile = button("", () => openPlace(item.id, tile), "place-tile");
  const cover = node("span", "", "cover");
  const img = new Image();
  img.loading = first ? "eager" : "lazy";
  setPhoto(img, item.image, "");
  cover.append(icon("pin"), img);
  if (item.rating) cover.append(badge(Number(item.rating).toFixed(1), "star"));
  const details = node("span", "", "tile-details");
  details.append(node("span", item.area + " · " + item.category, "stamp"),
    node("strong", item.name), node("span", format(item.freshCount) + " ta yangi · " + format(item.freeCount) + " ta bepul", "count"));
  if (item.average != null) {
    details.append(node("span", money(item.average) + " / kishi", "price"));
  }
  if (item.sample) cover.append(node("span", "Namuna", "tag"));
  if (item.opened && item.freshCount) details.append(badge("Ochildi", "tick"));
  tile.append(cover, details);
  return tile;
}

function renderPlaces() {
  const words = normalize(byId("search").value).split(/\s+/);
  const list = places.filter((item) => {
    if (category && item.category !== category) return false;
    const text = normalize([item.name, item.area, item.category, item.description].join(" "));
    return words.every((word) => text.includes(word));
  });
  const order = byId("sort").value;
  if (order === "price") list.sort((a, b) => (a.average ?? Infinity) - (b.average ?? Infinity));
  if (order === "rating") list.sort((a, b) => b.rating - a.rating);
  if (order === "reviews") list.sort((a, b) => b.count - a.count);
  byId("results").textContent = list.length + " ta manzil";
  byId("no-place").hidden = list.length > 0;
  byId("places").replaceChildren(...list.map((item, i) => placeCard(item, i === 0)));
}
byId("search").addEventListener("input", renderPlaces);
byId("sort").addEventListener("change", renderPlaces);

function stats(container, values) {
  byId(container).replaceChildren(...values.map(([label, value]) => {
    const cell = node("div", "");
    cell.append(node("span", label, "muted"), node("strong", value));
    return cell;
  }));
}

let freeTimer;
let freeDue = Infinity;
async function refreshAccess() {
  if (!place || page !== "place" || Date.now() < freeDue || document.hidden) return;
  const previous = place;
  try {
    const data = await request("place?id=" + previous.id);
    if (place !== previous || page !== "place") return;
    if (payment.open) payment.close();
    report = data.report;
    renderPlace(data.place, data.publicReviews);
    renderPlaces();
  } catch {
    if (place === previous) freeTimer = setTimeout(refreshAccess,5000);
  }
}
document.addEventListener("visibilitychange",refreshAccess);
function renderPlace(item, publicReviews = []) {
  clearTimeout(freeTimer);
  const delay = item.nextFreeIn == null ? Infinity : Math.ceil(item.nextFreeIn * 1000) + 150;
  freeDue = Date.now() + delay;
  if (Number.isFinite(delay)) freeTimer = setTimeout(refreshAccess,delay);
  const archive = byId("free-reviews");
  archive.hidden = !publicReviews.length;
  if (place?.id !== item.id || !item.freshCount) archive.open = !item.freshCount;
  byId("free-label").textContent = "Bepul sharhlar · " + publicReviews.length + " ta";
  byId("free-list").replaceChildren(...publicReviews.map(r => {
    const li = node("li","");
    li.append(reviewCard(r));
    return li;
  }));
  place = item;
  places = places.map((old) => old.id === item.id ? item : old);
  document.querySelectorAll("[data-venue]").forEach((label) => { label.textContent = item.name; });
  byId("venue-name").textContent = item.name;
  byId("venue-category").textContent = item.category;
  byId("area").textContent = item.area;
  setPhoto(byId("venue-image"), item.image, "");
  stats("venue-stats", [
    ["Baho", item.rating ? Number(item.rating).toFixed(1) + " / 5" : "—"],
    ["Sharhlar", String(item.count)],
    ["Bir kishiga", item.average == null ? "—" : money(item.average)],
  ]);
  byId("description").textContent = item.description;
  byId("source").textContent = item.sample ? "Namunaviy manzil va sharhlar" : "Foydalanuvchilar qo‘shgan manzil";
  const counts = [item.freshCount + " ta yangi sharh"];
  if (item.photos) counts.push(item.photos + " ta surat");
  if (item.videos) counts.push(item.videos + " ta video");
  byId("topics").textContent = item.freshCount ? counts.join(" · ") : item.freeCount ? "Barcha sharhlar bepul." : "Bu joyga birinchi sharhni siz yozing.";
  byId("latest").textContent = item.latest ? "So‘nggi kuzatuv · " + item.latest : "";
  byId("open-caption").textContent = item.opened ? "Yangi sharhlarni ko‘rish" : "Yangi sharhlarni ochish · " + money(item.price);
  byId("open-report").hidden = !item.freshCount;
  byId("dialog-price").textContent = money(item.price);
  byId("dialog-count").textContent = counts.join(" · ");
  byId("own-purchase").hidden = !item.hasOwnReview;
  setPhoto(byId("dialog-photo"), item.image, "");
}

async function openPlace(id, trigger) {
  const requestNumber = ++currentRequest;
  trigger.disabled = true;
  try {
    const data = await request("place?id=" + encodeURIComponent(id));
    if (requestNumber !== currentRequest) return;
    report = data.report;
    renderPlace(data.place, data.publicReviews);
    renderPlaces();
    byId("messages").replaceChildren();
    byId("question-form").reset();
    byId("plan-form").reset();
    showPage("place");
  } catch (error) {
    if (requestNumber === currentRequest) notice(error);
  } finally {
    trigger.disabled = false;
  }
}

function displayReport() {
  const paragraphs = report.summary.trim().split(/\n+/);
  byId("verdict").textContent = paragraphs.shift();
  byId("summary").textContent = paragraphs.join("\n");
  byId("limits").textContent = place.sample ? "Ushbu manzil uchun namunaviy sharhlar ham ishlatilgan." : "";
  byId("split").textContent = report.split;
  byId("distribution").hidden = !report.split;
  byId("reset").hidden = !place.sample;
  const topics = [...new Set(report.reviews.map((entry) => entry.topic))];
  pills("review-filters", ["", ...topics], "", renderTimeline);
  renderTimeline("");
  byId("suggestions").replaceChildren(...report.questions.map((question) => button(question, () => ask(question))));
  showPage("report");
}

const payment = byId("payment");
byId("open-report").addEventListener("click", () => {
  if (report) return displayReport();
  setError("payment-error");
  payment.showModal();
  updateBackButton();
});

byId("confirm-payment").addEventListener("click", async () => {
  const buttons = payment.querySelectorAll("button");
  buttons.forEach((b) => { b.disabled = true; });
  setError("payment-error");
  try {
    const result = await request("unlock", { id: place.id, version: place.version });
    renderPlace(result.place, result.publicReviews);
    report = result.report;
    payment.close();
    renderPlaces();
    displayReport();
    if (result.place.hasOwnReview) refresh();
  } catch (error) {
    setError("payment-error", error.message + " Manzilni qayta ochib ko‘ring.");
  } finally {
    buttons.forEach((b) => { b.disabled = false; });
  }
});

byId("reset").addEventListener("click", async (event) => {
  const trigger = event.currentTarget;
  trigger.disabled = true;
  try {
    await request("reset", { id: place.id });
    const data = await request("place?id=" + place.id);
    renderPlace(data.place, data.publicReviews);
    renderPlaces();
    report = data.report;
    byId("messages").replaceChildren();
    back();
  } catch (error) {
    notice(error);
  } finally {
    trigger.disabled = false;
  }
});

const viewer = byId("viewer");
let viewingUrl;
let mediaLoad = 0;
viewer.addEventListener("close", () => {
  mediaLoad++;
  byId("full-media").replaceChildren();
  if (viewingUrl) URL.revokeObjectURL(viewingUrl);
  viewingUrl = null;
});

async function viewMedia(item) {
  const target = byId("full-media");
  const load = ++mediaLoad;
  target.replaceChildren(node("span", "Yuklanmoqda…"));
  viewer.showModal();
  updateBackButton();
  try {
    let url = item.data || item.url;
    if (url.startsWith("/api/media/")) {
      const file = await request(url.slice(5), undefined, true);
      if (load !== mediaLoad) return;
      viewingUrl = URL.createObjectURL(file);
      url = viewingUrl;
    }
    const isVideo = item.kind === "video";
    const content = isVideo ? document.createElement("video") : new Image();
    if (isVideo) {
      content.controls = true;
      content.playsInline = true;
      content.autoplay = true;
    } else {
      content.alt = "Sharh surati";
    }
    content.onerror = () => {
      if (load === mediaLoad) target.textContent = "Faylni ochib bo‘lmadi.";
    };
    content.src = url;
    target.replaceChildren(content);
  } catch (error) {
    if (load === mediaLoad) target.textContent = error.message;
  }
}

function mediaButton(item, index) {
  const source = item.data || item.url;
  const video = item.kind === "video";
  const label = (video ? "Video " : "Surat ") + (index + 1);
  const trigger = button("", () => viewMedia(item), "picture");
  trigger.setAttribute("aria-label", label + " · ochish");
  if (video || source.startsWith("/api/media/")) {
    trigger.classList.add("attachment");
    trigger.append(icon(video ? "movie" : "photo"), label);
  } else {
    const image = new Image();
    image.loading = "lazy";
    image.alt = label;
    image.onerror = () => trigger.remove();
    image.src = source;
    trigger.append(image);
  }
  return trigger;
}

function reviewCard(review, mine = false) {
  const card = node("article", "", "card");
  const row = node("div", "", "row");
  row.append(node("strong", mine ? review.placeName : review.topic));
  if (review.score) row.append(badge(review.score + "/5", "star"));
  const meta = [mine ? review.topic : review.author, review.date];
  if (review.sample) meta.push("Namuna");
  card.append(row, node("p", meta.filter(Boolean).join(" · "), "stamp"),
    node("p", review.body, "observation"));
  if (review.media?.length) {
    const gallery = node("div", "", "gallery");
    gallery.append(...review.media.map(mediaButton));
    card.append(gallery);
  }
  if (review.perPerson != null && review.perPerson > 0) {
    card.append(node("p", money(review.perPerson) + " / kishi", "cost-note"));
  }
  return card;
}

function renderTimeline(topic) {
  const visible = report.reviews.filter((r) => !topic || r.topic === topic);
  byId("timeline-heading").textContent = visible.length + " ta kuzatuv";
  byId("timeline").replaceChildren(...visible.map((review) => {
    const li = node("li", "");
    li.append(reviewCard(review));
    return li;
  }));
}

function showReviews() {
  byId("empty").hidden = Boolean(myReviews.length);
  byId("my-reviews").replaceChildren(...myReviews.map((entry) => {
    const li = node("li", "");
    const card = reviewCard(entry, true);
    if (entry.rewardStatus) {
      const line = node("div", entry.rewardStatus, "income");
      if (entry.venueIncome) line.append(node("p", entry.venueIncome));
      if (entry.incomeNote) line.append(node("p", entry.incomeNote,
        entry.incomeNote.includes("+") ? "received" : "reason"));
      card.append(line);
    }
    if (entry.placeId) {
      card.append(button("Manzilni ochish", (event) => openPlace(entry.placeId, event.currentTarget), "text-link"));
    }
    li.append(card);
    return li;
  }));
}

let receiptTimer;
byId("receipt-close").onclick = () => { byId("receipt").hidden = true; };

function renderWallet(data) {
  if (wallet && wallet.revision > data.revision) return;
  const credits = wallet ? data.history.filter(h => h.amount > 0 && h.id > wallet.revision) : [];
  if (credits.length) {
    const sum = credits.reduce((value, h) => value + h.amount, 0);
    const label = credits.length === 1 ? credits[0].title : credits.length + " ta xarid";
    byId("receipt-total").textContent = "+" + money(sum) + " sandiqqa tushdi";
    byId("receipt-name").textContent = label + " · Sinov balansi →";
    byId("receipt").hidden = false;
    clearTimeout(receiptTimer);
    receiptTimer = setTimeout(() => { byId("receipt").hidden = true; }, 9000);
  }
  wallet = data;
  const last = wallet.history.find(h => h.amount > 0);
  byId("last-credit").hidden = !last;
  if (last) byId("last-credit").textContent =
    "Oxirgi tushum · +" + money(last.amount) + " · " + last.title + " · " + last.date;
  byId("balance").textContent = money(wallet.balance);
  byId("amount").textContent = money(wallet.balance);
  const goal = byId("goal");
  goal.max = wallet.threshold;
  goal.value = Math.min(wallet.threshold, wallet.balance);
  const due = wallet.threshold - wallet.balance;
  byId("minimum").textContent = due > 0
    ? "Yechish uchun yana " + money(due) + " kerak."
    : "Minimal summa " + money(wallet.threshold);
  byId("withdraw").disabled = due > 0;
  stats("sales", [["Sotuvlar", String(wallet.sold)], ["Kutilmoqda", money(wallet.pending)]]);
  byId("no-sales").hidden = wallet.history.length > 0;
  byId("history").replaceChildren(...wallet.history.map((entry) => {
    const li = node("li", "", "row");
    const name = node("div", entry.title);
    name.append(node("p", entry.date, "muted"));
    li.append(name, node("strong", (entry.amount > 0 ? "+" : "") + money(entry.amount)));
    return li;
  }));
}

let checkingCredits = false;
async function checkCredits() {
  if (checkingCredits || document.hidden || !wallet || (!myReviews.length && page !== "wallet")) return;
  checkingCredits = true;
  try {
    const update = await request("earnings?after=" + wallet.revision);
    if (update.wallet && update.revision > wallet.revision) {
      renderWallet(update.wallet);
      myReviews = update.reviews;
      showReviews();
    }
  } catch {
    // The previous balance remains visible until the next successful check.
  } finally {
    checkingCredits = false;
  }
}
setInterval(checkCredits, 4000);
document.addEventListener("visibilitychange", checkCredits);
window.addEventListener("focus", checkCredits);

const payout = byId("payout");
byId("withdraw").addEventListener("click", () => {
  setError("payout-error");
  byId("payout-label").textContent = money(wallet.balance);
  payout.showModal();
  updateBackButton();
});
byId("confirm-payout").addEventListener("click", async () => {
  const buttons = payout.querySelectorAll("button");
  buttons.forEach((item) => { item.disabled = true; });
  try {
    const result = await request("withdraw", {});
    renderWallet(result.wallet);
    payout.close();
    byId("payout-status").textContent = result.message;
    byId("payout-status").hidden = false;
  } catch (error) {
    setError("payout-error", error);
  } finally {
    buttons.forEach((item) => { item.disabled = false; });
  }
});

function setAmountInput(input) {
  input.maxLength = 12;
  input.addEventListener("input", () => {
    const digits = input.value.replace(/\D/g, "");
    input.value = digits ? format(Number(digits)) : "";
  });
}

function amount(id) {
  const value = Number(byId(id).value.replace(/\D/g, ""));
  if (value > 100000000) throw new Error("Har bir summa 100 000 000 so‘mdan oshmasin.");
  return value;
}

function partySize(id) {
  const n = Number(byId(id).value);
  if (!Number.isInteger(n) || n < 1 || n > 50) throw new Error("Kishi sonini 1 dan 50 gacha kiriting.");
  return n;
}

function renderEstimate(result) {
  const hasCost = result.total != null;
  byId("travellers").textContent = result.people + " kishi uchun taxmin";
  byId("total").textContent = hasCost ? money(result.total) : "Xarajatlar haqida ma’lumot yetarli emas";
  byId("each").textContent = hasCost ? "Bir kishiga o‘rtacha " + money(result.average) : "";
  byId("difference").textContent = result.advice;
  const values = [];
  for (const [kind, label] of Object.entries(expenses)) {
    const cost = result.costs?.[kind];
    if (cost) values.push(node("dt", label), node("dd", money(cost)));
  }
  byId("breakdown").replaceChildren(...values);
  const source = result.sample ? "Namunaviy xarajatlar" : "Mehmonlarning xarajatlari";
  const range = result.min == null || result.max == null ? "" :
    " " + result.people + " kishi uchun " + format(result.min) + " – " + money(result.max) + ".";
  byId("plan-note").textContent = hasCost ? source + " · " + result.count + " ta sharh." + range : "";
  byId("itinerary").replaceChildren(...result.steps.map((text) => node("li", text)));
  byId("route").hidden = !result.mapUrl;
  if (result.mapUrl) byId("route").href = result.mapUrl;
  byId("map-note").textContent = place.sample && result.mapUrl
    ? "Namunaviy joy uchun yo‘l hudud markazigacha ko‘rsatiladi." : "";
  byId("estimate").hidden = false;
}

async function calculate() {
  const submit = byId("plan-form").querySelector("button");
  const locationId = place.id;
  const queryId = ++currentRequest;
  setError("plan-error");
  byId("estimate").hidden = true;
  submit.disabled = true;
  submit.textContent = "Hisoblanmoqda…";
  try {
    const data = await request("plan", { id: locationId, people: partySize("people"), budget: amount("budget") });
    if (currentRequest === queryId) renderEstimate(data);
  } catch (error) {
    if (currentRequest === queryId) setError("plan-error", error);
  } finally {
    submit.disabled = false;
    submit.textContent = "Hisoblash";
  }
}

setAmountInput(byId("budget"));
byId("plan-form").addEventListener("submit", (event) => {
  event.preventDefault();
  calculate();
});
byId("plan-form").addEventListener("input", () => {
  currentRequest++;
  byId("estimate").hidden = true;
});
for (const id of ["open-plan", "plan-report"]) {
  byId(id).addEventListener("click", () => {
    showPage("plan");
    calculate();
  });
}
byId("route").addEventListener("click", (event) => {
  if (telegram?.openLink) {
    event.preventDefault();
    telegram.openLink(event.currentTarget.href);
  }
});

const chatForm = byId("question-form");
async function ask(question) {
  const trimmed = question.trim();
  if (trimmed.length < 2 || !report || chatForm.querySelector("button").disabled) return;
  const controls = document.querySelectorAll("#chat button");
  controls.forEach((b) => { b.disabled = true; });
  const answer = node("p", "Javob tayyorlanmoqda…", "answer");
  byId("messages").append(node("p", trimmed, "question"), answer);
  chatForm.scrollIntoView({ block: "nearest" });
  try {
    const result = await request("chat", { id: place.id, question: trimmed });
    answer.textContent = result.answer;
  } catch (error) {
    answer.textContent = error.message;
  } finally {
    controls.forEach((b) => { b.disabled = false; });
    if (page === "chat") answer.scrollIntoView({ block: "center" });
  }
}

chatForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const input = byId("question");
  if (input.value.trim().length < 2 || chatForm.querySelector("button").disabled) return;
  ask(input.value);
  input.value = "";
});

// A location ticket is all we keep in the draft. Coordinates are requested only on a tap.
function readLocation() {
  return new Promise((resolve, reject) => {
    const fail = () => reject(new Error("Joylashuvni aniqlay olmadik. GPS va joylashuv uchun ruxsatni tekshirib, yana urinib ko‘ring."));
    const browser = () => {
      if (!navigator.geolocation) return fail();
      navigator.geolocation.getCurrentPosition(({ coords }) => {
        resolve({ lat: coords.latitude, lon: coords.longitude, accuracy: coords.accuracy });
      }, fail, { enableHighAccuracy: true, maximumAge: 0, timeout: 20000 });
    };
    const manager = telegram?.isVersionAtLeast?.("8.0") && telegram.LocationManager;
    if (!manager) return browser();
    const read = () => {
      if (!manager.isLocationAvailable) return browser();
      manager.getLocation((point) => {
        if (!point) {
          byId("location-settings").hidden = false;
          return fail();
        }
        resolve({ lat: point.latitude, lon: point.longitude, accuracy: point.horizontal_accuracy ?? null });
      });
    };
    if (manager.isInited) read();
    else manager.init(read);
  });
}

byId("location-settings").addEventListener("click", () => telegram?.LocationManager?.openSettings());
byId("locate").addEventListener("click", async () => {
  const current = draft;
  const trigger = byId("locate");
  const label = trigger.querySelector("span");
  label.textContent = "Aniqlanmoqda…";
  trigger.disabled = true;
  byId("location-settings").hidden = true;
  byId("continue").disabled = true;
  setError("review-error");
  let timeout;
  try {
    const timer = new Promise((_, reject) => {
      timeout = setTimeout(() => reject(new Error("GPS javob bermadi. Joylashuvni qayta ulashing.")), 30000);
    });
    const point = await Promise.race([readLocation(), timer]);
    if (current !== draft || page !== "write") return;
    const data = await request("locate", point);
    if (current !== draft) return;
    Object.assign(draft, { ticket: data.ticket, area: data.area, nearby: data.nearby });
    byId("address").replaceChildren(icon("pin"), node("strong", data.area));
    byId("address").hidden = false;
    byId("match").hidden = false;
    renderMatches();
  } catch (error) {
    if (current === draft) setError("review-error", error);
  } finally {
    clearTimeout(timeout);
    trigger.disabled = false;
    label.textContent = draft.ticket ? "Joylashuvni yangilash" : "Joylashuvni ulashish";
    byId("continue").disabled = false;
  }
});

function displayReward() {
  byId("reward").hidden = !rewards || writingStep !== 0;
  if (!rewards) return;
  const selected = draft.venue;
  const isNew = !selected && byId("name").value.trim().length >= 2;
  const quote = selected?.reward || (isNew
    ? {authors: 1, share: rewards.pool}
    : {authors: 5, share: Math.floor(rewards.pool / 5)});
  byId("reward-label").textContent = selected ? "Taxminiy ulushingiz" : "Hisoblash misoli";
  byId("reward-value").textContent = money(quote.share * purchases);
  byId("reward-example").textContent =
    (quote.authors === 1 ? "Yagona muallif bo‘lsangiz" : "Siz bilan " + quote.authors + " ta muallif bo‘lsa") +
    ", har xariddan sizga " + money(quote.share) + ".";
  byId("reward-note").textContent = "24 soatdan so‘ng sharh hammaga bepul ochiladi. Yechish chegarasi " +
    money(wallet.threshold) + ". Haqiqiy pul o‘tkazilmaydi.";
  byId("reward-confirm").textContent = "24 soat ichida har yangi xariddan taxminan " +
    money(quote.share) + " olishingiz mumkin. Ulush xarid paytidagi mualliflar soniga bog‘liq. Xarid bo‘lmasa, sinov balansiga pul tushmaydi.";
  for (const choice of byId("reward-sales").children) {
    choice.setAttribute("aria-pressed", String(Number(choice.dataset.count) === purchases));
  }
}

for (const n of [1, 5, 10]) {
  const choice = button(n + " xarid", () => { purchases = n; displayReward(); });
  choice.dataset.count = String(n);
  byId("reward-sales").append(choice);
}

function chooseVenue(item) {
  draft.venue = item;
  byId("name").value = item.name;
  renderMatches();
}

function renderMatches() {
  displayReward();
  const search = normalize(byId("name").value);
  const nearby = new Set((draft.nearby || []).map((item) => item.id));
  const selected = draft.venue;
  const list = byId("match-buttons");
  list.replaceChildren();
  byId("new-venue").hidden = Boolean(selected) || search.length < 2;
  byId("continue").hidden = !draft.ticket || search.length < 2;
  if (selected) {
    const far = draft.ticket && !selected.sample && !nearby.has(selected.id);
    byId("matched").textContent = selected.area + " · " + selected.category +
      (selected.sample ? " · Namunaviy manzil" : far ? " · Joydan 500 metr ichida ekaningizni tekshiring." : "");
    const change = button("Boshqa joy tanlash", () => {
      draft.venue = null;
      byId("name").value = "";
      renderMatches();
      byId("name").focus();
    }, "text-link");
    list.append(change);
    return;
  }
  const all = new Map([...(draft.nearby || []), ...places].map((item) => [item.id, item]));
  for (const item of all.values()) {
    if (!normalize([item.name, item.category, item.area].join(" ")).includes(search)) continue;
    const choice = button("", () => chooseVenue(item), "match-item");
    let label = item.area + " · " + item.category;
    if (item.sample) label += " · Namuna";
    else if (nearby.has(item.id)) label += " · Yaqinda";
    const title = node("div", item.name);
    title.append(node("span", label, "stamp"));
    choice.append(icon("pin"), title);
    list.append(choice);
  }
  byId("matched").textContent = search.length < 2
    ? "Ro‘yxatdan tanlang yoki yangi joy nomini yozing."
    : "Ro‘yxatdan tanlamasangiz, yangi manzil qo‘shiladi.";
}

byId("name").addEventListener("input", () => {
  draft.venue = null;
  renderMatches();
});

byId("add-place").addEventListener("click", () => {
  if (!byId("name").value) byId("name").value = byId("search").value.trim().slice(0, 80);
  showPage("write");
});
byId("review-place").addEventListener("click", () => {
  if (!byId("name").value) chooseVenue(place);
  showPage("write");
});

function rate(score) {
  const labels = ["1 dan 5 gacha baho bering", "Juda yomon", "Qoniqarsiz", "O‘rtacha", "Yaxshi", "A’lo"];
  draft.score = score;
  byId("rating-hint").textContent = labels[score];
  [...byId("stars").children].forEach((star, i) => {
    star.classList.toggle("active", i < score);
    star.setAttribute("aria-pressed", String(i + 1 === score));
  });
}

for (let i = 1; i <= 5; i++) {
  const star = button("", () => rate(i));
  star.append(icon("star"));
  star.setAttribute("aria-label", i + " ball");
  byId("stars").append(star);
}
rate(0);
function suggestTopics() {
  const topics = ["Xizmat", "Narx", "Muhit", "Tozalik", "Navbat", "Yo‘l", "Qulaylik", "Taom", "Sifat"];
  pills("topic-options", topics, byId("topic").value, (topic) => { byId("topic").value = topic; });
}
byId("topic").addEventListener("input", suggestTopics);
byId("review-body").addEventListener("input", () => {
  byId("review-length").textContent = byId("review-body").value.trim().length + " / 700";
});

function videoData(file) {
  return new Promise((resolve, reject) => {
    if (file.size > 12 * 1024 * 1024) return reject(new Error("Video hajmi 12 MB dan oshmasin."));
    const reader = new FileReader();
    reader.onerror = () => reject(new Error("Videoni o‘qib bo‘lmadi."));
    reader.onload = () => resolve(reader.result);
    reader.readAsDataURL(file);
  });
}

function showMedia() {
  byId("preview").replaceChildren(...draft.media.map((item, i) => {
    const frame = node("div", "");
    const remove = button("", () => {
      draft.media.splice(i, 1);
      showMedia();
    }, "square");
    remove.setAttribute("aria-label", "Faylni olib tashlash");
    remove.append(icon("close"));
    frame.append(mediaButton(item, i), remove);
    return frame;
  }));
}
byId("add-photo").addEventListener("click", () => byId("attachment").click());
byId("attachment").addEventListener("change", async (event) => {
  const files = [...event.target.files];
  const current = draft;
  const hint = byId("media-hint");
  const initial = hint.textContent;
  event.target.value = "";
  byId("add-photo").disabled = true;
  byId("continue").disabled = true;
  setError("review-error");
  hint.textContent = "Fayllar tayyorlanmoqda…";
  try {
    for (const file of files) {
      if (current !== draft) break;
      if (file.type === "video/mp4") {
        if (draft.media.some((m) => m.kind === "video")) throw new Error("Bitta MP4 video biriktirish mumkin.");
        current.media.push({ kind: "video", data: await videoData(file) });
      } else if (file.type.startsWith("image/")) {
        if (draft.media.filter((m) => m.kind === "photo").length >= 4) throw new Error("4 tagacha surat tanlang.");
        current.media.push({ kind: "photo", data: await smallJpeg(file) });
      } else throw new Error("Surat yoki MP4 formatidagi video tanlang.");
    }
  } catch (error) {
    if (current === draft) setError("review-error", error);
  } finally {
    hint.textContent = initial;
    showMedia();
    byId("add-photo").disabled = false;
    byId("continue").disabled = false;
  }
});

for (const [key, text] of Object.entries(expenses)) {
  const label = node("label", text);
  const input = document.createElement("input");
  input.id = "cost-" + key;
  input.inputMode = "numeric";
  input.placeholder = "0";
  setAmountInput(input);
  label.append(input);
  byId("cost-inputs").append(label);
}

function costs() {
  const people = partySize("party");
  const values = Object.fromEntries(Object.keys(expenses).map((k) => [k, amount("cost-" + k)]));
  const total = Object.values(values).reduce((sum, value) => sum + value, 0);
  return { costs: values, people, total, perPerson: total ? Math.round(total / people) : null };
}

byId("expenses").addEventListener("input", () => {
  const summary = byId("expense-summary");
  try {
    const { total, perPerson } = costs();
    summary.hidden = !total;
    summary.textContent = money(total) + " · Bir kishiga " + money(perPerson);
  } catch (error) {
    summary.hidden = false;
    summary.textContent = error.message;
  }
});

function reviewPayload() {
  if (!draft.requestId) {
    const random = crypto.getRandomValues(new Uint8Array(16));
    draft.requestId = [...random].map((v) => v.toString(16).padStart(2, "0")).join("");
  }
  const { costs: breakdown, people } = costs();
  return {
    ticket: draft.ticket, placeId: draft.venue?.id ?? null,
    name: byId("name").value.trim(), category: draft.venue?.category || byId("category").value.trim(),
    score: draft.score, topic: byId("topic").value.trim(), body: byId("review-body").value.trim(),
    costs: breakdown, people, media: draft.media, requestId: draft.requestId,
  };
}

const stages = ["location", "assessment", "expenses", "confirm"];
function setStep(step) {
  writingStep = step;
  displayReward();
  byId("progress").value = step + 1;
  stages.forEach((id, index) => { byId(id).hidden = index !== step; });
  const next = byId("continue");
  next.hidden = false;
  next.replaceChildren(step === 3 ? "Sharhni e’lon qilish" : "Davom etish", icon(step === 3 ? "tick" : "arrow"));
  setError("review-error");
  if (step === 0) renderMatches();
  if (step === 1) {
    byId("rating-title").textContent = byId("name").value.trim() + " xizmatini baholang";
    suggestTopics();
  }
  if (step === 3) {
    const data = reviewPayload();
    const preview = reviewCard({ ...data, placeName: data.name, date: draft.venue?.area || draft.area,
      perPerson: costs().perPerson, sample: draft.venue?.sample }, true);
    preview.className = "";
    const sum = costs().total;
    preview.append(node("p", data.category + " · " + data.people + " kishi" +
      (sum ? " · Jami " + money(sum) : ""), "stamp"));
    byId("review-summary").replaceChildren(preview);
  }
  if (page === "write") window.scrollTo(0, 0);
}

function clearDraft() {
  purchases = 1;
  draft = { media: [] };
  byId("review-form").reset();
  byId("address").hidden = true;
  byId("location-settings").hidden = true;
  byId("match").hidden = true;
  byId("locate").querySelector("span").textContent = "Joylashuvni ulashish";
  byId("review-length").textContent = "8–700 ta belgi";
  byId("expense-summary").hidden = true;
  byId("review-summary").replaceChildren();
  showMedia();
  rate(0);
  setStep(0);
}

byId("discard").addEventListener("click", () => {
  clearDraft();
  back();
});
byId("edit").addEventListener("click", () => setStep(0));
byId("review-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (submitting || byId("continue").disabled) return;
  setError("review-error");
  try {
    if (writingStep === 0) {
      if (!draft.ticket) throw new Error("Avval joylashuvingizni ulashing.");
      if (byId("name").value.trim().length < 2) throw new Error("Joyning to‘liq nomini yozing.");
      if (!draft.venue && byId("category").value.trim().length < 2) throw new Error("Yangi joyning xizmat turini yozing.");
    }
    if (writingStep === 1) {
      if (!draft.score) throw new Error("Baho bering.");
      if (byId("topic").value.trim().length < 2) throw new Error("Mavzuni tanlang yoki yozing.");
      if (byId("review-body").value.trim().length < 8) throw new Error("Kuzatuvingizni kamida 8 ta belgi bilan yozing.");
    }
    if (writingStep === 2) costs();
    if (writingStep !== 3) return setStep(writingStep + 1);
    submitting = true;
    for (const id of ["edit", "discard", "continue"]) byId(id).disabled = true;
    byId("continue").textContent = "Saqlanmoqda…";
    const session = await request("reviews", reviewPayload());
    clearDraft();
    renderSession(session);
    historyStack = [];
    showPage("mine", true);
    byId("review-saved").textContent = "Sharhingiz e’lon qilindi. 24 soat davomida xaridlardan ulush olasiz. Keyin sharh hammaga bepul ochiladi.";
    byId("review-saved").hidden = false;
  } catch (error) {
    setError("review-error", error);
    if (writingStep === 3) byId("continue").textContent = "Qayta yuborish";
  } finally {
    if (submitting) {
      submitting = false;
      for (const id of ["edit", "discard", "continue"]) byId(id).disabled = false;
    }
  }
});

let refreshId = 0;
function renderSession(data) {
  if (!data.ready) {
    notice(new Error("Ilovani Telegramdagi RealGo botining menyusidan oching."));
    return;
  }
  places = data.places;
  if (!wallet || data.wallet.revision >= wallet.revision) myReviews = data.reviews;
  renderWallet(data.wallet);
  rewards = data.rewards;
  if (rewards) {
    byId("earn-link-text").textContent = "Har xariddan " + money(rewards.pool) + "gacha · Sinov";
    byId("reward-rules").replaceChildren(...rewards.rules.map(text => node("li", text)));
    displayReward();
  }
  showReviews();
  const types = [...new Set(places.map((item) => item.category))];
  if (!types.includes(category)) category = "";
  pills("categories", ["", ...types], category, (value) => {
    category = value;
    renderPlaces();
  });
  byId("type-list").replaceChildren(...types.map((text) => node("option", text)));
  renderPlaces();
  refreshId++;
}

async function refresh() {
  const token = ++refreshId;
  byId("retry").disabled = true;
  byId("notice").hidden = true;
  try {
    const data = await request("session");
    if (token === refreshId) renderSession(data);
  } catch (error) {
    if (token === refreshId) notice(error);
  } finally {
    byId("retry").disabled = false;
  }
}

byId("retry").addEventListener("click", refresh);
setStep(0);
refresh().then(() => {
  const pid = Number(new URLSearchParams(location.search).get("place"));
  if (page === "explore" && places.some(p => p.id === pid)) openPlace(pid, byId("retry"));
});
