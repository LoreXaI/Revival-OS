"use strict";

(() => {
  const tabSessionKey = "revival.native-session";

  function tabSession() {
    try {
      return sessionStorage.getItem(tabSessionKey) ?? "";
    } catch {
      return null;
    }
  }

  function setTabSession(principal) {
    try {
      if (principal) sessionStorage.setItem(tabSessionKey, principal);
      else sessionStorage.removeItem(tabSessionKey);
    } catch {
      // The HttpOnly session cookie still works when browser storage is blocked.
    }
  }

  function principalOf(session) {
    return (session.administrator === false ? "files:" : "admin:") + session.username;
  }

  async function sessionRequest(action, data) {
    const options = { credentials: "same-origin", cache: "no-store", redirect: "error" };
    if (action) {
      options.method = "POST";
      options.headers = { "Content-Type": "application/json", "X-Revival-Admin": "1" };
      options.body = JSON.stringify(data);
    }
    const response = await fetch(action ? `/api/session?action=${action}` : "/api/session", options);
    if (!response.ok) throw new Error(String(response.status));
    const session = await response.json();
    if (typeof session.authenticated !== "boolean") throw new Error("invalid");
    return session;
  }

  function errorMessage(error, denied) {
    if (error.message === "401" || error.message === "403") return denied;
    if (error.message === "429") return "Troppi tentativi. Riprova più tardi.";
    return "Il servizio di accesso non risponde.";
  }

  const login = document.querySelector("#login-form");
  if (login) {
    const fields = document.querySelector("#login-fields");
    const report = document.querySelector("#login-report");
    if (new URLSearchParams(location.search).get("expired") === "1")
      report.textContent = "La sessione è terminata. Accedi di nuovo per continuare.";
    login.addEventListener("submit", async (event) => {
      event.preventDefault();
      if (fields.disabled) return;
      const values = new FormData(login);
      fields.disabled = true;
      report.textContent = "";
      try {
        const session = await sessionRequest("login", {
          username: values.get("username"),
          password: values.get("password"),
        });
        if (!session.authenticated) throw new Error("401");
        setTabSession(principalOf(session));
        window.location.replace("/" + (session.administrator === false ? "#files" : window.location.hash));
      } catch (error) {
        report.textContent = errorMessage(error, "Credenziali non valide.");
      } finally {
        login.elements.password.value = "";
        fields.disabled = false;
      }
    });
    fields.disabled = false;
    return;
  }

  const actions = document.querySelector("#native-session-actions");
  if (!actions) return;
  const dialog = document.querySelector("#native-password-dialog");
  const form = document.querySelector("#native-password-form");
  const report = document.querySelector("#native-session-report");
  const passwordReport = document.querySelector("#native-password-report");
  const logout = document.querySelector("#native-logout");

  let checking = false;
  let redirecting = false;
  let previousPrincipal;

  function showLogin(expired, hash = "") {
    redirecting = true;
    setTabSession("");
    window.location.replace("/login.html" + (expired ? "?expired=1" : "") + hash);
  }

  async function checkSession() {
    if (checking || redirecting || document.hidden) return;
    checking = true;
    try {
      const session = await sessionRequest();
      const tab = tabSession();
      const principal = principalOf(session);
      if (!session.authenticated || (tab !== null && tab !== principal) ||
          (previousPrincipal && previousPrincipal !== principal)) {
        showLogin(Boolean(!session.authenticated && (tab || previousPrincipal)), window.location.hash);
        return;
      }
      previousPrincipal = principal;
      document.querySelector("#native-session-user").textContent = session.username || "";
      document.querySelector("#native-session-warning").hidden = session.default_password !== true;
      document.querySelector("#native-password-open").hidden = session.administrator === false;
      window.revivalDashboard?.setFileRole?.(session.administrator === false);
      if (actions.hidden) {
        actions.hidden = false;
        if (session.administrator !== false) window.revivalDashboard?.enablePackageManager?.();
      }
    } catch {
      // A transport error or a listener without native login cannot confirm expiry.
    } finally {
      checking = false;
    }
  }

  window.addEventListener("revival-session-check", checkSession);
  document.addEventListener("visibilitychange", checkSession);
  window.addEventListener("pageshow", event => {
    if (event.persisted) checkSession();
  });
  checkSession();

  logout.addEventListener("click", async () => {
    logout.disabled = true;
    try {
      await sessionRequest("logout", {});
      showLogin(false);
    } catch (error) {
      report.textContent = errorMessage(error, "Sessione scaduta. Accedi di nuovo.");
      if (error.message === "401") checkSession();
      logout.disabled = false;
    }
  });
  document.querySelector("#native-password-open").addEventListener("click", () => dialog.showModal());
  document.querySelector("#native-password-cancel").addEventListener("click", () => dialog.close());
  dialog.addEventListener("close", () => { form.reset(); passwordReport.textContent = ""; });
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const submit = form.querySelector('button[type="submit"]');
    if (submit.disabled) return;
    const values = new FormData(form);
    if (values.get("new_password") !== values.get("confirm_password")) {
      passwordReport.textContent = "Le nuove password non coincidono.";
      return;
    }
    submit.disabled = true;
    passwordReport.textContent = "";
    try {
      await sessionRequest("password", {
        current_password: values.get("current_password"),
        new_password: values.get("new_password"),
      });
      showLogin(false);
    } catch (error) {
      passwordReport.textContent = errorMessage(error, "La password corrente non è valida.");
      if (error.message === "401") checkSession();
    } finally {
      form.reset();
      submit.disabled = false;
    }
  });
})();
