"""make_starter.py - regenerate editor/default-component-design-system/.

    python3 editor/tools/ds/starter/make_starter.py

The component starter is GENERATED from the document starter
(editor/default-design-system): its CSS is split per block by split.py, so the
tokens and class names stay identical and the new-project customizer's token
overrides and style overlays apply to both kinds. The block catalog (props,
templates, examples, behaviors) is blocks.py, the icons icons.py, the sample
pages and DESIGN.md pages.py, the shared behaviors (services/) and the motion
presets (foundations/motion.css) services.py. Edit those, never the output,
and rerun this whenever the document starter changes. Stdlib only, 3.9-safe.
"""
import json
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import blocks as BL  # noqa: E402
import icons  # noqa: E402
import pages  # noqa: E402
import services  # noqa: E402
import split  # noqa: E402

REPO = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "..", "..", ".."))
SRC = os.path.join(REPO, "editor", "default-design-system")
OUT = os.path.join(REPO, "editor", "default-component-design-system")

TYPO = ["display", "h1", "h2", "h3", "h4", "h5", "h6", "text-base", "text-s", "text-xs", "text-strong", "text-stronger",
        "text-muted", "text-subtle", "title-page", "title-overlay", "title-paragraph", "title-mini", "mono", "tnum", "bignum"]
DROP = ["overlay-stage", "spacer-xxs", "spacer-xs", "spacer-s", "bulk-bar", "cell-lg"]

# Template stylesheets split into blocks, in the template's cascade order
# (all.css: styles.css, then the component partials; a page links its shell
# after all.css).
SOURCES = ["styles.css", "components/data-dense.css", "components/doc.css", "components/charts.css",
           "shells/app-shell.css", "shells/marketing-shell.css", "shells/mobile-shell.css", "shells/storefront-shell.css"]

# Per source file: exact selector -> new selector, or None to drop the rule.
RENAME = {
    # app-shell.css and marketing-shell.css never loaded together in the
    # template; here both live in the topbar block, so the app bar's base
    # rule gets its own modifier instead of styling every .topbar.
    "shells/app-shell.css": {".topbar": ".topbar--app"},
    # generic flat-row states: the starter keeps them on table rows only
    # (.row is the stack block)
    "components/data-dense.css": {".row--selected": None, ".row--active": None},
    # the storefront shell repeats the marketing shell's container and brand
    # rules; only its smaller brand mark is its own
    "shells/storefront-shell.css": {".shell-wrap": None, ".topbar__brand": None,
                                    ".topbar__brand img": ".topbar--store .topbar__brand img",
                                    ".topbar__brand svg": ".topbar--store .topbar__brand svg"},
}

# Per owning block: class names the starter renames. Chart marks get BEM names
# so generic page classes (.grid, .line, .center) never read as DS classes;
# borrowed classes of other blocks (.vsep, .status__time) get the owner's own.
CLASS_RENAME = {
    "table": {"row--selected": "table__row--selected", "row--active": "table__row--active"},
    "phone": {"status__time": "phone__time", "status__glyphs": "phone__glyphs"},
    "grid-legend": {"vsep": "dg-legend__sep"},
    "sparkline": {"line": "sparkline__line", "fill": "sparkline__fill", "dot": "sparkline__dot"},
    "chart": dict([(c, "chart__" + c) for c in ("grid", "axis", "tick", "line", "dot", "fill", "stroke", "area", "arc", "track", "center")]
                  + [("grid-line", "chart__grid"), ("axis-line", "chart__axis"), ("bar", "chart__bar"), ("series", "chart__series")]
                  + [(c + "--" + str(n), "chart__" + c + "--" + str(n)) for c in ("bar", "series", "fill", "stroke", "arc") for n in range(1, 6)]),
}

LITERALS = [
    (r"#ffd337\b", "var(--focus-ring)"),
    (r"#082b6e\b", "var(--login-grad-from)"),
    (r"#074ecf55\b", "var(--login-grad-tint)"),
    (r"#7fb9ee55\b", "var(--login-glow)"),
    (r"#F6F6F6\b", "var(--surface-default)"),
    (r"#FAFAFB\b", "var(--surface-default)"),
    (r"#737476\b", "var(--fg-subtle)"),
    (r"#E5E7EB\b", "var(--border-default)"),
    (r"var\(--tint-50,\s*rgba\(255,\s*255,\s*255,\s*\.5\)\)", "var(--tint-50)"),
    (r"rgba\(255,\s*255,\s*255,\s*\.12\)", "var(--tint-12)"),
    (r"rgba\(255,\s*255,\s*255,\s*\.18\)", "var(--tint-18)"),
    (r"rgba\(0,\s*0,\s*0,\s*\.12\)", "var(--shade-12)"),
    (r"#ffffff\b|#fff\b", "var(--white)"),
]
# The select's chevron as a data URI (light ink, and the dark-scheme ink).
SELECT_CHEVRON_LIGHT = 'url("data:image/svg+xml,%3Csvg xmlns=\'http://www.w3.org/2000/svg\' width=\'16\' height=\'16\' viewBox=\'0 0 24 24\' fill=\'none\' stroke=\'%2353565A\' stroke-width=\'2\'%3E%3Cpath d=\'M6 9l6 6 6-6\'/%3E%3C/svg%3E")'
SELECT_CHEVRON_DARK = SELECT_CHEVRON_LIGHT.replace("%2353565A", "%23A5A7AB")

EXTRA_TOKENS = ("  /* ---- added by the component split: values that were literals in block rules ---- */\n"
                "  --focus-ring:#ffd337; --tint-12:rgba(255,255,255,.12); --tint-18:rgba(255,255,255,.18); --shade-12:rgba(0,0,0,.12);\n"
                "  --login-grad-from:#082b6e; --login-grad-tint:#074ecf55; --login-glow:#7fb9ee55;\n"
                "  /* ink on the always-dark site footer; styles never re-point it */\n"
                "  --on-dark:#FFFFFF;\n"
                "  /* the logo's accent dot: the brand secondary, fixed so a style's palette never greys it */\n"
                "  --logo-dot:#E20E10;\n"
                "  /* the select's chevron, a token so dark mode and styles keep it */\n"
                "  --select-chevron:" + SELECT_CHEVRON_LIGHT + ";\n"
                "  /* width / height of the logo; the customizer rewrites it for an uploaded logo */\n"
                "  --logo-aspect:1;\n")

# Contrast fixes on split rules (block -> [(old, new)]). The template paired
# white text with fills that the styles and dark mode re-point: text on a
# primary fill uses --on-primary (pastel makes the fill light and sets a dark
# on-primary), the top menu takes the chrome gradient tokens the sidebar uses,
# and red / green delta text uses the -700 steps dark mode flips.
FIXES = {
    "tabs": [(".tab.is-active .tab__count{background:var(--primary-surface);color:var(--white);}",
              ".tab.is-active .tab__count{background:var(--primary-surface);color:var(--on-primary);}")],
    "card": [(".card--filled{background:var(--primary-surface);color:var(--white);}",
              ".card--filled{background:var(--primary-surface);color:var(--on-primary);}")],
    "segmented": [(".segmented button.is-active{background:var(--primary-surface);color:var(--white);}",
                   ".segmented button.is-active{background:var(--primary-surface);color:var(--on-primary);}")],
    "switch": [(".switch button.is-active{background:var(--primary-surface);color:var(--white);}",
                ".switch button.is-active{background:var(--primary-surface);color:var(--on-primary);}")],
    "button-group": [(".btn-group .btn.is-active{background:var(--primary-surface);color:var(--white);}",
                      ".btn-group .btn.is-active{background:var(--primary-surface);color:var(--on-primary);}")],
    "split-button": [("background:var(--primary-active);color:var(--white);", "background:var(--primary-active);color:var(--on-primary);")],
    "topnav": [("color:var(--white);background:linear-gradient(90deg,var(--primary-surface),var(--primary-700));",
                "color:var(--on-primary);background:linear-gradient(90deg,var(--primary-grad-from),var(--primary-grad-to));"),
               ("background:transparent;color:var(--white);font-family:inherit;", "background:transparent;color:inherit;font-family:inherit;"),
               (".topnav__logout{display:inline-flex;align-items:center;gap:var(--space-xs);color:var(--white);",
                ".topnav__logout{display:inline-flex;align-items:center;gap:var(--space-xs);color:inherit;"),
               ("background:transparent;color:var(--white);cursor:pointer;flex:none;z-index:1;}",
                "background:transparent;color:inherit;cursor:pointer;flex:none;z-index:1;}")],
    "kpi-strip": [(".kpi__delta.is-up{color:var(--success-600);}", ".kpi__delta.is-up{color:var(--success-700);}"),
                  (".kpi__delta.is-down{color:var(--error-600);}", ".kpi__delta.is-down{color:var(--error-700);}")],
    "table": [("height:51px;padding:var(--space-s) var(--space-base);}", "height:51px;padding:var(--space-s) var(--space-base);white-space:nowrap;}"),
              (".cell--delta.is-up{color:var(--success-600);}", ".cell--delta.is-up{color:var(--success-700);}"),
              (".cell--delta.is-down{color:var(--error-600);}", ".cell--delta.is-down{color:var(--error-700);}")],
    "avatar": [("overflow:hidden;flex:none;border:2px solid var(--white);}", "overflow:hidden;flex:none;border:2px solid var(--surface);}")],
    "grid-badge": [(".dg-badge--secondary{background:var(--secondary-50);color:var(--secondary-800);}",
                    ".dg-badge--secondary{background:color-mix(in srgb,var(--secondary-500) 14%,var(--surface));color:var(--chip-secondary-fg);}"),
                   (".dg-badge--tertiary{background:var(--tertiary-50);color:var(--tertiary-700);}",
                    ".dg-badge--tertiary{background:color-mix(in srgb,var(--tertiary-500) 14%,var(--surface));color:var(--chip-tertiary-fg);}")],
    # light / outline tags kept light-mode steps (pale pink, dark red ink) in
    # dark; a tint mixed over the page surface plus the chip inks flips
    "tag": [(".tag--secondary.tag--light{background:var(--secondary-100);color:var(--secondary-800);}",
             ".tag--secondary.tag--light{background:color-mix(in srgb,var(--secondary-500) 22%,var(--surface));color:var(--chip-secondary-fg);}"),
            (".tag--secondary.tag--outline{background:transparent;border-color:var(--secondary-600);color:var(--secondary-800);}",
             ".tag--secondary.tag--outline{background:transparent;border-color:var(--secondary-600);color:var(--chip-secondary-fg);}"),
            (".tag--tertiary.tag--light{background:var(--tertiary-100);color:var(--tertiary-700);}",
             ".tag--tertiary.tag--light{background:color-mix(in srgb,var(--tertiary-500) 22%,var(--surface));color:var(--chip-tertiary-fg);}"),
            (".tag--tertiary.tag--outline{background:transparent;border-color:var(--tertiary-600);color:var(--tertiary-700);}",
             ".tag--tertiary.tag--outline{background:transparent;border-color:var(--tertiary-600);color:var(--chip-tertiary-fg);}")],
    # the cart count overlapped the button label
    "topbar": [(".cart-btn{position:relative;}", ".cart-btn{position:relative;padding-right:calc(var(--space-base) + var(--space-xs));}")],
    "pagination": [(".pagination__item--icon:disabled{background:var(--tint-50);border:1px solid var(--neutral-200);color:var(--neutral-300);}",
                    ".pagination__item--icon:disabled{background:transparent;border:1px solid var(--border-default);color:var(--fg-subtle);}")],
    "progress": [(".progress__fill{height:100%;border-radius:var(--radius-pill);background:var(--primary-surface);}",
                  ".progress__fill{height:100%;border-radius:var(--radius-pill);background:var(--primary-fg-emphasis);}")],
    "input-affix": [("font:var(--w-regular) var(--text-base) var(--font);background:transparent;}",
                     "font:var(--w-regular) var(--text-base) var(--font);background:transparent;color:var(--fg-default);}")],
    "kv": [(".kv__value{font-size:var(--text-base);color:var(--fg-default);}",
            ".kv__value{font-size:var(--text-base);color:var(--fg-default);overflow-wrap:break-word;}")],
    # one line, so the block's behaviour can measure a figure too long for its card
    "stat-hero": [(".stat-hero__value{font-size:var(--text-display);", ".stat-hero__value{font-size:var(--text-display);white-space:nowrap;")],
    # a disc tinted from the emphasis ink stays visible on every style's face
    "tabbar": [(".tabbar__item.is-active .tabbar__icon{background:var(--primary-surface-subtle);",
                ".tabbar__item.is-active .tabbar__icon{background:color-mix(in srgb,var(--primary-fg-emphasis) 16%,var(--surface));")],
    "select": [('''background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='16' height='16' viewBox='0 0 24 24' fill='none' stroke='%2353565A' stroke-width='2'%3E%3Cpath d='M6 9l6 6 6-6'/%3E%3C/svg%3E")''', "background-image:var(--select-chevron)")],
    "field": [(".field__error{font-size:var(--text-xs);color:var(--error-600);}",
               ".field__error{font-size:var(--text-xs);color:var(--error-700);}"),
              (".field__label .req{color:var(--error-500);", ".field__label .req{color:var(--error-700);")],
    "sidebar": [("text-transform:uppercase;color:var(--tint-50);letter-spacing:.02em;}",
                 "text-transform:uppercase;color:var(--tint-80);letter-spacing:.02em;}")],
    "status": [(".status--disabled{background:var(--surface-strong);color:var(--fg-subtle);}",
                ".status--disabled{background:var(--surface-strong);color:var(--fg-muted);}")],
}
# Rules added after a block's split CSS (layout fixes found by the visual pass).
EXTRA_CSS = {
    # five KPIs share the row instead of wrapping 4 + 1
    # labels wrap in narrow cells; the figures stay level across the strip
    "kpi-strip": ".kpi-strip > .kpi{flex:1 1 140px;}\n.kpi__label{white-space:normal;text-wrap:balance;}\n.kpi__value{margin-top:auto;}",
    # a bare (boxless) description grows with its text instead of hiding lines
    "textarea": ".textarea--bare{field-sizing:content;}",
    # a smaller overlap so the next avatar's initials stay readable
    "avatar-stack": ".avatar-stack .avatar + .avatar{margin-left:-6px;}\n.avatar-stack .avatar--sm + .avatar--sm{margin-left:-4px;}",
}

# The gallery's documentation states (.btn.is-hover.btn--primary) outranked
# every style overlay; at the variant's own specificity an overlay wins.
DOC_STATE_RE = re.compile(r"\.btn\.is-(hover|pressed)\.btn--([\w-]+)")

# Overlay patches a style needs and the template never had (style -> rules).
THEME_PATCHES = {
    # minimal fills every split caret; the outline caret's icon kept its blue
    "minimal": ['[data-theme="minimal"] .btn-split__caret .icon{color:inherit;}'],
    # glass: outline buttons pinned to --primary-700 (never flips in dark);
    # its translucent surface let the saturated sign-in backdrop through the
    # login card; its placeholder ink was fixed navy
    "glassmorphism": ['[data-theme="glassmorphism"] .btn--outline{color:var(--primary-fg);}',
                      '[data-theme="glassmorphism"] .login-card{background:rgba(255,255,255,.84);}',
                      'html.lg-dark[data-theme="glassmorphism"] .login-card{background:rgba(30,35,44,.86);}',
                      'html.lg-dark[data-theme="glassmorphism"] :is(.input,.textarea,.input-affix input,.topbar__search input)::placeholder{color:rgba(232,235,239,.5);}',
                      # control edges were white-on-near-white; inputs kept navy ink in dark
                      '[data-theme="glassmorphism"] :is(.btn--outline,.btn--outline-mono,.dg-chip,.input,.select,.textarea,.input-affix,.topbar__search,.dg-filters__search){border-color:rgba(22,32,58,.2);}',
                      'html.lg-dark[data-theme="glassmorphism"] :is(.btn--outline,.btn--outline-mono,.dg-chip,.input,.select,.textarea,.input-affix,.topbar__search,.dg-filters__search){border-color:rgba(255,255,255,.24);}',
                      '[data-theme="glassmorphism"] .progress{background:rgba(22,32,58,.1);}',
                      'html.lg-dark[data-theme="glassmorphism"] .progress{background:rgba(255,255,255,.14);}',
                      'html.lg-dark[data-theme="glassmorphism"] :is(.input,.select,.textarea,.input-affix input,.topbar__search input){color:var(--fg-default);}',
                      # the host rules (!important) gave fields on a glass pane a white edge in
                      # light and navy ink in dark
                      'html:not(.lg-dark)[data-theme="glassmorphism"] .lg-host :is(.input,.select,.textarea){border-color:rgba(22,32,58,.2) !important;}',
                      'html.lg-dark[data-theme="glassmorphism"] .lg-host :is(.input,.select,.textarea){color:var(--fg-default) !important;}',
                      'html.lg-dark[data-theme="glassmorphism"] .sidebar{background:rgba(16,20,28,.55);}',
                      # pills lost their edge on light glass and kept navy ink in dark
                      '[data-theme="glassmorphism"] :is(.badge,.tag){border-color:rgba(22,32,58,.18);}',
                      'html.lg-dark[data-theme="glassmorphism"] :is(.badge,.tag){background:rgba(255,255,255,.12);color:var(--fg-default);}',
                      # the cart count stays a red counter in both modes
                      'html[data-theme="glassmorphism"] :is(.cart-btn,.lg-host .cart-btn) .badge{background:var(--secondary-surface) !important;color:var(--on-secondary) !important;border-color:transparent !important;text-shadow:none;}',
                      # the host ink rule (!important) painted the active segment's text dark on blue
                      '[data-theme="glassmorphism"] .lg-host :is(.segmented button.is-active,.switch button.is-active,.btn-group .btn.is-active){color:var(--on-primary) !important;}',
                      '[data-theme="glassmorphism"] .appbar{padding-inline:var(--space-base);}'],
    # analog paints filled cards and light buttons the same pale tint
    "rams": [':root[data-theme="rams"]{--series-2:#6E727A;}',
             # the sticky app bar was transparent, so scrolled content ran through its title
             '[data-theme="rams"] .appbar{background:var(--surface);}',
             '[data-theme="rams"] .btn-split:not(.btn-split--outline) .btn-split__caret{color:var(--on-primary);}',
             '[data-theme="rams"] .avatar{box-shadow:0 0 0 1px var(--ram-ink-subtle),var(--ram-raise-sm);}'],
    # chart titles wrap into a two-line slot so the charts in a row stay level
    "techminimalism": ['[data-theme="techminimalism"] .chart-card__title{letter-spacing:.06em;line-height:1.25;min-height:2.5em;text-wrap:balance;}'],
    # the active tab pill ran into the phone's rounded corner
    "claymorphism": [':root[data-theme="claymorphism"]{--fg-muted:#5F564C;--fg-subtle:#746A5E;}',
                     ':root.ds-scheme-dark[data-theme="claymorphism"]{--fg-subtle:#9C9384;}',
                     '[data-theme="claymorphism"] .tabbar{padding-inline:var(--space-s);}',
                     # bare fields kept the well's 16px inset, so values sat right of their labels
                     '[data-theme="claymorphism"] :is(.input.input--bare,.textarea.textarea--bare){padding-inline:var(--space-3xs);}'],
    "analog": ['[data-theme="analog"] .card--filled .btn--light{background:var(--surface);box-shadow:var(--shadow-s);}'],
    # captions, table sub-lines and tab-bar labels were 2.2 to 3:1 on these
    # styles' faces; muted and subtle now clear 4.5:1 (muted stays darker)
    "neumorphism": [':root[data-theme="neumorphism"]{--neu-text-muted:#4C5770;--neu-text-subtle:#5C6880;}',
                    '[data-theme="neumorphism"] .progress{box-shadow:var(--neu-inset);}',
                    '[data-theme="neumorphism"] .avatar{box-shadow:var(--neu-raise-sm);}',
                    ':root.ds-scheme-dark[data-theme="neumorphism"]{--neu-text-muted:#AEB4C1;--neu-text-subtle:#949BAA;}'],
}

# A style that restyles the side rail but not the top menu leaves the menu on
# the primary gradient with on-primary ink, which some styles (neumorphism,
# rams) turn into white on a pale face. The menu takes the rail's rules
# instead: (rail subject, menu subject, properties carried over).
# Field-shaped parts the overlays never styled take the look the overlay gives
# .input (neumorphism's inset, clay's well, glass's pane), and the mono outline
# buttons take its .btn--outline treatment with their neutral ink; otherwise
# they render flat and vanish into the face. (source, target, properties).
FIELD_LIKE = [
    (".input", ".input-affix", ("background", "background-color", "border", "border-color", "border-radius", "box-shadow", "backdrop-filter", "-webkit-backdrop-filter")),
    (".input", ".topbar__search", ("background", "background-color", "border", "border-color", "box-shadow", "backdrop-filter", "-webkit-backdrop-filter")),
    (".input:focus", ".input-affix:focus-within", ("border", "border-color", "box-shadow", "outline")),
    (".input:focus", ".topbar__search:focus-within", ("border", "border-color", "box-shadow", "outline")),
    (".btn--outline", ".btn--outline-mono", ("background", "background-color", "border", "border-color", "box-shadow", "backdrop-filter", "-webkit-backdrop-filter")),
    (".btn--outline", ".btn--outline-mono-shadow", ("background", "background-color", "border", "border-color", "box-shadow", "backdrop-filter", "-webkit-backdrop-filter")),
    (".btn--text", ".btn--tertiary", ("background", "border", "box-shadow", "text-transform")),
    (".btn--text", ".btn--tertiary-mono", ("background", "border", "box-shadow", "text-transform")),
    (".card", ".metric-tile", ("background", "background-color", "border", "border-radius", "box-shadow", "backdrop-filter", "-webkit-backdrop-filter")),
]
# A style that repaints .input / .textarea outranks the bare (boxless) variants;
# these bring the bare look back unless the style designs its own bare fields.
BARE_RESTORE = ('.input.input--bare,.textarea.textarea--bare{background:transparent;border:0;box-shadow:inset 0 -1px 0 0 transparent;'
                'padding:var(--space-2xs) var(--space-3xs);height:auto;min-height:32px;}',
                '.input.input--bare:hover,.textarea.textarea--bare:hover{background:var(--surface-default);}',
                '.input.input--bare:focus,.textarea.textarea--bare:focus{background:transparent;box-shadow:inset 0 -1px 0 0 var(--primary-border);}')

RAIL_TO_MENU = [
    (".sidebar", ".topnav", ("background", "background-color", "background-image", "color")),
    (".sidebar__wave", ".topnav__wave", ("display", "opacity")),
    (".sidebar__logo .title", ".topnav__title", ("color",)),
    (".sidebar__logo .sep", ".topnav__sep", ("background", "background-color")),
    (".nav-link", ".topnav__item", ("color",)),
    (".nav-link:hover", ".topnav__item:hover", ("background", "background-color", "color")),
    (".nav-link.is-active", ".topnav__item.is-active", ("background", "background-color", "color", "box-shadow")),
]

FONT_IMPORT = "@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@300;400;500;600;700&display=swap');"


def write(rel, text):
    p = os.path.join(OUT, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(text.rstrip() + "\n")


def read(rel):
    with open(os.path.join(SRC, rel), "r", encoding="utf-8") as f:
        return f.read()


def root_blocks(css):
    """The first :root{} block (tokens) and the :root[data-theme="dark"]{} block."""
    m = re.search(r":root\s*\{", css)
    end = css.index("}", m.end())
    tokens = css[m.start():end + 1]
    d = re.search(r':root\[data-theme="dark"\]\s*\{', css)
    dend = css.index("}", d.end())
    return tokens, css[d.start():dend + 1]


def main():
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)

    styles = read("styles.css")
    tokens, dark = root_blocks(styles)
    # white on the 500 step is 2.9:1 for the default tertiary; the 700 step clears
    # 4.5:1 (dark mode and the customizer's dark roles set their own fill)
    assert "--tertiary-surface:var(--tertiary-500)" in tokens
    tokens = tokens.replace("--tertiary-surface:var(--tertiary-500)", "--tertiary-surface:var(--tertiary-700)")
    # charts.css adds the chart series vocabulary in its own :root{}
    series = re.search(r":root\s*\{([^}]*)\}", split.strip_comments(read("components/charts.css"))).group(1)
    series = "".join("  " + d.strip() + ";\n" for d in series.split(";") if d.strip())
    tokens = (tokens.rstrip("}").rstrip() + "\n\n" + EXTRA_TOKENS
              + "  /* chart series - from the template's components/charts.css; styles re-skin them */\n" + series + "}")
    write("tokens/tokens.css",
          "/* tokens - the template design system's :root vocabulary (same names, so the\n"
          "   customizer and the style overlays apply unchanged). Font loaded from Google Fonts. */\n"
          + FONT_IMPORT + "\n\n" + tokens)
    dark = dark.rstrip().rstrip("}").rstrip() + "\n  --select-chevron:" + SELECT_CHEVRON_DARK + ";\n}"
    write("themes/dark.css", "/* Dark scheme - <html data-theme=\"dark\">. Remaps surfaces, text, borders and brand roles. */\n" + dark)

    # every block's CSS roots -> block name
    owner = {}
    for r in TYPO:
        owner[r] = "foundations/typography"
    for r in DROP:
        owner[r] = None
    for name, blk in BL.B.items():
        for r in blk["roots"]:
            if r in owner and owner[r] is not None:
                raise SystemExit("root " + r + " mapped twice (" + str(owner[r]) + ", " + name + ")")
            owner[r] = name
    lit = [(re.compile(rx, re.I), rep) for rx, rep in LITERALS]
    sp = split.Splitter(owner, lit, {"spin": "spinner"})
    sp.class_rename = CLASS_RENAME
    for rel in SOURCES:
        css = read(rel)
        sp.rename = RENAME.get(rel, {})
        if rel == "styles.css":
            tok, drk = root_blocks(css)
            css = css.replace(tok, "").replace(drk, "")
        sp.rules(split.parse(css))

    unknown = {k: v for k, v in sp.unknown.items() if k not in ("googleapis", "com")}
    print("dropped roots:", dict(sp.dropped))
    if unknown:
        print("UNMAPPED roots:", unknown)

    found = {"foundations/base": "base.css", "foundations/typography": "typography.css"}
    for key, fn in found.items():
        write("foundations/" + fn, "/* " + key + " - split from the template's styles.css. */\n" + "\n".join(sp.out.get(key, [])))

    for name, blk in BL.B.items():
        d = os.path.join(blk["dir"], name)
        rules = sp.out.get(name, [])
        css = "\n".join(rules)
        for old, new in FIXES.get(name, []):
            if old not in css:
                raise SystemExit("FIXES for " + name + " no longer match: " + old)
            css = css.replace(old, new)
        if name == "button":
            css = DOC_STATE_RE.sub(r".btn--\2:where(.is-\1)", css)
        if name in EXTRA_CSS:
            css = css + "\n" + EXTRA_CSS[name]
        if blk["css"]:
            css = (css + "\n\n/* added for the component markup */\n" if css else "") + blk["css"]
        if css:
            write(d + "/style.css", "/* " + name + " */\n" + css)
        spec = dict(blk["spec"])
        write(d + "/component.json", json.dumps(spec, indent=2, ensure_ascii=False))
        write(d + "/template.html", blk["template"])
        write(d + "/examples.json", json.dumps(blk["examples"], indent=2, ensure_ascii=False))
        if blk["js"]:
            write(d + "/behavior.js", blk["js"])

    for key in sp.out:
        if key not in BL.B and key not in found and key != "tokens":
            print("OWNER WITHOUT BLOCK:", key)

    # literal check outside tokens/themes
    for root, _, files in os.walk(OUT):
        for fn in files:
            if not fn.endswith(".css"):
                continue
            rel = os.path.relpath(os.path.join(root, fn), OUT)
            if rel.startswith(("tokens", "themes")):
                continue
            for i, line in enumerate(open(os.path.join(root, fn), encoding="utf-8").read().split("\n")):
                if split.COLOR_LITERAL_RE.search(re.sub(r"url\([^)]*\)", "", line)):
                    print("LITERAL", rel, i + 1, line.strip()[:120])

    # style overlays + their runtimes (the customizer previews them; a bake keeps one).
    # Selectors aimed at the document template's own page samples and the
    # components the starter does not ship are dropped, so their class names do
    # not leak into the DS vocabulary (a page class .lp-cta would read as a DS class).
    vocab = set(TYPO)
    for blk in BL.B.values():
        vocab.update(blk["roots"])
    keep = {"ds-scheme-dark", "lg-canvas", "lg-dark", "lg-host", "analog-tex", "svg", "current", "sep", "title"}
    # overlay rules aimed at the renamed row and status-bar classes follow them
    overlay_rename = dict(CLASS_RENAME["table"], **CLASS_RENAME["phone"])

    def foreign(sel):
        # classes inside :is() / :where() / :not() are alternatives, not requirements
        sel = re.sub(r":(?:is|where|not)\([^()]*\)", "", sel)
        for c in split.CLASS_RE.findall(sel):
            if split.STATE.match(c) or c in keep or split.bem_root(c) in vocab:
                continue
            return True
        return False

    def overlay(items, indent=""):
        out = []
        for it in items:
            if it[0] == "import":
                out.append(indent + it[1])
            elif it[0] == "raw-at":
                out.append(indent + it[1] + "{" + it[2].strip() + "}")
            elif it[0] == "at":
                inner = overlay(it[2], indent + "  ")
                if inner:
                    out.append(indent + it[1] + "{\n" + "\n".join(inner) + "\n" + indent + "}")
            else:
                sels = [x for x in (split.rename_classes(s, overlay_rename) for s in split.split_selectors(it[1])) if not foreign(x)]
                if sels:
                    out.append(indent + ",".join(sels) + "{" + split.tidy_body(it[2]) + "}")
        return out

    for fn in sorted(os.listdir(os.path.join(SRC, "themes"))):
        if fn.startswith("_") or fn.startswith("slice9"):
            continue
        if fn.endswith(".js"):
            shutil.copyfile(os.path.join(SRC, "themes", fn), os.path.join(OUT, "themes", fn))
        elif fn.endswith(".css"):
            src = read("themes/" + fn)
            head = re.match(r"\s*/\*[\s\S]*?\*/", src)
            rules = overlay(split.parse(src))
            # Every overlay restyles .card's background at higher specificity
            # than .card--filled. Most also design their own filled card; the
            # ones that do not (clay, glass) left its white text on their light
            # card face. A solid card gets the brand fill back with its
            # on-colour ink; a translucent (glass) one keeps its face and the
            # style's ink.
            tid = fn[:-4]

            def parts(rule):
                sels, _, body = rule.partition("{")
                return [x.strip() for x in split.split_selectors(sels)], body.rstrip("}")

            def subject(sel):
                return re.split(r"[\s>+~]+", sel)[-1]
            card_bodies = [b for r in rules for (ss, b) in [parts(r)]
                           if re.search(r"(^|;)background(-color)?:", b) and any(re.search(r"\.card(?![\w-])", subject(x)) for x in ss)]
            names_filled = any(re.search(r"\.card--filled(?![\w-])", subject(x)) for r in rules for x in parts(r)[0])
            if card_bodies and not names_filled:
                if any("backdrop-filter" in b for b in card_bodies):
                    rules.append('[data-theme="' + tid + '"] .card--filled{color:var(--fg-default);}')
                else:
                    rules.append('[data-theme="' + tid + '"] .card.card--filled{background:var(--primary-surface);color:var(--on-primary);}')
            # the top menu follows the side rail (see RAIL_TO_MENU)
            if tid != "glassmorphism" and not any(".topnav" in r for r in rules):
                for r in list(rules):
                    sels, body = parts(r)
                    for rail, menu, props in RAIL_TO_MENU:
                        mapped = [x[:-len(rail)] + menu for x in sels if x.endswith(" " + rail)]
                        if not mapped:
                            continue
                        decls = [d.strip() for d in body.split(";") if d.strip()]
                        carry = [d for d in decls if d.split(":", 1)[0].strip() in props]
                        if carry:
                            rules.append(",".join(mapped) + "{" + ";".join(carry) + ";}")
            for src_sel, dst_sel, props in FIELD_LIKE:
                if any(re.search(re.escape(dst_sel) + r"(?![\w-])", r.partition("{")[0]) for r in rules):
                    continue
                for r in list(rules):
                    sels, body = parts(r)
                    mapped = [x[:-len(src_sel)] + dst_sel for x in sels if x.endswith(" " + src_sel)]
                    if not mapped:
                        continue
                    carry = [d.strip() for d in body.split(";") if d.strip() and d.split(":", 1)[0].strip() in props]
                    if carry:
                        rules.append(",".join(mapped) + "{" + ";".join(carry) + ";}")
            # a style that designs its bare input but not the bare textarea gives the
            # textarea the same look (at the specificity that beats its .textarea rule)
            if any("input--bare" in r for r in rules) and not any("textarea--bare" in r for r in rules):
                for r in list(rules):
                    sels, body = parts(r)
                    mapped = [re.sub(r"\.input--bare(?![\w-])", ".textarea.textarea--bare", x) for x in sels if re.search(r" \.input--bare(?![\w-])", x)]
                    if mapped:
                        rules.append(",".join(mapped) + "{" + body + "}")
            if not any("--bare" in r for r in rules) and any(
                    re.search(r"(^|;)(background|border|box-shadow):", parts(r)[1]) and any(re.search(r"\.(input|textarea)(?![\w-])", subject(x)) for x in parts(r)[0])
                    for r in rules):
                rules.extend(",".join('[data-theme="' + tid + '"] ' + x for x in rr.partition("{")[0].split(",")) + "{" + rr.partition("{")[2]
                             for rr in BARE_RESTORE)
            # a style that repaints .select with the background shorthand wipes
            # the chevron image; the longhands bring it back
            if any(re.search(r"(^|;)background:", parts(r)[1]) and any(re.search(r"\.select(?![\w-])", subject(x)) for x in parts(r)[0]) for r in rules):
                rules.append('[data-theme="' + tid + '"] .select{background-image:var(--select-chevron);background-repeat:no-repeat;background-position:right 12px center;}')
            rules.extend(THEME_PATCHES.get(tid, []))
            write("themes/" + fn, (head.group(0).strip() + "\n" if head else "")
                  + "/* Copied from editor/default-design-system/themes/" + fn + " minus the rules for components and page\n"
                  + "   samples this starter does not ship. */\n" + "\n".join(rules))

    os.makedirs(os.path.join(OUT, "assets"), exist_ok=True)
    shutil.copyfile(os.path.join(SRC, "assets", "sidebar-grid.svg"), os.path.join(OUT, "assets", "sidebar-grid.svg"))
    # The template's logo.svg paints a white D and a red dot. The component logo
    # block masks the D shape with currentColor and draws the dot from a token,
    # so only the shape ships.
    d_path = re.search(r'<path[^>]*\bd="([^"]+)"', read("assets/logo.svg")).group(1)
    write("assets/logo-mark.svg", '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48"><path fill-rule="evenodd" d="' + d_path + '"/></svg>')

    for set_name, table in (("outline", icons.OUTLINE), ("solid", icons.SOLID)):
        for name, body in table.items():
            write("icons/" + set_name + "/" + name + ".svg", '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">' + body + "</svg>")

    for name, src in services.SERVICES.items():
        write("services/" + name + ".js", src)
    for fn, css in services.FOUNDATIONS.items():
        write("foundations/" + fn, css)
    for rel, text in pages.PAGES.items():
        write(rel, text)
    write("DESIGN.md", pages.DESIGN_MD)

    src_meta = json.load(open(os.path.join(SRC, "meta.json")))
    meta = {
        "id": "default",
        "label": "Template Component System",
        "kind": "component",
        "componentFormat": 1,
        "schemes": ["light", "dark"],
        "defaultScheme": "light",
        "genre": src_meta.get("genre"),
        "font": src_meta.get("font"),
        "defaultIconStyle": "outline",
        "builtFrom": {"method": "generated from editor/default-design-system by editor/tools/ds/starter/make_starter.py "
                                "(same tokens and class names, CSS split per block)"},
        "files": {"bundle": "build/ds.css", "runtime": "build/ds-runtime.js", "catalog": "build/CATALOG.md",
                  "gallery": "build/gallery.html", "designMd": "DESIGN.md"},
        "styles": [s for s in src_meta.get("styles", []) if s.get("id") != "slice9"],
        "assets": ["assets/logo-mark.svg", "assets/sidebar-grid.svg"],
        "templates": pages.TEMPLATES,
    }
    write("meta.json", json.dumps(meta, indent=2, ensure_ascii=False))

    sys.path.insert(0, os.path.join(REPO, "editor", "tools", "ds"))
    import build_ds  # noqa: E402
    ds, wrote = build_ds.build(OUT)
    counts = {}
    for f in ds.findings:
        counts[f.level] = counts.get(f.level, 0) + 1
        if f.level in ("error", "warn"):
            print(f.fmt(OUT))
    print("build:", wrote, len(ds.blocks), "blocks", counts)


if __name__ == "__main__":
    main()
