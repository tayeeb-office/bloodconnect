import { api } from "./api.js";

const byId = (id) => document.getElementById(id);
const DATE = new Intl.DateTimeFormat("en-GB", { day: "2-digit", month: "short", year: "numeric", timeZone: "UTC" });
const STATUS = {
  open: "Open", matched: "Matched", fulfilled: "Fulfilled", cancelled: "Cancelled",
  proposed: "Waiting for donor", accepted: "Accepted", donated: "Donated", unmatched: "Unmatched",
};

function capital(word) {
  return word[0].toUpperCase() + word.slice(1);
}

// textContent only: names and areas come from users.
function cell(content, className = "", span = 1) {
  const td = document.createElement("td");
  td.append(content ?? "");
  td.className = className;
  td.colSpan = span;
  return td;
}

function tag(text, kind) {
  const span = document.createElement("span");
  span.className = "tag " + kind;
  span.textContent = text;
  return span;
}

function button(text, action, className = "") {
  const element = document.createElement("button");
  element.textContent = text;
  element.className = className;
  element.addEventListener("click", () => action(element));
  return element;
}

function toLogin(error) {
  if (error.status !== 401) return false;
  location.href = "/";
  return true;
}

function requestRow(r) {
  const row = document.createElement("tr");
  const partly = r.status === "partly_matched";
  const actions = document.createElement("div");
  actions.className = "actions";
  actions.append(button("View", () => view(r.request_id), "plain"));
  if (r.status === "open" || partly) {
    actions.append(button("Find donors", (element) => findDonors(r.request_id, element)));
  }
  row.append(
    cell(r.request_id), cell(`${r.units} × ${r.blood_group}`), cell(capital(r.urgency)),
    cell(DATE.format(new Date(r.needed_date))),
    cell(tag(partly ? `${r.matched} of ${r.units} matched` : STATUS[r.status], partly ? "partly_matched" : r.status)),
    cell(actions),
  );
  return row;
}

async function loadRequests() {
  const requests = await api("/requests");
  byId("requests").replaceChildren(...requests.map(requestRow));
  byId("no-requests").hidden = requests.length > 0;
}

function unitRow(line) {
  const row = document.createElement("tr");
  const status = cell(tag(STATUS[line.status], line.status));
  if (line.status === "unmatched") {
    row.append(cell(line.unit_no), cell(line.reason ? "No donor found: " + line.reason : "No donor yet", "", 6), status);
    return row;
  }
  row.append(
    cell(line.unit_no), cell(line.donor), cell(line.blood_group), cell(line.area), cell(line.phone, "nowrap"),
    cell(`${Math.round(line.travel_minutes)} min`, "nowrap"), cell(line.willingness.toFixed(2)), status,
  );
  return row;
}

function showResult(request, message) {
  byId("result-title").textContent = `Match result: ${request.request_id} (${request.units} × ${request.blood_group})`;
  byId("result-message").textContent = message;
  byId("units").replaceChildren(...request.result.map(unitRow));
  byId("result").hidden = false;
  byId("result").scrollIntoView({ block: "nearest" });
}

function showError(error) {
  if (toLogin(error)) return;
  byId("form-message").textContent = error.message;
}

async function view(id) {
  try {
    showResult(await api(`/requests/${id}`), "");
  } catch (error) {
    showError(error);
  }
}

async function findDonors(id, element) {
  element.disabled = true;
  element.textContent = "Searching…";
  byId("form-message").textContent = "";
  try {
    const request = await api(`/requests/${id}/match`, {});
    const matched = request.result.filter((line) => line.status !== "unmatched").length;
    showResult(request, `${matched} of ${request.units} units have a donor.`);
  } catch (error) {
    showError(error);
  }
  await loadRequests().catch(showError);
}

byId("new-request").addEventListener("submit", async (event) => {
  event.preventDefault();
  byId("form-message").textContent = "";
  const values = Object.fromEntries(new FormData(event.target));
  try {
    await api("/requests", { ...values, units: Number(values.units) });
    await loadRequests();
  } catch (error) {
    showError(error);
  }
});

byId("logout").addEventListener("click", async () => {
  await api("/auth/logout", {}).catch(() => {});
  location.href = "/";
});

async function start() {
  const now = new Date();
  const today = new Date(now - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
  const field = document.querySelector("[name=needed_date]");
  field.min = field.value = today;
  try {
    const me = await api("/me");
    if (me.role !== "hospital") return void (location.href = "/");
    byId("hospital").textContent = me.hospital;
    await loadRequests();
  } catch (error) {
    showError(error);
  }
}

start();
