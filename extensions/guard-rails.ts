/** Bypassable defence in depth, never an identity/security boundary. */
import { readFileSync, realpathSync } from "node:fs";
import { basename, dirname, join, resolve, sep } from "node:path";
import { homedir } from "node:os";
import { isToolCallEventType } from "@earendil-works/pi-coding-agent";

export default function (pi) {
  const extensionDir = dirname(realpathSync(__filename));
  // Snapshot at startup. Even a later bash edit cannot change this session's rules.
  // Register fail-closed handlers even if initialization fails (Pi otherwise logs
  // an extension-factory error and continues without its hooks).
  let rules = [];
  let initializationError = "";
  try {
    const data = JSON.parse(readFileSync(join(extensionDir, "guard-rails.json"), "utf8"));
    if (!Array.isArray(data) || !data.length) throw new Error("missing approval patterns");
    rules = data.map((rule) => {
      if (typeof rule.id !== "string" || typeof rule.pattern !== "string" ||
          !["context", "command", "content", "file"].includes(rule.kind) ||
          (rule.when !== undefined && typeof rule.when !== "string")) {
        throw new Error("invalid approval pattern");
      }
      return {
        ...rule,
        regex: new RegExp(rule.pattern, "i"),
        when: rule.when === undefined ? undefined : new RegExp(rule.when, "i"),
      };
    });
    for (const kind of ["context", "command", "content", "file"]) {
      if (!rules.some((rule) => rule.kind === kind)) throw new Error(`missing ${kind} patterns`);
    }
  } catch (error) {
    initializationError = String(error);
  }
  function target(raw, cwd) {
    const expanded = raw.replace(/^@/, "").replace(/^~(?=\/|$)/, homedir());
    const path = resolve(cwd, expanded);
    let probe = path;
    const tail = [];
    for (;;) {
      try { return join(realpathSync(probe), ...tail); } catch {
        const parent = dirname(probe);
        if (parent === probe) throw new Error("cannot resolve target");
        tail.unshift(basename(probe));
        probe = parent;
      }
    }
  }
  function matches(kind, text) {
    return rules.find((rule) => rule.kind === kind && rule.regex.test(text))?.id;
  }
  function bodyReason(text) {
    const direct = matches("content", text);
    if (direct) return direct;
    // API --input files can encode a bare approval line inside a JSON body.
    try {
      const inspect = (value) => {
        if (typeof value === "string") return matches("content", value);
        if (value && typeof value === "object") {
          for (const child of Object.values(value)) {
            const reason = inspect(child);
            if (reason) return reason;
          }
        }
      };
      return inspect(JSON.parse(text));
    } catch { return undefined; }
  }
  function commandReason(raw, cwd) {
    if (initializationError) return initializationError;
    const command = raw.replace(/\\\r?\n/g, "")
      .replace(/(["'])(gh|curl|wget|http)\1(?=\s)/gi, "$2");
    const direct = matches("command", command);
    if (direct) return direct;
    if (matches("context", command)) {
      for (const rule of rules.filter((r) => r.kind === "file")) {
        // gh pr/issue -F is a body file; gh api -F is a key=value field.
        if (rule.when && !rule.when.test(command)) continue;
        for (const match of command.matchAll(new RegExp(rule.pattern, "gi"))) {
          const file = match.slice(1).find((value) => value !== undefined);
          if (!file || file === "-" || /[$`\\<>]/.test(file)) return "opaque body file; use a literal file path";
          try {
            const body = readFileSync(target(file, cwd), "utf8");
            // Payload prose is data, not shell: describing a review/approval
            // is allowed. Review writes and opaque GraphQL are held above.
            const reason = bodyReason(body);
            if (reason) return reason;
          } catch { return "unreadable body file"; }
        }
      }
    }
  }
  function blocked(reason) {
    return { block: true, reason: `Orchestration guard rail: ${reason}. Stop and ask the owner; branch protection is the enforcement.` };
  }
  pi.on("tool_call", (event, ctx) => {
    if (isToolCallEventType("bash", event)) {
      const reason = commandReason(event.input.command, ctx.cwd);
      if (reason) return blocked(reason);
    } else if (isToolCallEventType("write", event) || isToolCallEventType("edit", event)) {
      if (initializationError) return blocked(initializationError);
      const path = target(event.input.path, ctx.cwd);
      if (path === extensionDir || path.startsWith(extensionDir + sep)) return blocked("protected hook directory");
      let text;
      if (isToolCallEventType("write", event)) text = event.input.content;
      else {
        text = readFileSync(path, "utf8");
        for (const edit of event.input.edits) text = text.replace(edit.oldText, edit.newText);
      }
      const reason = bodyReason(text);
      if (reason) return blocked(reason);
    }
  });
  pi.on("user_bash", (event, ctx) => {
    const reason = commandReason(event.command, ctx.cwd);
    if (reason) return { result: { output: blocked(reason).reason, exitCode: 1, cancelled: false, truncated: false } };
  });
}
