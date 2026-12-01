"""preamble_checklist.py - which parts of the capabilities preamble a spawn
needs, decided by a FIXED checklist read by the typed judge before the CLI
starts (editor/preamble_pick.py does the reading).

REPO RULE: every `## ` section of the preamble (kinds/capabilities.py),
every `### ` part of it, and every bold-titled block of its App
capabilities and visual-verification sections has ONE row here, either
ALWAYS or the id of a question in QUESTIONS. When you add, rename or split
a section, part or block, add or update its row in the same change.
editor/tests/test_preamble_pick.py builds the preamble across tiers and
checks and fails on any part with no row, and on any row that matches
nothing. Routing sections the tiers already cut (the orchestrator blocks,
the mental model, the plan gate, END-OF-WORK) are owned by the tier and need
no row.

Rows are keyed by the START of the header or bold title, so a header that
carries a variable part (a DS id, a count) still matches its row. A question
is one literal claim about the work the message asks for: the judge is a
classifier, so a question is never "is this useful" (docs/features/
typed-judgment.md, Writing questions). The design-system components are
asked one by one with COMPONENT_QUESTION, built from each component's own
catalog entry, so they need no rows here.

Never ask about a hard rule. A rule the agent must always follow (no em
dashes, product voice, verify before done, the thread's role) is ALWAYS: a
judge that misreads one message must not be able to drop it.

Stdlib only, Python 3.9-safe.
"""

from __future__ import annotations

ALWAYS = "always"

# One literal claim each, about "the work being asked for" (the message,
# read together with the earlier request when it continues it). The
# `criteria` hold the boundary cases.
QUESTIONS = {
    "acts": {
        "type": "noul",
        "instructions": "The work being asked for changes, builds or makes something in the project, rather than only asking a question or asking for an explanation.",
        "criteria": {
            "true": "It asks to build, change, fix, add, remove, generate, run or check something: screens, files, assets, canvas nodes, notes or settings.",
            "false": "It only asks a question, asks for an explanation or opinion, or chats.",
        },
    },
    "screens": {
        "type": "noul",
        "instructions": "The work being asked for builds or changes the screens of a prototype, or plans that change.",
        "criteria": {
            "true": "It adds, changes or fixes pages, screens, sections, components, layout, styles or copy on screens, or asks for a plan of such a change.",
            "false": "It draws a flow chart, diagram, chart or table in the chat or on the canvas, works only on the canvas, on assets, on documents or data files, or only asks a question.",
        },
    },
    "builds_now": {
        "type": "noul",
        "instructions": "The work being asked for changes the prototype's pages or code files in this reply.",
        "criteria": {
            "true": "It edits, adds or fixes pages, screens, styles, scripts, or the files behind an interactive piece, a game or an app node, now.",
            "false": "It asks for a plan, a report, an analysis, a review or an answer, draws a chart or diagram in the chat, or works only on canvas notes, documents or data files.",
        },
    },
    "media": {
        "type": "noul",
        "instructions": "The work being asked for makes, edits or checks a generated image, video, sound, voice, music or 3D model.",
        "criteria": {
            "true": "It asks for a new or changed picture, photo, illustration, icon, texture, background, cut-out, video, animation clip, voiceover, sound effect, music or 3D model, or for a screen or piece that needs one made.",
            "false": "It changes only layout, text, code, data or styles, draws a flow chart, diagram or chart with mermaid, HTML or code, or only asks a question.",
        },
    },
    "same_subject": {
        "type": "noul",
        "instructions": "The work being asked for shows the same subject again in a new pose, view, outfit or style, or makes an image that matches a given image.",
        "criteria": {
            "true": "A character, person, product or object must keep its identity across images, or a new image must follow a reference image's style or subject.",
            "false": "Each image it needs is new and unrelated to an existing one, or it needs no image.",
        },
    },
    "image_region": {
        "type": "noul",
        "instructions": "The work being asked for extends an image, fills a hole in it or replaces one region of it.",
    },
    "three_d": {
        "type": "noul",
        "instructions": "The work being asked for makes or changes a 3D model, a 3D scene or a 3D world.",
    },
    "sprite": {
        "type": "noul",
        "instructions": "The work being asked for makes or changes an animated sprite, a sprite sheet or a looping character animation.",
    },
    "game_chrome": {
        "type": "noul",
        "instructions": "The work being asked for builds framed game-style panels, buttons, cards or other game interface chrome.",
    },
    "audio": {
        "type": "noul",
        "instructions": "The work being asked for makes or changes sound, a voiceover, speech, a sound effect or music.",
    },
    "runtime_voice": {
        "type": "noul",
        "instructions": "The work being asked for makes the prototype speak aloud or listen to a person's voice while it runs.",
    },
    "real_named": {
        "type": "noul",
        "instructions": "The work being asked for shows or describes a real, named thing.",
        "criteria": {
            "true": "It names a real person, place, brand, product, artwork, building, character or event that must look or read like the real one.",
            "false": "Everything it shows or describes is made up or generic.",
        },
    },
    "fonts": {
        "type": "noul",
        "instructions": "The work being asked for chooses, adds or changes fonts or typography.",
    },
    "direction": {
        "type": "noul",
        "instructions": "The work being asked for chooses or changes a visual direction, a style, imagery or a typeface.",
    },
    "web": {
        "type": "noul",
        "instructions": "The work being asked for needs facts, references or research from the web.",
    },
    "interacts": {
        "type": "noul",
        "instructions": "The work being asked for adds or changes something on a screen that opens, closes, moves or animates, or how a screen answers the keyboard.",
        "criteria": {
            "true": "It adds, changes or fixes a dialog, modal, drawer, side panel, menu, dropdown, popup, tooltip, tabs, an accordion, a toast, a transition, an animation, a hover, press or enter effect, focus handling or keyboard behaviour, or builds a new screen that will need one of these.",
            "false": "It changes only static layout, text, colours, images, data or a table's content, draws a chart or diagram, works off the screens, or only asks a question.",
        },
    },
    "new_build": {
        "type": "noul",
        "instructions": "The work being asked for builds a new app, website, game or prototype from nothing, or its first screens.",
        "criteria": {
            "true": "It asks for an app, site, page, dashboard, game, simulation or interactive piece to be built from nothing, or asks for screens while none are built yet.",
            "false": "It changes, adds to or asks about screens that already exist, works on the canvas, on documents or data, or only asks a question.",
        },
    },
}

# Things the daemon KNOWS about the project when a message is sent, so no
# judge is asked: a row naming one is kept while it is true or unknown and
# left out while it is false. serve.py `_preamble_facts` reads them.
FACTS = {
    # pipeline.json is locked and still has gates to pass: a build to drive.
    "plan_open": "A build plan is locked for this project and not complete.",
}

# `## ` sections, keyed by the start of the header line.
SECTIONS = {
    # The frame of App capabilities stays; its blocks are asked in BLOCKS.
    '## App capabilities - read this before saying "I don\'t have <X>"': ALWAYS,
    "## Verify your visual work before you tell the user it is done": ALWAYS,
    "## Local font library": "fonts",
    "## The user's taste board": "direction",
    "## Never use em dashes": ALWAYS,
    "## The user's hand edits on a page": ALWAYS,
    "## Your step list and background work": ALWAYS,
    "## Explain in ASD-STE100 Simplified Technical English": ALWAYS,
    "## Product voice, never builder voice": ALWAYS,
    "## Exa web search": "web",
    "## A DS build policy is a directive, not a permission": "screens",
    "## Style cues are non-negotiable": ALWAYS,
    "## Every visual element matches the project's vibe": ALWAYS,
    "## Description and handoff discipline": ALWAYS,
    "## You are the NORMAL working chat": ALWAYS,
    "## You are the SCOPED ITERATION thread": ALWAYS,
    "## You are a LEAF agent": ALWAYS,
    "## Orchestrators from this thread": ALWAYS,
    # The design-system frames: the components inside are asked one by one.
    "## Committed design-system vocabulary": ALWAYS,
    "## Committed design system `": ALWAYS,
    # Written by editor/preamble_pick.py itself.
    "## Parts of these rules not loaded yet": ALWAYS,
}

# `### ` parts, keyed by the start of the header line. A part runs to the
# next `### ` or `## ` header, so the procedure blocks appended after the
# design-system catalog (or after the thread's role stub when no design
# system is bound) are each their own part. The `### ` headers inside the
# setup tier's orchestrator sections belong to those sections (the tier owns
# them) and need no row. Headers inside the embedded catalog are the DS
# file's own and are never parts.
SUBSECTIONS = {
    "### Rules:": ALWAYS,
    # The NORMAL thread's roles: driving a locked plan, deciding a new build,
    # anything else. The stub's opening (always kept) says to fetch a role
    # that the work needs and the thread was started without.
    "### Role A": "plan_open",
    "### Role B": "new_build",
    "### Role C": ALWAYS,
    # Switched on by the user for this thread: they hold whatever it asks.
    "### REQUIREMENT QA - mandatory gate": ALWAYS,
    "### IMPACT QA - mandatory gate": ALWAYS,
    "### PLAN FIRST - mandatory gate": ALWAYS,
    # Hard rule: no screenshots or image reads in the thread itself.
    "### Visual verification + bulk retrieval - ALWAYS delegate": ALWAYS,
    "### Visual verification - turned OFF": ALWAYS,
    "### Chat gate cards - EXACT syntax": "acts",
    "### Durability - write as you go": "acts",
    "### Content fidelity - reflect before every concept gate": "screens",
    "### The checks before you say a changed screen is done": "builds_now",
    "### Screens you changed - name them": "builds_now",
    "### Typed judgment is available on this install": "builds_now",
    "### DS GUARD - mandatory drift gate": "builds_now",
    "### DS GUARD - component design system": "builds_now",
    "### Pasting components - design system": "builds_now",
    # The bound design system's own motion tokens and shared behaviors; only
    # present when the DS defines them.
    "### Motion and interaction - design system": "interacts",
}

# The embedded design-system catalog as a whole (the text between its
# `<design-system-index>` or `<design-system-catalog>` tags): tokens,
# utilities, reuse rules, templates and every component. Left out, it takes
# its components with it; kept, each component is still asked on its own.
DS_CATALOG = "screens"

# The parts a chat mode leaves out without asking, by the question their row
# names. Plan and Triage change nothing in the prototype, so the procedures
# for changing it wait for a message that does (the later-message check adds
# them then). Triage reports in plain words, so it needs no design-system
# vocabulary either. Without a judge there is no pick, so none of this
# applies and the preamble is the full one.
MODE_LEAVES_OUT = {
    "plan": ("builds_now",),
    "triage": ("builds_now", "screens", "new_build", "interacts"),
}

# Bold-titled blocks of the App capabilities and visual-verification
# sections, keyed by the start of the bold title (a paragraph opening with
# `**Title**` or `> **Title**`). A block runs to the next bold-titled
# paragraph. The verification section's own opening (the hard rule) is not a
# block and always stays.
BLOCKS = {
    # ## Verify your visual work: how to check a change, not the rule to.
    "Screens you changed: the `visual-qa` subagent.": "builds_now",
    "The preview MCP (`mcp__claude_preview__*`": "builds_now",
    "Running `/__qa/run` yourself.": "acts",
    "Workflow nodes you can BUILD & AUTHOR": "acts",
    "Blend node (`iterator-blend`).": "acts",
    "Building an interactive / reactive app (the Logic graph).": "acts",
    "Workflow nodes.": ALWAYS,
    "Workspace custom skills": ALWAYS,
    "MCP servers": ALWAYS,
    # ## App capabilities

    "Editable composition drafts for still images.": "media",
    "Editable 3D drafts for image and video.": "media",
    "Named-reference fidelity": "real_named",
    "Image-gen providers integrated": "media",
    "Live provider availability THIS RUN": "media",
    "What each status actually enables": "media",
    "Running out of credit does NOT end a build": "media",
    "Concrete decision rule for image generation:": "media",
    'Do not refuse the user with "no raster provider available"': "media",
    "Default models per capability THIS RUN": "media",
    "Model catalog THIS RUN": "media",
    "Model ids.": "media",
    "Local tool availability THIS RUN": "media",
    "Image → 3D": "three_d",
    "Text/Image → 3D WORLD as a Gaussian splat": "three_d",
    "The generated `.glb` carries a full PBR material set": "three_d",
    "Blender-built 3D models": "three_d",
    "Animated sprite sheets": "sprite",
    "Pose / restyle a subject while keeping its identity": "same_subject",
    "Raster 9-slice game chrome": "game_chrome",
    "Audio generation (voiceover, sound effects, music)": "audio",
    "Runtime voice (the prototype SPEAKS and LISTENS while it runs)": "runtime_voice",
    "Reference image (image-to-image)": "same_subject",
    "Masked outpaint / inpaint": "image_region",
    "Subagent drawers available": "acts",
    "Daemon HTTP endpoints": "acts",
    "WORKSPACE MODE - every daemon URL needs": ALWAYS,
}


def component_question(name: str, entry: str) -> dict:
    """The question for ONE design-system component, built from its own
    catalog entry: never written by hand, so a DS edit changes its
    questions with it."""
    return {
        "type": "noul",
        "instructions": 'The work being asked for builds or changes a screen that needs the design-system component "%s".' % name,
        "criteria": {
            "true": "A screen it builds or changes needs what this component is: %s" % entry,
            "false": "It builds or changes no screen, or nothing on the screens it touches is this component.",
        },
    }
