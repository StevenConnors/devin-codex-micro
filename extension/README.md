# Devin Micro

Devin Micro 0.8.2 connects a Codex Micro to Devin Desktop on macOS. Run the
matching Python bridge from the [repository](https://github.com/StevenConnors/devin-codex-micro#setup)
on this Mac. The VSIX contains the Desktop extension and native helpers.
Session routes and composer commands are internal and may change between builds.

## Layer 2 and pointer control

Keep layer 1 for Codex. Tap the bottom-left touch sensor to select **layer 2**
for Devin. Hover over **Micro** in the status bar to see the layer and connection.
The bridge pauses physical controls and key-light updates on other or unknown layers.

On firmware 0.7.0, layer 2 may start blank. The bridge does not program the
keymap. Over USB, save the same vendor key and dial assignments as layer 1
and set the stick to `VENDOR`. The saved rainbow underglow runs independently of the
six session lights. See the [layer 2 assignments](https://github.com/StevenConnors/devin-codex-micro#3-configure-layer-2-and-connect-the-micro).

Set `devinMicro.preview` to `true` in User Settings and run **Devin Micro: Show
Connection Log** to inspect commands. Turn preview off to enable actions and
pointer motion. Focus Devin for the dial and action keys. **The stick moves
the macOS pointer even with another app in front.** Push farther for more speed
and release to stop. Pointer movement requires Accessibility access.

## Agent Keys in Agents view (macOS)

With the white dial on the left, the top pair maps to 1–2 and the four below
to 3–6, each left to right. In Cloud mode the extension reads the visible
**Recent** rows on focus, Agent Key press or when opening the key list. It also
refreshes every five seconds while focused on layer 2. Orange means your input
is needed and takes priority over a green open PR badge. Green is reserved
for PR review. Finished and unread sessions return to white, like idle sessions.
Blue means working, red means error, and empty keys are off. The selected key pulses.
Expanded children count in place. Collapsed children, Automations and
Participated do not count. Scroll
or expand the sidebar to change the mapping. Use **Devin Micro: Show Agent Keys** to see the list.
If the list is hidden or a key has no corresponding row, it won't open a
substitute chat. Requires macOS Accessibility access and English Desktop UI.

Press **FAST (ACT06)** to mark the current Cloud session done. Keep Devin
focused and **Recent** expanded. A second press after 1.5 seconds marks the chat
not done. FAST ignores Bots and an ambiguous or different selected Recent chat.
Local hook mode keeps mode cycling.

Press **SPLIT (ACT09)** to switch between Sessions and Bots in Cloud mode.
With the Bots sidebar open, the keys turn purple and open the first six bots
in order without sending a message. The selected bot pulses. Empty keys stay off.
Remove any `ACT09` override from your bindings to enable the toggle.

## White dial

The default click opens the key list. For the [repository control profile](https://github.com/StevenConnors/devin-codex-micro#control-map),
set `"devinMicro.bindings": { "ENC_CLK": "new" }` in User Settings to open a
new session instead. Holding for 650 ms opens the extension settings.

## Keyboard controls and Cloud voice prompts (macOS)

Turn the dial right for Tab or left for Shift+Tab, one step per notch. Outside
dictation, CODEX sends Return to the focused Devin control. That can submit a draft, activate
a button, or execute a terminal command. Switching away from Devin disables
these controls. Preview mode logs the action without posting keyboard events.

In a focused Agents chat, tap MIC to record. Press CODEX while recording for
Desktop's **Stop and send**. Tap MIC again instead to stop and edit,
then press CODEX with the composer focused. To use the Cloud send
button instead of Return, set `devinMicro.bindings` to `{"ACT12":"send"}`.
Devin needs Accessibility access and microphone access.

From the repository's `extension` directory, run `npm run vscode:prepublish`
to build the native helpers. With Devin focused, `./keyboard --check` checks permissions and focus once,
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
