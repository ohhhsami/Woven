# Woven

Woven is a Mac app for building interactive prototypes with a coding agent. Collect references on the **Board**, describe a project in **Chat**, then try it in **Preview**. On the **Canvas**, you can trace a screen back to its assets, change one illustration, or keep two versions side by side.

![Woven's design catalog and an example trail guide open in Preview](docs/woven-social-preview.jpg)

[Install the desktop app](#install-on-mac) · [Connect an agent](#connect-an-agent) · [Build a prototype](#build-your-first-prototype) · [Board](#give-woven-visual-references) · [Sharing](#share-or-export) · [Troubleshooting](#troubleshooting)

## Install on Mac

**[Download Woven for Mac](https://github.com/heysami/Woven/releases/latest)** and choose **Woven-macos.zip**. If GitHub shows a 404, sign in with an account that has repository access.

The desktop app requires macOS 13 or later and an internet connection for setup. It includes the editor and automatically installs missing tools.

1. Double-click **Woven-macos.zip** in Downloads. Drag **Woven.app** into **Applications**.
2. Open **Woven** from Applications. If it opens normally, skip to step 4.
3. **If macOS says it can't verify the developer**, close the alert. Apple hasn't notarized Woven yet. Only proceed if you downloaded the app from the official Woven release and trust it. Open **Terminal**, paste this command and press **Return**. It removes the download quarantine flag from this copy of Woven.

   ```bash
   xattr -d com.apple.quarantine "/Applications/Woven.app"
   ```

   Open **Woven** again. If you prefer to skip Terminal, use [Apple's Open Anyway option](https://support.apple.com/en-us/102445) under **System Settings > Privacy & Security** after the blocked launch.

4. Let Woven finish setup. If Apple's Command Line Tools installer appears, click **Install**. Allow access to Documents when macOS asks so Woven can create your workspace.

For everyday use, open **Woven** from Applications or pin it to your Dock. The app starts the local server for you.

Woven shows a checklist on first launch and checks again on later launches. If something is missing, the checklist reappears.

<img src="docs/screenshots/mac-setup.png" width="480" alt="Woven setup has finished checking Python, Node.js and the local server and is installing the shader render check.">

| What Woven checks | What happens automatically |
| --- | --- |
| Apple Command Line Tools, Python 3.9+, Node.js 18+ and npm | Woven uses compatible installations it finds. It opens Apple's installer when needed and puts a fallback Python or Node.js in `~/Woven/runtime/`. |
| Editor and local server | Woven unpacks the bundled editor, starts its local server and opens the editor in an app window. If a Woven server is already running on the configured port, the app connects to it. |
| Local tools | When the app starts the server, it installs missing tools for background removal (`rembg`), share links (`cloudflared`), shader compilation (`glslang`) and render checks (Playwright and Chromium). |

**You choose a coding agent and sign in.** Media provider keys, Blender, user testing and Figma integration are optional. If you already have an agent and the required tools, you can [go straight to Projects](#build-your-first-prototype).

For updates, use **Check for Updates** in the Woven menu bar. When an update is ready, finish any active runs and choose **Restart Daemon** to apply it. Your projects live separately from the installed editor.

## Connect an agent

Open **Projects** using the folder icon. On a fresh workspace, Woven shows a setup card if it still needs a model or a required tool. If you land on the Board, **Finish setup** takes you there.

1. Choose **Install a CLI** to see the install and sign-in commands for **Claude Code**, **Codex**, **opencode** and **Gemini CLI**. Pick one, run its commands in Terminal and complete sign-in.
2. Click **I've installed it · refresh**. If you already use one of these tools, choose **I've already set one up · refresh** on the first screen instead.
3. Choose your chat send key and click **Next**. You can leave the model and orchestrator defaults in place for your first build.
4. Under **Local services**, wait for the required tools to finish. On **Done**, click **Got it**. The quick tour shows you how to start a project.

<img src="docs/screenshots/01-onboarding-step1.png" width="480" alt="First setup step with Install a CLI, refresh and chat send key choices.">

<details>
<summary>See the CLI commands and the remaining setup screens</summary>

### Agent model

The dialog has a **Copy** button for each command. The install command sets up the CLI and the second command starts sign-in.

<img src="docs/screenshots/02-onboarding-cli-picker.png" width="700" alt="Install a model CLI dialog with four providers and their command pairs.">

### Models & keys

Add only the providers your work needs. For example, fal.ai supports images and video, Quiver AI generates SVG, ElevenLabs provides audio, Meshy creates 3D models and Exa supplies web search. You can change these later in **Settings > Model Config > API keys**.

An API key alone can run simple prompts with a supported text provider. **Continue without agents** leaves chat, agent workflows and orchestrators disabled until you connect a CLI.

<img src="docs/screenshots/03-onboarding-asset-providers.png" width="480" alt="Provider key rows with links to get keys and a collapsed Default models section.">

### Orchestrators

An orchestrator coordinates specialists for a task such as choosing an art direction or building a game. These switches set defaults for new projects. Open **Settings > Orchestrators** inside a project to change its selection.

<img src="docs/screenshots/03c-onboarding-orchestrators.png" width="480" alt="Orchestrator switches for Art Director, Creative visual, Game experience and Hero 3D.">

### Local services

This screen automatically tries to install any missing required services. **New project** needs cloudflared, glslang and Shader render-verify. Background removal is optional in the editor, even though the Mac app installs it. Choose **Install Blender** here if you need it for 3D work.

<img src="docs/screenshots/03b-onboarding-local-skills.png" width="480" alt="Local services with four tools installed and an optional Install Blender button.">

### Done

**All set!** confirms the agent CLI and required services are ready. You can return to user testing and Figma setup later.

<img src="docs/screenshots/03d-onboarding-done.png" width="480" alt="All set screen with optional user testing, Send to Figma, browser information and Got it.">

</details>

## Build your first prototype

In **Projects**, click **New project** or **Create your first project**. The arrow beside **New project** also lets you start **From GitHub**.

![Projects tab with the folder icon selected and both project creation buttons visible](docs/screenshots/04-projects-landing.png)

Name the project **Weekend Walks**. Woven shows the folder ID `weekend-walks`. Leave **No design system** selected, keep the other defaults and click **+ Create**. This starts a blank canvas. You can ask the agent to create a design system as part of the build.

<details>
<summary>See the project form and design system options</summary>

<img src="docs/screenshots/05-new-project-wizard.png" width="420" alt="Weekend Walks project form with an optional export folder, design system, brand, orchestrators and MCP servers.">

- **Template design system** offers two starting points. Choose **Gallery based** for written guidance and sample components, or **Code based** for [reusable components](docs/features/component-ds-format.md). Click **Customize** to preview a style on several layouts before tuning the details.
- **Existing global design system** links a system another project has promoted to the workspace. You can push and pull changes between them.
- **Brand** gives a brand's preferences priority over your own. **Orchestrators** and **MCP servers** control which specialists and connected tools the project can use.
- **Export folder** sets the destination for exported assets. You can change it in **Settings > Exports**.

![Code based template customizer with a landing page preview, layout tabs and a choice of visual styles](docs/screenshots/customize.png)

</details>

### Send a brief

Paste this into **Your workflow is empty** and click **Send**. You can also drop reference images or files into the box.

> Build Weekend Walks, a responsive trail guide. Show three walks with distance, time and difficulty. Draw the landscapes in SVG. Let me save walks, see the count and remove them from Saved. Include an empty state.

![The Weekend Walks brief in the Canvas composer, ready to send](docs/screenshots/canvas.png)

Follow the run in **Chat**. If the agent offers visual directions, choose one there. For later changes, **Normal** starts work directly, **Plan** lets you review the proposed changes first, and **Triage** examines the impact without editing. The model menu lets you choose a model for a thread. See [Model per part](docs/features/model-policy.md) for workspace defaults.

### Try the result

Woven switches to **Preview** as the first prototype takes shape. Use the desktop, tablet and mobile buttons above the page to check how it adapts. Here is one example of the trail guide with **Heron Lake** saved. Your design will vary.

![Example Weekend Walks prototype showing three illustrated trails, a selected bookmark and Saved (1)](docs/screenshots/preview.jpg)

Starting with no saved walks, save two and open **Saved**. Remove one and check that the count drops to one. Remove the last one and check what the empty list says. For a follow-up, try asking the same chat to “Remember my saved walks after I reload the page.”

### Keep iterating

- **Canvas** shows how prompts, tools and outputs connect. The bottom toolbar has whiteboard tools, **Nodes** and **App nodes**. Use **Prototypes & HTML** or **Visual assets** on the left to find a result.
- To compare two takes, branch an asset into a sibling node. Pin a version you want to keep, or restore a previous version. [How asset versions work](docs/features/asset-versioning.md)
- Use the right side of the editor for tasks, comments and Git. The **…** menu beside **Preview** opens additional views including **Testing**, **Architecture** and **Develop**.

## Give Woven visual references

The **Board** is the first icon on the home screen. Open **Catalog** to browse styles, photography, illustration, motion, materials, fonts and other references. Try searching for a style, open a card and mark the part you like. A note like “Keep the muted greens, but use larger labels” gives the agent a specific preference to work with.

![Board with Catalog selected, filters for Vibes and Patterns, a search box and visual reference cards](docs/screenshots/board.jpg)

**My taste** collects your pins, reactions and notes. Drag in your own references or use **Add**. **Suggestions** holds finds from the Caretaker for you to review before adding them to the catalog. See the [Board guide](docs/features/catalog-board.md) for brands, regions and filters.

## Share or export

Open **Share** in the project toolbar. **Prototype / HTML** is for individual pages and prototypes, **Visual Assets** is for artwork, and **Project** starts a [live co-editing session](docs/features/live-session.md). Guests in a live session use the host's agent.

| Review link | What the reviewer sees | Does your Mac need to stay online? |
| --- | --- | --- |
| **Hosted** | An uploaded snapshot. Choose **Update snapshot** after edits. | No |
| **Stable link** | The live prototype at a reusable address. | Yes |
| **Randomised URL** | The live prototype at a temporary address. Copy the new URL after a restart. | Yes |

Available options depend on your sharing configuration. Manage links and review comments from **Shares** on the home screen. For a file handoff, use **Export** on the selected asset. To send editable layers to Figma, follow **Settings > Send to Figma**.

<details>
<summary>Developer instructions for running the editor from source</summary>

From a checkout or the unpacked `Woven-<tag>.zip`, double-click **editor/serve.command** in Finder or run the following from the repository root.

```bash
open editor/serve.command
```

The launcher checks and installs prerequisites, starts the server and opens [the editor](http://localhost:5731/editor/) in your browser. Use **Local services** in setup to finish installing required tools. The editor has no build step.

If Python, Node.js and npm are already available, you can start the server directly. This skips the launcher checks. Create the workspace directory first, then open the URL printed in Terminal.

```bash
mkdir -p "$HOME/WovenProjects"
TH_WORKSPACE_DIR="$HOME/WovenProjects" python3 editor/serve.py
```

For Mac app builds and release packaging, see the [Mac app guide](macapp/README.md) and [release workflow](.github/workflows/release.yml).

</details>

## Where your work lives

The Mac app uses `~/Documents/Woven/` by default. A fresh source checkout uses the repository root unless you set `TH_WORKSPACE_DIR`. One project can contain several prototypes.

```text
<workspace>/
  workspace.json                     Project registry
  design-systems/                    Shared design systems
  projects/<project-id>/
    source/<prototype-id>/           HTML, CSS, JavaScript and assets
    design-systems/                  Project design systems
    editor/                          Canvas data and chat history
    workflow/workflow.json           Nodes, connections and whiteboard
    workflow/runs/                   Asset versions
    workflow/views/                  Saved combinations of asset versions
```

Woven stores provider keys separately in `~/.test-harness/media-config.json`. Keep this file private. The Mac app keeps editor releases under `~/Woven/app/` and writes its server log to `~/Library/Logs/Woven/daemon.log`.

## Troubleshooting

| Symptom | What to try |
| --- | --- |
| Setup stops during installation | Read the failed row and choose **Retry**. For local tool failures, **Continue** opens the editor. Retry missing tools under **Settings > Things to install**. |
| **New project** is disabled | Check that Woven detects a CLI or provider key and all three required local services. Use **Re-check** after an install. The shader render check downloads Chromium and can take a few minutes. |
| Terminal says `npm` is missing when installing a CLI | If Woven installed Node.js for you, run `export PATH="$HOME/Woven/runtime/node/bin:$PATH"` in that Terminal window, then retry the CLI command. |
| A CLI is installed but agents are disabled | Run the CLI in Terminal and complete sign-in. If you just changed your shell path, reopen Woven and refresh detection. A provider key alone only enables simple prompts. |
| An image, video or audio node needs a key | Check the selected provider under **Settings > Model Config > Default models**, then add its key under **API keys**. |
| The app window is blank or video shows a still | Try [the browser editor](http://localhost:5731/editor/) while the app is running. See [Mac rendering recovery](macapp/README.md#blank-window-on-launch). |
| The server is down or port 5731 is busy | Use **Restart Daemon** in the Mac app. For a separate source server, run `EDITOR_PORT=5740 python3 editor/serve.py` and open the URL it prints. Avoid running two servers on one workspace. |
| A reviewer sees an old page or a dead link | For **Hosted**, update the snapshot. For a live link, keep Woven running and copy the active address from **Shares**. |
