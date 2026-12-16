import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

from helpers import ROOT, module

converter = module("node_source", ROOT / "tests/node-source.py")
RULES = json.loads((ROOT / "extensions/guard-rails.json").read_text())
H = "c" * 40


def mirror(command):
    command = re.sub(r"\\\r?\n", "", command)
    command = re.sub(r"([\"'])(gh|curl|wget|http)\1(?=\s)", r"\2", command, flags=re.I)
    return any(rule["kind"] == "command" and re.search(rule["pattern"], command, re.I) for rule in RULES)


RUNNER = r"""
const fs=require('node:fs');
const payload=JSON.parse(fs.readFileSync(0,'utf8'));
const factory=new Function('require','__filename',payload.source+'\nreturn extension;');
const hook=factory(require,payload.filename), hooks={};
hook({on:(name,fn)=>{hooks[name]=fn;}});
const ctx={cwd:payload.cwd};
if(payload.snapshot) fs.writeFileSync(require('node:path').join(require('node:path').dirname(payload.filename),'guard-rails.json'),'[]');
fs.symlinkSync(require('node:path').dirname(payload.filename),require('node:path').join(payload.cwd,'hook-alias'));
const results=[];
for(const item of payload.events){
 let result;
 if(item.kind==='user_bash') result=hooks.user_bash({command:item.command},ctx);
 else result=hooks.tool_call({toolName:item.kind || 'bash',input:item.input || {command:item.command}},ctx);
 results.push(Boolean(result?.block || result?.result?.exitCode));
}
console.log(JSON.stringify(results));
"""


@unittest.skipUnless(shutil.which("node"), "node absent")
class GuardRailTests(unittest.TestCase):
    def run_events(self, events, files=None, rules=None, snapshot=False):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            ext = root / "extensions"
            ext.mkdir()
            filename = ext / "guard-rails.ts"
            filename.write_text((ROOT / "extensions/guard-rails.ts").read_text())
            (ext / "guard-rails.json").write_text(json.dumps(RULES if rules is None else rules))
            for name, text in (files or {}).items():
                (root / name).write_text(text)
            result = subprocess.run(["node", "-e", RUNNER], input=json.dumps(dict(
                source=converter.source(), filename=str(filename), cwd=directory, events=events, snapshot=snapshot)),
                text=True, capture_output=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)

    def test_command_python_node_parity(self):
        blocked = [
            "gh pr review 1 --approve", "'gh' pr review 1 --approve",
            "gh pr merge 1", "gh pr merge 1 --auto --squash",
            f"gh pr merge 1 --auto --squash --match-head-commit {H} --admin",
            f"gh pr merge 1 --auto=false --squash --match-head-commit {H}",
            f"gh pr merge 1 --auto --squash --match-head-commit {H[:8]}",
            f"gh pr merge --auto --squash --match-head-commit {H}",
            f"xargs gh pr merge 1 --auto --squash --match-head-commit {H}",
            f"parallel gh pr merge 1 --auto --squash --match-head-commit {H}",
            "gh alias set ship 'pr merge'", "gh alias import aliases.yml",
            "python3 -c \"subprocess.run(['gh','pr','merge','1'])\"",
            "gh api repos/o/r/pulls/1/merge -X PUT",
            "curl -X PUT https://api.github.com/repos/o/r/pulls/1/merge",
            "gh api graphql -f query='mutation { mergePullRequest(input:{}) { clientMutationId } }'",
            "gh api graphql -f query='mutation { enablePullRequestAutoMerge(input:{}) { clientMutationId } }'",
            "git push origin main", "git push origin HEAD:refs/heads/main",
            "git push origin +agent/feature", "git push origin +HEAD:agent/feature",
            "git -C repo push --all origin", "git push --mirror origin",
            "git push", "git push origin HEAD", "git push origin --force agent/feature",
            "gh pr \\\nreview 1 --approve",
        ]
        allowed = [
            "git status", "git push origin agent/feature", "gh pr view 1",
            "gh api repos/o/r/pulls/1/merge", "echo ordinary text",
            f"gh pr merge 1 --auto --squash --match-head-commit {H}",
            f"gh pr merge --repo owner/repo --match-head-commit '{H}' 1 --squash --auto",
            "gh pr merge 1 --disable-auto",
            f"gh pr comment 1 --body 'Needs: `/approve {H}`'",
        ]
        commands = blocked + allowed
        expected = [True] * len(blocked) + [False] * len(allowed)
        for command, want in zip(commands, expected):
            with self.subTest(command=command):
                self.assertEqual(mirror(command), want)
        self.assertEqual(self.run_events([dict(command=c) for c in commands]), expected)
        self.assertEqual(self.run_events([dict(command=c, kind="user_bash") for c in commands]), expected)

    def test_body_files_json_and_literal_asks(self):
        commands = ["gh pr comment 1 --body-file good.md", "gh pr comment 1 --body-file bad.md",
                    "gh pr comment 1 -F 'bad space.md'", "gh api repos/o/r/issues/1/comments --input body.json",
                    'gh pr comment 1 --body-file "$FILE"', "gh pr comment 1 --body-file -",
                    "gh pr comment 1 --body-file absent.md"]
        files = {"good.md": f"Needs: `/approve {H}`", "bad.md": f"/approve {H}\n",
                 "bad space.md": f"/approve {H}", "body.json": json.dumps({"body": f"text\n/approve {H}"})}
        self.assertEqual(self.run_events([dict(command=c) for c in commands], files),
                         [False, True, True, True, True, True, True])

    def test_write_edit_protected_paths_and_read(self):
        events = [dict(kind="write", input=dict(path="body.md", content=f"/approve {H}")),
                  dict(kind="write", input=dict(path="ask.md", content=f"Needs: `/approve {H}`")),
                  dict(kind="edit", input=dict(path="draft.md", edits=[dict(oldText="/ap", newText=f"/approve {H}")])),
                  dict(kind="write", input=dict(path="extensions/guard-rails.json", content="[]")),
                  dict(kind="read", input=dict(path="extensions/guard-rails.json")),
                  dict(kind="write", input=dict(path="hook-alias/guard-rails.json", content="[]"))]
        self.assertEqual(self.run_events(events, {"draft.md": "/ap"}), [True, False, True, True, False, True])

    def test_loaded_rules_are_a_snapshot(self):
        self.assertEqual(self.run_events([dict(command="gh pr review 1 --approve")], snapshot=True), [True])

    def test_invalid_configuration_fails_closed(self):
        self.assertEqual(self.run_events([dict(command="echo harmless"), dict(kind="user_bash", command="echo harmless")], rules=[]), [True, True])

    def test_node_syntax_wrapper(self):
        result = subprocess.run(["node", "--check", "--input-type=commonjs"], input=converter.source(), text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
