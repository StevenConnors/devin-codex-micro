# Devin Micro

Local Codex Micro controller for Devin Desktop. Install the included Python bridge
on the Mac running this extension. Use **Devin Micro: Show Agent Keys** to check
the connection and **Devin Micro: Show Connection Log** to review action dispatch.
Enable `devinMicro.preview` in User Settings to inspect commands without executing
them. Requires an active Devin Desktop window for action keys. Session routes and
composer commands are internal and may change between builds.

## Agent Keys in Agents view (macOS)

With the white dial on the left, the top pair maps to 1–2 and the four below
to 3–6, each left to right. In Cloud mode the extension reads the visible
**Recent** rows on focus, Agent Key press or when opening the key list. Expanded children count in
place. Collapsed children, Automations and Participated do not count. Scroll
or expand the sidebar to change the mapping. Use **Devin Micro: Show Agent Keys** to see the list.
If the list is hidden or a key has no corresponding row, it won't open a
substitute chat. Requires macOS Accessibility access and English Desktop UI.

## White dial

The default click opens the key list. For the [repository control profile](https://github.com/StevenConnors/devin-codex-micro#control-map),
set `"devinMicro.bindings": { "ENC_CLK": "new" }` in User Settings to open a
new session instead. Holding for 650 ms opens the extension settings.

## Keyboard controls and Cloud voice prompts (macOS)

Turn the dial right for Tab or left for Shift+Tab, one step per notch. CODEX
sends Return to the focused Devin control. That can submit a draft, activate
a button, or execute a terminal command. Switching away from Devin disables
these controls. Preview mode logs the action without posting keyboard events.

In a focused Agents chat, tap MIC to record. Tap MIC again to stop and edit,
then press CODEX with the composer focused. To restore the old Cloud send
button instead of Return, set `devinMicro.bindings` to `{"ACT12":"send"}`.
Devin needs Accessibility access and microphone access. Run `npm run
vscode:prepublish` to build the native helpers. With Devin focused, `./keyboard --check` checks permissions and focus once,
without reading stdin or posting events. Use `./keyboard --dry-run` for a stream
of timestamped actions without posting keys. `./composer voice --check` checks
voice readiness without recording.

## Request keys

In the focused Agents chat, review the request and keep both buttons visible.
APPR presses **Approve** or **Allow once**. REJ presses **Decline**, **Deny** or
**Reject**. These controls require the physical USB or Bluetooth Micro. They
ignore ambiguous pairs, disabled targets, background windows, and preview mode.
They do not choose broader permissions, submit a draft, or stop Devin. Handle
other prompts, including macOS dialogs, manually. `./composer approve --check`
and `./composer decline --check` inspect without pressing a button.
