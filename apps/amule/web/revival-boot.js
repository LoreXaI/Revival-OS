try {
  if (localStorage.getItem("revival-theme") === "dark") document.documentElement.dataset.theme = "dark";
} catch { /* Browser storage is optional. */ }

const status = document.getElementById("amule-start-status");
const placeholder = status.parentElement;
let failed = false;

function showFailure() {
  failed = true;
  placeholder.classList.replace("placeholder-loading", "placeholder-error");
  status.textContent = "Impossibile caricare aMule.";
}

placeholder.classList.replace("placeholder-error", "placeholder-loading");
status.textContent = "Caricamento…";
const timeout = setTimeout(showFailure, 12000);
import("./app.js").then(({ startApp }) => {
  if (!failed) startApp();
}).catch(showFailure).finally(() => clearTimeout(timeout));
