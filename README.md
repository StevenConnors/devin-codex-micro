# Devin Codex Micro

Use a [Work Louder Codex Micro](https://developers.openai.com/codex/features/codex-micro) to switch chats, dictate prompts, and answer requests in Devin Desktop on macOS. A Python bridge reads the device over **USB or Bluetooth Low Energy**. A Devin Desktop extension routes each press to the app.

This is an unofficial integration. It uses internal Desktop commands and English macOS Accessibility labels, which may change between releases. No separate Cloud API key or firmware modification is required.

## Control map

With the white dial on the left, read the translucent keys left to right across each row:

```text
  Dial     [1]     [2]     Stick
   [3]     [4]     [5]      [6]
```

In **Agents → Recent**, key 1 opens the first visible chat, key 2 the second, and so on. Expanded child chats count in place. Collapsed children, Automations, and Participated don't count. Scrolling or expanding the list can change the assignments. A missing row does nothing. Run **Devin Micro: Show Agent Keys** in the Command Palette to inspect the six titles.

Double-tap the same assigned key within 350 ms to bring Devin forward if it is in the background. For the dial, stick, and action keys, focus Devin first.

The table describes the [settings below](#3-apply-the-control-profile). USB and Bluetooth use the same bindings. **Cloud** follows the Agents sidebar; **Local** follows Devin Local hooks instead.

| Physical control | Input | Cloud / Agents | Local |
| --- | --- | --- | --- |
| Translucent keys 1–6 | `AG00`–`AG05` | Open visible Recent row 1–6 | Open assigned session; show key list if empty |
| Dial clockwise | `ENC_CW` | Tab, once per notch | Same |
| Dial counterclockwise | `ENC_CC` | Shift+Tab, once per notch | Same |
| **Dial click** | `ENC_CLK` | **Open a new Cloud session** | Open a new Local session |
| Dial hold (at least 650 ms) | `ENC_HOLD` | Open Devin Micro settings | Same |
| Stick left / right | `LEFT` / `RIGHT` | Go back / forward in navigation history | Previous / next session |
| Stick up | `UP` | Toggle Plan mode | Search sessions or show the key list |
| Stick down | `DOWN` | Toggle the sidebar | Focus chat |
| FAST | `ACT06` | Cycle modes | Cycle modes |
| APPR | `ACT07` | Approve or Allow once | Same, on supported request cards |
| REJ | `ACT08` | Decline, Deny, or Reject | Same, on supported request cards |
| SPLIT | `ACT09` | Duplicate the current session | Open a new Local session |
| MIC | `ACT10` + `ACT11` | Start dictation; tap again to stop and edit | Invoke Desktop voice input if available |
| CODEX logo | `ACT12` | Return in the focused Devin control | Same |

**Dictation:** In a focused Agents chat, tap MIC, speak, then tap MIC again. Review the draft and press CODEX with the message box focused. CODEX is **Enter**, not a dedicated send button: it can also activate a focused button or run a command in a terminal.

**Approvals:** Review the request first. Both decision buttons must be visible on one unambiguous request card in the focused chat. APPR never selects *Allow for this session*. REJ does not stop a task. Use the on-screen controls for unsupported prompts or macOS dialogs.

**Compatibility:** Recent chat switching, dictation, keyboard navigation, and Mac access decisions have been exercised on hardware with firmware 0.7.0. The table lists bindings, not a guarantee that every Desktop build exposes every command. In particular, mode, plan, duplicate, and Local commands depend on the installed build.

## Setup

### 1. Build and install on the Mac running Devin

Use a signed-in Devin Desktop with an English UI, Python 3.9+ (standard library only), Node.js 22 with npm, and Xcode Command Line Tools (`xcode-select --install` if missing). Clone to a permanent location. The build compiles three macOS helpers, so build on the target Mac.

```sh
git clone https://github.com/StevenConnors/devin-codex-micro.git
cd devin-codex-micro
(
  cd extension &&
  npx --yes @vscode/vsce@3.6.2 package --no-dependencies --allow-missing-repository --skip-license --out ../devin-micro.vsix
)
/Applications/Devin.app/Contents/Resources/app/bin/devin-desktop --install-extension "$PWD/devin-micro.vsix"
```

Alternatively, select **Extensions → … → Install from VSIX…** and choose the built package. Save your work, quit Devin with **⌘Q**, and reopen **Agents**.

### 2. Connect the Micro and grant permissions

Quit any other app controlling the Micro. Connect via USB, or pair it in **System Settings → Bluetooth** and unplug USB. The bridge prefers USB when both are available and retries when disconnected. Start one bridge from the repository root and leave it running:

```sh
python3 bridge/micro.py serve
```

In **System Settings → Privacy & Security**, grant only the permissions needed:

| Permission | Process and purpose |
| --- | --- |
| Input Monitoring | Terminal or the process running the bridge, if macOS blocks HID access |
| Accessibility | Devin Desktop or the helper macOS identifies, for Recent rows, button presses, and focused keyboard input |
| Microphone | Devin Desktop, for dictation |

Relaunch the affected process after changing permissions. The bridge does not record audio; MIC uses Devin's own voice controls.

### 3. Apply the control profile

In Devin Desktop, run **Preferences: Open User Settings (JSON)**. Merge these keys into your user settings. If you already have `devinMicro.bindings`, add `ENC_CLK` inside it rather than replacing your other bindings.

```json
{
  "devinMicro.source": "cloud",
  "devinMicro.preview": true,
  "devinMicro.bindings": {
    "ENC_CLK": "new"
  }
}
```

**The dial override matters:** without it, a short click shows the key list. Set `ENC_CLK` to `slots` to restore that behavior. To disable decisions, add `"ACT07": "off"` and `"ACT08": "off"` inside the bindings object.

### 4. Check the connection, then enable live actions

From another terminal in the same folder:

```sh
python3 bridge/micro.py status
```

Look for `device` = `USB` or `Bluetooth Low Energy`, `editors` ≥ 1, and `feed` = `ready` in Cloud mode. Keep **Recent** visible and run **Devin Micro: Show Connection Log**. Turn the dial one notch each way; preview should log `tab` and `shiftTab` without moving focus.

**Set `devinMicro.preview` to `false` to enable the controls.** Try a short dial click to open a blank session. To check wireless operation, unplug USB, wait for Bluetooth to connect, and check `status` again. No remapping is needed.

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
| Lavender | Session started |
| Blue | Prompt submitted or tool running/succeeded |
| Pulsing amber | Permission requested |
| Red | Tool failed |
| Green | Turn stopped, not necessarily successful |
| Off | Unassigned or ended |

## Troubleshooting

| Symptom | Check |
| --- | --- |
| `offline` | Check the cable or Bluetooth pairing, quit competing controllers, and check Input Monitoring. A device is only reported after it answers `device.status`. |
| `editors: 0` | Confirm the extension is installed, reopen Desktop, and check that only one bridge is running. |
| Empty or incorrect keys | Focus Agents, show Recent, check expanded children, and verify Accessibility access and the selected source. |
| Dial opens the key list | Apply the `ENC_CLK` override in **User** settings. |
| Events logged but nothing happens | Check preview, focus, and the connection log. A command returning does not guarantee Desktop changed its UI. |
| MIC or request keys do nothing | Show one chat with the relevant controls visible. Check permissions and English labels. Never test with an approval you don't intend to grant. |

## Development and privacy

The bridge and extension communicate through a per-user Unix socket at `~/.devin-micro/pad.sock`, not a TCP server. Processes running under the same account are trusted. Status output can contain chat titles and IDs; redact it before sharing. The bridge uses [FreeMicro's HID implementation](https://github.com/eliBenven/freemicro) with local adaptations; see the [vendored MIT license](bridge/vendor/LICENSE).

Run from the repository root on macOS:

```sh
python3 -m unittest discover -s tests -v
node --test tests/actions.test.js
clang -Wall -Werror -fobjc-arc -framework Foundation tests/decision.m -o tests/decision-test && ./tests/decision-test
```

For a hardware-free check, turn **preview on** and stop any hardware bridge before starting `python3 bridge/micro.py serve --simulate`. In another terminal run `python3 bridge/micro.py press ENC_CW --ble`. The simulator tests the input path, not real pairing. Stop it before disabling preview.

## Remove

Stop the foreground bridge with Ctrl+C. If installed at login, run `launchctl bootout "gui/$(id -u)/local.devin-micro"` and remove `~/Library/LaunchAgents/local.devin-micro.plist`. If you enabled Local hooks, run `python3 setup_micro.py disable-hooks` from the original folder with the same Python. Uninstall **Devin Micro**, remove the `devinMicro.*` settings you added, and restart Desktop.
