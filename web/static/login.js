import { api } from "./api.js";

const form = document.getElementById("login");
const message = document.getElementById("message");

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  message.textContent = "";
  try {
    const { role } = await api("/auth/login", Object.fromEntries(new FormData(form)));
    if (role === "hospital") {
      location.href = "/hospital";
    } else {
      message.textContent = `You are logged in as ${role}, but the ${role} page is not ready yet. Hospitals can use the website now.`;
    }
  } catch (error) {
    message.textContent = error.message;
  }
});
