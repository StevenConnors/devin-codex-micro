# Devin Codex Micro

Use a [Work Louder Codex Micro](https://developers.openai.com/codex/features/codex-micro) to switch chats, dictate prompts, and answer requests in Devin Desktop on macOS. A Python bridge reads the device over **USB or Bluetooth Low Energy**. A Devin Desktop extension routes each press to the app.

**Devin Micro 0.8.2 uses layer 2.** Keep layer 1 for Codex. Tap the bottom-left touch sensor to cycle layers. Hover over **Micro** in the Desktop status bar to see the current layer. On any other layer or when the layer is unknown, the bridge pauses Devin input and key-light updates.

This is an unofficial integration. It uses internal Desktop commands and English macOS Accessibility labels, which may change between releases. No separate Cloud API key or firmware modification is required.

## Control map

With the white dial on the left, read the translucent keys left to right across each row:

```text
  Dial     [1]     [2]     Stick
   [3]     [4]     [5]      [6]
```

In **Agents → Recent**, key 1 opens the first visible chat, key 2 the second, and so on. Expanded child chats count in place. Collapsed children, Automations, and Participated don't count. Scrolling or expanding the list can change the assignments. A missing row does nothing. Run **Devin Micro: Show Agent Keys** in the Command Palette to inspect the six titles.

Double-tap the same assigned key within 350 ms to bring Devin forward if it is in the background. Focus Devin for the dial and action keys. **The stick moves the macOS pointer even when another app has focus.** Push farther to move faster and release to stop.

The table describes the [settings below](#2-apply-the-control-profile). USB and Bluetooth use the same bindings. **Cloud** follows the Agents sidebar. **Local** follows Devin Local hooks.

| Physical control | Input | Cloud / Agents | Local |
| --- | --- | --- | --- |
| Translucent keys 1–6 | `AG00`–`AG05` | Open Recent row or sidebar bot 1–6 | Open assigned session; show key list if empty |
| Dial clockwise | `ENC_CW` | Tab, once per notch | Same |
| Dial counterclockwise | `ENC_CC` | Shift+Tab, once per notch | Same |
| **Dial click** | `ENC_CLK` | **Open a new Cloud session** | Open a new Local session |
| Dial hold (at least 650 ms) | `ENC_HOLD` | Open Devin Micro settings | Same |
| Stick | `VENDOR` analog joystick | Move the pointer | Same |
| FAST | `ACT06` | Mark current Cloud session done | Cycle modes |
| APPR | `ACT07` | Approve or Allow once | Same, on supported request cards |
| REJ | `ACT08` | Decline, Deny, or Reject | Same, on supported request cards |
| SPLIT | `ACT09` | Toggle Sessions and Bots | Open a new Local session |
| MIC | `ACT10` + `ACT11` | Start dictation; tap again to stop and edit | Invoke Desktop voice input if available |
| CODEX logo | `ACT12` | Stop and send while recording; otherwise Return | Return |

**FAST:** With Devin focused, press the leftmost key in row 3 to mark the open Cloud chat done. Keep **Recent** expanded. FAST checks the current chat rather than the last key you pressed. A second press after 1.5 seconds marks the chat not done. FAST ignores Bots and an ambiguous or different selected Recent chat. Set `"ACT06": "mode"` to restore mode cycling.

**Bots:** In Cloud mode, press SPLIT to switch views. Keep the sidebar open. Keys 1–6 open the first six bots in sidebar order, without sending a message. Remove any old `ACT09` override such as `new` or `fork` to use the toggle. The dial stays on New Session with the profile below.

**Dictation:** Tap MIC, speak, then press CODEX **while recording**. Desktop's **Stop and send** finishes transcription and sends the message. To edit first, press MIC again instead. Outside dictation, CODEX sends Return to the focused Devin control, which can also activate a button or run a terminal command.

**Approvals:** Review the request first. Both decision buttons must be visible on one unambiguous request card in the focused chat. APPR never selects *Allow for this session*. REJ does not stop a task. Use the on-screen controls for unsupported prompts or macOS dialogs.

**Compatibility** — Both layers can emit the same key codes. The bridge checks the layer for Devin, but it cannot stop another controller from reacting on layer 2.

## Setup

### 1. Build and install on the Mac running Devin

Use a signed-in Devin Desktop with an English UI, Python 3.9+ (standard library only), Node.js 22 with npm, and Xcode Command Line Tools (`xcode-select --install` if missing). Clone to a permanent location. The VSIX contains the extension and native helpers built on this Mac. The Python bridge runs separately from the checkout.

**Upgrading?** Stop the existing bridge first. For a login job, check its paths with `launchctl print "gui/$(id -u)/local.devin-micro"` and unload it with `launchctl bootout "gui/$(id -u)/local.devin-micro"`. Update the checkout the bridge uses, rebuild and reinstall the VSIX from the same revision, then repeat [Start at login](#start-at-login) after checking the controls. If moving folders, [remove the old hooks](#remove) before enabling them at the new path.

```sh
git clone https://github.com/StevenConnors/devin-codex-micro.git
cd devin-codex-micro
```

From the repository root, run `node -p "require('./extension/package.json').version"` and confirm you have `0.8.2`. Then build and install the extension.

```sh
(
  cd extension &&
  npx --yes @vscode/vsce@3.6.2 package --no-dependencies --allow-missing-repository --skip-license --out ../devin-micro.vsix
) &&
/Applications/Devin.app/Contents/Resources/app/bin/devin-desktop --install-extension "$PWD/devin-micro.vsix"
```

Alternatively, select **Extensions → … → Install from VSIX…** and choose the built package. Save your work, quit Devin with **⌘Q**, and reopen **Agents**.

### 2. Apply the control profile

In Devin Desktop, run **Preferences: Open User Settings (JSON)**. Merge these keys into your user settings. If you already have `devinMicro.bindings`, add `ENC_CLK` inside it to preserve your other bindings.

```json
{
  "devinMicro.source": "cloud",
  "devinMicro.preview": true,
  "devinMicro.bindings": {
    "ENC_CLK": "new"
  }
}
```

**The dial override matters.** Without it, a short click shows the key list. Set `ENC_CLK` to `slots` to restore that behavior. To disable decisions, add `"ACT07": "off"` and `"ACT08": "off"` inside the bindings object.

### 3. Configure layer 2 and connect the Micro

On the Micro tested over USB with **firmware 0.7.0**, layer 2 started blank. If yours is blank, use a compatible device configurator over USB to copy the layer 1 vendor assignments to the same positions on layer 2. Save the layer on the device. The bridge reads these reports and does not program the keymap. See the [Work Louder setup guide](https://www.worklouder.cc/setup/codex-micro) for the layer and connection controls.

| Layer 2 control | Assignment |
| --- | --- |
| Six translucent keys, in diagram order | `KV_OAI_AG00` through `KV_OAI_AG05` |
| FAST, APPR, REJ, SPLIT, both MIC switches, CODEX | `ACT06` through `ACT12`, in order |
| Dial counterclockwise, clockwise, click | `ENC_CC`, `ENC_CW`, `ENC_CLK` |
| Analog stick | `VENDOR` |

For the moving rainbow rim, save **Rainbow** underglow on layer 2 with speed **0.55** and brightness **1**. The bridge only updates the six translucent keys.

The key colors follow [Codex Micro](https://learn.chatgpt.com/docs/features/codex-micro) except that green is reserved for PR review. The selected key pulses in its status color. Desktop exposes only some statuses through Accessibility, so an unrecognized row stays white.

| Key | Desktop status |
| --- | --- |
| Orange (amber) | Needs your input or approval, even with a green PR badge |
| Blue | Working |
| Green | PR or PR stack ready for review, including a green open, non-draft PR badge; not a CI guarantee |
| Red | Error |
| White | Idle, finished, unread or assigned without a recognized status |
| Purple | Assigned bot |
| Off | Unassigned |

Quit other apps controlling the Micro. Use a USB data cable or pair a Bluetooth-capable Micro in **System Settings → Bluetooth**. Select layer 2. The bridge prefers USB when both transports are available and retries when disconnected. Start one bridge from the repository root and leave it running.

```sh
python3 bridge/micro.py serve
```

In **System Settings → Privacy & Security**, grant only the permissions needed:

| Permission | Process and purpose |
| --- | --- |
| Input Monitoring | Terminal or the process running the bridge, if macOS blocks HID access |
| Accessibility | Devin Desktop or the helper macOS identifies, for Recent rows, button presses, focused keyboard input and pointer movement |
| Microphone | Devin Desktop, for dictation |

Relaunch the affected process after changing permissions. The bridge does not record audio; MIC uses Devin's own voice controls.

### 4. Check the connection, then enable live actions

From another terminal in the same folder:

```sh
python3 bridge/micro.py status
```

Look for `device` = `USB` or `Bluetooth Low Energy`, `layer` = `2`, `devinActive` = `true`, `editors` ≥ 1, and `feed` = `ready` in Cloud mode. Keep **Recent** visible and run **Devin Micro: Show Connection Log**. Turn the dial one notch each way. Preview should log `tab` and `shiftTab` without moving focus. Pointer movement is disabled in preview.

**Set `devinMicro.preview` to `false` to enable the controls.** Check that `pointerReady` becomes `true`, move the stick and try a short dial click to open a blank session. Switch to layer 1 and confirm the tooltip says **paused**, then return to layer 2. To check wireless operation, unplug USB, select the paired Bluetooth channel and check `status` again.

## Optional setup

### Start at login

Stop the foreground bridge with Ctrl+C first. If you already have a `local.devin-micro` job, don't install a second copy. From the permanent repository folder:

```sh
mkdir -p "$HOME/Library/LaunchAgents"
agent="$HOME/Library/LaunchAgents/local.devin-micro.plist"
python3 setup_micro.py plist > "$agent" && launchctl bootstrap "gui/$(id -u)" "$agent"
```

The LaunchAgent stores absolute paths and may need separate Input Monitoring approval. If the folder or Python interpreter moves, remove and regenerate the job.

### Follow Devin Local sessions

Set `devinMicro.source` to `local`. From the permanent folder, inspect and enable [Devin Local hooks](https://docs.devin.ai/desktop/devin-local/customizations#hooks):

```sh
python3 bridge/micro.py hook-config
python3 setup_micro.py enable-hooks
```

This updates `~/.config/devin/config.json`, preserving other settings but reformatting JSON. Restart Desktop, open a trusted workspace, and start a Local session with the bridge running. Hooks also see local CLI sessions. Slots fill in first-event order and clear on session end. After a bridge restart, sessions reappear as hooks fire.

| Local key light | Last reported event |
| --- | --- |
| White | Session started or turn stopped |
| Blue | Prompt submitted or tool running/succeeded |
| Amber | Permission requested |
| Red | Tool failed |
| Off | Unassigned or ended |

## Troubleshooting

| Symptom | Check |
| --- | --- |
| `offline` | Check the cable or Bluetooth pairing, quit competing controllers, and check Input Monitoring. A device is only reported after it answers `device.status`. |
| `editors: 0` | Confirm the extension is installed, reopen Desktop, and check that only one bridge is running. |
| `paused` or `devinActive: false` | Select layer 2. If the layer stays unknown, reconnect the Micro and check that the firmware reports `layer_index` in `device.status`. |
| Layer 2 active but no events | Check the saved layer 2 assignments. The layer number alone cannot confirm the keymap. |
| Stick does nothing | Check `VENDOR` joystick mode, preview, Accessibility and the installed VSIX version. `pointerReady` reports the extension subscription, independent of macOS permissions. |
| Empty or incorrect keys | Focus Agents, show Recent, check expanded children, and verify Accessibility access and the selected source. |
| Dial opens the key list | Apply the `ENC_CLK` override in **User** settings. |
| Events logged but nothing happens | Check preview, focus, and the connection log. A command returning does not guarantee Desktop changed its UI. |
| MIC or request keys do nothing | Show one chat with the relevant controls visible. Check permissions and English labels. Never test with an approval you don't intend to grant. |

## Development and privacy

The bridge and extension communicate through a per-user Unix socket at `~/.devin-micro/pad.sock`, not a TCP server. Processes running under the same account are trusted. Status output can contain chat titles and IDs; redact it before sharing. The bridge uses [FreeMicro's HID implementation](https://github.com/eliBenven/freemicro) with local adaptations; see the [vendored MIT license](bridge/vendor/LICENSE).

Run from the repository root on macOS:

```sh
python3 -m unittest discover -s tests -v
node --test tests/*.test.js
clang -Wall -Werror -fobjc-arc -framework Foundation tests/decision.m -o tests/decision-test && ./tests/decision-test
```

For a hardware-free check, turn **preview on** and stop any hardware bridge before starting `python3 bridge/micro.py serve --simulate`. In another terminal run `python3 bridge/micro.py press ENC_CW --ble` and look for `Preview: keyboard tab` in the connection log. Simulation uses Local slots and bypasses physical layer checks. Use hardware to verify pairing, the saved keymap and pointer motion. Stop the simulator before disabling preview.

## Remove

Stop the foreground bridge with Ctrl+C. If installed at login, run `launchctl bootout "gui/$(id -u)/local.devin-micro"` and remove `~/Library/LaunchAgents/local.devin-micro.plist`. If you enabled Local hooks, run `python3 setup_micro.py disable-hooks` from the original folder with the same Python. Uninstall **Devin Micro**, remove the `devinMicro.*` settings you added, and restart Desktop.
