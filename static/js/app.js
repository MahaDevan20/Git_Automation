import { apiGet, apiPost } from "./api.js";

const $ = (id) => document.getElementById(id);
let folder = null, user = "", selectedRepo = null;

function el(tag, props = {}, ...kids) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...kids.filter(Boolean));
  return node;
}
const btn = (text, onclick, className = "") => el("button", { type: "button", textContent: text, className, onclick });

const show = (title, ...kids) => {
  $("message").hidden = true;
  $("screen").replaceChildren(el("h1", { textContent: title }), ...kids.filter(Boolean));
};

const showSub = (title, ...kids) => {
  show(
    title,
    el("div", { className: "row" }, btn("← Back to Home", home, "quiet")),
    ...kids
  );
};

function say(text) {
  $("message").textContent = text;
  $("message").hidden = false;
  clearTimeout(say.t);
  say.t = setTimeout(() => ($("message").hidden = true), 9000);
}

function ask(title, text, yes, danger) {
  $("askTitle").textContent = title;
  $("askText").textContent = text;
  $("askYes").textContent = yes;
  $("askYes").className = danger ? "danger" : "";
  $("ask").returnValue = "";
  $("ask").showModal();
  return new Promise((done) => ($("ask").onclose = () => done($("ask").returnValue === "yes")));
}

async function call(url, body = {}) {
  document.body.style.cursor = "wait";
  document.querySelectorAll("button").forEach((b) => (b.disabled = true));
  try {
    return (await apiPost(url, body)).data;
  } catch {
    return { ok: false, error: "The app did not answer. Is it still running?" };
  } finally {
    document.body.style.cursor = "";
    document.querySelectorAll("button").forEach((b) => (b.disabled = false));
  }
}

const failed = (r) => {
  if (!r.ok) say([r.error, r.fix].filter(Boolean).join(" "));
  return !r.ok;
};

/* Send an action, asking first whenever the safety check wants a yes. */
async function careful(url, body) {
  let r = await call(url, body);
  if (r.needs_file_confirmation) {
    const files = r.scan.files;
    if (!(await ask(`Send these ${files.length} files?`, files.slice(0, 20).join(", ") + (files.length > 20 ? " and more" : ""), "Yes, send them"))) return null;
    r = await call(url, (body = { ...body, confirm_files: true }));
  }
  if (r.needs_warning_confirmation) {
    const risky = [...r.scan.secrets_found, ...r.scan.large_files].map((x) => x.file).join(", ");
    if (!(await ask("Stop! These may be secret or too big", `${risky}. Others could see your passwords. Go back and hide them unless you are sure.`, "Send anyway", true))) return null;
    r = await call(url, { ...body, confirm_warnings: true });
  }
  return failed(r) ? null : r;
}

async function setFolderPath(pathStr, next) {
  const info = await call("/api/folder/inspect", { path: pathStr });
  if (failed(info)) return;
  folder = info;
  next();
}

async function pickFolder(next) {
  const r = await call("/api/folder/pick");
  if (failed(r) || r.cancelled) return;
  await setFolderPath(r.path, next);
}

function needFolder(title, next) {
  if (folder) return false;
  const [pathRow, pathInput] = field("Or paste folder path", "", "/path/to/your/project");
  showSub(
    title,
    el("p", { textContent: "First, choose the folder that holds your project." }),
    el("div", { className: "row" }, btn("Choose folder", () => pickFolder(next))),
    pathRow,
    btn("Use pasted path", () => setFolderPath(pathInput.value.trim(), next), "quiet")
  );
  return true;
}

const folderBar = (next) =>
  el(
    "div",
    { className: "box row" },
    el("b", { textContent: "📁 " + folder.suggested_repo_name }),
    btn("Change folder", () => {
      folder = null;
      needFolder("Choose folder", next);
    }, "quiet")
  );

function field(label, value = "", placeholder = "") {
  const input = el("input", { value, placeholder });
  return [el("label", {}, label, input), input];
}

const tile = (title, help, go) =>
  el("button", { className: "tile", onclick: go }, title, el("small", { textContent: help }));

function home() {
  selectedRepo = null;
  show(
    "Git Helper Home",
    el(
      "div",
      { className: "tiles" },
      tile("Clone repo", "Download a repository from GitHub to this computer", download),
      tile("My repos", "View your GitHub repositories, make private/public, or delete", dashboard),
      tile("Put a project on GitHub", "Upload a local folder for the first time", () => {
        folder = null;
        publish();
      }),
      tile("All other options", "Save changes, hide files, branches, and setup check", () => allOptions(null))
    )
  );
}

function allOptions(repo = null) {
  if (repo && repo.nameWithOwner) {
    selectedRepo = repo;
    folder = null;
  }
  const heading = selectedRepo ? `Options for ${selectedRepo.nameWithOwner}` : "All options";
  const repoNotice = selectedRepo && !folder
    ? el(
        "div",
        { className: "box row" },
        el("b", { textContent: `Selected GitHub repo: ${selectedRepo.nameWithOwner}` }),
        btn("Choose local folder", () => pickFolder(() => allOptions(selectedRepo)), "quiet"),
        btn("Clone to this computer", () => download(selectedRepo.nameWithOwner), "quiet")
      )
    : folder
    ? folderBar(() => allOptions(selectedRepo))
    : null;

  showSub(
    heading,
    repoNotice,
    el(
      "div",
      { className: "tiles" },
      tile("Put a project on GitHub", "Upload a folder for the first time", publish),
      tile("Save my changes", "Stage, commit, push, or pull your work", save),
      tile("Hide files", "Build or update .gitignore without duplicates", hide),
      tile("Try ideas safely", "Create, switch, merge, or abort branches", branches),
      tile("Setup check", "Check Git, GitHub CLI, and your Git name/email", () => nameCheck(true))
    )
  );
}

function publish() {
  const title = "Put a project on GitHub";
  if (needFolder(title, publish)) return;
  if (folder.has_remote) {
    return showSub(
      title,
      folderBar(publish),
      el("p", { textContent: "This folder is already connected to GitHub." }),
      btn("Save my changes", save)
    );
  }
  const defaultName = folder.suggested_repo_name.replace(/[^\w.-]+/g, "-");
  const [nameRow, name] = field("Project name (no spaces)", defaultName);
  const open = el("input", { type: "checkbox", style: "width:auto" });

  // .gitignore option + data
  const addGi = el("input", { type: "checkbox", style: "width:auto" });
  const [giWordsRow, giWords] = field("What should .gitignore hide? (e.g. python, node, .env, logs)", "", "python, node, .env, logs");
  const giPreview = el("textarea", { placeholder: "Click 'Preview .gitignore' or type rules directly..." });
  const giSection = el(
    "div",
    { className: "box", hidden: true },
    giWordsRow,
    el(
      "div",
      { className: "row" },
      btn(
        "Preview .gitignore",
        async () => {
          const r = await call("/api/gitignore/preview", { path: folder.path, query: giWords.value });
          if (!failed(r)) giPreview.value = r.preview;
        },
        "quiet"
      )
    ),
    el("label", {}, ".gitignore content", giPreview)
  );
  addGi.onchange = () => (giSection.hidden = !addGi.checked);

  // README.md option + field
  const addReadme = el("input", { type: "checkbox", style: "width:auto" });
  const readmeText = el("textarea", { value: `# ${defaultName}\n\n` });
  const readmeSection = el(
    "div",
    { className: "box", hidden: true },
    el("label", {}, "README.md content", readmeText)
  );
  addReadme.onchange = () => (readmeSection.hidden = !addReadme.checked);

  showSub(
    title,
    folderBar(publish),
    nameRow,
    el("p", {}, el("label", {}, open, " Let everyone see it (public)")),
    el("p", {}, el("label", {}, addGi, " Add .gitignore")),
    giSection,
    el("p", {}, el("label", {}, addReadme, " Add README.md")),
    readmeSection,
    btn("Upload to GitHub", async () => {
      if (addGi.checked) {
        let contentToSave = giPreview.value;
        if (!contentToSave.trim()) {
          const prev = await call("/api/gitignore/preview", { path: folder.path, query: giWords.value });
          if (failed(prev)) return;
          contentToSave = prev.preview;
        }
        if (contentToSave.trim()) {
          if (failed(await call("/api/gitignore/apply", { path: folder.path, content: contentToSave }))) return;
        }
      }
      if (addReadme.checked && readmeText.value.trim()) {
        let rm = await call("/api/repo/readme", { path: folder.path, content: readmeText.value, overwrite: false });
        if (!rm.ok && rm.error && rm.error.includes("already exists")) {
          if (await ask("Overwrite README.md?", "A README.md already exists in this folder. Replace it?", "Yes, replace", true)) {
            rm = await call("/api/repo/readme", { path: folder.path, content: readmeText.value, overwrite: true });
          } else {
            rm = { ok: true };
          }
        }
        if (failed(rm)) return;
      }

      const r = await careful("/api/repo/create", {
        path: folder.path,
        repo_name: name.value,
        branch_name: folder.current_branch || "main",
        visibility: open.checked ? "public" : "private",
      });
      if (!r) return;
      folder.has_git = folder.has_remote = true;
      showSub(
        "Done! Your project is on GitHub",
        el("p", {}, el("a", { href: r.repo_url, target: "_blank", textContent: r.repo_url }))
      );
    })
  );
}

function save() {
  const title = "Save my changes";
  if (needFolder(title, save)) return;
  if (!folder.has_git) {
    return showSub(
      title,
      folderBar(save),
      el("p", { textContent: "This folder is not a Git repository yet. Put it on GitHub first." }),
      btn("Put a project on GitHub", publish)
    );
  }
  const [noteRow, note] = field("What did you change?", "", "I fixed the start button");
  showSub(
    title,
    folderBar(save),
    noteRow,
    el(
      "div",
      { className: "row" },
      btn("Save and send", async () => {
        const s = await call("/api/daily/status", { path: folder.path });
        if (failed(s)) return;
        if (s.staged.length + s.unstaged.length + s.untracked.length) {
          if (!note.value.trim()) return say("Write a few words about what you changed.");
          if (failed(await call("/api/daily/stage", { path: folder.path, stage_all: true }))) return;
          if (!(await careful("/api/daily/commit", { path: folder.path, message: note.value }))) return;
        }
        if (!failed(await call("/api/daily/push", { path: folder.path }))) say("Saved! GitHub has your latest work.");
      }),
      btn(
        "Get the latest from GitHub",
        async () => {
          if (!failed(await call("/api/daily/pull", { path: folder.path }))) say("You now have the latest work.");
        },
        "quiet"
      )
    )
  );
}

function hide() {
  const title = "Hide files";
  if (needFolder(title, hide)) return;
  const [row, words] = field("What should never be uploaded?", "", "python, node_modules, .env");
  const result = el("div");
  showSub(
    title,
    folderBar(hide),
    row,
    btn("Show me the list", async () => {
      const r = await call("/api/gitignore/preview", { path: folder.path, query: words.value });
      if (failed(r)) return;
      result.replaceChildren(
        el("div", { className: "box" }, el("pre", { textContent: r.preview })),
        r.tracked_warnings.length ? el("p", { textContent: "Already being tracked, so still uploaded: " + r.tracked_warnings.join(", ") }) : "",
        btn("Save this list", async () => {
          if (!failed(await call("/api/gitignore/apply", { path: folder.path, content: r.preview }))) say("Saved your hidden-files list.");
        })
      );
    }),
    result
  );
}

function picture({ main, current, branches: list }) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", `0 0 600 ${70 + list.length * 55}`);
  const draw = (tag, attrs, text = "") => {
    const n = document.createElementNS(ns, tag);
    for (const k in attrs) n.setAttribute(k, attrs[k]);
    n.textContent = text;
    svg.append(n);
  };
  const label = (x, y, name) =>
    draw(
      "text",
      { x, y, fill: "#3b1c3f", "font-size": 17, "font-weight": name === current ? 700 : 400 },
      name + (name === current ? "  ← you are here" : "")
    );
  draw("path", { d: "M20 30H580", stroke: "#6d2e62", "stroke-width": 8 });
  label(20, 18, main);
  list.forEach((b, i) => {
    const y = 85 + i * 55;
    draw("path", { d: `M60 30C90 30 80 ${y} 130 ${y}H260`, fill: "none", stroke: "#b07d00", "stroke-width": 6 });
    draw("circle", { cx: 260, cy: y, r: 11, fill: "#e0a800", stroke: "#3b1c3f", "stroke-width": 3 });
    label(282, y + 6, `${b.name} (${b.ahead} new)`);
  });
  return svg;
}

async function branches() {
  const title = "Try ideas safely";
  if (needFolder(title, branches)) return;
  showSub(title, folderBar(branches));
  const map = await call("/api/branchmap", { path: folder.path });
  if (failed(map)) return;
  const act = async (url, extra) => {
    const r = await call(url, { path: folder.path, ...extra });
    await branches();
    failed(r);
  };
  const [row, name] = field("Start a new idea", "", "blue-button");
  showSub(
    title,
    folderBar(branches),
    el("p", { textContent: "A branch is a copy where you can try things without breaking your main work. Save your changes before moving." }),
    el("div", { className: "box" }, picture(map)),
    ...[map.main, ...map.branches.map((b) => b.name)]
      .filter((n) => n && n !== map.current)
      .map((n) =>
        el(
          "div",
          { className: "box row" },
          el("b", { textContent: n }),
          btn("Go there", () => act("/api/branches/switch", { branch: n }), "quiet"),
          btn(`Bring into ${map.current}`, async () => {
            if (await ask("Join the work?", `Add everything from ${n} into ${map.current}.`, "Yes, join")) act("/api/branches/merge", { branch: n });
          })
        )
      ),
    map.merging ? btn("Abort merge", () => act("/api/branches/abort-merge", {}), "danger") : null,
    row,
    btn("Make branch", () => act("/api/branches/create", { branch: name.value.trim() }))
  );
}

async function dashboard() {
  showSub("My repos", el("p", { textContent: "Loading…" }));
  const r = await call("/api/repos");
  if (failed(r)) {
    return showSub(
      "My repos",
      el("p", { textContent: "Sign in to see your GitHub repositories." }),
      btn("All other options", allOptions, "quiet")
    );
  }
  const change = async (name, action) => {
    const res = await call("/api/repos/change", { name, action });
    if (!failed(res)) dashboard();
  };
  showSub(
    "My repos",
    ...r.repos.map((p) => {
      const isPublic = typeof p.isPrivate === "boolean" ? !p.isPrivate : String(p.visibility || "").toUpperCase() === "PUBLIC";
      const currentLabel = isPublic ? "public" : "private";
      const other = isPublic ? "private" : "public";
      return el(
        "div",
        { className: "box row" },
        el("b", {}, el("a", { href: p.url, target: "_blank", textContent: p.nameWithOwner }), ` (${currentLabel})`),
        btn(
          `Make ${other}`,
          async () => {
            if (
              await ask(
                `Make it ${other}?`,
                other === "public"
                  ? "Anyone on the internet will be able to see all of it, including old saves."
                  : "Only you and people you invite will see it. Stars and watchers may be lost.",
                "Yes, change access"
              )
            ) {
              change(p.nameWithOwner, other);
            }
          },
          "quiet"
        ),
        btn(
          "Delete",
          async () => {
            if (await ask(`Delete ${p.nameWithOwner}?`, "It will be removed from GitHub. You may not be able to get it back.", "Yes, delete", true)) {
              change(p.nameWithOwner, "delete");
            }
          },
          "danger"
        ),
        btn("All other options", () => allOptions(p), "quiet")
      );
    }),
    r.repos.length ? null : el("div", { className: "row" }, el("p", { textContent: "No projects yet." }), btn("All other options", () => allOptions(null), "quiet"))
  );
}

function download(prefill = "") {
  const [row, link] = field("Paste the project link or owner/repo", typeof prefill === "string" ? prefill : "", "https://github.com/name/project");
  const [pathRow, parentInput] = field("Parent folder path (or use Browse below)", "", "/path/to/parent/folder");
  showSub(
    "Clone repo",
    row,
    pathRow,
    el(
      "div",
      { className: "row" },
      btn("Browse folder & clone", async () => {
        const where = await call("/api/folder/pick");
        if (failed(where) || where.cancelled) return;
        parentInput.value = where.path;
        if (!failed(await call("/api/repo/clone", { source: link.value, parent_path: where.path }))) say("Downloaded!");
      }),
      btn(
        "Clone into pasted path",
        async () => {
          if (!failed(await call("/api/repo/clone", { source: link.value, parent_path: parentInput.value.trim() }))) say("Downloaded!");
        },
        "quiet"
      )
    )
  );
}

async function account() {
  let data = {};
  try {
    data = (await apiGet("/api/me")).data;
  } catch {}
  user = data.user || "";
  $("account").replaceChildren(
    ...(user
      ? [
          el("span", { textContent: `Hi, ${user}  ` }),
          btn(
            "Log out",
            async () => {
              if (await ask("Log out?", "You will need to sign in again to use GitHub.", "Log out")) {
                if (!failed(await call("/api/logout", { user }))) {
                  await account();
                  home();
                }
              }
            },
            "quiet"
          ),
        ]
      : [btn("Log in to GitHub", login)])
  );
  if ($("screen").querySelector("h1")?.textContent === "Git Helper Home") {
    // Keep header auth state updated without extra Home tiles
  }
}

async function login() {
  const r = await call("/api/login");
  if (failed(r)) return;
  showSub(
    "Log in to GitHub",
    el("p", { textContent: "1. Copy this code:" }),
    el("div", { className: "box" }, el("h1", { textContent: r.code })),
    el("p", {}, "2. ", el("a", { href: r.url, target: "_blank", textContent: "Open GitHub and type the code" })),
    btn("3. I did it", async () => {
      await account();
      if (user) {
        home();
        nameCheck(false);
      } else {
        say("Not signed in yet. Finish on GitHub, then press again.");
      }
    })
  );
}

/* Git needs a name and email before it can save anything. */
async function nameCheck(forceShow = false) {
  let s;
  try {
    s = (await apiGet("/api/setup")).data;
  } catch {
    return;
  }
  if (!s.git.installed || !s.gh.installed) return say("Please install Git and the GitHub CLI (gh), then restart the app.");
  if (!forceShow && s.identity.name && s.identity.email) return;
  const [a, name] = field("Your name", s.identity.name),
    [b, email] = field("Your email", s.identity.email);
  showSub(
    "Tell Git who you are",
    a,
    b,
    btn("Save", async () => {
      if (!failed(await call("/api/setup/identity", { name: name.value, email: email.value }))) home();
    })
  );
}

$("home").onclick = home;
home();
account();
nameCheck(false);
