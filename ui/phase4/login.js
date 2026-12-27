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

  async function sessionRequest(action, data, signal) {
    const options = { credentials: "same-origin", cache: "no-store", redirect: "error", signal };
    if (action) {
      options.method = "POST";
      options.headers = { "Content-Type": "application/json", "X-Revival-Admin": "1" };
      options.body = JSON.stringify(data);
    }
    const response = await fetch(action ? `/api/session?action=${action}` : "/api/session", options);
    if (!response.ok) {
      const error = new Error(String(response.status));
      error.status = response.status;
      throw error;
    }
    const session = await response.json();
    signal?.throwIfAborted();
    if (typeof session.authenticated !== "boolean" ||
        (session.authenticated && (typeof session.username !== "string" || !session.username ||
          typeof session.administrator !== "boolean"))) throw new Error("invalid");
    return session;
  }

  function errorMessage(error, denied) {
    if (error.message === "401" || error.message === "403") return denied;
    if (error.message === "429") return "Troppi tentativi. Riprova più tardi.";
    return "Il servizio di accesso non risponde.";
  }

  const login = document.querySelector("#login-form");
  if (login) {
    let theme = "dark";
    try { if (localStorage.getItem("revival-theme") === "light") theme = "light"; }
    catch { /* The login remains usable when browser storage is blocked. */ }
    document.body.dataset.theme = theme;
    document.documentElement.dataset.revivalTheme = theme;
    const fields = document.querySelector("#login-fields");
    const report = document.querySelector("#login-report");
    const notice = new URLSearchParams(location.search);
    if (notice.get("expired") === "1")
      report.textContent = "La sessione è terminata. Accedi di nuovo per continuare.";
    else if (notice.get("changed") === "1")
      report.textContent = "La sessione è cambiata. Accedi di nuovo per continuare.";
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
  const dashboard = window.revivalDashboard;
  if (!actions || document.body.dataset.dashboardListener === "loopback") return;
  const dialog = document.querySelector("#native-password-dialog");
  const form = document.querySelector("#native-password-form");
  const report = document.querySelector("#native-session-report");
  const passwordReport = document.querySelector("#native-password-report");
  const logout = document.querySelector("#native-logout");
  const checkMessage = document.querySelector("#session-check-message");
  const retryCheck = document.querySelector("#session-check-retry");

  let checking;
  let retry;
  let changing = false;
  let redirecting = false;
  let certificateListener = false;
  let previousPrincipal;
  const unavailable = "Il servizio di accesso non risponde. Nuovo tentativo in attesa.";

  function showLogin(reason = "", hash = "") {
    redirecting = true;
    clearTimeout(retry);
    checking?.abort();
    dashboard.endSession();
    setTabSession("");
    window.location.replace("/login.html" + (reason ? "?" + reason + "=1" : "") + hash);
  }

  async function checkSession() {
    if (checking || changing || redirecting || certificateListener || document.hidden) return;
    clearTimeout(retry);
    const request = new AbortController();
    const signal = AbortSignal.any([request.signal, AbortSignal.timeout(7000)]);
    checking = request;
    if (document.activeElement === retryCheck) document.querySelector("#session-check-heading").focus();
    retryCheck.hidden = true;
    if (checkMessage.textContent !== "Verifica dell’accesso…") checkMessage.textContent = "Verifica dell’accesso…";
    dashboard.pauseSession();
    try {
      const session = await sessionRequest(undefined, undefined, signal).catch(error => {
        // The certificate listener has no session endpoint.
        if (error.status === 404 && !previousPrincipal) return null;
        throw error;
      });
      if (session === null) {
        await dashboard.setSession("certificate", request.signal);
        certificateListener = true;
        return;
      }
      const tab = tabSession();
      const principal = session.authenticated ? principalOf(session) : "";
      if (!session.authenticated) {
        showLogin(tab || previousPrincipal ? "expired" : "", window.location.hash);
        return;
      }
      if ((tab !== null && tab !== principal) || (previousPrincipal && previousPrincipal !== principal)) {
        showLogin(tab || previousPrincipal ? "changed" : "", window.location.hash);
        return;
      }
      previousPrincipal = principal;
      document.querySelector("#native-session-user").textContent = session.username || "";
      document.querySelector("#native-session-warning").hidden = session.default_password !== true;
      document.querySelector("#native-password-open").hidden = session.administrator === false;
      await dashboard.setSession(session.administrator ? "native" : "files", request.signal);
      if (!request.signal.aborted) actions.hidden = false;
    } catch (error) {
      if (request.signal.aborted) return;
      if (error.status === 401) {
        showLogin(tabSession() || previousPrincipal ? "expired" : "", window.location.hash);
      } else {
        checkMessage.textContent = unavailable;
        retryCheck.hidden = false;
        if (!document.hidden) retry = setTimeout(checkSession, 15_000);
      }
    } finally {
      if (checking === request) checking = undefined;
    }
  }

  window.addEventListener("revival-session-check", checkSession);
  retryCheck.addEventListener("click", checkSession);
  function suspendSession() {
    if (certificateListener || redirecting) return;
    clearTimeout(retry);
    checking?.abort();
    checking = undefined;
    dashboard.pauseSession();
  }
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) suspendSession();
    else checkSession();
  });
  window.addEventListener("pagehide", suspendSession);
  window.addEventListener("pageshow", event => {
    if (event.persisted) checkSession();
  });
  checkSession();

  function changeSession() {
    changing = true;
    clearTimeout(retry);
    checking?.abort();
    checking = undefined;
    dashboard.pauseSession({cover: false});
  }

  logout.addEventListener("click", async () => {
    if (changing) return;
    changeSession();
    logout.disabled = true;
    try {
      await sessionRequest("logout", {});
      showLogin();
    } catch (error) {
      report.textContent = errorMessage(error, "Sessione scaduta. Accedi di nuovo.");
    } finally {
      changing = false;
      if (!redirecting) {
        logout.disabled = false;
        checkSession();
      }
    }
  });
  document.querySelector("#native-password-open").addEventListener("click", () => dialog.showModal());
  document.querySelector("#native-password-cancel").addEventListener("click", () => dialog.close());
  dialog.addEventListener("close", () => { form.reset(); passwordReport.textContent = ""; });
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const submit = form.querySelector('button[type="submit"]');
    if (submit.disabled || changing) return;
    const values = new FormData(form);
    if (values.get("new_password") !== values.get("confirm_password")) {
      passwordReport.textContent = "Le nuove password non coincidono.";
      return;
    }
    changeSession();
    submit.disabled = true;
    passwordReport.textContent = "";
    try {
      await sessionRequest("password", {
        current_password: values.get("current_password"),
        new_password: values.get("new_password"),
      });
      showLogin();
    } catch (error) {
      passwordReport.textContent = errorMessage(error, "La password corrente non è valida.");
    } finally {
      form.reset();
      submit.disabled = false;
      changing = false;
      if (!redirecting) checkSession();
    }
  });
})();
