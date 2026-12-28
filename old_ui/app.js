import { apiGet, apiPost, onCommandsLogged } from "./api.js";

const state = {
  mode: "beginner",
  currentStep: 1,
  folderPath: "",
  extraTemplates: new Set(),
  lastScan: null,
};

// Elements
const workspaceGrid = document.getElementById("workspace-grid");
const stepper = document.getElementById("wizard-stepper");
const proShortcutsBar = document.getElementById("pro-shortcuts-bar");
const btnModeBeginner = document.getElementById("btn-mode-beginner");
const btnModePro = document.getElementById("btn-mode-pro");

const commandLogEl = document.getElementById("command-log");
const btnClearLog = document.getElementById("btn-clear-log");

// Command Log
onCommandsLogged((commands) => {
  const empty = commandLogEl.querySelector(".log-empty");
  if (empty) empty.remove();
  for (const cmd of commands) {
    const div = document.createElement("div");
    div.className = "log-entry";
    div.textContent = `$ ${cmd}`;
    commandLogEl.appendChild(div);
  }
  commandLogEl.scrollTop = commandLogEl.scrollHeight;
});

btnClearLog.addEventListener("click", () => {
  commandLogEl.innerHTML = '<div class="log-empty">Commands executed by Git Helper will appear here.</div>';
});

// Mode & Wizard Navigation
function setMode(mode) {
  state.mode = mode;
  try {
    localStorage.setItem("git_helper_mode", mode);
  } catch (_) {}
  if (mode === "beginner") {
    workspaceGrid.classList.remove("pro-mode");
    workspaceGrid.classList.add("beginner-mode");
    stepper.classList.remove("hidden");
    proShortcutsBar.classList.add("hidden");
    btnModeBeginner.classList.add("active");
    btnModePro.classList.remove("active");
    goToStep(state.currentStep);
  } else {
    workspaceGrid.classList.remove("beginner-mode");
    workspaceGrid.classList.add("pro-mode");
    stepper.classList.add("hidden");
    proShortcutsBar.classList.remove("hidden");
    btnModePro.classList.add("active");
    btnModeBeginner.classList.remove("active");
  }
}

function goToStep(stepNum) {
  state.currentStep = Number(stepNum);
  document.querySelectorAll(".step-pill").forEach((pill) => {
    pill.classList.toggle("active", Number(pill.dataset.step) === state.currentStep);
  });
  document.querySelectorAll("#workspace-grid .card").forEach((card) => {
    card.classList.toggle("active-step", Number(card.dataset.step) === state.currentStep);
  });
}

btnModeBeginner.addEventListener("click", () => setMode("beginner"));
btnModePro.addEventListener("click", () => setMode("pro"));
document.querySelectorAll(".step-pill").forEach((pill) => {
  pill.addEventListener("click", () => goToStep(pill.dataset.step));
});
document.querySelectorAll(".next-step-btn").forEach((btn) => {
  btn.addEventListener("click", () => goToStep(btn.dataset.next));
});
document.querySelectorAll(".prev-step-btn").forEach((btn) => {
  btn.addEventListener("click", () => goToStep(btn.dataset.prev));
});

// 1. Setup Check
const setupStatusList = document.getElementById("setup-status-list");
const setupIssuesEl = document.getElementById("setup-issues");
const identityForm = document.getElementById("identity-form");
const gitNameInput = document.getElementById("git-name-input");
const gitEmailInput = document.getElementById("git-email-input");

async function runSetupCheck() {
  setupStatusList.innerHTML = '<div class="status-item">Checking environment...</div>';
  const { data } = await apiGet("/api/setup");

  const items = [
    {
      label: "Git",
      ok: data.git.installed,
      text: data.git.installed ? data.git.version : "Not installed",
    },
    {
      label: "GitHub CLI (gh)",
      ok: data.gh.installed,
      text: data.gh.installed ? data.gh.version : "Not installed",
    },
    {
      label: "GitHub Login",
      ok: data.gh.logged_in,
      text: data.gh.logged_in ? `Signed in${data.gh.user ? " as " + data.gh.user : ""}` : "Not signed in",
    },
    {
      label: "Git Identity",
      ok: Boolean(data.identity.name && data.identity.email),
      text: data.identity.name && data.identity.email ? `${data.identity.name} <${data.identity.email}>` : "Missing name or email",
    },
  ];

  setupStatusList.innerHTML = items
    .map(
      (it) => `
      <div class="status-item">
        <span class="badge ${it.ok ? "badge-ok" : "badge-err"}">${it.ok ? "OK" : "Action Needed"}</span>
        <div><strong>${it.label}</strong></div>
        <div>${escapeHtml(it.text)}</div>
      </div>`
    )
    .join("");

  if (data.identity.name) gitNameInput.value = data.identity.name;
  if (data.identity.email) gitEmailInput.value = data.identity.email;

  if (data.issues && data.issues.length > 0) {
    setupIssuesEl.classList.remove("hidden");
    setupIssuesEl.innerHTML = data.issues
      .map((issue) => {
        let fixHtml = "";
        if (issue.fix.windows) {
          fixHtml = `<ul>
            <li><strong>Windows:</strong> ${escapeHtml(issue.fix.windows)}</li>
            <li><strong>macOS:</strong> ${escapeHtml(issue.fix.macos)}</li>
            <li><strong>Linux:</strong> ${escapeHtml(issue.fix.linux)}</li>
          </ul>`;
        } else if (issue.fix.command) {
          fixHtml = `<p>${escapeHtml(issue.fix.instructions)}</p><p>Command: <code>${escapeHtml(issue.fix.command)}</code></p>`;
        } else {
          fixHtml = `<p>${escapeHtml(issue.fix.instructions || "")}</p>`;
        }
        return `<div class="alert alert-warning"><strong>${escapeHtml(issue.title)}</strong>${fixHtml}</div>`;
      })
      .join("");
  } else {
    setupIssuesEl.classList.add("hidden");
    setupIssuesEl.innerHTML = "";
  }

  // Always show identity form if missing or let user edit
  if (!data.identity.name || !data.identity.email) {
    identityForm.classList.remove("hidden");
  } else {
    identityForm.classList.add("hidden");
  }
}

document.getElementById("btn-refresh-setup").addEventListener("click", runSetupCheck);

identityForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const { ok, data } = await apiPost("/api/setup/identity", {
    name: gitNameInput.value,
    email: gitEmailInput.value,
  });
  if (!ok) {
    alert(data.error || "Failed to save Git identity.");
    return;
  }
  await runSetupCheck();
});

// 2. Folder Picker & Inspection
const folderInput = document.getElementById("folder-path-input");
const folderStateBox = document.getElementById("folder-state-box");
const repoNameInput = document.getElementById("repo-name-input");

document.getElementById("btn-browse-folder").addEventListener("click", async () => {
  const { ok, data } = await apiPost("/api/folder/pick", {});
  if (!ok) {
    folderStateBox.classList.remove("hidden");
    folderStateBox.innerHTML = `<div class="alert alert-warning">${escapeHtml(data.error)}</div>`;
    return;
  }
  if (!data.cancelled && data.path) {
    folderInput.value = data.path;
    await inspectSelectedFolder();
  }
});

document.getElementById("btn-inspect-folder").addEventListener("click", inspectSelectedFolder);

async function inspectSelectedFolder() {
  const pathVal = folderInput.value.trim();
  if (!pathVal) return;

  const { ok, data } = await apiPost("/api/folder/inspect", { path: pathVal });
  folderStateBox.classList.remove("hidden");

  if (!ok) {
    folderStateBox.innerHTML = `<div class="alert alert-danger">${escapeHtml(data.error)}</div>`;
    return;
  }

  state.folderPath = data.path;
  if (!repoNameInput.value.trim() && data.suggested_repo_name) {
    repoNameInput.value = data.suggested_repo_name;
  }

  let html = `<div class="alert alert-success">Selected folder: <code>${escapeHtml(data.path)}</code></div>`;
  if (data.has_remote) {
    html += `<div class="alert alert-warning">
      <strong>Existing Git repository &amp; remote detected.</strong><br/>
      Remote(s): ${data.remotes.map((r) => `<code>${escapeHtml(r.name)}: ${escapeHtml(r.url)}</code>`).join(", ")}<br/>
      Git Helper will never overwrite an existing repository or remote.
    </div>`;
  } else if (data.has_git) {
    html += `<div class="alert alert-warning">
      <strong>Existing <code>.git</code> folder detected</strong> (branch: <code>${escapeHtml(data.current_branch || "none")}</code>, commits: ${data.has_commits ? "yes" : "none"}).
      Existing history will never be overwritten.
    </div>`;
  } else {
    html += `<p>No <code>.git</code> folder yet — ready to initialize a new repository.</p>`;
  }

  folderStateBox.innerHTML = html;
  await refreshGitignorePreview();
}

// 3. .gitignore Builder
const gitignoreQuery = document.getElementById("gitignore-query");
const gitignoreDetected = document.getElementById("gitignore-detected");
const gitignoreTemplatesBar = document.getElementById("gitignore-templates-bar");
const gitignoreTrackedWarning = document.getElementById("gitignore-tracked-warning");
const gitignorePreview = document.getElementById("gitignore-preview");
const gitignoreSaveMsg = document.getElementById("gitignore-save-msg");

let previewDebounce = null;
gitignoreQuery.addEventListener("input", () => {
  clearTimeout(previewDebounce);
  previewDebounce = setTimeout(refreshGitignorePreview, 250);
});

document.getElementById("btn-preview-gitignore").addEventListener("click", refreshGitignorePreview);

async function refreshGitignorePreview() {
  if (!state.folderPath) return;
  const { ok, data } = await apiPost("/api/gitignore/preview", {
    path: state.folderPath,
    query: gitignoreQuery.value,
    extra_templates: Array.from(state.extraTemplates),
  });
  if (!ok) return;

  if (data.detected && data.detected.length > 0) {
    gitignoreDetected.innerHTML =
      `<span class="subtitle">Detected:</span> ` +
      data.detected
        .map(
          (d) =>
            `<button type="button" class="chip ${state.extraTemplates.has(d.template) ? "selected" : ""}" data-tpl="${escapeHtml(d.template)}" title="${escapeHtml(d.reason)}">+ ${escapeHtml(d.template)} (${escapeHtml(d.reason)})</button>`
        )
        .join("");
  } else {
    gitignoreDetected.innerHTML = "";
  }

  gitignoreTemplatesBar.innerHTML =
    `<span class="subtitle">Templates:</span> ` +
    data.available_templates
      .map(
        (t) =>
          `<button type="button" class="chip ${state.extraTemplates.has(t.key) || data.matched_templates.includes(t.key) ? "selected" : ""}" data-tpl="${escapeHtml(t.key)}">${escapeHtml(t.label)}</button>`
      )
      .join("");

  document.querySelectorAll("#panel-gitignore .chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      const tpl = chip.dataset.tpl;
      if (state.extraTemplates.has(tpl)) state.extraTemplates.delete(tpl);
      else state.extraTemplates.add(tpl);
      refreshGitignorePreview();
    });
  });

  if (data.tracked_warnings && data.tracked_warnings.length > 0) {
    gitignoreTrackedWarning.classList.remove("hidden");
    gitignoreTrackedWarning.innerHTML = `<strong>Warning:</strong> These files are already tracked by Git, so adding them to <code>.gitignore</code> won't untrack them automatically: <code>${data.tracked_warnings.map(escapeHtml).join(", ")}</code>`;
  } else {
    gitignoreTrackedWarning.classList.add("hidden");
  }

  gitignorePreview.value = data.preview || "";
}

document.getElementById("btn-apply-gitignore").addEventListener("click", async () => {
  if (!state.folderPath) {
    gitignoreSaveMsg.textContent = "Please select a folder first.";
    return;
  }
  const { ok, data } = await apiPost("/api/gitignore/apply", {
    path: state.folderPath,
    content: gitignorePreview.value,
  });
  if (!ok) {
    gitignoreSaveMsg.innerHTML = `<span class="alert alert-danger">${escapeHtml(data.error)}</span>`;
    return;
  }
  gitignoreSaveMsg.innerHTML = `<span class="badge badge-ok">Saved</span> <code>${escapeHtml(data.path)}</code>`;
});

// 4. Safety Scan & Create Repository
const branchInput = document.getElementById("branch-name-input");
const commitMsgInput = document.getElementById("commit-msg-input");
const visibilitySelect = document.getElementById("repo-visibility-select");
const createCmdPreview = document.getElementById("create-cmd-preview");

const scanResultsBox = document.getElementById("scan-results-box");
const scanFileCount = document.getElementById("scan-file-count");
const scanWarnings = document.getElementById("scan-warnings");
const scanFileList = document.getElementById("scan-file-list");
const confirmFilesCb = document.getElementById("confirm-files-checkbox");
const confirmWarningsWrap = document.getElementById("confirm-warnings-wrap");
const confirmWarningsCb = document.getElementById("confirm-warnings-checkbox");
const btnCreateRepo = document.getElementById("btn-create-repo");
const createResultBox = document.getElementById("create-result-box");

function updateCreateCommandPreview() {
  const repo = repoNameInput.value.trim() || "<repo-name>";
  const branch = branchInput.value.trim() || "main";
  const msg = commitMsgInput.value.trim() || "Initial commit";
  const visFlag = visibilitySelect.value === "public" ? "--public" : "--private";
  createCmdPreview.innerHTML = `Commands: <code>git init -b ${escapeHtml(branch)} &amp;&amp; git add --all &amp;&amp; git commit -m "${escapeHtml(msg)}" &amp;&amp; gh repo create ${escapeHtml(repo)} ${visFlag} --source=. --remote=origin --push</code>`;
}

[repoNameInput, branchInput, commitMsgInput, visibilitySelect].forEach((el) => {
  el.addEventListener("input", updateCreateCommandPreview);
  el.addEventListener("change", updateCreateCommandPreview);
});

function updateCreateButtonState() {
  const filesConfirmed = confirmFilesCb.checked;
  const warningsNeedConfirm = state.lastScan && state.lastScan.has_warnings;
  const warningsConfirmed = !warningsNeedConfirm || confirmWarningsCb.checked;
  const hasBlockers = state.lastScan && state.lastScan.has_blockers;
  btnCreateRepo.disabled = !(filesConfirmed && warningsConfirmed && !hasBlockers);
}

confirmFilesCb.addEventListener("change", updateCreateButtonState);
confirmWarningsCb.addEventListener("change", updateCreateButtonState);

document.getElementById("btn-scan-files").addEventListener("click", async () => {
  if (!state.folderPath) {
    alert("Please choose a project folder first.");
    return;
  }
  createResultBox.classList.add("hidden");
  confirmFilesCb.checked = false;
  confirmWarningsCb.checked = false;

  const { ok, data } = await apiPost("/api/repo/scan", { path: state.folderPath });
  if (!ok) {
    createResultBox.classList.remove("hidden");
    createResultBox.innerHTML = `<div class="alert alert-danger">${escapeHtml(data.error)}</div>`;
    return;
  }

  state.lastScan = data;
  scanResultsBox.classList.remove("hidden");
  scanFileCount.textContent = data.total_files;

  const warningParts = [];
  if (data.secrets_found && data.secrets_found.length > 0) {
    warningParts.push(
      `<div class="alert alert-danger"><strong>Possible secrets detected:</strong><ul>` +
        data.secrets_found
          .map((s) => `<li><code>${escapeHtml(s.file)}</code> — ${escapeHtml(s.type)}: ${escapeHtml(s.detail)}</li>`)
          .join("") +
        `</ul>Consider adding these files to <code>.gitignore</code> before committing.</div>`
    );
  }
  if (data.large_files && data.large_files.length > 0) {
    warningParts.push(
      `<div class="alert ${data.has_blockers ? "alert-danger" : "alert-warning"}"><strong>Large files detected:</strong><ul>` +
        data.large_files
          .map((lf) => `<li><code>${escapeHtml(lf.file)}</code> (${lf.size_mb} MB) — ${escapeHtml(lf.reason)}</li>`)
          .join("") +
        `</ul></div>`
    );
  }
  scanWarnings.innerHTML = warningParts.join("");

  if (data.has_warnings && !data.has_blockers) {
    confirmWarningsWrap.classList.remove("hidden");
  } else {
    confirmWarningsWrap.classList.add("hidden");
  }

  scanFileList.innerHTML =
    data.files.length > 0
      ? data.files.map((f) => `<li>${escapeHtml(f)}</li>`).join("")
      : "<li><em>No files to commit.</em></li>";

  updateCreateButtonState();
});

btnCreateRepo.addEventListener("click", async () => {
  if (!state.folderPath) return;
  btnCreateRepo.disabled = true;
  createResultBox.classList.remove("hidden");
  createResultBox.innerHTML = `<div class="alert alert-warning">Creating repository and pushing to GitHub...</div>`;

  const { ok, data } = await apiPost("/api/repo/create", {
    path: state.folderPath,
    repo_name: repoNameInput.value.trim(),
    branch_name: branchInput.value.trim(),
    commit_message: commitMsgInput.value.trim(),
    visibility: visibilitySelect.value,
    confirm_files: confirmFilesCb.checked,
    confirm_warnings: confirmWarningsCb.checked,
  });

  updateCreateButtonState();

  if (!ok || !data.ok) {
    createResultBox.innerHTML = `<div class="alert alert-danger">
      <strong>Could not create repository:</strong> ${escapeHtml(data.error || "Unknown error")}
      ${data.fix ? `<br/><strong>Suggested fix:</strong> ${escapeHtml(data.fix)}` : ""}
    </div>`;
    return;
  }

  createResultBox.innerHTML = `<div class="alert alert-success">
    <strong>Success!</strong> Created <code>${escapeHtml(data.repo_name)}</code> (${escapeHtml(data.visibility)}) on branch <code>${escapeHtml(data.branch)}</code> and pushed ${data.files_committed} file(s).
    ${data.repo_url ? `<br/>URL: <a href="${escapeHtml(data.repo_url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(data.repo_url)}</a>` : ""}
  </div>`;
});

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

// Initialize
let initialMode = "beginner";
try {
  const saved = localStorage.getItem("git_helper_mode");
  if (saved === "pro" || saved === "beginner") initialMode = saved;
} catch (_) {}
setMode(initialMode);
runSetupCheck();
updateCreateCommandPreview();


// ---------------------------------------------------------------------------
// 5. Phase 2: Daily Work (status, diff, stage, unstage, commit, push, pull, history)
// ---------------------------------------------------------------------------
const dailyBranchBadge = document.getElementById("daily-branch-badge");
const dailyMsgBox = document.getElementById("daily-msg-box");
const dailyStagedList = document.getElementById("daily-staged-list");
const dailyUnstagedList = document.getElementById("daily-unstaged-list");
const dailyDiffView = document.getElementById("daily-diff-view");
const diffFilenameEl = document.getElementById("diff-filename");
const dailyCommitMsg = document.getElementById("daily-commit-msg");
const dailyScanWarnings = document.getElementById("daily-scan-warnings");
const dailyConfirmWarningsWrap = document.getElementById("daily-confirm-warnings-wrap");
const dailyConfirmWarningsCb = document.getElementById("daily-confirm-warnings-cb");
const dailyCmdPreview = document.getElementById("daily-cmd-preview");
const dailyHistoryList = document.getElementById("daily-history-list");

function showDailyMsg(html, isError = false) {
  dailyMsgBox.classList.remove("hidden");
  dailyMsgBox.innerHTML = `<div class="alert ${isError ? "alert-danger" : "alert-success"}">${html}</div>`;
}

function clearDailyMsg() {
  dailyMsgBox.classList.add("hidden");
  dailyMsgBox.innerHTML = "";
}

async function refreshDailyStatus() {
  if (!state.folderPath) return;
  clearDailyMsg();
  const { ok, data } = await apiPost("/api/daily/status", { path: state.folderPath });
  if (!ok) {
    dailyBranchBadge.classList.add("hidden");
    dailyStagedList.innerHTML = `<li class="change-item">${escapeHtml(data.error)}</li>`;
    dailyUnstagedList.innerHTML = "";
    return;
  }

  if (data.branch) {
    dailyBranchBadge.textContent = data.branch;
    dailyBranchBadge.classList.remove("hidden");
  }

  // Render staged
  if (data.staged.length === 0) {
    dailyStagedList.innerHTML = '<li class="change-item"><span class="subtitle">No staged files.</span></li>';
  } else {
    dailyStagedList.innerHTML = data.staged
      .map(
        (item) => `
        <li class="change-item">
          <span class="change-name">[${escapeHtml(item.status)}] ${escapeHtml(item.file)}</span>
          <span class="change-actions">
            <button type="button" class="btn btn-secondary btn-sm btn-diff-file" data-file="${escapeHtml(item.file)}" data-staged="1">Diff</button>
            <button type="button" class="btn btn-secondary btn-sm btn-unstage-file" data-file="${escapeHtml(item.file)}">Unstage</button>
          </span>
        </li>`
      )
      .join("");
  }

  // Render unstaged + untracked
  const combinedUnstaged = [
    ...data.unstaged.map((u) => ({ file: u.file, badge: u.status, untracked: false })),
    ...data.untracked.map((f) => ({ file: f, badge: "?", untracked: true })),
  ];
  if (combinedUnstaged.length === 0) {
    dailyUnstagedList.innerHTML = '<li class="change-item"><span class="subtitle">Working tree clean.</span></li>';
  } else {
    dailyUnstagedList.innerHTML = combinedUnstaged
      .map(
        (item) => `
        <li class="change-item">
          <span class="change-name">[${escapeHtml(item.badge)}] ${escapeHtml(item.file)}</span>
          <span class="change-actions">
            ${item.untracked ? "" : `<button type="button" class="btn btn-secondary btn-sm btn-diff-file" data-file="${escapeHtml(item.file)}" data-staged="0">Diff</button>`}
            <button type="button" class="btn btn-primary btn-sm btn-stage-file" data-file="${escapeHtml(item.file)}">Stage</button>
          </span>
        </li>`
      )
      .join("");
  }

  document.querySelectorAll(".btn-stage-file").forEach((btn) => {
    btn.addEventListener("click", async () => {
      await apiPost("/api/daily/stage", { path: state.folderPath, files: [btn.dataset.file] });
      await refreshDailyStatus();
    });
  });

  document.querySelectorAll(".btn-unstage-file").forEach((btn) => {
    btn.addEventListener("click", async () => {
      await apiPost("/api/daily/unstage", { path: state.folderPath, files: [btn.dataset.file] });
      await refreshDailyStatus();
    });
  });

  document.querySelectorAll(".btn-diff-file").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const staged = btn.dataset.staged === "1";
      const file = btn.dataset.file;
      diffFilenameEl.textContent = `(${file}${staged ? ", staged" : ""})`;
      const res = await apiPost("/api/daily/diff", { path: state.folderPath, file, staged });
      dailyDiffView.textContent = res.ok ? res.data.diff || "(No text diff)" : res.data.error;
    });
  });
}

async function loadDailyHistory() {
  if (!state.folderPath) return;
  const { ok, data } = await apiPost("/api/daily/history", { path: state.folderPath, limit: 20 });
  if (!ok) {
    dailyHistoryList.innerHTML = `<div class="log-empty">${escapeHtml(data.error)}</div>`;
    return;
  }
  if (!data.commits || data.commits.length === 0) {
    dailyHistoryList.innerHTML = '<div class="log-empty">No commits yet.</div>';
    return;
  }
  dailyHistoryList.innerHTML = data.commits
    .map(
      (c) => `
      <div class="history-row">
        <span class="history-hash">${escapeHtml(c.hash)}</span>
        <span>${escapeHtml(c.subject)}</span>
        <span class="history-meta">${escapeHtml(c.author)} · ${escapeHtml(c.date)}</span>
      </div>`
    )
    .join("");
}

document.getElementById("btn-daily-refresh").addEventListener("click", async () => {
  await refreshDailyStatus();
  await loadDailyHistory();
});

document.getElementById("btn-stage-all").addEventListener("click", async () => {
  if (!state.folderPath) return;
  await apiPost("/api/daily/stage", { path: state.folderPath, stage_all: true });
  await refreshDailyStatus();
});

document.getElementById("btn-unstage-all").addEventListener("click", async () => {
  if (!state.folderPath) return;
  await apiPost("/api/daily/unstage", { path: state.folderPath, unstage_all: true });
  await refreshDailyStatus();
});

const proAmendCb = document.getElementById("pro-amend-cb");
const proNoVerifyCb = document.getElementById("pro-noverify-cb");
const newBranchBaseInput = document.getElementById("new-branch-base-input");
const proBranchSwitchCb = document.getElementById("pro-branch-switch-cb");

function updateDailyCommandPreview() {
  const msg = dailyCommitMsg.value.trim() || "<message>";
  const flags = [];
  if (state.mode === "pro" && proAmendCb.checked) flags.push("--amend");
  if (state.mode === "pro" && proNoVerifyCb.checked) flags.push("--no-verify");
  const flagStr = flags.length ? ` ${flags.join(" ")}` : "";
  dailyCmdPreview.innerHTML = `Command: <code>git commit${flagStr} -m "${escapeHtml(msg)}"</code>`;
}

dailyCommitMsg.addEventListener("input", updateDailyCommandPreview);
proAmendCb.addEventListener("change", updateDailyCommandPreview);
proNoVerifyCb.addEventListener("change", updateDailyCommandPreview);

document.getElementById("btn-daily-commit").addEventListener("click", async () => {
  if (!state.folderPath) return;
  clearDailyMsg();
  dailyScanWarnings.innerHTML = "";

  const { ok, data } = await apiPost("/api/daily/commit", {
    path: state.folderPath,
    message: dailyCommitMsg.value,
    confirm_warnings: dailyConfirmWarningsCb.checked,
    amend: state.mode === "pro" && proAmendCb.checked,
    no_verify: state.mode === "pro" && proNoVerifyCb.checked,
  });

  if (data.needs_warning_confirmation && data.scan) {
    const parts = [];
    if (data.scan.secrets_found?.length) {
      parts.push(
        `<div class="alert alert-danger"><strong>Possible secrets detected:</strong><ul>` +
          data.scan.secrets_found.map((s) => `<li><code>${escapeHtml(s.file)}</code> — ${escapeHtml(s.type)}</li>`).join("") +
          `</ul></div>`
      );
    }
    if (data.scan.large_files?.length) {
      parts.push(
        `<div class="alert alert-warning"><strong>Large files detected:</strong><ul>` +
          data.scan.large_files.map((lf) => `<li><code>${escapeHtml(lf.file)}</code> (${lf.size_mb} MB)</li>`).join("") +
          `</ul></div>`
      );
    }
    dailyScanWarnings.innerHTML = parts.join("");
    dailyConfirmWarningsWrap.classList.remove("hidden");
    return;
  }

  if (!ok || !data.ok) {
    showDailyMsg(
      `<strong>Commit failed:</strong> ${escapeHtml(data.error)}${data.fix ? `<br/><strong>Suggested fix:</strong> ${escapeHtml(data.fix)}` : ""}`,
      true
    );
    return;
  }

  dailyCommitMsg.value = "";
  dailyConfirmWarningsCb.checked = false;
  dailyConfirmWarningsWrap.classList.add("hidden");
  showDailyMsg("Committed staged changes successfully.");
  await refreshDailyStatus();
  await loadDailyHistory();
});

document.getElementById("btn-daily-push").addEventListener("click", async () => {
  if (!state.folderPath) return;
  showDailyMsg("Pushing to GitHub...");
  const { ok, data } = await apiPost("/api/daily/push", { path: state.folderPath });
  if (!ok || !data.ok) {
    showDailyMsg(
      `<strong>Push failed:</strong> ${escapeHtml(data.error)}${data.fix ? `<br/><strong>Suggested fix:</strong> ${escapeHtml(data.fix)}` : ""}`,
      true
    );
    return;
  }
  showDailyMsg("Pushed changes to GitHub successfully.");
});

document.getElementById("btn-daily-pull").addEventListener("click", async () => {
  if (!state.folderPath) return;
  showDailyMsg("Pulling latest changes...");
  const { ok, data } = await apiPost("/api/daily/pull", { path: state.folderPath });
  if (!ok || !data.ok) {
    showDailyMsg(
      `<strong>Pull failed:</strong> ${escapeHtml(data.error)}${data.fix ? `<br/><strong>Suggested fix:</strong> ${escapeHtml(data.fix)}` : ""}`,
      true
    );
    return;
  }
  showDailyMsg("Pulled latest changes successfully.");
  await refreshDailyStatus();
  await loadDailyHistory();
});

document.getElementById("btn-daily-history").addEventListener("click", loadDailyHistory);

// Refresh daily work automatically when a folder is inspected
document.getElementById("btn-inspect-folder").addEventListener("click", () => {
  setTimeout(() => {
    if (state.folderPath) {
      refreshDailyStatus();
      loadDailyHistory();
    }
  }, 200);
});


// ---------------------------------------------------------------------------
// 6. Phase 3: Branches & Abort Merge
// ---------------------------------------------------------------------------
const mergeConflictBanner = document.getElementById("merge-conflict-banner");
const branchMsgBox = document.getElementById("branch-msg-box");
const newBranchInput = document.getElementById("new-branch-input");
const localBranchesList = document.getElementById("local-branches-list");
const remoteBranchesList = document.getElementById("remote-branches-list");

function showBranchMsg(html, isError = false) {
  branchMsgBox.classList.remove("hidden");
  branchMsgBox.innerHTML = `<div class="alert ${isError ? "alert-danger" : "alert-success"}">${html}</div>`;
}

async function refreshBranches() {
  if (!state.folderPath) return;
  const { ok, data } = await apiPost("/api/branches/list", { path: state.folderPath });
  if (!ok) {
    localBranchesList.innerHTML = `<li class="change-item">${escapeHtml(data.error)}</li>`;
    remoteBranchesList.innerHTML = "";
    mergeConflictBanner.classList.add("hidden");
    return;
  }

  mergeConflictBanner.classList.toggle("hidden", !data.merge_in_progress);

  if (data.local.length === 0) {
    localBranchesList.innerHTML = '<li class="change-item"><span class="subtitle">No local branches yet.</span></li>';
  } else {
    localBranchesList.innerHTML = data.local
      .map((b) => {
        const isCurrent = b === data.current;
        return `
          <li class="change-item">
            <span class="change-name">${isCurrent ? "★ " : ""}${escapeHtml(b)} ${isCurrent ? '<span class="badge badge-ok">current</span>' : ""}</span>
            <span class="change-actions">
              ${isCurrent ? "" : `<button type="button" class="btn btn-primary btn-sm btn-switch-branch" data-branch="${escapeHtml(b)}">Switch</button>`}
              ${isCurrent ? "" : `<button type="button" class="btn btn-secondary btn-sm btn-merge-branch" data-branch="${escapeHtml(b)}">Merge into ${escapeHtml(data.current || "HEAD")}</button>`}
              ${isCurrent ? "" : `<button type="button" class="btn btn-danger btn-sm btn-delete-branch" data-branch="${escapeHtml(b)}">Delete</button>`}
            </span>
          </li>`;
      })
      .join("");
  }

  if (data.remote.length === 0) {
    remoteBranchesList.innerHTML = '<li class="change-item"><span class="subtitle">No remote branches.</span></li>';
  } else {
    remoteBranchesList.innerHTML = data.remote
      .map((b) => `<li class="change-item"><span class="change-name">${escapeHtml(b)}</span></li>`)
      .join("");
  }

  document.querySelectorAll(".btn-switch-branch").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const res = await apiPost("/api/branches/switch", { path: state.folderPath, branch: btn.dataset.branch });
      if (!res.ok) {
        showBranchMsg(`${escapeHtml(res.data.error)}${res.data.fix ? `<br/><strong>Fix:</strong> ${escapeHtml(res.data.fix)}` : ""}`, true);
      } else {
        showBranchMsg(`Switched to branch <code>${escapeHtml(res.data.branch)}</code>.`);
        await refreshBranches();
        await refreshDailyStatus();
      }
    });
  });

  document.querySelectorAll(".btn-merge-branch").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const br = btn.dataset.branch;
      const res = await apiPost("/api/branches/merge", { path: state.folderPath, branch: br });
      if (!res.ok) {
        showBranchMsg(`${escapeHtml(res.data.error)}${res.data.fix ? `<br/><strong>Fix:</strong> ${escapeHtml(res.data.fix)}` : ""}`, true);
        await refreshBranches();
      } else {
        showBranchMsg(`Merged <code>${escapeHtml(br)}</code> cleanly.`);
        await refreshBranches();
        await refreshDailyStatus();
        await loadDailyHistory();
      }
    });
  });

  document.querySelectorAll(".btn-delete-branch").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const br = btn.dataset.branch;
      if (!window.confirm(`Delete local branch '${br}'?`)) return;
      let res = await apiPost("/api/branches/delete", { path: state.folderPath, branch: br, force: false });
      if (!res.ok && res.data.unmerged) {
        if (window.confirm(`Branch '${br}' has unmerged commits. Force-delete it anyway? This cannot be undone easily.`)) {
          res = await apiPost("/api/branches/delete", { path: state.folderPath, branch: br, force: true });
        } else {
          return;
        }
      }
      if (!res.ok) {
        showBranchMsg(`${escapeHtml(res.data.error)}${res.data.fix ? `<br/><strong>Fix:</strong> ${escapeHtml(res.data.fix)}` : ""}`, true);
      } else {
        showBranchMsg(`Deleted branch <code>${escapeHtml(br)}</code>.`);
        await refreshBranches();
      }
    });
  });
}

document.getElementById("btn-branches-refresh").addEventListener("click", refreshBranches);

document.getElementById("btn-create-branch").addEventListener("click", async () => {
  if (!state.folderPath) return;
  const br = newBranchInput.value.trim();
  const baseRef = state.mode === "pro" ? newBranchBaseInput.value.trim() : "";
  const doSwitch = state.mode === "pro" ? proBranchSwitchCb.checked : true;
  const res = await apiPost("/api/branches/create", {
    path: state.folderPath,
    branch: br,
    switch: doSwitch,
    base_ref: baseRef,
  });
  if (!res.ok) {
    showBranchMsg(`${escapeHtml(res.data.error)}${res.data.fix ? `<br/><strong>Fix:</strong> ${escapeHtml(res.data.fix)}` : ""}`, true);
    return;
  }
  newBranchInput.value = "";
  newBranchBaseInput.value = "";
  showBranchMsg(`${doSwitch ? "Created and switched to" : "Created branch"} <code>${escapeHtml(res.data.branch)}</code>.`);
  await refreshBranches();
  await refreshDailyStatus();
});

document.getElementById("btn-abort-merge").addEventListener("click", async () => {
  if (!state.folderPath) return;
  if (!window.confirm("Abort the current merge and restore files to before the merge started?")) return;
  const res = await apiPost("/api/branches/abort-merge", { path: state.folderPath });
  if (!res.ok) {
    showBranchMsg(escapeHtml(res.data.error), true);
    return;
  }
  showBranchMsg("Merge aborted cleanly.");
  await refreshBranches();
  await refreshDailyStatus();
});

// ---------------------------------------------------------------------------
// 7. Phase 3: Clone Repository
// ---------------------------------------------------------------------------
const cloneSourceInput = document.getElementById("clone-source-input");
const cloneParentInput = document.getElementById("clone-parent-input");
const cloneTargetName = document.getElementById("clone-target-name");
const cloneCmdPreview = document.getElementById("clone-cmd-preview");
const cloneResultBox = document.getElementById("clone-result-box");

function updateClonePreview() {
  const src = cloneSourceInput.value.trim() || "<url-or-owner/repo>";
  const isSlug = /^[A-Za-z0-9._-]+\/[A-Za-z0-9._-]+$/.test(src);
  const cmd = isSlug ? `gh repo clone ${src}` : `git clone -- ${src}`;
  cloneCmdPreview.innerHTML = `Command: <code>${escapeHtml(cmd)}</code>`;
}

cloneSourceInput.addEventListener("input", updateClonePreview);

document.getElementById("btn-browse-clone-folder").addEventListener("click", async () => {
  const { ok, data } = await apiPost("/api/folder/pick", {});
  if (ok && !data.cancelled && data.path) {
    cloneParentInput.value = data.path;
  }
});

document.getElementById("btn-clone-repo").addEventListener("click", async () => {
  cloneResultBox.classList.remove("hidden");
  cloneResultBox.innerHTML = `<div class="alert alert-warning">Cloning repository...</div>`;

  const res = await apiPost("/api/repo/clone", {
    source: cloneSourceInput.value,
    parent_path: cloneParentInput.value,
    target_name: cloneTargetName.value,
  });

  if (!res.ok) {
    cloneResultBox.innerHTML = `<div class="alert alert-danger">${escapeHtml(res.data.error)}${res.data.fix ? `<br/><strong>Fix:</strong> ${escapeHtml(res.data.fix)}` : ""}</div>`;
    return;
  }

  cloneResultBox.innerHTML = `<div class="alert alert-success">Cloned into <code>${escapeHtml(res.data.cloned_path)}</code>. <button type="button" class="btn btn-secondary btn-sm" id="btn-open-cloned">Use This Folder</button></div>`;
  document.getElementById("btn-open-cloned").addEventListener("click", async () => {
    folderInput.value = res.data.cloned_path;
    await inspectSelectedFolder();
    await refreshBranches();
  });
});

document.getElementById("btn-inspect-folder").addEventListener("click", () => {
  setTimeout(() => {
    if (state.folderPath) {
      refreshBranches();
    }
  }, 200);
});


// ---------------------------------------------------------------------------
// 8. Phase 4: Pro Keyboard Shortcuts (no Ctrl+Shift+P)
// ---------------------------------------------------------------------------
document.addEventListener("keydown", (e) => {
  if (e.altKey && !e.ctrlKey && !e.metaKey) {
    const key = e.key.toLowerCase();
    if (key === "1") {
      e.preventDefault();
      setMode("beginner");
    } else if (key === "2") {
      e.preventDefault();
      setMode("pro");
    } else if (key === "r" && state.folderPath) {
      e.preventDefault();
      refreshDailyStatus();
      loadDailyHistory();
      refreshBranches();
    } else if (key === "u" && state.folderPath) {
      e.preventDefault();
      document.getElementById("btn-daily-push").click();
    } else if (key === "l" && state.folderPath) {
      e.preventDefault();
      document.getElementById("btn-daily-pull").click();
    }
  } else if (e.ctrlKey && e.key === "Enter" && document.activeElement === dailyCommitMsg) {
    e.preventDefault();
    document.getElementById("btn-daily-commit").click();
  }
});
