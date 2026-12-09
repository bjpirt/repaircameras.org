// The Process Files button on the table page: starts `process` on the server and
// shows what it's doing — the latest status line above the scrolling log. The
// run belongs to the server, not the page: reload or close the tab and it keeps
// going, and opening the page again picks the log back up.

"use strict";

const POLL_MS = 1000;
let processLines = 0, processTimer = null, wasRunning = false;

const el = (id) => document.getElementById(id);

async function startProcess() {
  if (wasRunning) {                       // a run is going: the button just shows it
    el("process").hidden = false;
    return;
  }
  try {
    showProcess(await api("/api/process", {}), true);
  } catch (e) {
    el("process").hidden = false;
    el("process-result").textContent = "Couldn't start: " + e.message;
    el("process-result").className = "failed";
    return;
  }
  schedulePoll();
}

async function stopProcess() {
  showProcess(await api("/api/process/stop", {}));
}

async function poll() {
  let job;
  try {
    job = await api(`/api/process?since=${processLines}`);
  } catch (e) {
    el("process-status").textContent = "Lost contact with the app: " + e.message;
    schedulePoll();
    return;
  }
  showProcess(job);
  if (job.running) schedulePoll();
}

function schedulePoll() {
  clearTimeout(processTimer);
  processTimer = setTimeout(poll, POLL_MS);
}

function showProcess(job, fresh = false) {
  const log = el("process-log");
  if (fresh) {
    log.textContent = "";
    processLines = 0;
  }
  const atBottom = log.scrollHeight - log.scrollTop - log.clientHeight < 40;
  if (job.log.length) log.textContent += job.log.join("\n") + "\n";
  processLines = job.lines;
  if (atBottom) log.scrollTop = log.scrollHeight;

  if (fresh) el("process").hidden = false;
  el("process-start").textContent = job.running ? "Show progress" : "Process files";
  el("process-stop").hidden = !job.running;
  el("process-stop").disabled = job.stopping;
  const status = job.status.text || (job.running ? "Starting…" : "");
  el("process-status").textContent = job.stopping ? `Stopping… (${status})` : status;

  const result = el("process-result");
  if (job.running) {
    result.textContent = "";
    result.className = "muted";
  } else if (job.returncode !== null) {
    const ok = job.returncode === 0;
    result.textContent = ok ? "Finished." : `Stopped (exit ${job.returncode}).`;
    result.className = ok ? "ok" : "failed";
  }
  // A run that just ended has changed States: show the table as it is now.
  if (wasRunning && !job.running) reloadRows();
  wasRunning = job.running;
}

async function reloadRows() {
  allRows = await api("/api/rows");
  render();
}

async function initProcess() {
  el("process-start").addEventListener("click", startProcess);
  el("process-stop").addEventListener("click", stopProcess);
  el("process-close").addEventListener("click", () => { el("process").hidden = true; });
  const job = await api("/api/process?since=0");
  if (job.started) {
    showProcess(job, true);
    el("process").hidden = !job.running;
    if (job.running) schedulePoll();
  }
}

initProcess();
