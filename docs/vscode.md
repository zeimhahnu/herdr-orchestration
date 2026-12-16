# Watch through VS Code and herdr-core

Open the repository in VS Code and use an integrated terminal:
```sh
hc ls --table
hc attach <terminal-address-or-name>
```
Detach with Ctrl+\ to return without stopping the program.
Use hc read <t> for captured output and hc get <t> for identity/status.
An idle status is not acceptance evidence; read the result file.

The VS Code herdr integration is an optional viewer of the same herdr-core service.
Install/configure the integration supplied with your herdr distribution and connect
it to the same local or remote core. This kit uses no editor-specific command IDs
and needs no desktop application. If the integration is unavailable, hc attach in
an integrated terminal is the supported fallback.

Exact extension distribution, connection UI and command names vary by build and
are not verified by this kit's offline tests. Confirm them in your installed
integration's documentation. No particular marketplace extension ID is assumed.

For a remote machine, configure hc machine add first. Addresses are
<machine>/<terminal> on the parent. Use hc ls --table and verify the recorded
name/labels before attaching. Keep long logs and reports in files, not messages.

A VS Code window closing does not itself delete core terminals. Host shutdown,
logout policy, or parent lifetime can still stop programs. Lanes use
--outlive-parent, but overnight persistence must be smoke-tested on the host.
