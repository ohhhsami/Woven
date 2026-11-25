"""Block catalog for the component starter (docs/features/component-ds-format.md).

Each entry: name -> dict(dir, roots, spec, template, examples, css, js).
  roots   class roots whose template-CSS rules land in this block's style.css
  css     extra rules appended after the split rules (new markup hooks)
  js      behavior.js body (optional)

Interaction is shared, not copied: a behavior calls the services in services.py
(DS.overlay, DS.popup, DS.focus, DS.roving, DS.motion). A block that answers
the keyboard declares it (keyboard={key: what it does}); one that enters and
leaves names its preset (motion="scale").
"""
import icons

ICON_NAMES = icons.all_names()
B = {}


def block(name, dir, layer, title, one, use, notfor, template, examples, props=None, slots=None,
          roots=None, root_class=None, class_roots=None, replaces=None, parts=None, events=None,
          states=None, contains=None, copy=None, keyboard=None, motion=None, css="", js=None):
    spec = {"name": name, "title": title, "layer": layer, "oneLine": one, "useWhen": use}
    if notfor:
        spec["notForUseWhen"] = notfor
    if replaces:
        spec["replaces"] = replaces
    if roots and not root_class:
        root_class = roots[0]
    if roots and class_roots is None:
        class_roots = [r for r in roots[1:] if r != root_class]
    if root_class:
        spec["rootClass"] = root_class
    if class_roots:
        spec["classRoots"] = class_roots
    spec["props"] = props or {}
    if slots:
        spec["slots"] = slots
    if contains:
        spec["contains"] = contains
    if parts:
        spec["parts"] = parts
    if events:
        spec["events"] = events
    if states:
        spec["states"] = states
    if copy:
        spec["copy"] = copy
    if keyboard:
        spec["keyboard"] = keyboard
    if motion:
        spec["motion"] = motion
    B[name] = {"dir": dir, "roots": roots or [], "spec": spec, "template": template,
               "examples": examples, "css": css.strip(), "js": js}


def enum(values, default=None, desc=None):
    p = {"type": "enum", "values": list(values)}
    if default is not None:
        p["default"] = default
    if desc:
        p["desc"] = desc
    return p


def s(desc=None, required=False, default=None):
    p = {"type": "string"}
    if required:
        p["required"] = True
    if default is not None:
        p["default"] = default
    if desc:
        p["desc"] = desc
    return p


def b(desc=None, default=None):
    p = {"type": "boolean"}
    if default is not None:
        p["default"] = default
    if desc:
        p["desc"] = desc
    return p


def num(desc=None, default=None):
    p = {"type": "number"}
    if default is not None:
        p["default"] = default
    if desc:
        p["desc"] = desc
    return p


def lst(desc=None, default=None):
    p = {"type": "list"}
    if default is not None:
        p["default"] = default
    if desc:
        p["desc"] = desc
    return p


def js_(desc=None):
    p = {"type": "json"}
    if desc:
        p["desc"] = desc
    return p


ICON = enum(ICON_NAMES, desc="Icon name from icons/ (see the Icons section of the gallery).")
TONES4 = ["success", "attention", "error", "info"]

# ════════════════════════════════════════════════════════════════════ layout
block("stack", "components", "layout", "Stack",
      "Lays children out in a row or a column with the DS gap.",
      "Grouping buttons, chips or fields side by side, or stacking blocks with even spacing.",
      "Page sections with their own grid (a page class on a raw element).",
      '{{#if direction == "col"}}<div class="col"><ds-slot></ds-slot></div>'
      '{{else}}<div class="row{{#if justify != "start"}} row--{{justify}}{{/if}}"><ds-slot></ds-slot></div>{{/if}}',
      [{"title": "Row of buttons", "props": {},
        "slots": {"default": '<ds-button label="Save"></ds-button><ds-button variant="outline" label="Cancel"></ds-button>'}},
       {"title": "Row, spaced between", "props": {"justify": "between"},
        "slots": {"default": '<ds-tag label="Left"></ds-tag><ds-tag look="light" label="Right"></ds-tag>'}},
       {"title": "Row, at the end", "props": {"justify": "end"},
        "slots": {"default": '<ds-button variant="outline" label="Cancel"></ds-button><ds-button label="Save"></ds-button>'}},
       {"title": "Column", "props": {"direction": "col"},
        "slots": {"default": '<ds-input placeholder="First name"></ds-input><ds-input placeholder="Last name"></ds-input>'}}],
      props={"direction": enum(["row", "col"], "row"),
             "justify": enum(["start", "end", "between"], "start", "Row only: where the children sit along the line.")},
      slots={"default": {"accepts": "any"}},
      roots=["row", "col"], root_class="row", class_roots=["col"],
      css="""
.row--end{justify-content:flex-end;}
.row--between{justify-content:space-between;}
""")

block("container", "components", "layout", "Container",
      "Centers page content at the DS max width with side padding.",
      "Every marketing or content section that should line up with the masthead and footer.",
      "App screens inside the app shell (the shell already pads its content).",
      '<div class="shell-wrap"><ds-slot></ds-slot></div>',
      [{"title": "Centered content", "props": {}, "slots": {"default": '<p class="text-muted">Content sits inside the max content width.</p>'}}],
      slots={"default": {"accepts": "any"}}, roots=["shell-wrap"])

block("page-head", "components", "layout", "Page head",
      "Page title row: optional breadcrumbs, title, subtitle and right-aligned actions.",
      "The top of every app screen, inside the app shell content.",
      "Section headings inside a page (ds-section-card has its own title).",
      '<div class="page-head"><div class="page-head__text">{{#if @slot.crumbs}}<div class="page-head__crumbs"><ds-slot name="crumbs"></ds-slot></div>{{/if}}'
      '<h1 class="title-page page-head__title">{{title}}</h1>{{#if sub}}<p class="page-head__sub">{{sub}}</p>{{/if}}</div>'
      '{{#if @slot.actions}}<div class="page-head__actions"><ds-slot name="actions"></ds-slot></div>{{/if}}</div>',
      [{"title": "Title and actions", "props": {"title": "Portfolios", "sub": "12 active portfolios"},
        "slots": {"actions": '<ds-button variant="outline" label="Export"></ds-button><ds-button icon="plus" label="New portfolio"></ds-button>'}},
       {"title": "With breadcrumbs", "props": {"title": "Marlow Portfolio"},
        "slots": {"crumbs": '<ds-breadcrumbs items=\'[{"label":"Portfolios","href":"#"},{"label":"Marlow Portfolio"}]\'></ds-breadcrumbs>'}}],
      props={"title": s(required=True), "sub": s("Short line under the title.")},
      slots={"crumbs": {"accepts": ["breadcrumbs", "back-link"]}, "actions": {"accepts": ["button", "split-button", "link", "segmented"]}},
      roots=["page-head"], copy={"title": {"maxWords": 6}},
      css="""
.page-head__text{display:flex;flex-direction:column;gap:var(--space-3xs);min-width:0;}
.page-head__crumbs{margin-bottom:var(--space-2xs);}
.page-head__title{margin:0;}
.page-head__sub{margin:0;font-size:var(--text-s);color:var(--fg-muted);}
.page-head__actions{display:flex;align-items:center;gap:var(--space-s);flex-wrap:wrap;}
""")

block("kv-grid", "components", "layout", "Label / value grid",
      "Read-only details laid out as label over value in 1 to 4 columns.",
      "Showing a record's details (profile, application summary, settings readout).",
      "Editable forms (use ds-field with inputs).",
      '<div class="kv-grid kv-grid--{{cols}}"><ds-slot></ds-slot></div>',
      [{"title": "Four columns", "props": {"cols": "4"},
        "slots": {"default": '<ds-kv label="Reference" value="REQ-2041"></ds-kv><ds-kv label="Owner" value="Avery Lin"></ds-kv><ds-kv label="Created" value="02 Jul 2026"></ds-kv><ds-kv label="Status"><ds-status tone="success" label="Approved"></ds-status></ds-kv>'}},
       {"title": "Three columns", "props": {"cols": "3"}, "slots": {"default": '<ds-kv label="Name" value="Sample organisation"></ds-kv><ds-kv label="Country" value="Singapore"></ds-kv><ds-kv label="Size" value="51 to 200"></ds-kv>'}},
       {"title": "Two columns", "props": {"cols": "2"}, "slots": {"default": '<ds-kv label="From" value="02 Jul 2026"></ds-kv><ds-kv label="To" value="12 Aug 2026"></ds-kv>'}},
       {"title": "One column", "props": {"cols": "1"}, "slots": {"default": '<ds-kv label="Summary" value="One record per row."></ds-kv>'}}],
      props={"cols": enum(["1", "2", "3", "4"], "4")},
      slots={"default": {"accepts": ["kv"]}}, roots=["kv-grid"], contains=["kv"],
      css="""
.kv-grid--1{--kv-cols:1;} .kv-grid--2{--kv-cols:2;} .kv-grid--3{--kv-cols:3;} .kv-grid--4{--kv-cols:4;}
""")

block("kv", "components", "atom", "Label / value",
      "One read-only label over its value.",
      "Inside ds-kv-grid.",
      "A form input with a label (ds-field).",
      '<div class="kv{{#if span == "2"}} kv--span2{{/if}}{{#if span == "full"}} kv--span4{{/if}}"><span class="kv__label">{{label}}</span>'
      '<span class="kv__value"><ds-slot>{{value}}</ds-slot></span></div>',
      [{"title": "Default", "props": {"label": "Owner", "value": "Avery Lin"}}, {"title": "Spans two columns", "props": {"label": "Address", "value": "12 Harbour Road", "span": "2"}},
       {"title": "Full row", "props": {"label": "Notes", "value": "Renewal due in March.", "span": "full"}}],
      props={"label": s(required=True), "value": s(), "span": enum(["1", "2", "full"], "1", "Columns the item spans in the grid.")},
      slots={"default": {"accepts": "any"}}, roots=["kv"])

# ═════════════════════════════════════════════════════════════════════ atoms
block("icon", "components", "atom", "Icon",
      "One glyph from the DS icon set, 20px, drawn in currentColor.",
      "A standalone glyph beside a label or in a toolbar. Blocks that carry an icon take an icon prop instead.",
      "Illustrations and logos (images, ds-logo).",
      '{{#if set == "solid"}}<svg class="icon" viewBox="{{iconViewBox name set}}" fill="currentColor" aria-hidden="true">{{icon name set}}</svg>'
      '{{else}}<svg class="icon" viewBox="{{iconViewBox name set}}" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{{icon name set}}</svg>{{/if}}',
      [{"title": "Outline", "props": {"name": "settings"}}, {"title": "Solid", "props": {"name": "success", "set": "solid"}}],
      props={"name": dict(ICON, required=True), "set": enum(["outline", "solid"], "outline")},
      roots=["icon"])

block("logo", "components", "atom", "Logo",
      "The brand mark, drawn in the text colour of the chrome it sits in (so it reads on light and dark), or a given image.",
      "Brand slots in the sidebar, top menu, masthead, footer and login card.",
      "Product imagery or icons.",
      '{{#if src}}<img class="logo{{#if size != "m"}} logo--{{size}}{{/if}}" src="{{src}}" alt="{{label}}">'
      '{{else}}<span class="logo logo--mark{{#if tile}} logo--tile{{/if}}{{#if size != "m"}} logo--{{size}}{{/if}}" role="img" aria-label="{{label}}"></span>{{/if}}',
      [{"title": "Default mark", "props": {"label": "Brand"}}, {"title": "Tile, for light surfaces", "props": {"label": "Brand", "tile": True}}, {"title": "Small", "props": {"label": "Brand", "size": "s"}}, {"title": "Large", "props": {"label": "Brand", "size": "l"}}],
      props={"label": s(default="Brand", desc="Accessible name."), "src": s("Image URL, when the page shows a different logo."),
             "size": enum(["s", "m", "l"], "m"), "tile": b("The mark on a brand-gradient tile, so it reads on white surfaces.")},
      roots=["logo"],
      css="""
.logo{display:block;height:40px;width:auto;flex:none;}
.logo--mark{position:relative;aspect-ratio:var(--logo-aspect,1);}
/* the D takes the surrounding text colour, so it reads on every chrome and style */
.logo--mark::before{content:"";position:absolute;inset:0;background:currentColor;-webkit-mask:url(../../assets/logo-mark.svg) center/contain no-repeat;mask:url(../../assets/logo-mark.svg) center/contain no-repeat;}
/* the accent dot is the brand secondary (--logo-dot, set by the customizer) */
.logo--mark::after{content:"";position:absolute;left:75%;top:17.7%;width:16.7%;height:16.7%;border-radius:50%;background:var(--logo-dot);}
.logo--s{height:32px;} .logo--l{height:56px;}
.logo--tile{aspect-ratio:1;border-radius:var(--radius-m);color:var(--on-primary);background:linear-gradient(135deg,transparent,var(--shade-15)),var(--primary-surface);}
.logo--tile::before{inset:18%;}
.logo--tile::after{left:66%;top:29.3%;width:10.7%;height:10.7%;box-shadow:0 0 0 1.5px currentColor;}
""")

BTN_VARIANTS = ["primary", "outline", "light", "outline-mono", "outline-mono-shadow", "well", "text", "tertiary", "tertiary-mono"]
_btn_cls = ('btn btn--{{variant}}{{#if size != "m"}} btn--{{size}}{{/if}}{{#if icon-only}} btn--icon{{/if}}{{#if block}} btn--block{{/if}}'
            '{{#if demo-state != "none"}} is-{{demo-state}}{{/if}}')
_btn_inner = '{{#if icon}}<ds-icon name="{{icon}}"></ds-icon>{{/if}}{{#if icon-only}}{{else}}<ds-slot>{{label}}</ds-slot>{{/if}}'
block("button", "components", "atom", "Button",
      "Triggers an action: nine emphasis styles, four sizes, icon and icon-only forms.",
      "Any action: submit, save, open, cancel, add. One primary per view, outline for the others, text or tertiary for low emphasis.",
      "Navigation inside running text (ds-link). A button with a dropdown caret (ds-split-button). Joined toggle buttons (ds-button-group, ds-segmented).",
      '{{#if href}}<a class="' + _btn_cls + '{{#if disabled}} is-disabled{{/if}}" href="{{href}}"{{#if icon-only}} aria-label="{{label}}"{{/if}}>' + _btn_inner + '</a>'
      '{{else}}<button class="' + _btn_cls + '" type="{{type}}"{{#if disabled}} disabled{{/if}}{{#if icon-only}} aria-label="{{label}}"{{/if}}>' + _btn_inner + '</button>{{/if}}',
      [{"title": "Primary", "props": {"label": "Button"}},
       {"title": "Outline", "props": {"variant": "outline", "label": "Button"}},
       {"title": "Light", "props": {"variant": "light", "label": "Button"}},
       {"title": "Outline mono", "props": {"variant": "outline-mono", "label": "Button"}},
       {"title": "Mono shadow", "props": {"variant": "outline-mono-shadow", "label": "Button"}},
       {"title": "Well", "props": {"variant": "well", "label": "Button"}},
       {"title": "Text", "props": {"variant": "text", "label": "Button"}},
       {"title": "Tertiary", "props": {"variant": "tertiary", "label": "Tertiary"}},
       {"title": "Tertiary mono", "props": {"variant": "tertiary-mono", "label": "Tertiary"}},
       {"title": "Hover (documentation state)", "props": {"label": "Button", "demo-state": "hover"}},
       {"title": "Pressed (documentation state)", "props": {"label": "Button", "demo-state": "pressed"}},
       {"title": "Disabled", "props": {"label": "Button", "disabled": True}},
       {"title": "Size L", "props": {"size": "l", "label": "Button"}},
       {"title": "Size S", "props": {"size": "s", "label": "Button"}},
       {"title": "Size XS", "props": {"size": "xs", "label": "Button"}},
       {"title": "Icon and label", "props": {"icon": "plus", "label": "Add"}},
       {"title": "Icon only", "props": {"icon": "plus", "icon-only": True, "label": "Add"}},
       {"title": "Full width", "props": {"label": "Continue", "block": True}},
       {"title": "As a link", "props": {"variant": "outline", "label": "Open", "href": "#"}},
       {"title": "Submits its form", "props": {"label": "Submit", "type": "submit"}}, {"title": "Resets its form", "props": {"variant": "text", "label": "Reset", "type": "reset"}}],
      props={"label": s("The text when no child content is given; the accessible name of an icon-only button."),
             "variant": enum(BTN_VARIANTS, "primary"), "size": enum(["m", "l", "s", "xs"], "m", "m 34, l 42, s 27, xs 24."),
             "icon": ICON, "icon-only": b("Square button holding only the icon (label becomes its aria-label)."),
             "block": b("Full width of its container."), "href": s("Renders an <a class=\"btn\"> that navigates."),
             "type": enum(["button", "submit", "reset"], "button"), "disabled": b(),
             "demo-state": enum(["none", "hover", "pressed"], "none", "Paints hover or pressed statically, for documentation only.")},
      slots={"default": {"accepts": "text"}}, roots=["btn"], replaces=["button"], contains=["icon"],
      copy={"label": {"maxWords": 4}},
      css="""
.btn .icon{width:16px;height:16px;}
.btn--icon .icon{width:20px;height:20px;}
.btn--block{width:100%;}
""")

block("link", "components", "atom", "Link",
      "Inline navigation in running text.",
      "Moving to another page or section from text, tables and lists.",
      "Actions that change data (ds-button variant text or tertiary).",
      '<a class="link{{#if variant == "mono"}} link--mono{{/if}}{{#if disabled}} is-disabled{{/if}}" href="{{href}}"{{#if new-tab}} target="_blank" rel="noopener"{{/if}}><ds-slot>{{label}}</ds-slot></a>',
      [{"title": "Default", "props": {"label": "View details"}}, {"title": "Mono", "props": {"label": "Mono link", "variant": "mono"}},
       {"title": "Disabled", "props": {"label": "Disabled", "disabled": True}}],
      props={"label": s(), "href": s(default="#"), "variant": enum(["default", "mono"], "default"), "disabled": b(),
             "new-tab": b("Opens in a new tab.")},
      slots={"default": {"accepts": "text"}}, roots=["link"], replaces=["a"])

block("tag", "components", "atom", "Tag",
      "Brand-coloured category label.",
      "Categories, types and keywords (Draft, Internal, Q3).",
      "Process state with meaning (ds-status). Counts (ds-badge).",
      '<span class="tag{{#if color != "primary"}} tag--{{color}}{{/if}}{{#if look != "filled"}} tag--{{look}}{{/if}}{{#if size != "m"}} tag--{{size}}{{/if}}"><ds-slot>{{label}}</ds-slot></span>',
      [{"title": "Primary", "props": {"label": "Value"}}, {"title": "Light", "props": {"label": "Value", "look": "light"}},
       {"title": "Outline", "props": {"label": "Value", "look": "outline"}}, {"title": "Secondary", "props": {"label": "Value", "color": "secondary"}},
       {"title": "Tertiary light", "props": {"label": "Value", "color": "tertiary", "look": "light"}},
       {"title": "Mono outline", "props": {"label": "Value", "color": "mono", "look": "outline"}},
       {"title": "Small", "props": {"label": "Small", "size": "sm"}}, {"title": "XS", "props": {"label": "XS", "size": "xs"}}],
      props={"label": s(), "color": enum(["primary", "secondary", "tertiary", "mono"], "primary"),
             "look": enum(["filled", "light", "outline"], "filled"), "size": enum(["m", "sm", "xs"], "m")},
      slots={"default": {"accepts": "text"}}, roots=["tag"], copy={"label": {"maxWords": 3}})

block("badge", "components", "atom", "Badge",
      "Count or dot indicator in brand or semantic colours.",
      "Counts on tabs, nav and list rows; a dot for unread.",
      "Category labels (ds-tag). Process state (ds-status).",
      '<span class="badge{{#if color != "primary"}} badge--{{color}}{{/if}}{{#if look != "filled"}} badge--{{look}}{{/if}}{{#if form != "count"}} badge--{{form}}{{/if}}{{#if size != "m"}} badge--{{size}}{{/if}}"{{#if form == "dot"}} aria-hidden="true"{{/if}}>'
      '{{#if icon}}<ds-icon name="{{icon}}"></ds-icon>{{/if}}{{#if form != "dot"}}<ds-slot>{{label}}</ds-slot>{{/if}}</span>',
      [{"title": "Count", "props": {"label": "99"}}, {"title": "Light", "props": {"label": "99", "look": "light"}},
       {"title": "Outline", "props": {"label": "99", "look": "outline"}}, {"title": "Positive", "props": {"label": "3", "color": "positive"}},
       {"title": "Attention light", "props": {"label": "3", "color": "attention", "look": "light"}},
       {"title": "Negative outline", "props": {"label": "3", "color": "negative", "look": "outline"}},
       {"title": "Secondary light", "props": {"label": "12", "color": "secondary", "look": "light"}},
       {"title": "Tertiary", "props": {"label": "4", "color": "tertiary"}}, {"title": "Mono", "props": {"label": "4", "color": "mono"}},
       {"title": "Dot", "props": {"form": "dot"}}, {"title": "Text", "props": {"form": "text", "label": "Text"}},
       {"title": "With icon", "props": {"icon": "check", "label": "9"}},
       {"title": "Size L", "props": {"label": "99", "size": "l"}}, {"title": "Size SM", "props": {"label": "3", "size": "sm"}},
       {"title": "Size XS", "props": {"label": "3", "size": "xs"}}],
      props={"label": s(), "color": enum(["primary", "secondary", "tertiary", "mono", "positive", "attention", "negative"], "primary"),
             "look": enum(["filled", "light", "outline"], "filled"), "form": enum(["count", "dot", "text"], "count"),
             "size": enum(["l", "m", "sm", "xs"], "m"), "icon": ICON},
      slots={"default": {"accepts": "text"}}, roots=["badge"], contains=["icon"],
      css="""
.badge .icon{width:14px;height:14px;margin-right:2px;}
/* a plain unread dot uses the emphasis ink, which every style keeps visible (pastel's fill is pale) */
.badge--dot:where(:not(.badge--secondary,.badge--tertiary,.badge--mono,.badge--positive,.badge--attention,.badge--negative)){background:var(--primary-fg-emphasis);}
.badge--secondary.badge--light{background:color-mix(in srgb,var(--secondary-500) 22%,var(--surface));color:var(--chip-secondary-fg);}
.badge--secondary.badge--outline{background:transparent;border-color:var(--secondary-600);color:var(--chip-secondary-fg);}
.badge--tertiary.badge--light{background:color-mix(in srgb,var(--tertiary-500) 22%,var(--surface));color:var(--chip-tertiary-fg);}
.badge--tertiary.badge--outline{background:transparent;border-color:var(--tertiary-600);color:var(--chip-tertiary-fg);}
.badge--mono.badge--light{background:var(--neutral-100);color:var(--fg-default);}
.badge--mono.badge--outline{background:transparent;border-color:var(--neutral-300);color:var(--fg-default);}
.badge--positive.badge--outline{background:transparent;border-color:var(--success-600);color:var(--success-700);}
.badge--attention.badge--outline{background:transparent;border-color:var(--attention-600);color:var(--attention-700);}
.badge--negative.badge--outline{background:transparent;border-color:var(--error-600);color:var(--error-700);}
""")

block("status", "components", "atom", "Status",
      "Semantic process state: success, attention, error, info, disabled.",
      "Approved / Pending / Rejected / Draft / Terminated on records, rows and headers.",
      "Brand categories (ds-tag). Counts (ds-badge).",
      '<span class="status status--{{tone}}{{#if form != "light"}} status--{{form}}{{/if}}{{#if size != "m"}} status--{{size}}{{/if}}"{{#if form == "icon-only"}} role="img" aria-label="{{label}}"{{/if}}>'
      '{{#if form != "box"}}{{#if icon}}<ds-icon set="solid" name="{{tone}}"></ds-icon>{{/if}}{{/if}}{{#if form != "icon-only"}}<ds-slot>{{label}}</ds-slot>{{/if}}</span>',
      [{"title": "Success", "props": {"tone": "success", "label": "Approved"}}, {"title": "Attention", "props": {"tone": "attention", "label": "Pending"}},
       {"title": "Error", "props": {"tone": "error", "label": "Rejected"}}, {"title": "Info", "props": {"tone": "info", "label": "Draft"}},
       {"title": "Disabled", "props": {"tone": "disabled", "label": "Terminated"}},
       {"title": "Colour box", "props": {"tone": "success", "label": "Approved", "form": "box"}},
       {"title": "Icon and text", "props": {"tone": "attention", "label": "Pending", "form": "icon-text"}},
       {"title": "Icon only", "props": {"tone": "error", "label": "Rejected", "form": "icon-only"}},
       {"title": "Small", "props": {"tone": "success", "label": "Active", "size": "sm"}},
       {"title": "XS", "props": {"tone": "success", "label": "Active", "size": "xs"}}],
      props={"label": s(required=True), "tone": enum(TONES4 + ["disabled"], "info"),
             "form": enum(["light", "box", "icon-text", "icon-only"], "light"), "size": enum(["m", "sm", "xs"], "m"),
             "icon": b("Leading semantic icon (light, icon-text and icon-only forms).", True)},
      slots={"default": {"accepts": "text"}}, roots=["status"], contains=["icon"], copy={"label": {"maxWords": 3}})

block("avatar", "components", "atom", "Avatar",
      "A person as initials or a photo.",
      "Owners, assignees, comment authors, the signed-in user.",
      "Brand marks (ds-logo).",
      '<span class="avatar{{#if size != "m"}} avatar--{{size}}{{/if}}{{#if tone != "primary"}} avatar--{{tone}}{{/if}}">{{#if src}}<img src="{{src}}" alt="{{alt}}">'
      '{{else if icon}}<ds-icon name="{{icon}}"></ds-icon>{{else}}{{initials}}{{/if}}</span>',
      [{"title": "Large", "props": {"initials": "AL", "size": "lg"}}, {"title": "Default", "props": {"initials": "AL"}},
       {"title": "Small", "props": {"initials": "AL", "size": "sm"}}, {"title": "Secondary", "props": {"initials": "BK", "tone": "secondary"}},
       {"title": "Tertiary", "props": {"initials": "CM", "tone": "tertiary"}}, {"title": "Neutral", "props": {"initials": "+5", "tone": "neutral"}},
       {"title": "Icon (a merchant, a system actor)", "props": {"icon": "cart"}}],
      props={"initials": s(), "src": s("Photo URL."), "alt": s(default=""), "icon": dict(ICON, desc="A glyph instead of initials, for things that are not people."),
             "size": enum(["lg", "m", "sm"], "m"), "tone": enum(["primary", "secondary", "tertiary", "neutral"], "primary")},
      roots=["avatar"], contains=["icon"],
      css="""
/* tints mixed over the page surface + the chip inks, so the pair holds in dark mode too */
.avatar--secondary{background:color-mix(in srgb,var(--secondary-500) 30%,var(--surface));color:var(--chip-secondary-fg);}
.avatar--tertiary{background:color-mix(in srgb,var(--tertiary-500) 30%,var(--surface));color:var(--chip-tertiary-fg);}
.avatar--neutral{background:var(--surface-strong);color:var(--fg-default);}
.avatar .icon{width:18px;height:18px;stroke-width:1.8;}
""")

block("avatar-stack", "components", "molecule", "Avatar stack",
      "Overlapping avatars for a group of people.",
      "Several owners or participants in a row or card.",
      None,
      '<span class="avatar-stack"><ds-slot></ds-slot></span>',
      [{"title": "Group", "slots": {"default": '<ds-avatar initials="AL"></ds-avatar><ds-avatar initials="BK" tone="secondary"></ds-avatar><ds-avatar initials="CM" tone="tertiary"></ds-avatar><ds-avatar initials="+5" tone="neutral"></ds-avatar>'}}],
      slots={"default": {"accepts": ["avatar"]}}, roots=["avatar-stack"], contains=["avatar"])

_state = enum(["none", "error", "valid", "focus"], "none", "Validation look. focus paints the focus ring statically, for documentation only.")
_state_cls = '{{#if state == "error"}} is-error{{/if}}{{#if state == "valid"}} is-valid{{/if}}{{#if state == "focus"}} is-focus{{/if}}'
block("input", "components", "atom", "Input",
      "Single-line text input.",
      "Any free-text value. Wrap it in ds-field for a label, hint and error.",
      "A choice from a list (ds-select). Search with an icon (ds-input-icon). A prefix or unit (ds-input-affix).",
      '<input class="input{{#if pill}} input--pill{{/if}}{{#if bare}} input--bare{{/if}}' + _state_cls + '" type="{{type}}"{{#if name}} name="{{name}}"{{/if}}{{#if value}} value="{{value}}"{{/if}}'
      '{{#if placeholder}} placeholder="{{placeholder}}"{{/if}}{{#if autocomplete}} autocomplete="{{autocomplete}}"{{/if}}{{#if required}} required{{/if}}'
      '{{#if readonly}} readonly{{/if}}{{#if disabled}} disabled{{/if}}>',
      [{"title": "Placeholder", "props": {"placeholder": "Placeholder"}}, {"title": "Filled", "props": {"value": "Value"}},
       {"title": "Focus (documentation state)", "props": {"placeholder": "Placeholder", "state": "focus"}},
       {"title": "Valid", "props": {"value": "Valid", "state": "valid"}}, {"title": "Error", "props": {"value": "Invalid", "state": "error"}},
       {"title": "Disabled", "props": {"value": "Value", "disabled": True}}, {"title": "Pill (toolbar search)", "props": {"placeholder": "Search", "pill": True}},
       {"title": "Boxless (document register)", "props": {"value": "Elena Marsh", "placeholder": "Unassigned", "bare": True}},
       {"title": "Boxless, focused (documentation state)", "props": {"value": "In review", "bare": True, "state": "focus"}}],
      props={"type": s("Input type: text, email, password, number, search, tel, url, date, time.", default="text"),
             "name": s(), "value": s(), "placeholder": s(), "autocomplete": s(), "required": b(), "readonly": b(), "disabled": b(),
             "state": _state, "pill": b("Pill shape, for toolbar search and filters only (not form fields)."),
             "bare": b("Boxless: reads as plain text, a faint pad on hover, one underline on focus. For document pages (ds-doc).")},
      roots=["input"], replaces=["input"])

block("select", "components", "atom", "Select",
      "Native dropdown for one value from a short list.",
      "Choosing one option from a list of up to about 15.",
      "Two to four options (ds-segmented or ds-choice-group). Filters over a table (ds-filter-chip).",
      '<select class="select' + _state_cls + '"{{#if name}} name="{{name}}"{{/if}}{{#if disabled}} disabled{{/if}}>'
      '{{#if placeholder}}<option value="">{{placeholder}}</option>{{/if}}{{#each options as o}}<option{{#if o == value}} selected{{/if}}>{{o}}</option>{{/each}}</select>',
      [{"title": "Default", "props": {"placeholder": "Select...", "options": ["Monthly", "Quarterly", "Yearly"]}},
       {"title": "Selected", "props": {"options": ["Monthly", "Quarterly", "Yearly"], "value": "Quarterly"}},
       {"title": "Error", "props": {"placeholder": "Select...", "options": ["A", "B"], "state": "error"}},
       {"title": "Valid", "props": {"options": ["Monthly"], "state": "valid"}}, {"title": "Focus (documentation state)", "props": {"options": ["Monthly"], "state": "focus"}},
       {"title": "Disabled", "props": {"options": ["Locked"], "disabled": True}}],
      props={"options": lst("Option labels."), "value": s("The selected option."), "placeholder": s("An empty first option."),
             "name": s(), "disabled": b(), "state": _state},
      roots=["select"], replaces=["select"])

block("textarea", "components", "atom", "Textarea",
      "Multi-line text input.",
      "Comments, notes, descriptions. Give ds-field a counter for a character limit.",
      "Single-line values (ds-input).",
      '<textarea class="textarea{{#if bare}} textarea--bare{{/if}}' + _state_cls + '"{{#if name}} name="{{name}}"{{/if}}{{#if placeholder}} placeholder="{{placeholder}}"{{/if}}'
      '{{#if rows}} rows="{{rows}}"{{/if}}{{#if maxlength}} maxlength="{{maxlength}}"{{/if}}{{#if readonly}} readonly{{/if}}{{#if disabled}} disabled{{/if}}>{{value}}</textarea>',
      [{"title": "Placeholder", "props": {"placeholder": "Notes"}}, {"title": "Error", "props": {"value": "Too short", "state": "error"}},
       {"title": "Valid", "props": {"value": "Looks good", "state": "valid"}}, {"title": "Focus (documentation state)", "props": {"placeholder": "Notes", "state": "focus"}},
       {"title": "Boxless (document register)", "props": {"value": "A boxless brief surface for product specs.", "rows": 2, "bare": True}}],
      props={"name": s(), "value": s(), "placeholder": s(), "rows": num(), "maxlength": num(), "readonly": b(), "disabled": b(), "state": _state,
             "bare": b("Boxless: plain text until hovered or focused. For document pages (ds-doc).")},
      roots=["textarea"], replaces=["textarea"])

block("checkbox", "components", "atom", "Checkbox",
      "A bare checkbox indicator.",
      "Row selection in tables and menus. For a labelled option use ds-choice.",
      "A labelled option (ds-choice). An on/off setting with words (ds-switch).",
      '<input type="checkbox" class="checkbox{{#if shape == "circle"}} checkbox--circle{{/if}}{{#if error}} is-error{{/if}}"{{#if name}} name="{{name}}"{{/if}}'
      '{{#if value}} value="{{value}}"{{/if}}{{#if checked}} checked{{/if}}{{#if disabled}} disabled{{/if}}>',
      [{"title": "Checked", "props": {"checked": True}}, {"title": "Off", "props": {}}, {"title": "Disabled", "props": {"checked": True, "disabled": True}},
       {"title": "Error", "props": {"error": True}}, {"title": "Circle", "props": {"checked": True, "shape": "circle"}}],
      props={"checked": b(), "disabled": b(), "error": b(), "shape": enum(["square", "circle"], "square"), "name": s(), "value": s()},
      roots=["checkbox"])

block("radio", "components", "atom", "Radio",
      "A bare radio indicator, ring or simple dot.",
      "Inside custom option rows. For a labelled option use ds-choice.",
      "A labelled option (ds-choice, ds-choice-group).",
      '<input type="radio" class="{{#if shape == "dot"}}dot-select{{else}}radio{{/if}}{{#if error}} is-error{{/if}}"{{#if name}} name="{{name}}"{{/if}}'
      '{{#if value}} value="{{value}}"{{/if}}{{#if checked}} checked{{/if}}{{#if disabled}} disabled{{/if}}>',
      [{"title": "On", "props": {"checked": True}}, {"title": "Off", "props": {}}, {"title": "Simple dot", "props": {"checked": True, "shape": "dot"}}],
      props={"checked": b(), "disabled": b(), "error": b(), "shape": enum(["ring", "dot"], "ring"), "name": s(), "value": s()},
      roots=["radio", "dot-select"], root_class="radio", class_roots=["dot-select"])

block("choice", "components", "molecule", "Choice",
      "A checkbox or radio with its label.",
      "Any labelled yes/no or one-of option in a form.",
      "Several options from one list (ds-choice-group renders them).",
      '<label class="choice{{#if readonly}} is-readonly{{/if}}">{{#if type == "radio"}}<ds-radio data-ds-part="control" name="{{name}}" value="{{value}}"{{#if checked}} checked{{/if}}{{#if disabled}} disabled{{/if}}></ds-radio>'
      '{{else}}<ds-checkbox data-ds-part="control" name="{{name}}" value="{{value}}"{{#if checked}} checked{{/if}}{{#if disabled}} disabled{{/if}}></ds-checkbox>{{/if}}<span>{{label}}</span></label>',
      [{"title": "Checkbox", "props": {"label": "Send me updates", "checked": True}}, {"title": "Radio", "props": {"type": "radio", "label": "Yes", "name": "yn", "checked": True}},
       {"title": "Read-only", "props": {"label": "Locked option", "readonly": True}}],
      props={"type": enum(["checkbox", "radio"], "checkbox"), "label": s(required=True), "name": s(), "value": s(), "checked": b(),
             "disabled": b(), "readonly": b()},
      parts={"control": "The checkbox or radio: control:id, control:onchange."},
      roots=["choice"], contains=["checkbox", "radio"])

block("choice-group", "components", "molecule", "Choice group",
      "A set of labelled radios or checkboxes from one list of options.",
      "One-of or many-of answers with up to about six options.",
      "Long lists (ds-select). Two or three short options in a toolbar (ds-segmented).",
      '<div class="choice-group{{#if direction == "vertical"}} choice-group--vertical{{/if}}" role="{{#if type == "radio"}}radiogroup{{else}}group{{/if}}">'
      '{{#each options as o}}<ds-choice type="{{type}}" name="{{name}}" label="{{o}}" value="{{o}}"{{#if o == value}} checked{{/if}}></ds-choice>{{/each}}</div>',
      [{"title": "Horizontal radios", "props": {"type": "radio", "name": "plan", "options": ["Monthly", "Yearly"], "value": "Monthly"}},
       {"title": "Vertical checkboxes", "props": {"type": "checkbox", "options": ["Email", "SMS", "Push"], "direction": "vertical", "value": "Email"}}],
      props={"options": lst(), "value": s("The checked option."), "type": enum(["radio", "checkbox"], "radio"), "name": s(),
             "direction": enum(["horizontal", "vertical"], "horizontal")},
      roots=["choice-group"], contains=["choice"])

block("check-button", "components", "atom", "Check button",
      "A pill that toggles on and off, with a tick when on.",
      "Multi-select chips in a form (interests, days of the week).",
      "Filters over a table (ds-filter-chip). One-of choices (ds-segmented).",
      '<button type="button" class="check-btn{{#if active}} is-active{{/if}}" aria-pressed="{{#if active}}true{{else}}false{{/if}}"><ds-icon name="check" class="check-btn__tick"></ds-icon>{{label}}</button>',
      [{"title": "Selected", "props": {"label": "Selected", "active": True}}, {"title": "Unselected", "props": {"label": "Unselected"}}],
      props={"label": s(required=True), "active": b()}, events=["ds:change"], states=["is-active"],
      roots=["check-btn"], contains=["icon"],
      css=".check-btn .icon{width:16px;height:16px;stroke-width:2.5;}",
      js="""DS.behavior("check-button", {
  on: {
    "click": function (e, root) {
      var on = !root.classList.contains("is-active");
      root.classList.toggle("is-active", on);
      root.setAttribute("aria-pressed", on ? "true" : "false");
      DS.emit(root, "ds:change", { active: on });
    }
  }
});""")

_seg_js = """DS.behavior("%s", {
  on: {
    "click button": function (e, root) {
      if (root.classList.contains("is-readonly") || root.classList.contains("is-disabled")) return;
      var btn = e.target.closest("button");
      var all = root.querySelectorAll("button");
      for (var i = 0; i < all.length; i++) {
        var on = all[i] === btn;
        all[i].classList.toggle("is-active", on);
        all[i].setAttribute("aria-pressed", on ? "true" : "false");
      }
      DS.emit(root, "ds:change", { value: btn.textContent.trim() });
    }
  }
});"""

block("switch", "components", "atom", "Switch",
      "A binary choice shown as two joined buttons (Yes / No).",
      "Yes / no and on / off questions in forms.",
      "Three or more options (ds-segmented).",
      '<div class="switch{{#if readonly}} is-readonly{{/if}}" role="group">{{#each options as o}}<button type="button"{{#if o == value}} class="is-active" aria-pressed="true"{{else}} aria-pressed="false"{{/if}}>{{o}}</button>{{/each}}</div>',
      [{"title": "Default", "props": {"value": "Yes"}}, {"title": "Read-only", "props": {"value": "No", "readonly": True}}],
      props={"options": lst(default=["Yes", "No"]), "value": s(), "readonly": b()}, events=["ds:change"], states=["is-active"],
      roots=["switch"], js=_seg_js % "switch")

block("progress", "components", "atom", "Progress",
      "Linear completion bar.",
      "Upload, quota, completion of a multi-part task.",
      "Steps of a flow (ds-steps).",
      '<div class="progress{{#if tone != "default"}} progress--{{tone}}{{/if}}{{#if light}} is-light{{/if}}" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="{{value}}" style="--progress:{{value}}%"><div class="progress__fill"></div></div>',
      [{"title": "Default", "props": {"value": 60}}, {"title": "Pending", "props": {"value": 45, "tone": "pending"}},
       {"title": "Error", "props": {"value": 30, "tone": "error"}}, {"title": "Success", "props": {"value": 100, "tone": "success"}}],
      props={"value": num("Percent complete, 0 to 100.", 0), "tone": enum(["default", "pending", "error", "success"], "default"),
             "light": b("Lighter track, for use on grey surfaces.")},
      roots=["progress"], css=".progress__fill{width:var(--progress,0%);}")

block("chip", "components", "atom", "Chip",
      "A removable token: an entered value, an attachment or a person.",
      "Values typed into a multi-value field, attached files, selected people.",
      "Read-only categories (ds-tag). Filters over a table (ds-filter-chip).",
      '<span class="chip">{{#if kind == "thumbnail"}}<span class="chip__thumb"></span>{{/if}}{{#if kind == "attachment"}}<ds-icon name="paperclip"></ds-icon>{{/if}}<ds-slot>{{label}}</ds-slot>'
      '{{#if removable}}<button type="button" class="chip__close" aria-label="Remove"><ds-icon name="close"></ds-icon></button>{{/if}}</span>',
      [{"title": "Input", "props": {"label": "Input", "removable": True}}, {"title": "Thumbnail", "props": {"label": "Thumbnail", "kind": "thumbnail"}},
       {"title": "Attachment", "props": {"label": "file.pdf", "kind": "attachment", "removable": True}}],
      props={"label": s(), "kind": enum(["input", "thumbnail", "attachment"], "input"), "removable": b()},
      slots={"default": {"accepts": "text"}}, events=["ds:remove"], roots=["chip"], contains=["icon"],
      css="""
.chip .icon{width:16px;height:16px;color:var(--fg-muted);}
.chip__close{border:0;background:transparent;padding:0;}
.chip__close .icon{width:14px;height:14px;}
""",
      js="""DS.behavior("chip", {
  on: {
    "click .chip__close": function (e, root) {
      var ev = DS.emit(root, "ds:remove", { label: root.textContent.trim() });
      if (!ev.defaultPrevented && root.parentNode) root.parentNode.removeChild(root);
    }
  }
});""")

block("tooltip", "components", "atom", "Tooltip",
      "A short hint shown on hover or focus of its trigger.",
      "Explaining an icon-only control or an abbreviation.",
      "Anything the user must read to proceed (put it on the page).",
      '<span class="tooltip{{#if open}} tooltip--open{{/if}}{{#if placement == "bottom"}} tooltip--bottom{{/if}}"><ds-slot></ds-slot><span class="tooltip__bubble" role="tooltip">{{text}}</span></span>',
      [{"title": "Open, below", "props": {"text": "Tooltip content", "open": True, "placement": "bottom"},
        "slots": {"default": '<ds-button variant="outline-mono" icon="settings" icon-only label="Settings"></ds-button>'}, "frame": {"height": 120}},
       {"title": "Open, above", "props": {"text": "Shown on hover", "open": True}, "frame": {"height": 120},
        "slots": {"default": '<span class="text-s">Hover target</span>'}}],
      props={"text": s(required=True), "open": b("Always shown, for documentation."), "placement": enum(["top", "bottom"], "top")},
      slots={"default": {"accepts": "any"}}, roots=["tooltip"], copy={"text": {"maxWords": 12}},
      states=["is-dismissed"], keyboard={"Escape": "Hides the hint until the pointer or focus leaves."},
      css="""
.tooltip__bubble{position:absolute;left:50%;bottom:calc(100% + var(--space-xs));transform:translateX(-50%);opacity:0;pointer-events:none;transition:opacity var(--motion-state);z-index:20;}
.tooltip--bottom .tooltip__bubble{bottom:auto;top:calc(100% + var(--space-xs));}
.tooltip:hover .tooltip__bubble,.tooltip:focus-within .tooltip__bubble,.tooltip--open .tooltip__bubble{opacity:1;}
.tooltip.is-dismissed:not(.tooltip--open) .tooltip__bubble{opacity:0;}
""",
      js="""/* tooltip: the hint is tied to its trigger for screen readers (aria-describedby),
   and Escape hides it without moving the pointer. */
var hovered = null;
function trigger(root) {
  var bubble = root.querySelector(".tooltip__bubble"), els = DS.focus.list(root);
  for (var i = 0; i < els.length; i++) if (!bubble.contains(els[i])) return els[i];
  return null;
}
document.addEventListener("keydown", function (e) {
  if (e.key === "Escape" && hovered) hovered.classList.add("is-dismissed");
});
DS.behavior("tooltip", {
  on: {
    "keydown": function (e, root) { if (e.key === "Escape") root.classList.add("is-dismissed"); },
    "mouseenter": function (e, root) { if (e.target === root) hovered = root; },
    "mouseleave": function (e, root) {
      if (e.target !== root) return;
      if (hovered === root) hovered = null;
      root.classList.remove("is-dismissed");
    },
    "focusout": function (e, root) { if (!root.contains(e.relatedTarget)) root.classList.remove("is-dismissed"); }
  },
  init: function (root) {
    var bubble = root.querySelector(".tooltip__bubble"), t = trigger(root);
    if (!bubble || !t) return;
    if (!bubble.id) bubble.id = "ds-tip-" + root.getAttribute("data-ds-i");
    var ids = (t.getAttribute("aria-describedby") || "").split(/\\s+/).filter(Boolean);
    if (ids.indexOf(bubble.id) < 0) ids.push(bubble.id);
    t.setAttribute("aria-describedby", ids.join(" "));
  }
});""")

block("separator", "components", "atom", "Separator",
      "Divides content: a line, a labelled line, or a vertical rule.",
      "Between groups in a form, panel or toolbar.",
      "Spacing alone (ds-stack gaps).",
      '{{#if vertical}}<hr class="separator-v{{#if space != "none"}} separator-v--{{space}}{{/if}}" aria-orientation="vertical">'
      '{{else if label}}<div class="separator--label" role="separator">{{label}}</div>'
      '{{else}}<hr class="separator{{#if weight != "thin"}} separator--{{weight}}{{/if}}">{{/if}}',
      [{"title": "Default", "props": {}}, {"title": "With label", "props": {"label": "Label"}}, {"title": "Thick", "props": {"weight": "thick"}}, {"title": "Thick L", "props": {"weight": "thick-l"}},
       {"title": "Vertical, small margin", "props": {"vertical": True, "space": "xs"}}, {"title": "Vertical, wide margin", "props": {"vertical": True, "space": "m"}},
       {"title": "Vertical", "props": {"vertical": True, "space": "base"}}],
      props={"label": s(), "weight": enum(["thin", "thick", "thick-l"], "thin"), "vertical": b(),
             "space": enum(["none", "xs", "base", "m"], "none", "Vertical rule: side margin.")},
      roots=["separator", "separator-v"], root_class="separator", class_roots=["separator-v"], replaces=["hr"],
      css=".separator-v{margin:0;min-height:20px;}")

block("spinner", "components", "atom", "Spinner",
      "Indeterminate loading indicator.",
      "A short wait on a button, panel or modal.",
      "Known progress (ds-progress).",
      '<svg class="spinner" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" role="img" aria-label="{{label}}"><path d="M12 3a9 9 0 109 9" opacity=".9"/></svg>',
      [{"title": "Default", "props": {}}],
      props={"label": s(default="Loading")}, roots=["spinner"],
      css=".spinner{width:20px;height:20px;}")

_lg_color = '{{#if it.series}} legend__swatch--{{it.series}}{{else}} legend__dot--{{it.tone}}{{/if}}'
block("legend", "components", "atom", "Legend",
      "Colour key for a chart or map: round dots or square series swatches.",
      "Under or beside a chart (ds-chart-card renders one from its legend prop).",
      "Icon keys for table cells (ds-grid-legend).",
      '<span class="legend">{{#each items as it}}<span class="legend__item">{{#if marker == "swatch"}}<span class="legend__swatch' + _lg_color + '"></span>'
      '{{else}}<span class="dot' + _lg_color + '"></span>{{/if}}{{it.label}}</span>{{/each}}</span>',
      [{"title": "Dots", "props": {"items": [{"label": "Revenue", "tone": "primary"}, {"label": "Cost", "tone": "secondary"}, {"label": "Margin", "tone": "tertiary"}]}},
       {"title": "Chart series swatches", "props": {"marker": "swatch", "items": [{"label": "Icons", "series": 1}, {"label": "Layouts", "series": 2},
                                                                                {"label": "Tokens", "series": 3}, {"label": "Patterns", "series": 4}, {"label": "Other", "series": 5}]}}],
      props={"items": js_("[{label, series?, tone?}]: series 1 to 5 matches the colour of that ds-chart series; otherwise tone primary | secondary | tertiary | success | attention | error | info | neutral."),
             "marker": enum(["dot", "swatch"], "dot", "Round dot, or the square swatch charts use.")},
      roots=["legend"],
      css="""
.legend__dot--primary{background:var(--primary-surface);} .legend__dot--secondary{background:var(--secondary-500);}
.legend__dot--tertiary{background:var(--tertiary-500);} .legend__dot--success{background:var(--success-500);}
.legend__dot--attention{background:var(--attention-500);} .legend__dot--error{background:var(--error-500);}
.legend__dot--info{background:var(--info-500);} .legend__dot--neutral{background:var(--neutral-400);}
""")

block("notice-banner", "components", "atom", "Notice banner",
      "A thin strip above the masthead for a site-wide notice.",
      "Official-site notices, maintenance windows, cookie notes.",
      "Messages about the current task (ds-alert).",
      '<div class="notice-banner"><ds-slot>{{text}}</ds-slot></div>',
      [{"title": "Default", "props": {"text": "Scheduled maintenance on Sunday 02:00 to 04:00."}}],
      props={"text": s()}, slots={"default": {"accepts": "any"}}, roots=["notice-banner"])

# ═════════════════════════════════════════════════════════════════ molecules
block("field", "components", "molecule", "Field",
      "Label, control and helper text: hint, error or success.",
      "Every form control that needs a visible label.",
      "Read-only record details (ds-kv-grid).",
      '<div class="field{{#if readonly}} field--readonly{{/if}}{{#if bare}} field--bare{{/if}}"><label class="field__label" data-ds-part="label"{{#if for}} for="{{for}}"{{/if}}>{{label}}{{#if required}} <span class="req">*</span>{{/if}}</label>'
      '<ds-slot></ds-slot>{{#if counter}}<div class="textarea-counter">{{counter}}</div>{{/if}}'
      '{{#if error}}<span class="field__error">{{error}}</span>{{else if ok}}<span class="field__ok"><ds-icon name="check"></ds-icon>{{ok}}</span>{{else if hint}}<span class="field__hint">{{hint}}</span>{{/if}}</div>',
      [{"title": "Hint and required", "props": {"label": "Email", "required": True, "hint": "We'll never share it."},
        "slots": {"default": '<ds-input type="email" placeholder="you@example.com"></ds-input>'}},
       {"title": "Error", "props": {"label": "Email", "error": "Enter a valid email."}, "slots": {"default": '<ds-input value="not-an-email" state="error"></ds-input>'}},
       {"title": "Validated", "props": {"label": "Email", "ok": "Valid"}, "slots": {"default": '<ds-input value="you@example.com" state="valid"></ds-input>'}},
       {"title": "Read-only", "props": {"label": "Email", "readonly": True}, "slots": {"default": '<ds-input value="you@example.com" readonly></ds-input>'}},
       {"title": "Textarea with counter", "props": {"label": "Remarks", "counter": "0 / 2000"}, "slots": {"default": '<ds-textarea placeholder="Max. 2000 characters"></ds-textarea>'}},
       {"title": "Boxless (document register)", "props": {"label": "Owner", "bare": True}, "slots": {"default": '<ds-input bare value="Elena Marsh" placeholder="Unassigned"></ds-input>'}}],
      props={"label": s(required=True), "for": s("The id of the control, so a click on the label focuses it."), "required": b(),
             "hint": s(), "error": s("Replaces the hint while shown."), "ok": s("Success message, when valid."),
             "counter": s("Character count line, e.g. 0 / 2000."), "readonly": b(),
             "bare": b("Boxless field: a small muted label over a bare control (give the input or textarea bare too). For document pages.")},
      slots={"default": {"accepts": ["input", "select", "textarea", "input-icon", "input-affix", "otp", "upload", "choice-group",
                                     "choice", "segmented", "switch"]}},
      parts={"label": "The label element: label:id."},
      roots=["field", "textarea-counter", "req"], class_roots=["textarea-counter"], contains=["icon", "switch", "segmented", "input", "textarea"],
      copy={"label": {"maxWords": 5}},
      css="""
.field__ok .icon{width:14px;height:14px;stroke-width:2.5;}
.field > .switch,.field > .segmented{align-self:flex-start;}
""")

block("input-icon", "components", "molecule", "Input with icon",
      "Text input with a leading or trailing icon (search, date).",
      "Search boxes, date entry.",
      "Prefixes, units, steppers (ds-input-affix).",
      '<span class="input-icon{{#if position == "right"}} input-icon--right{{/if}}"><ds-icon name="{{icon}}"></ds-icon>'
      '<ds-input data-ds-part="input" type="{{type}}" name="{{name}}" value="{{value}}" placeholder="{{placeholder}}"{{#if disabled}} disabled{{/if}}{{#if error}} state="error"{{/if}}></ds-input></span>',
      [{"title": "Search", "props": {"placeholder": "Search"}}, {"title": "Date, icon right", "props": {"icon": "calendar", "position": "right", "placeholder": "DD-Mmm-YYYY"}}],
      props={"icon": dict(ICON, default="search"), "position": enum(["left", "right"], "left"),
             "type": s("Input type: text, search, email, date.", default="text"), "name": s(), "value": s(), "placeholder": s(),
             "disabled": b(), "error": b()},
      parts={"input": "The text input: input:id, input:oninput, input:autocomplete."},
      roots=["input-icon"], contains=["icon", "input"])

block("input-affix", "components", "molecule", "Input with affix",
      "Text input with a prefix, a unit suffix, a stepper or a show-password toggle.",
      "Phone prefixes, units (kg, %), number steppers, passwords.",
      "Leading search or date icons (ds-input-icon).",
      '<span class="input-affix{{#if stepper}} input-affix--stepper{{/if}}">{{#if stepper}}<button type="button" class="stepper-btn" data-step="-1" aria-label="Decrease">−</button>{{/if}}'
      '{{#if prefix}}<span class="input-affix__pre">{{prefix}}</span>{{/if}}'
      '<input data-ds-part="input"{{#if type}} type="{{type}}"{{/if}}{{#if name}} name="{{name}}"{{/if}}{{#if value}} value="{{value}}"{{/if}}{{#if placeholder}} placeholder="{{placeholder}}"{{/if}}'
      '{{#if stepper}} inputmode="numeric"{{/if}}{{#if disabled}} disabled{{/if}}>'
      '{{#if suffix}}<span class="input-affix__post">{{suffix}}</span>{{/if}}'
      '{{#if reveal}}<button type="button" class="input-affix__post input-affix__reveal" aria-label="Show password"><ds-icon name="eye"></ds-icon></button>{{/if}}'
      '{{#if stepper}}<button type="button" class="stepper-btn" data-step="1" aria-label="Increase">+</button>{{/if}}</span>',
      [{"title": "Phone prefix", "props": {"prefix": "+1", "placeholder": "xxxxxxxx"}}, {"title": "Unit", "props": {"value": "100", "suffix": "kg"}},
       {"title": "Stepper", "props": {"value": "3", "stepper": True}}, {"title": "Password", "props": {"type": "password", "value": "secret123", "reveal": True}}],
      props={"prefix": s(), "suffix": s(), "stepper": b(), "reveal": b("Show-password toggle."),
             "type": s("Input type: text, password, number, tel, email.", default="text"), "name": s(), "value": s(), "placeholder": s(), "disabled": b()},
      parts={"input": "The text input: input:id, input:oninput."}, events=["ds:change"],
      roots=["input-affix", "stepper-btn"], class_roots=["stepper-btn"], contains=["icon"],
      css="""
.input-affix--stepper input{text-align:center;}
.input-affix__reveal{border:0;background:transparent;cursor:pointer;text-transform:none;height:100%;}
.input-affix__reveal .icon{width:16px;height:16px;}
""",
      js="""DS.behavior("input-affix", {
  on: {
    "click .stepper-btn": function (e, root) {
      var input = root.querySelector("input");
      var step = Number(e.target.closest(".stepper-btn").getAttribute("data-step")) || 0;
      var v = (Number(input.value) || 0) + step;
      input.value = String(v);
      input.dispatchEvent(new Event("input", { bubbles: true }));
      DS.emit(root, "ds:change", { value: v });
    },
    "click .input-affix__reveal": function (e, root) {
      var input = root.querySelector("input");
      var show = input.type === "password";
      input.type = show ? "text" : "password";
      e.target.closest("button").setAttribute("aria-label", show ? "Hide password" : "Show password");
    }
  }
});""")

block("otp", "components", "molecule", "One-time code",
      "Separate boxes for a 4 or 6 digit verification code.",
      "Verification codes sent by SMS or email.",
      "Ordinary numbers (ds-input type number).",
      '<span class="otp" role="group" aria-label="{{label}}">{{#if length == "6"}}'
      '<input inputmode="numeric" maxlength="1" aria-label="Digit 1"><input inputmode="numeric" maxlength="1" aria-label="Digit 2"><input inputmode="numeric" maxlength="1" aria-label="Digit 3">'
      '<input inputmode="numeric" maxlength="1" aria-label="Digit 4"><input inputmode="numeric" maxlength="1" aria-label="Digit 5"><input inputmode="numeric" maxlength="1" aria-label="Digit 6">{{else}}'
      '<input inputmode="numeric" maxlength="1" aria-label="Digit 1"><input inputmode="numeric" maxlength="1" aria-label="Digit 2"><input inputmode="numeric" maxlength="1" aria-label="Digit 3">'
      '<input inputmode="numeric" maxlength="1" aria-label="Digit 4">{{/if}}</span>',
      [{"title": "Four digits", "props": {}}, {"title": "Six digits", "props": {"length": "6"}}],
      props={"length": enum(["4", "6"], "4"), "label": s(default="One-time code")}, events=["ds:complete"],
      keyboard={"A digit": "Fills the box and moves to the next one.", "Backspace": "In an empty box: back to the previous one."},
      roots=["otp"],
      js="""DS.behavior("otp", {
  on: {
    "input input": function (e, root) {
      var boxes = root.querySelectorAll("input"), i = Array.prototype.indexOf.call(boxes, e.target);
      e.target.value = e.target.value.replace(/\\D/g, "").slice(-1);
      if (e.target.value && i < boxes.length - 1) boxes[i + 1].focus();
      var code = "";
      for (var k = 0; k < boxes.length; k++) code += boxes[k].value;
      if (code.length === boxes.length) DS.emit(root, "ds:complete", { code: code });
    },
    "keydown input": function (e, root) {
      if (e.key !== "Backspace" || e.target.value) return;
      var boxes = root.querySelectorAll("input"), i = Array.prototype.indexOf.call(boxes, e.target);
      if (i > 0) boxes[i - 1].focus();
    }
  }
});""")

block("upload", "components", "molecule", "Upload",
      "A drop zone that opens the file picker on click.",
      "Attaching documents or images to a form.",
      None,
      '<label class="{{#if look == "soft"}}dropzone{{else}}upload{{/if}}"><ds-icon name="upload"></ds-icon><span class="text-s">{{title}}</span>{{#if hint}}<span class="text-xs text-subtle">{{hint}}</span>{{/if}}'
      '<input type="file" class="upload__input" data-ds-part="input"{{#if accept}} accept="{{accept}}"{{/if}}{{#if multiple}} multiple{{/if}}></label>',
      [{"title": "Dashed", "props": {"hint": "PDF, DOCX, max 3 MB"}}, {"title": "Soft", "props": {"look": "soft"}}],
      props={"title": s(default="Drag & drop or click to upload"), "hint": s(), "accept": s("File types, e.g. .pdf,.docx"),
             "multiple": b(), "look": enum(["dashed", "soft"], "dashed")},
      parts={"input": "The file input: input:id, input:name, input:onchange."}, events=["ds:files"],
      roots=["upload", "dropzone"], root_class="upload", class_roots=["dropzone"], contains=["icon"],
      css="""
.upload{position:relative;display:flex;flex-direction:column;align-items:center;gap:var(--space-2xs);cursor:pointer;}
.upload .icon{width:22px;height:22px;stroke-width:1.8;}
.dropzone{position:relative;cursor:pointer;}
.upload__input{position:absolute;width:1px;height:1px;opacity:0;pointer-events:none;}
.upload.is-dragover,.dropzone.is-dragover{border-color:var(--primary-border);background:var(--primary-surface-subtle);}
""",
      js="""DS.behavior("upload", {
  on: {
    "change .upload__input": function (e, root) { DS.emit(root, "ds:files", { files: e.target.files }); },
    "dragover": function (e, root) { e.preventDefault(); root.classList.add("is-dragover"); },
    "dragleave": function (e, root) { root.classList.remove("is-dragover"); },
    "drop": function (e, root) {
      e.preventDefault();
      root.classList.remove("is-dragover");
      if (e.dataTransfer && e.dataTransfer.files) DS.emit(root, "ds:files", { files: e.dataTransfer.files });
    }
  }
});""")

block("button-group", "components", "molecule", "Button group",
      "Joined outline buttons where one is active.",
      "Switching a view or mode in a toolbar (List / Board / Calendar).",
      "Form answers (ds-segmented, ds-switch).",
      '<div class="btn-group{{#if readonly}} is-readonly{{/if}}" role="group">{{#each options as o}}<ds-button variant="outline" label="{{o}}"{{#if o == value}} class="is-active"{{/if}}></ds-button>{{/each}}</div>',
      [{"title": "Default", "props": {"options": ["List", "Board", "Calendar"], "value": "List"}},
       {"title": "Read-only", "props": {"options": ["List", "Board"], "value": "Board", "readonly": True}}],
      props={"options": lst(), "value": s(), "readonly": b()}, events=["ds:change"], states=["is-active"],
      roots=["btn-group"], contains=["button"],
      css=".btn-group.is-readonly .btn.is-active{color:var(--on-primary);}",
      js="""DS.behavior("button-group", {
  on: {
    "click .btn": function (e, root) {
      if (root.classList.contains("is-readonly")) return;
      var btn = e.target.closest(".btn"), all = root.querySelectorAll(".btn");
      for (var i = 0; i < all.length; i++) all[i].classList.toggle("is-active", all[i] === btn);
      DS.emit(root, "ds:change", { value: btn.textContent.trim() });
    }
  }
});""")

block("split-button", "components", "molecule", "Split button",
      "A main action plus a caret that opens more actions.",
      "A primary action with close alternatives (Save / Save as draft). The caret opens a ds-menu: caret:aria-controls=\"<menu id>\" on a hidden ds-menu with that id.",
      "Unrelated actions (separate buttons).",
      '<span class="btn-split{{#if variant == "outline"}} btn-split--outline{{/if}}"><ds-button variant="{{variant}}" label="{{label}}" data-ds-part="action"></ds-button>'
      '<button type="button" class="btn-split__caret" data-ds-part="caret" aria-label="{{caret-label}}" aria-haspopup="menu"><ds-icon name="chevron-down"></ds-icon></button></span>',
      [{"title": "Primary", "props": {"label": "Action"}}, {"title": "Outline", "props": {"label": "Action", "variant": "outline"}}],
      props={"label": s(required=True), "variant": enum(["primary", "outline"], "primary"), "caret-label": s(default="More actions")},
      parts={"action": "The main button: action:onclick.", "caret": "The caret button: caret:aria-controls names the ds-menu it opens; caret:onclick."}, events=["ds:menu"],
      keyboard={"ArrowDown": "On the caret: opens its menu and moves focus to the first item.", "Enter / Space": "On the caret: opens or closes its menu."},
      roots=["btn-split"], contains=["button", "icon"],
      js="""DS.behavior("split-button", {
  on: { "click .btn-split__caret": function (e, root) { DS.emit(root, "ds:menu", {}); } }
});""")

block("segmented", "components", "molecule", "Segmented control",
      "Single-select pill group for two to five short options.",
      "Picking a period (Day / Week / Month), a yes/no answer, a compact mode.",
      "Long option lists (ds-select). Switching sibling views of a page (ds-tabs).",
      '<div class="segmented{{#if look == "outline"}} segmented--outline{{/if}}{{#if block}} segmented--mobile{{/if}}{{#if readonly}} is-readonly{{/if}}{{#if disabled}} is-disabled{{/if}}" role="group">'
      '{{#each options as o}}<button type="button"{{#if o == value}} class="is-active" aria-pressed="true"{{else}} aria-pressed="false"{{/if}}>{{o}}</button>{{/each}}</div>',
      [{"title": "Filled", "props": {"options": ["Day", "Week", "Month"], "value": "Day"}},
       {"title": "Outline", "props": {"options": ["Day", "Week", "Month"], "value": "Week", "look": "outline"}},
       {"title": "Yes / No", "props": {"options": ["Yes", "No"], "value": "Yes"}},
       {"title": "Full width (phone screens)", "props": {"options": ["Light", "Dark", "Auto"], "value": "Auto", "block": True}}],
      props={"options": lst(), "value": s(), "look": enum(["filled", "outline"], "filled"), "readonly": b(), "disabled": b(),
             "block": b("Full width with equal segments, for phone screens.")},
      events=["ds:change"], states=["is-active"], roots=["segmented"], js=_seg_js % "segmented")

block("tabs", "components", "molecule", "Tabs",
      "Switches between sibling views of one page: underline, cards or buttons.",
      "Sections of one record or page (Overview / Activity / Settings).",
      "Changing a value in a form (ds-segmented). Moving to other pages (ds-subnav, sidebar).",
      '<div class="tabs tabs--{{look}}" role="tablist">{{#if items}}{{#each items as t}}<button type="button" role="tab" class="tab{{#if t.sub}} tab--stacked{{/if}}{{#if t.label == active}} is-active{{/if}}" aria-selected="{{#if t.label == active}}true{{else}}false{{/if}}" data-value="{{t.label}}">'
      '{{t.label}}{{#if t.count}}<span class="tab__count">{{t.count}}</span>{{/if}}{{#if t.sub}}<span class="tab__sub">{{t.sub}}</span>{{/if}}</button>{{/each}}'
      '{{else}}{{#each labels as l}}<button type="button" role="tab" class="tab{{#if l == active}} is-active{{/if}}" aria-selected="{{#if l == active}}true{{else}}false{{/if}}" data-value="{{l}}">{{l}}</button>{{/each}}{{/if}}</div>',
      [{"title": "Underline", "props": {"labels": ["Overview", "Activity", "Settings"], "active": "Overview"}},
       {"title": "Cards", "props": {"labels": ["Overview", "Activity", "Settings"], "active": "Activity", "look": "cards"}},
       {"title": "Buttons", "props": {"labels": ["Overview", "Activity", "Settings"], "active": "Overview", "look": "buttons"}},
       {"title": "With counts", "props": {"items": [{"label": "Open", "count": 12}, {"label": "Closed", "count": 99}], "active": "Open"}},
       {"title": "Stacked sub-label", "props": {"items": [{"label": "Pending", "sub": "4 items"}, {"label": "Done", "sub": "12 items"}], "active": "Pending"}}],
      props={"labels": lst("Tab labels (simple form)."), "items": js_("[{label, count?, sub?}] for counts or sub-labels."),
             "active": s("The label of the active tab."), "look": enum(["underline", "cards", "buttons"], "underline")},
      events=["ds:change"], states=["is-active"], roots=["tabs", "tab"], class_roots=["tab"],
      keyboard={"ArrowRight / ArrowLeft": "Next or previous tab, and shows it; wraps at the ends.", "Home / End": "First or last tab.",
                "Tab": "Leaves the strip: only the active tab is a tab stop."},
      css=".tabs--buttons{width:max-content;max-width:100%;}",
      js="""/* tabs: a press makes that tab active and emits ds:change {value, index}.
   Panels: elements marked data-tab-panel="<label>" next to the strip (inside
   its parent) show only for the active tab. */
function showPanels(root, value) {
  var scope = root.parentElement;
  if (!scope) return;
  var panels = scope.querySelectorAll("[data-tab-panel]");
  for (var i = 0; i < panels.length; i++) panels[i].hidden = panels[i].getAttribute("data-tab-panel") !== value;
}
function activate(root, tab) {
  var all = root.querySelectorAll(".tab");
  for (var i = 0; i < all.length; i++) {
    var on = all[i] === tab;
    all[i].classList.toggle("is-active", on);
    all[i].setAttribute("aria-selected", on ? "true" : "false");
    all[i].tabIndex = on ? 0 : -1;
  }
}
DS.behavior("tabs", {
  on: {
    "click .tab": function (e, root) {
      var tab = e.target.closest(".tab"), all = Array.prototype.slice.call(root.querySelectorAll(".tab"));
      activate(root, tab);
      showPanels(root, tab.getAttribute("data-value"));
      DS.emit(root, "ds:change", { value: tab.getAttribute("data-value"), index: all.indexOf(tab) });
    },
    "keydown .tab": function (e, root) {
      var next = DS.roving.move(e, root.querySelectorAll(".tab"), { orientation: "horizontal" });
      if (!next) return;
      next.focus();
      next.click();
    }
  },
  init: function (root) {
    var active = root.querySelector(".tab.is-active") || root.querySelector(".tab");
    if (!active) return;
    activate(root, active);
    showPanels(root, active.getAttribute("data-value"));
  }
});""")

block("breadcrumbs", "components", "molecule", "Breadcrumbs",
      "The path to the current page; the last item is the current page.",
      "Pages two or more levels deep.",
      "A single level up (ds-back-link).",
      '<nav class="breadcrumbs" aria-label="Breadcrumb">{{#each items as c}}{{#if @last}}<span class="current" aria-current="page">{{c.label}}</span>'
      '{{else}}{{#if c.more}}<span class="crumb-more" aria-label="More levels">···</span>{{else}}<a href="{{#if c.href}}{{c.href}}{{else}}#{{/if}}">{{c.label}}</a>{{/if}}<span class="sep" aria-hidden="true">/</span>{{/if}}{{/each}}</nav>',
      [{"title": "Full", "props": {"items": [{"label": "Breadcrumb 1", "href": "#"}, {"label": "Breadcrumb 2", "href": "#"}, {"label": "Breadcrumb 3"}]}},
       {"title": "Truncated", "props": {"items": [{"label": "Breadcrumb 1", "href": "#"}, {"more": True}, {"label": "Breadcrumb 4"}]}}],
      props={"items": js_("[{label, href?}] from the top level to the current page; {more: true} for collapsed levels.")},
      roots=["breadcrumbs"])

block("back-link", "components", "molecule", "Back link",
      "One level up, with a left arrow.",
      "Detail pages and wizard steps that return to one parent.",
      "Deeper paths (ds-breadcrumbs).",
      '<a class="breadcrumb-back" href="{{href}}"><ds-icon name="arrow-left"></ds-icon>{{label}}</a>',
      [{"title": "Default", "props": {"label": "Back to portfolios"}}],
      props={"label": s(required=True), "href": s(default="#")}, roots=["breadcrumb-back"], contains=["icon"])

block("alert", "components", "molecule", "Alert",
      "Inline contextual message with a semantic icon.",
      "A message about the content around it: a warning above a form, a success after saving.",
      "Transient feedback (ds-toast). Site-wide notices (ds-notice-banner).",
      '<div class="alert alert--{{tone}}" role="status"><ds-icon set="solid" name="{{tone}}" class="alert__icon"></ds-icon><div class="alert__body">{{#if title}}<div class="alert__title">{{title}}</div>{{/if}}'
      '<div class="text-s"><ds-slot>{{text}}</ds-slot></div>{{#if @slot.actions}}<div class="alert__actions"><ds-slot name="actions"></ds-slot></div>{{/if}}</div></div>',
      [{"title": "Success", "props": {"tone": "success", "title": "Saved", "text": "Your changes are live."}},
       {"title": "Attention", "props": {"tone": "attention", "title": "Attention", "text": "Two fields need review."}},
       {"title": "Error", "props": {"tone": "error", "title": "Error", "text": "We could not save your changes."}},
       {"title": "Info with action", "props": {"tone": "info", "title": "Info", "text": "A new version is available."},
        "slots": {"actions": '<ds-button variant="text" label="Update now"></ds-button>'}}],
      props={"tone": enum(TONES4, "info"), "title": s(), "text": s()},
      slots={"default": {"accepts": "text"}, "actions": {"accepts": ["button", "link"]}},
      roots=["alert"], contains=["icon"],
      css="""
.alert__body{flex:1;min-width:0;}
.alert__actions{display:flex;gap:var(--space-s);margin-top:var(--space-xs);}
""")

block("toast", "components", "molecule", "Toast",
      "Transient feedback after an action, with a close button.",
      "Confirming an action or reporting a failure. From JS: DS.toast.show(text, {tone, title}).",
      "Messages that must stay on the page (ds-alert).",
      '<div class="toast toast--{{tone}}" role="status">{{#if title}}{{else}}<ds-icon set="solid" name="{{tone}}" class="toast__icon"></ds-icon>{{/if}}'
      '<div class="toast__body">{{#if title}}<div class="toast__title">{{title}}</div>{{/if}}<div><ds-slot>{{text}}</ds-slot></div></div>'
      '{{#if closable}}<button type="button" class="toast__close" aria-label="Dismiss"><ds-icon name="close"></ds-icon></button>{{/if}}</div>',
      [{"title": "Success", "props": {"tone": "success", "text": "You have successfully submitted the form."}},
       {"title": "Error", "props": {"tone": "error", "text": "There is 1 or more errors."}},
       {"title": "Long message", "props": {"tone": "attention", "title": "Your session is expiring soon",
                                           "text": "You'll be logged out in 5 minutes due to inactivity."}},
       {"title": "Info", "props": {"tone": "info", "text": "Lorem ipsum"}}],
      props={"tone": enum(["success", "error", "info", "attention"], "info"), "title": s("Bold title; the long-message layout drops the icon."),
             "text": s(), "closable": b(default=True)},
      slots={"default": {"accepts": "text"}}, events=["ds:dismiss"], motion="rise",
      roots=["toast", "toast-stack"], class_roots=["toast-stack"], contains=["icon"],
      css="""
.toast-stack{position:fixed;right:var(--space-m);bottom:var(--space-m);z-index:1100;display:flex;flex-direction:column;gap:var(--space-xs);width:min(380px,calc(100vw - 32px));}
.toast-stack .toast{box-shadow:var(--shadow-base);}
""",
      js="""DS.behavior("toast", {
  on: {
    "click .toast__close": function (e, root) {
      var ev = DS.emit(root, "ds:dismiss", {});
      if (!ev.defaultPrevented) DS.toast.dismiss(root);
    }
  }
});""")

block("menu", "components", "molecule", "Menu",
      "Floating list of actions or options.",
      "Overflow menus, split-button menus, account menus. As a popup: give it an id and hidden, and put aria-haspopup=\"menu\" aria-controls=\"<id>\" on the button that opens it.",
      "Choosing a form value (ds-select).",
      '<div class="menu" role="menu">{{#each items as it}}{{#if it.divider}}<hr class="menu__divider">{{else}}<div class="menu__item{{#if it.danger}} menu__item--danger{{/if}}" role="menuitem" tabindex="-1" data-value="{{#if it.value}}{{it.value}}{{else}}{{it.label}}{{/if}}">'
      '{{#if it.icon}}<ds-icon name="{{it.icon}}"></ds-icon>{{/if}}{{it.label}}</div>{{/if}}{{/each}}</div>',
      [{"title": "Actions", "props": {"items": [{"label": "Edit", "icon": "edit"}, {"label": "Duplicate", "icon": "layers"}, {"divider": True}, {"label": "Delete", "icon": "trash", "danger": True}]}}],
      props={"items": js_("[{label, value?, icon?, danger?}] or {divider: true}.")}, events=["ds:select", "ds:open", "ds:close"],
      motion="drop",
      keyboard={"ArrowDown / ArrowUp": "Next or previous item; wraps at the ends.", "Home / End": "First or last item.",
                "A letter": "The next item that starts with it.", "Enter / Space": "Chooses the item.",
                "Escape": "As a popup: closes it and returns focus to its button.", "Tab": "As a popup: closes it and moves on."},
      roots=["menu"], contains=["icon"],
      css="""
.menu{width:max-content;max-width:100%;}
.menu__item{display:flex;align-items:center;gap:var(--space-xs);}
.menu__item .icon{width:16px;height:16px;color:var(--fg-muted);}
.menu__item--danger,.menu__item--danger .icon{color:var(--error-700);}
.menu__divider{border:0;border-top:1px solid var(--border-default);margin:var(--space-2xs) 0;}
.menu[hidden]{display:none;}
.menu__item:focus{outline:0;background:var(--surface-default);}
.menu__item:focus-visible{outline:2px solid var(--focus-ring);outline-offset:-2px;}
""",
      js="""/* menu: one tab stop; arrows, Home, End and letters move inside it (DS.roving).
   Opened as a popup (DS.popup), choosing an item closes it. */
DS.behavior("menu", {
  on: {
    "click .menu__item": function (e, root) {
      DS.emit(root, "ds:select", { value: e.target.closest(".menu__item").getAttribute("data-value") });
      if (DS.popup.isOpen(root)) DS.popup.close();
    },
    "keydown .menu__item": function (e, root) {
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); e.target.closest(".menu__item").click(); return; }
      var items = root.querySelectorAll(".menu__item");
      var next = DS.roving.move(e, items) || DS.roving.type(e, items);
      if (next) DS.roving.focus(items, next);
    }
  },
  init: function (root) {
    var first = root.querySelector(".menu__item");
    if (first) first.tabIndex = 0;
  }
});""")

block("pagination", "components", "molecule", "Pagination",
      "Record count and a numbered pager.",
      "Under tables and long lists.",
      "Infinite feeds.",
      '<div class="pagination-bar">{{#if info}}<span class="pagination__info">{{info}}</span>{{/if}}<div class="pagination" role="navigation" aria-label="Pagination">'
      '<button type="button" class="pagination__item pagination__item--icon" data-page="prev" aria-label="Previous page"{{#if page == "1"}} disabled{{/if}}><ds-icon name="chevron-left"></ds-icon></button>'
      '{{#each items as p}}{{#if p == "…"}}<span class="pagination__item pagination__item--more" aria-hidden="true">…</span>'
      '{{else}}<button type="button" class="pagination__item{{#if p == page}} is-active{{/if}}" data-page="{{p}}"{{#if p == page}} aria-current="page"{{/if}}>{{p}}</button>{{/if}}{{/each}}'
      '<button type="button" class="pagination__item pagination__item--icon" data-page="next" aria-label="Next page"{{#if page == pages}} disabled{{/if}}><ds-icon name="chevron-right"></ds-icon></button></div></div>',
      [{"title": "Info and pager", "props": {"info": "1 to 6 of 65 records", "page": 1, "pages": 10, "items": ["1", "2", "3", "…", "10"]}},
       {"title": "Pager only, middle page", "props": {"page": 5, "pages": 10, "items": ["1", "…", "4", "5", "6", "…", "10"]}}],
      props={"page": num("The current page.", 1), "pages": num("Total pages."), "items": lst("Page labels to show, with … for gaps. Filled from page / pages when left out."),
             "info": s("Record count line, e.g. 1 to 6 of 65 records.")},
      events=["ds:page"], roots=["pagination", "pagination-bar"], root_class="pagination-bar", class_roots=["pagination"], contains=["icon"],
      css="""
.pagination-bar{display:flex;align-items:center;justify-content:space-between;gap:var(--space-s);flex-wrap:wrap;}
.pagination-bar .pagination{margin-left:auto;}
.pagination__item .icon{width:16px;height:16px;}
""",
      js="""/* pagination: fills the page window when `items` is left out; a press emits
   ds:page {page} (cancelable) and, unless prevented, moves to that page. */
function windowOf(page, pages) {
  var out = [], i;
  if (pages <= 7) { for (i = 1; i <= pages; i++) out.push(String(i)); return out; }
  out.push("1");
  if (page > 3) out.push("\\u2026");
  for (i = Math.max(2, page - 1); i <= Math.min(pages - 1, page + 1); i++) out.push(String(i));
  if (page < pages - 2) out.push("\\u2026");
  out.push(String(pages));
  return out;
}
DS.behavior("pagination", {
  on: {
    "click [data-page]": function (e, root) {
      var btn = e.target.closest("[data-page]");
      if (btn.disabled) return;
      var p = DS.props(root) || {}, page = Number(p.page) || 1, pages = Number(p.pages) || page, to = btn.getAttribute("data-page");
      to = to === "prev" ? page - 1 : to === "next" ? page + 1 : Number(to);
      if (!to || to < 1 || to > pages || to === page) return;
      var ev = DS.emit(root, "ds:page", { page: to });
      if (ev.defaultPrevented) return;
      var next = { page: to };
      if (p.__autoItems || !p.items) next.items = windowOf(to, pages);
      DS.update(root, next);
    }
  },
  init: function (root, props) {
    if (!props.items && props.pages) DS.update(root, { items: windowOf(Number(props.page) || 1, Number(props.pages)) });
  }
});""")

block("filter-chip", "components", "atom", "Filter chip",
      "A pill that opens one filter over a table or list.",
      "Each filter in a filter bar (Status, Owner, Date).",
      "Form fields that submit a value (ds-select).",
      '<button type="button" class="dg-chip{{#if more}} dg-chip--more{{/if}}"{{#if more}} aria-label="More filters"{{/if}}>{{#if more}}<ds-icon name="more"></ds-icon>{{else}}{{label}}<ds-icon name="chevron-down"></ds-icon>{{/if}}</button>',
      [{"title": "Default", "props": {"label": "Status"}}, {"title": "More", "props": {"more": True}}],
      props={"label": s(), "more": b("The overflow chip that opens the rest of the filters.")},
      roots=["dg-chip"], contains=["icon"])

block("filter-bar", "components", "organism", "Filter bar",
      "Search box plus a row of filter chips and actions over a table.",
      "Above every data table that can be searched or filtered.",
      "A single search box (ds-input-icon).",
      '<div class="dg-filters"><div class="dg-filters__search"><ds-input-icon placeholder="{{placeholder}}" data-ds-part="search"></ds-input-icon><span class="vsep"></span>'
      '<ds-button variant="outline" label="{{search-label}}" data-ds-part="submit"></ds-button></div>'
      '{{#if @slot.chips}}<div class="dg-filters__row"><div class="dg-filters__chips"><ds-slot name="chips"></ds-slot></div>{{#if @slot.actions}}<div class="dg-filters__actions"><ds-slot name="actions"></ds-slot></div>{{/if}}</div>{{/if}}</div>',
      [{"title": "Search, chips and actions", "props": {"placeholder": "Search portfolios"},
        "slots": {"chips": '<ds-filter-chip label="Status"></ds-filter-chip><ds-filter-chip label="Owner"></ds-filter-chip><ds-filter-chip label="Date"></ds-filter-chip><ds-filter-chip more></ds-filter-chip>',
                  "actions": '<ds-button variant="text" label="Clear all"></ds-button><ds-button variant="text" label="Apply filter"></ds-button>'}}],
      props={"placeholder": s(default="Search"), "search-label": s(default="Search")},
      slots={"chips": {"accepts": ["filter-chip"]}, "actions": {"accepts": ["button"]}},
      parts={"search": "The search box: search:oninput (the input event bubbles from the field).", "submit": "The search button: submit:onclick."},
      roots=["dg-filters", "vsep"], class_roots=["vsep"], contains=["input-icon", "input", "button", "filter-chip"])

block("bulk-actions", "components", "organism", "Bulk actions",
      "Action bar shown when table rows are selected.",
      "Acting on several selected rows at once (assign, approve, delete).",
      None,
      '<div class="dg-bulk">{{#each items as a}}{{#if a.divider}}<span class="dg-bulk__sep"></span>{{else}}<button type="button" class="dg-bulk__act{{#if a.tone}} dg-bulk__act--{{a.tone}}{{/if}}" data-value="{{a.label}}">'
      '{{#if a.icon}}<ds-icon name="{{a.icon}}"></ds-icon>{{/if}}{{a.label}}</button>{{/if}}{{/each}}<span class="dg-bulk__spacer"></span><ds-slot name="actions"></ds-slot></div>',
      [{"title": "Default", "props": {"items": [{"label": "Select all"}, {"label": "Deselect all"}, {"divider": True},
                                                 {"label": "Assign", "icon": "plus", "tone": "assign"}, {"label": "Delete", "icon": "trash", "tone": "delete"},
                                                 {"label": "Approve", "icon": "check", "tone": "approve"}, {"label": "Reject", "icon": "close", "tone": "reject"},
                                                 {"label": "Send back", "icon": "reply", "tone": "sendback"}]},
        "slots": {"actions": '<ds-button label="Select"></ds-button>'}}],
      props={"items": js_("[{label, icon?, tone?}] with tone assign | update | delete | reject | approve | sendback, or {divider: true}.")},
      slots={"actions": {"accepts": ["button"]}}, events=["ds:action"], roots=["dg-bulk"], contains=["icon", "button"],
      js="""DS.behavior("bulk-actions", {
  on: { "click .dg-bulk__act": function (e, root) { DS.emit(root, "ds:action", { value: e.target.closest(".dg-bulk__act").getAttribute("data-value") }); } }
});""")

# ═════════════════════════════════════════════════════════════════ organisms
_th = ('<th class="{{#if col.num}}cell--num {{/if}}{{#if col.sortable}}is-sortable{{/if}}{{#if col.sort == "asc"}} is-asc{{/if}}{{#if col.sort == "desc"}} is-desc{{/if}}"'
       '{{#if col.sortable}} tabindex="0" aria-sort="{{#if col.sort == "asc"}}ascending{{else if col.sort == "desc"}}descending{{else}}none{{/if}}"{{/if}}>'
       '{{#if col.label}}{{col.label}}{{else}}{{col}}{{/if}}{{#if col.sortable}} <span class="sort"><ds-icon name="sort"></ds-icon></span>{{/if}}</th>')
_thead = ('<thead><tr>{{#if selectable}}<th class="col-select"><ds-checkbox data-ds-part="select-all" aria-label="Select all rows"></ds-checkbox></th>{{/if}}'
          '{{#each columns as col}}' + _th + '{{/each}}</tr></thead><tbody data-ds-part="tbody"><!--ds-slot name="rows"--></tbody>')
_rows = ('<tr><td class="col-select"><ds-checkbox aria-label="Select row"></ds-checkbox></td><td class="cell-title">System<div class="cell-sub">Manage users and assets</div></td>'
         '<td><ds-avatar initials="AL" size="sm"></ds-avatar></td><td><ds-status tone="success" size="sm" label="Active"></ds-status></td><td><ds-progress value="70"></ds-progress></td>'
         '<td><span class="cell-actions"><ds-button variant="tertiary-mono" icon="edit" icon-only label="Edit"></ds-button><ds-button variant="tertiary-mono" icon="trash" icon-only label="Delete"></ds-button></span></td></tr>'
         '<tr class="table__row--selected"><td class="col-select"><ds-checkbox checked aria-label="Select row"></ds-checkbox></td><td class="cell-title">Marlow Portfolio</td>'
         '<td><ds-avatar-stack><ds-avatar initials="BK" size="sm"></ds-avatar><ds-avatar initials="CM" size="sm" tone="tertiary"></ds-avatar></ds-avatar-stack></td>'
         '<td><ds-status tone="attention" size="sm" label="Pending"></ds-status></td><td><ds-progress value="40" tone="pending"></ds-progress></td><td><span class="cell-navto"><ds-icon name="chevron-right"></ds-icon></span></td></tr>'
         '<tr class="table__row--disabled"><td class="col-select"><ds-checkbox disabled aria-label="Select row"></ds-checkbox></td><td class="cell-title">Field Service</td><td>-</td>'
         '<td><ds-status tone="disabled" size="sm" label="Terminated"></ds-status></td><td><ds-progress value="20" tone="error"></ds-progress></td><td></td></tr>')
_tcls = 'table{{#if look == "flat"}} table--flat{{/if}}{{#if look == "dense"}} table--flat table--dense{{/if}}'
_dense_rows = ('<tr class="table__row--selected"><td><strong>EQ01</strong></td><td>Semiconductors</td><td class="cell--num">131.88</td><td class="cell--delta is-up">+3.63%</td>'
               '<td class="cell--num">412.7M</td><td><ds-sparkline look="cell" trend="up" values="4,6,5,11,10,15,13,18,20"></ds-sparkline></td><td><ds-badge color="positive" look="light" label="Active"></ds-badge></td></tr>'
               '<tr><td><strong>EQ04</strong></td><td>Online retail</td><td class="cell--num">186.10</td><td class="cell--delta is-down">-0.70%</td>'
               '<td class="cell--num">31.7M</td><td><ds-sparkline look="cell" trend="down" values="16,14,15,11,12,9,10,6,5"></ds-sparkline></td><td><ds-badge color="positive" look="light" label="Active"></ds-badge></td></tr>'
               '<tr class="table__row--active"><td><strong>EQ07</strong></td><td>Electric vehicles</td><td class="cell--num">183.01</td><td class="cell--delta is-down">-3.04%</td>'
               '<td class="cell--num">96.2M</td><td><ds-sparkline look="cell" trend="down" values="18,16,17,13,11,12,8,6,3"></ds-sparkline></td><td><ds-badge color="attention" look="light" label="Volatile"></ds-badge></td></tr>'
               '<tr><td><strong>EQ08</strong></td><td>Banking</td><td class="cell--num">201.44</td><td class="cell--delta is-up">+0.18%</td>'
               '<td class="cell--num">8.7M</td><td><ds-sparkline look="cell" values="10,11,9,11,10,12,11,12,11"></ds-sparkline></td><td><ds-grid-badge color="secondary" label="Watch"></ds-grid-badge></td></tr>')
_dense_cols = ['Symbol', 'Industry', {"label": "Last", "num": True, "sortable": True, "sort": "desc"}, {"label": "Chg %", "num": True},
               {"label": "Volume", "num": True}, "1D trend", "Status"]
block("table", "components", "organism", "Table",
      "Data table: header from columns, rows from the rows slot, optional select column and sortable headers. Flat and dense looks for data-heavy screens.",
      "Any list of records with several attributes. look=flat or dense for trading, analytics and ops screens with many rows. "
      "Rows are raw <tr>/<td> and may use the table's cell classes: cell-title, cell-sub, cell-actions, cell-navto, cell--num (right-aligned figures), "
      "cell--delta with is-up or is-down, and table__row--selected / table__row--active on the <tr>.",
      "Two-attribute lists (ds-list). Read-only details of one record (ds-kv-grid).",
      '{{#if scroll}}<div class="table-scroll"><table class="' + _tcls + '">' + _thead + '</table></div>{{else}}<table class="' + _tcls + '">' + _thead + '</table>{{/if}}',
      [{"title": "Selectable, sortable", "props": {"selectable": True, "columns": [{"label": "Name", "sortable": True, "sort": "asc"}, {"label": "Owner", "sortable": True}, "Status", "Progress", "Actions"]},
        "slots": {"rows": _rows}},
       {"title": "Simple", "props": {"columns": ["Name", "Description", "Status"]},
        "slots": {"rows": '<tr><td class="cell-title">System</td><td>Manage users and assets</td><td><ds-tag size="sm" label="Active"></ds-tag></td></tr>'
                          '<tr><td class="cell-title">Field Service</td><td>Lorem ipsum dolor sit amet</td><td><ds-tag size="sm" color="mono" look="light" label="Off"></ds-tag></td></tr>'}},
       {"title": "Flat: hairline rows, no card", "props": {"look": "flat", "columns": _dense_cols}, "slots": {"rows": _dense_rows}},
       {"title": "Dense: 28px rows, small type", "props": {"look": "dense", "scroll": True, "columns": _dense_cols}, "slots": {"rows": _dense_rows}}],
      props={"columns": js_("Header labels: strings, or {label, sortable?, sort: asc | desc, num?} objects (num right-aligns a figures column)."),
             "look": enum(["default", "flat", "dense"], "default", "default: the card table. flat: hairline rows, no card, sticky header. dense: flat with 28px rows and small type."),
             "selectable": b("Adds a select-all checkbox column; give each row a first <td class=\"col-select\"> with a ds-checkbox."),
             "scroll": b("Scrolls sideways when the table is wider than its container.")},
      slots={"rows": {"accepts": "any", "ownClasses": True}},
      parts={"select-all": "The header checkbox: select-all:id.", "tbody": "The <tbody>: tbody:id for a page script that fills rows itself."},
      events=["ds:sort", "ds:select"], states=["is-selected", "is-asc", "is-desc"],
      keyboard={"Enter / Space": "On a sortable header: sorts by that column, then reverses."},
      roots=["table", "table-scroll", "cell-title", "cell-sub", "cell-actions", "cell-reorder", "cell-navto", "cell-chips", "cell-range", "col-select", "sort", "cell"],
      class_roots=["table-scroll", "cell-title", "cell-sub", "cell-actions", "cell-reorder", "cell-navto", "cell-chips", "cell-range", "col-select", "sort", "cell"],
      contains=["checkbox", "icon", "avatar", "avatar-stack", "status", "progress", "tag", "badge", "button", "link", "sparkline", "grid-badge"],
      css="""
.table tr.table__row--selected td{background:var(--primary-surface-muted);}
.table--flat tbody tr.is-selected td,.table--flat tbody tr.is-selected:hover td{background:var(--primary-surface-subtle);}
/* the active rail marks the row once, on its first cell */
.table--flat tbody tr.table__row--active td + td{box-shadow:none;}
.table th.cell--num{text-align:right;}
.table tr.table__row--disabled td{color:var(--fg-subtle);background:var(--surface-strong);}
.table tr.table__row--disabled:hover td{background:var(--surface-strong);}
.table .progress{width:80px;}
.cell-actions .btn--icon{width:auto;height:auto;}
.cell-actions .btn .icon,.cell-navto .icon{width:18px;height:18px;}
.cell-actions .btn .icon{stroke-width:1.8;}
""",
      js="""/* table: select-all and row selection (runtime is-selected), sortable headers.
   A press on a sortable header emits ds:sort {column, dir} (cancelable); unless
   prevented, the rows are reordered in place by that column's text. */
function rowsOf(root) { return Array.prototype.slice.call(root.querySelectorAll("tbody > tr")); }
function syncAll(root) {
  var head = root.querySelector("thead .col-select input"), boxes = root.querySelectorAll("tbody .col-select input:not(:disabled)"), on = 0;
  for (var i = 0; i < boxes.length; i++) if (boxes[i].checked) on++;
  if (head) { head.checked = on > 0 && on === boxes.length; head.indeterminate = on > 0 && on < boxes.length; }
  DS.emit(root, "ds:select", { count: on });
}
DS.behavior("table", {
  on: {
    "change thead .col-select input": function (e, root) {
      var boxes = root.querySelectorAll("tbody .col-select input:not(:disabled)");
      for (var i = 0; i < boxes.length; i++) { boxes[i].checked = e.target.checked; boxes[i].closest("tr").classList.toggle("is-selected", e.target.checked); }
      syncAll(root);
    },
    "change tbody .col-select input": function (e, root) {
      e.target.closest("tr").classList.toggle("is-selected", e.target.checked);
      syncAll(root);
    },
    "click th.is-sortable": function (e, root) {
      var th = e.target.closest("th"), ths = Array.prototype.slice.call(th.parentNode.children), col = ths.indexOf(th);
      var dir = th.classList.contains("is-asc") ? "desc" : "asc";
      var ev = DS.emit(root, "ds:sort", { column: th.textContent.trim(), dir: dir });
      if (ev.defaultPrevented) return;
      for (var i = 0; i < ths.length; i++) { ths[i].classList.remove("is-asc", "is-desc"); if (ths[i].classList.contains("is-sortable")) ths[i].setAttribute("aria-sort", "none"); }
      th.classList.add(dir === "asc" ? "is-asc" : "is-desc");
      th.setAttribute("aria-sort", dir === "asc" ? "ascending" : "descending");
      var rows = rowsOf(root), body = rows.length ? rows[0].parentNode : null;
      if (!body) return;
      rows.sort(function (a, b) {
        var x = (a.children[col] || {}).textContent || "", y = (b.children[col] || {}).textContent || "";
        var nx = parseFloat(x), ny = parseFloat(y), c = !isNaN(nx) && !isNaN(ny) ? nx - ny : x.localeCompare(y);
        return dir === "asc" ? c : -c;
      });
      for (var r = 0; r < rows.length; r++) body.appendChild(rows[r]);
    },
    "keydown th.is-sortable": function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); e.target.closest("th").click(); } }
  },
  init: function (root) {
    var rows = root.querySelectorAll("tbody .col-select input:checked");
    for (var i = 0; i < rows.length; i++) rows[i].closest("tr").classList.add("is-selected");
  }
});""")

block("card", "components", "organism", "Card",
      "Groups related content on a soft surface: default, plain (outlined) or filled.",
      "Statistics, announcements, grouped settings, dashboard tiles.",
      "Form sections with a title and icon (ds-section-card).",
      '<div class="card{{#if look != "default"}} card--{{look}}{{/if}}{{#if compact}} card--compact{{/if}}">{{#if value}}<div class="display">{{value}}</div><div class="text-s{{#if look != "filled"}} text-muted{{/if}}">{{caption}}</div>{{/if}}<ds-slot></ds-slot></div>',
      [{"title": "Statistic", "props": {"value": "99", "caption": "Statistic"}}, {"title": "Filled", "props": {"look": "filled", "value": "99", "caption": "Filled"}},
       {"title": "Plain with content", "props": {"look": "plain"},
        "slots": {"default": '<div class="text-xs text-subtle">1 April 2026</div><h3 class="h5">Announcement</h3><p class="text-s text-muted">Lorem ipsum dolor sit amet.</p><ds-button variant="text" label="Read more"></ds-button>'}},
       {"title": "Compact tile", "props": {"look": "plain", "compact": True},
        "slots": {"default": '<ds-icon name="send"></ds-icon><div class="text-strong">Send</div><div class="text-xs text-subtle">Pay a contact</div>'}}],
      props={"look": enum(["default", "plain", "filled"], "default"), "value": s("Big statistic figure."), "caption": s("Line under the statistic."),
             "compact": b("Tighter padding, for small tiles in a grid (phone quick actions).")},
      slots={"default": {"accepts": "any"}}, roots=["card"], css=".card--compact{padding:var(--space-base);}")

block("section-card", "components", "organism", "Section card",
      "Titled white section with an optional icon disc and actions.",
      "Each section of a form or detail page.",
      "Small dashboard tiles (ds-card).",
      '<section class="section-card">{{#if title}}<div class="section-card__head">{{#if icon}}<span class="section-card__icon"><ds-icon name="{{icon}}"></ds-icon></span>{{/if}}'
      '<div><h2 class="section-card__title">{{title}}</h2>{{#if desc}}<p class="section-card__desc">{{desc}}</p>{{/if}}</div>'
      '{{#if @slot.actions}}<div class="section-card__actions"><ds-slot name="actions"></ds-slot></div>{{/if}}</div>{{/if}}<ds-slot></ds-slot></section>',
      [{"title": "With icon and action", "props": {"title": "Organisation", "desc": "The legal entity this account belongs to.", "icon": "building"},
        "slots": {"actions": '<ds-button variant="outline" size="s" label="Edit"></ds-button>',
                  "default": '<ds-kv-grid cols="3"><ds-kv label="Name" value="Sample organisation"></ds-kv><ds-kv label="Country" value="Singapore"></ds-kv><ds-kv label="Size" value="51 to 200"></ds-kv></ds-kv-grid>'}}],
      props={"title": s(), "desc": s(), "icon": ICON}, slots={"default": {"accepts": "any"}, "actions": {"accepts": ["button", "split-button", "link"]}},
      roots=["section-card"], contains=["icon"], css=".section-card__icon .icon{width:22px;height:22px;}")

block("list", "components", "organism", "List",
      "Stacked rows: a label with a meta line, a count or a link.",
      "Short lists of items with one or two attributes.",
      "Records with many attributes (ds-table).",
      '<div class="list list--{{look}}">{{#each items as it}}<div class="list__item"><span class="text-strong">{{it.label}}</span>'
      '{{#if it.badge}}<ds-badge size="sm" label="{{it.badge}}"></ds-badge>{{else if it.href}}<ds-link href="{{it.href}}" label="{{#if it.action}}{{it.action}}{{else}}View{{/if}}"></ds-link>'
      '{{else if it.meta}}<span class="text-s text-subtle">{{it.meta}}</span>{{/if}}</div>{{/each}}<ds-slot></ds-slot></div>',
      [{"title": "Card list", "props": {"items": [{"label": "Portfolios", "meta": "12 items"}, {"label": "Requests", "badge": "3"}, {"label": "Schedules", "href": "#"}]}},
       {"title": "Simple", "props": {"look": "simple", "items": [{"label": "Owner", "meta": "Avery Lin"}, {"label": "Due", "meta": "12 Aug"}]}}],
      props={"items": js_("[{label, meta? | badge? | href? (+ action label)}]."), "look": enum(["card", "simple"], "card")},
      slots={"default": {"accepts": "any", "ownClasses": True}}, roots=["list"], contains=["badge", "link"])

block("feed", "components", "organism", "Feed",
      "Actionable rows: notifications or tasks with a title, description, status and time.",
      "Inboxes, task lists, activity on a dashboard.",
      None,
      '<div class="feed">{{#each items as it}}<div class="feed__item">{{#if it.unread}}<span class="feed__dot" aria-label="Unread"></span>{{/if}}'
      '<div class="feed__body"><div class="feed__title">{{it.title}}</div>{{#if it.desc}}<div class="feed__desc">{{it.desc}}</div>{{/if}}</div>'
      '{{#if it.status}}<ds-status size="sm"{{#if it.tone}} tone="{{it.tone}}"{{/if}} label="{{it.status}}"></ds-status>{{/if}}{{#if it.meta}}<span class="feed__meta">{{it.meta}}</span>{{/if}}<ds-icon name="chevron-right"></ds-icon></div>{{/each}}<ds-slot></ds-slot></div>',
      [{"title": "Tasks", "props": {"items": [{"title": "Review the Q3 budget", "desc": "Finance asked for sign-off by Friday.", "status": "Pending", "tone": "attention", "meta": "2h ago", "unread": True},
                                              {"title": "Onboard Marcus", "desc": "Accounts and laptop are ready.", "status": "Done", "tone": "success", "meta": "Yesterday"}]}}],
      props={"items": js_("[{title, desc?, status?, tone?, meta?, unread?}].")},
      slots={"default": {"accepts": "any", "ownClasses": True}}, roots=["feed"], contains=["status", "icon"])

block("timeline", "components", "organism", "Timeline",
      "Chronological status sequence.",
      "The history of an application, order or case.",
      "Progress through a flow the user is in (ds-steps).",
      '<div class="timeline">{{#each items as it}}<div class="timeline__item timeline--{{it.state}}"><span class="timeline__icon">{{#if it.state == "success"}}<ds-icon name="check"></ds-icon>{{/if}}{{#if it.state == "unsuccessful"}}<ds-icon name="close"></ds-icon>{{/if}}</span>'
      '<div><div class="timeline__label">{{it.label}}</div>{{#if it.date}}<div class="timeline__date">{{it.date}}</div>{{/if}}</div></div>{{/each}}</div>',
      [{"title": "States", "props": {"items": [{"label": "Current pending", "date": "02 Jul 2026", "state": "current-pending"}, {"label": "Success", "date": "28 Jun 2026", "state": "success"},
                                               {"label": "Unsuccessful", "date": "20 Jun 2026", "state": "unsuccessful"}, {"label": "Cancelled", "date": "12 Jun 2026", "state": "cancelled"}]}}],
      props={"items": js_("[{label, date?, state}] with state current-pending | future-pending | success | unsuccessful | cancelled.")},
      roots=["timeline"], contains=["icon"],
      css="""
.timeline__icon .icon{stroke-width:3;}
.timeline--current-pending .timeline__label{font-weight:var(--w-medium);}
.timeline--cancelled .timeline__label{color:var(--fg-subtle);}
""")

block("steps", "components", "organism", "Steps",
      "Progress through a multi-step flow, numbered automatically.",
      "Wizards and multi-page forms.",
      "History of past events (ds-timeline).",
      '<div class="steps{{#if vertical}} steps--vertical{{/if}}">{{#each items as st}}{{#if @first}}{{else}}<span class="steps__line{{#if st.state == "done"}} is-done{{/if}}{{#if st.state == "current"}} is-done{{/if}}"></span>{{/if}}'
      '<div class="step{{#if st.state == "done"}} step--done{{/if}}{{#if st.state == "current"}} step--current{{/if}}"><span class="step__badge">{{#if st.state == "done"}}<ds-icon name="check"></ds-icon>{{/if}}</span><span class="step__label">{{st.label}}</span></div>{{/each}}</div>',
      [{"title": "Horizontal", "props": {"items": [{"label": "Details", "state": "done"}, {"label": "Documents", "state": "current"}, {"label": "Review"}]}},
       {"title": "Vertical", "props": {"vertical": True, "items": [{"label": "Details", "state": "done"}, {"label": "Documents", "state": "current"}, {"label": "Review"}]}}],
      props={"items": js_("[{label, state?}] with state done | current (later steps leave it out)."), "vertical": b()},
      roots=["steps", "step"], class_roots=["step"], contains=["icon"],
      css="""
.steps{counter-reset:ds-step;}
.step{counter-increment:ds-step;}
.step__badge::before{content:counter(ds-step);}
.step--done .step__badge::before{content:none;}
.step__badge .icon{width:14px;height:14px;stroke-width:3;}
""")

block("empty-state", "components", "organism", "Empty state",
      "Placeholder for no data, no results or no access.",
      "An empty table, list or page, with an optional action.",
      None,
      '<div class="blank-slate blank-slate--{{kind}}"><ds-icon set="solid" name="{{kind}}" class="blank-slate__icon"></ds-icon><div class="blank-slate__title">{{title}}</div><ds-slot name="actions"></ds-slot></div>',
      [{"title": "No data", "props": {"kind": "nodata", "title": "No records yet."}, "slots": {"actions": '<ds-button variant="outline" icon="plus" label="Add record"></ds-button>'}},
       {"title": "No results", "props": {"kind": "noresults", "title": "There is no result for your criteria. Try different filters."}},
       {"title": "No access", "props": {"kind": "noaccess", "title": "You have no access to this content."}}],
      props={"kind": enum(["nodata", "noresults", "noaccess"], "nodata"), "title": s(required=True)},
      slots={"actions": {"accepts": ["button", "link"]}}, roots=["blank-slate"], root_class="blank-slate", contains=["icon"])

_close = '<button type="button" class="modal__close{{#if layout == "header"}} modal__close--inline{{/if}}" data-ds-part="close" aria-label="Close"><ds-icon name="close"></ds-icon></button>'
_mstatus = ('{{#if status == "question"}}<ds-icon name="question"></ds-icon>{{/if}}{{#if status == "info"}}<ds-icon name="info-mark"></ds-icon>{{/if}}'
            '{{#if status == "success"}}<ds-icon name="check"></ds-icon>{{/if}}{{#if status == "stop"}}<ds-icon name="close"></ds-icon>{{/if}}'
            '{{#if status == "warn"}}<ds-icon set="solid" name="warn"></ds-icon>{{/if}}{{#if status == "delete"}}<ds-icon set="solid" name="trash"></ds-icon>{{/if}}'
            '{{#if status == "discard"}}<ds-icon name="discard"></ds-icon>{{/if}}{{#if status == "noaccess"}}<ds-icon name="unavailable"></ds-icon>{{/if}}'
            '{{#if status == "loading"}}<ds-spinner></ds-spinner>{{/if}}')
_mrows = ('{{#each rows as r}}<div class="modal-row"><div><div class="modal-row__title">{{r.title}}</div>{{#if r.sub}}<div class="modal-row__sub">{{r.sub}}</div>{{/if}}</div>'
          '{{#if r.value}}<span class="text-strong">{{r.value}}</span>{{/if}}</div>{{/each}}')
block("modal", "components", "organism", "Modal",
      "Dialog card: centered feedback (confirm, delete, success, loading) or a header layout for forms and lists.",
      "Confirmations, short forms, choosing from a list. Place it in ds-scrim; open the scrim, never the modal.",
      "Long forms or detail panels (ds-slideout).",
      '{{#if layout == "centered"}}<div class="modal modal--{{size}} modal--centered" role="dialog" aria-modal="true" tabindex="-1">{{#if dismissible}}' + _close + '{{/if}}'
      '{{#if status != "none"}}<span class="modal__status modal__status--{{status}}">' + _mstatus + '</span>{{/if}}'
      '<h2 class="modal__title" data-ds-part="title">{{title}}</h2>{{#if sub}}<p class="modal__sub">{{sub}}</p>{{/if}}<ds-slot></ds-slot>'
      '{{#if @slot.actions}}<div class="modal__actions"><ds-slot name="actions"></ds-slot></div>{{/if}}</div>'
      '{{else}}<div class="modal modal--{{size}}" role="dialog" aria-modal="true" tabindex="-1"><div class="modal__head"><h2 class="modal__title" data-ds-part="title">{{title}}</h2>{{#if dismissible}}' + _close + '{{/if}}</div>'
      '<div class="modal__body">' + _mrows + '<ds-slot></ds-slot></div>{{#if @slot.actions}}<div class="modal__foot{{#if foot == "form"}} modal__foot--form{{/if}}"><ds-slot name="actions"></ds-slot></div>{{/if}}</div>{{/if}}',
      [{"title": "Confirmation", "props": {"layout": "centered", "status": "question", "title": "Confirm the transfer?", "sub": "The owner will be notified."},
        "slots": {"actions": '<ds-button label="Confirm"></ds-button>'}},
       {"title": "Delete", "props": {"layout": "centered", "status": "delete", "title": "Are you sure you want to delete?", "sub": "These items will be impacted by this deletion."},
        "slots": {"actions": '<ds-button label="Yes, delete"></ds-button><ds-button variant="outline" label="Cancel"></ds-button>'}},
       {"title": "Success", "props": {"layout": "centered", "status": "success", "title": "Submission successful", "sub": "We'll email you when it is reviewed."},
        "slots": {"actions": '<ds-button label="Continue"></ds-button>'}},
       {"title": "Loading", "props": {"layout": "centered", "status": "loading", "title": "Action in progress", "sub": "Please wait.", "dismissible": False}},
       {"title": "Form", "props": {"title": "Overlay title", "size": "lg"},
        "slots": {"default": '<ds-field label="Reason" required><ds-select placeholder="Select..." options="Duplicate,Out of scope,Other"></ds-select></ds-field><ds-field label="Remarks" counter="0 / 2000"><ds-textarea placeholder="Max. 2000 characters"></ds-textarea></ds-field>',
                  "actions": '<ds-button label="Confirm"></ds-button>'}},
       {"title": "List", "props": {"title": "Select item", "rows": [{"title": "Value A", "sub": "Subvalue"}, {"title": "Value B", "sub": "Subvalue"}]},
        "slots": {"actions": '<ds-button label="Confirm"></ds-button>'}},
       {"title": "Warning", "props": {"layout": "centered", "status": "warn", "title": "Are you sure you want to leave?", "sub": "Unsaved changes will be lost."},
        "slots": {"actions": '<ds-button label="Yes"></ds-button><ds-button variant="outline" label="No"></ds-button>'}},
       {"title": "Discard changes", "props": {"layout": "centered", "status": "discard", "title": "There are unsaved changes", "sub": "Your changes will be lost if you do not save them."},
        "slots": {"actions": '<ds-button label="Save and exit"></ds-button><ds-button variant="outline" label="Discard"></ds-button>'}},
       {"title": "Stop", "props": {"layout": "centered", "size": "sm", "status": "stop", "title": "Unable to proceed", "sub": "Lorem ipsum dolor sit amet."},
        "slots": {"actions": '<ds-button label="Dismiss"></ds-button>'}},
       {"title": "No access", "props": {"layout": "centered", "size": "sm", "status": "noaccess", "title": "Sorry, content is unavailable"},
        "slots": {"actions": '<ds-button label="Dismiss"></ds-button>'}},
       {"title": "Info", "props": {"layout": "centered", "status": "info", "title": "Go to the item page to continue"},
        "slots": {"actions": '<ds-button label="Continue"></ds-button>'}},
       {"title": "Plain footer", "props": {"title": "Share link", "foot": "plain", "size": "sm"},
        "slots": {"default": '<ds-input value="https://example.test/s/4f2a"></ds-input>', "actions": '<ds-button label="Copy link"></ds-button>'}}],
      props={"layout": enum(["header", "centered"], "header"), "size": enum(["sm", "md", "lg"], "md", "320 / 480 / 640 wide."),
             "status": enum(["none", "question", "warn", "discard", "delete", "stop", "noaccess", "info", "success", "loading"], "none", "Centered layout: the feedback glyph."),
             "title": s(required=True), "sub": s(), "dismissible": b(default=True), "foot": enum(["form", "plain"], "form", "Header layout: grey or white footer."),
             "rows": js_("Header layout: [{title, sub?, value?}] list rows above the slot.")},
      slots={"default": {"accepts": "any"}, "actions": {"accepts": ["button"]}},
      parts={"close": "The close button: close:onclick.", "title": "The title heading: title:id, for aria-labelledby."},
      events=["ds:open", "ds:close"], roots=["modal", "modal-row"], class_roots=["modal-row"], contains=["icon", "spinner", "button"],
      copy={"title": {"maxWords": 10}}, motion="scale",
      keyboard={"Escape": "Closes it, when it has a close button.", "Tab": "Stays inside the dialog while it is open."},
      css="""
.modal__close--inline{position:static;}
.modal-row__title{font-weight:var(--w-medium);}
.modal-row__sub{font-size:var(--text-s);color:var(--fg-subtle);}
.modal__status .spinner{width:52px;height:52px;}
.modal__status--question .icon{stroke-width:2.2;}
.modal__status--info .icon,.modal__status--stop .icon{stroke-width:2.4;}
.modal__status--success .icon{stroke-width:2.6;}
.modal__status--discard .icon,.modal__status--noaccess .icon{stroke-width:1.7;}
""",
      js="""/* modal: opening, focus, Escape and closing are DS.overlay's (services/overlay.js).
   The close button emits ds:close {reason} (cancelable); unless prevented, the
   enclosing ds-scrim (or the modal itself) plays its exit and is hidden. */
DS.behavior("modal", {
  on: { "click [data-ds-part=close]": function (e, root) { DS.overlay.close(root, "close"); } },
  init: function (root) { DS.overlay.label(root); }
});""")

block("scrim", "components", "layout", "Scrim",
      "Dimmed full-screen backdrop that holds a modal (centered) or slideout (right).",
      "Wrapping every modal and slideout. Give it an id and hidden; a button with aria-haspopup=\"dialog\" aria-controls=\"<id>\" opens it, or DS.overlay.open(id) / DS.overlay.close(id) from JS.",
      None,
      '<div class="scrim{{#if side == "right"}} scrim--right{{/if}}"><ds-slot></ds-slot></div>',
      [{"title": "With a modal", "props": {}, "frame": {"height": 320},
        "slots": {"default": '<ds-modal layout="centered" status="info" title="Go to the item page to continue"><ds-button slot="actions" label="Continue"></ds-button></ds-modal>'}},
       {"title": "With a slideout", "props": {"side": "right"}, "frame": {"height": 320},
        "slots": {"default": '<ds-slideout size="sm" title="Details"><ds-kv label="Owner" value="Avery Lin"></ds-kv></ds-slideout>'}}],
      props={"side": enum(["center", "right"], "center")}, slots={"default": {"accepts": ["modal", "slideout"]}},
      events=["ds:open", "ds:close"], roots=["scrim"], contains=["modal", "slideout"], motion="fade",
      css="""
.scrim--right{justify-content:flex-end;padding:0;}
.scrim[hidden]{display:none;}
/* the page behind an open scrim does not scroll */
html:has(.scrim:not([hidden])){overflow:hidden;}
""",
      js="""/* scrim: a press on the backdrop closes its dialog, when that dialog can be
   dismissed. A scrim already on screen at load keeps Tab inside and answers Escape. */
DS.behavior("scrim", {
  on: { "click": function (e, root) { if (e.target === root) DS.overlay.close(root, "backdrop"); } },
  init: function (root) { DS.overlay.adopt(root); }
});""")

_so_top = ('<div class="slideout__top"><span class="title-overlay" data-ds-part="title">{{title}}</span>{{#if dismissible}}<button type="button" class="modal__close modal__close--inline" data-ds-part="close" aria-label="Close"><ds-icon name="close"></ds-icon></button>{{/if}}</div>')
block("slideout", "components", "organism", "Slideout",
      "Right-docked panel: simple (one column) or complex (main plus summary rail). Sizes 30 / 60 / 90 percent.",
      "Long forms, record details and review screens over a list. Place it in ds-scrim side=right.",
      "Short confirmations (ds-modal).",
      '<div class="slideout slideout--{{size}}{{#if complex}} slideout--complex{{/if}}" role="dialog" aria-modal="true" tabindex="-1">{{#if complex}}<div class="slideout__main">' + _so_top +
      '<div class="slideout__content"><ds-slot></ds-slot></div></div><div class="slideout__summary"><div class="slideout__top"><span class="title-overlay">{{summary-title}}</span></div>'
      '<div class="slideout__content">{{#each summary as row}}<div class="modal-row"><span class="text-s text-subtle">{{row.label}}</span><span class="text-strong">{{row.value}}</span></div>{{/each}}</div>'
      '<div class="slideout__bottom"><ds-slot name="actions"></ds-slot></div></div>{{else}}' + _so_top +
      '<div class="slideout__content"><ds-slot></ds-slot></div>{{#if @slot.actions}}<div class="slideout__bottom"><ds-slot name="actions"></ds-slot></div>{{/if}}{{/if}}</div>',
      [{"title": "Simple form", "props": {"title": "Overlay title", "size": "md"}, "frame": {"height": 420},
        "slots": {"default": '<ds-field label="Reason" required><ds-select placeholder="Select..." options="Duplicate,Other"></ds-select></ds-field><ds-field label="Remarks"><ds-textarea placeholder="Max. 2000 characters"></ds-textarea></ds-field>',
                  "actions": '<ds-button variant="outline" label="Cancel"></ds-button><ds-button label="Confirm"></ds-button>'}},
       {"title": "Complex", "props": {"title": "Review application", "size": "lg", "complex": True, "summary-title": "Summary",
                                      "summary": [{"label": "Applicant", "value": "Avery Lin"}, {"label": "Amount", "value": "$4,200"}]}, "frame": {"height": 420},
        "slots": {"default": '<ds-kv-grid cols="2"><ds-kv label="Reference" value="APP-2041"></ds-kv><ds-kv label="Submitted" value="02 Jul 2026"></ds-kv></ds-kv-grid>',
                  "actions": '<ds-button variant="outline" label="Send back"></ds-button><ds-button label="Approve"></ds-button>'}},
       {"title": "Small", "props": {"title": "Quick note", "size": "sm"}, "frame": {"height": 320}, "slots": {"default": '<ds-textarea placeholder="Note"></ds-textarea>'}}],
      props={"size": enum(["sm", "md", "lg"], "md"), "title": s(required=True), "complex": b("Main column plus a summary rail on the right."),
             "summary-title": s(default="Summary"), "summary": js_("Complex layout: [{label, value}] rows in the summary rail."), "dismissible": b(default=True)},
      slots={"default": {"accepts": "any"}, "actions": {"accepts": ["button"]}},
      parts={"close": "The close button: close:onclick.", "title": "The title: title:id."}, events=["ds:open", "ds:close"],
      motion="slide-right",
      keyboard={"Escape": "Closes it, when it has a close button.", "Tab": "Stays inside the panel while it is open."},
      roots=["slideout", "slideout-field"], class_roots=["slideout-field"], contains=["modal", "icon", "button", "input", "select", "textarea"],
      js="""/* slideout: same contract as the modal (DS.overlay). */
DS.behavior("slideout", {
  on: { "click [data-ds-part=close]": function (e, root) { DS.overlay.close(root, "close"); } },
  init: function (root) { DS.overlay.label(root); }
});""")

block("lifecycle", "components", "organism", "Lifecycle bar",
      "Record status row with an optional callout explaining what happens next.",
      "The top of a record that moves through states (an application, a request).",
      None,
      '<div class="lifecycle"><div class="lifecycle__row"><ds-status tone="{{tone}}" label="{{status}}"></ds-status><ds-slot name="meta"></ds-slot></div>'
      '{{#if callout}}<div class="lifecycle__callout lifecycle__callout--{{callout-tone}}">{{callout}}</div>{{/if}}</div>',
      [{"title": "Pending with callout", "props": {"status": "Pending review", "tone": "attention", "callout": "Your application is with the reviewer. You will hear back within 5 working days."},
        "slots": {"meta": '<span class="text-s text-muted">Submitted 02 Jul 2026</span>'}},
       {"title": "Approved", "props": {"status": "Approved", "tone": "success"}}, {"title": "Draft", "props": {"status": "Draft", "tone": "info"}},
       {"title": "Rejected with callout", "props": {"status": "Rejected", "tone": "error", "callout": "Two documents were missing. Resubmit to continue.", "callout-tone": "error"}},
       {"title": "Withdrawn", "props": {"status": "Withdrawn", "tone": "disabled"}}],
      props={"status": s(required=True), "tone": enum(TONES4 + ["disabled"], "info"), "callout": s(), "callout-tone": enum(["attention", "error"], "attention")},
      slots={"meta": {"accepts": "any"}}, roots=["lifecycle"], contains=["status"])

block("subnav", "components", "organism", "Sub navigation",
      "Vertical in-page navigation beside content, with counts.",
      "Settings sections, inbox folders, categories within one page.",
      "Primary navigation (ds-sidebar, ds-topnav). Sibling views (ds-tabs).",
      '<nav class="subnav">{{#each items as it}}<a class="subnav__item{{#if it.label == active}} is-active{{/if}}" href="{{#if it.href}}{{it.href}}{{else}}#{{/if}}">{{it.label}}{{#if it.count}}<span class="subnav__count">{{it.count}}</span>{{/if}}</a>{{/each}}</nav>',
      [{"title": "Default", "props": {"active": "Assigned to me", "items": [{"label": "Assigned to me", "count": 8}, {"label": "Team", "count": 23}, {"label": "Completed"}]}}],
      props={"items": js_("[{label, count?, href?}]."), "active": s("The label of the current item.")}, events=["ds:change"], states=["is-active"],
      roots=["subnav"],
      js="""DS.behavior("subnav", {
  on: {
    "click .subnav__item": function (e, root) {
      var item = e.target.closest(".subnav__item");
      if (item.getAttribute("href") === "#") e.preventDefault();
      var all = root.querySelectorAll(".subnav__item");
      for (var i = 0; i < all.length; i++) all[i].classList.toggle("is-active", all[i] === item);
      DS.emit(root, "ds:change", { value: item.firstChild ? item.firstChild.textContent.trim() : "" });
    }
  }
});""")

block("sidebar", "components", "organism", "Sidebar",
      "The app's side rail: brand, sections, nav links with icons and a user row.",
      "Primary navigation of an app. Place it in the app shell's rail slot.",
      "In-page navigation (ds-subnav). Marketing sites (ds-topbar look=marketing).",
      '<aside class="sidebar"><span class="sidebar__wave" aria-hidden="true"></span><div class="sidebar__logo"><ds-logo label="{{brand}}"></ds-logo>{{#if title}}<span class="sep"></span><span class="title">{{title}}</span>{{/if}}</div>'
      '<nav class="sidebar__nav">{{#each items as it}}{{#if it.section}}<div class="sidebar__section">{{it.section}}</div>{{else}}<a class="nav-link{{#if it.sub}} nav-link--sub{{/if}}{{#if it.active}} is-active{{/if}}" href="{{#if it.href}}{{it.href}}{{else}}#{{/if}}"{{#if it.active}} aria-current="page"{{/if}}>'
      '{{#if it.icon}}<ds-icon name="{{it.icon}}"></ds-icon>{{/if}}<span class="nav-label">{{it.label}}</span></a>{{/if}}{{/each}}</nav>'
      '{{#if user}}<div class="sidebar__user"><a class="nav-link" href="{{user-href}}"><ds-icon name="user"></ds-icon><span class="nav-label">{{user}}</span></a></div>{{/if}}</aside>',
      [{"title": "App rail", "props": {"brand": "Brand", "title": "Workspace", "user": "Marcus Vale",
                                       "items": [{"section": "Manage"}, {"label": "Portfolios", "icon": "list", "active": True}, {"label": "Requests", "icon": "grid"},
                                                 {"label": "Schedules", "icon": "clock"}, {"label": "Components", "icon": "panel"}, {"label": "Sub item", "sub": True},
                                                 {"label": "Settings", "icon": "settings"}]}, "frame": {"height": 520}}],
      props={"items": js_("[{label, icon?, href?, active?, sub?}] or {section: 'Title'}."), "brand": s(default="Brand", desc="Logo accessible name."),
             "title": s("Product name beside the logo."), "user": s("Signed-in user's name for the bottom row."), "user-href": s(default="#")},
      roots=["sidebar", "nav-link", "nav-label"], class_roots=["nav-link", "nav-label"], contains=["logo", "icon"],
      css="""
.sidebar__wave{background:url(../../assets/sidebar-grid.svg) center bottom/cover no-repeat;}
.nav-link .icon{stroke-width:1.8;}
""")

block("topnav", "components", "organism", "Top menu",
      "Horizontal app navigation on the brand gradient, with logo, items and log out.",
      "Apps that navigate across the top instead of a side rail; the mobile menu bar (burger).",
      "Marketing sites (ds-topbar look=marketing).",
      '<nav class="topnav">{{#if burger}}<button type="button" class="topnav__burger" aria-label="Menu"><ds-icon name="menu"></ds-icon></button>{{/if}}'
      '<span class="topnav__logo"><ds-logo label="{{brand}}" size="s"></ds-logo>{{#if title}}<span class="topnav__sep"></span><span class="topnav__title">{{title}}</span>{{/if}}</span>'
      '{{#if items}}<div class="topnav__items">{{#each items as it}}{{#if it.divider}}<span class="topnav__divider"></span>{{else}}<a class="topnav__item{{#if it.active}} is-active{{/if}}" href="{{#if it.href}}{{it.href}}{{else}}#{{/if}}">'
      '{{#if it.icon}}<ds-icon name="{{it.icon}}"></ds-icon>{{/if}}{{it.label}}{{#if it.caret}}<ds-icon name="chevron-down" class="caret"></ds-icon>{{/if}}</a>{{/if}}{{/each}}</div>{{/if}}'
      '<span class="topnav__spacer"></span><span class="topnav__wave" aria-hidden="true"></span>{{#if logout}}<a class="topnav__logout" href="{{logout-href}}"><ds-icon name="logout"></ds-icon>{{logout}}</a>{{/if}}</nav>',
      [{"title": "Top menu", "props": {"brand": "Brand", "title": "Workspace", "logout": "Log out",
                                       "items": [{"label": "Home", "icon": "home", "active": True}, {"label": "Links", "icon": "link"}, {"label": "Tags", "icon": "tag"}, {"divider": True},
                                                 {"label": "Assets", "icon": "layers", "caret": True}, {"label": "Users", "icon": "users", "caret": True}]}},
       {"title": "Mobile bar", "props": {"brand": "Brand", "title": "Workspace", "burger": True}}],
      props={"items": js_("[{label, icon?, href?, active?, caret?}] or {divider: true}."), "brand": s(default="Brand"), "title": s(),
             "burger": b("Menu button for the mobile bar."), "logout": s("Log out label; leave out to hide it."), "logout-href": s(default="#")},
      roots=["topnav", "caret"], contains=["logo", "icon"],
      css="""
.topnav__logo .logo{height:34px;}
.topnav__item:hover{text-decoration:none;}
.topnav__item .icon:not(.caret),.topnav__logout .icon{stroke-width:1.8;}
.topnav__wave{width:240px;background:url(../../assets/sidebar-grid.svg) right bottom/cover no-repeat;}
""")

_tb_link = '<a href="{{#if l.href}}{{l.href}}{{else}}#{{/if}}"{{#if l.active}} class="is-active"{{/if}}>{{#if l.label}}{{l.label}}{{else}}{{l}}{{/if}}</a>'
block("topbar", "components", "organism", "Top bar",
      "The header row: an app screen's title bar, a marketing site's frosted masthead, or a shop's bar with categories, search and cart.",
      "App shell header (look=app), every marketing page (look=marketing), shops and product catalogs (look=store).",
      "Brand-gradient app navigation (ds-topnav).",
      '{{#if look == "marketing"}}<header class="topbar topbar--marketing"><nav class="shell-wrap topbar__nav"><a class="topbar__brand" href="{{brand-href}}"><ds-logo label="{{brand}}" size="s"></ds-logo>{{brand}}</a>'
      '<div class="topbar__links">{{#each links as l}}' + _tb_link + '{{/each}}</div>'
      '<div class="topbar__cta"><ds-slot name="actions"></ds-slot></div></nav></header>'
      '{{else if look == "store"}}<header class="topbar topbar--store"><nav class="shell-wrap topbar__nav"><a class="topbar__brand" href="{{brand-href}}"><ds-logo label="{{brand}}" size="s"></ds-logo>{{brand}}</a>'
      '<div class="topbar__cats">{{#each links as l}}' + _tb_link + '{{/each}}</div>'
      '{{#if search}}<label class="topbar__search"><ds-icon name="search"></ds-icon><input type="search" placeholder="{{search}}" aria-label="{{search}}" data-ds-part="search"></label>{{/if}}'
      '<span class="cart-btn"><ds-button variant="outline-mono" icon="cart" label="{{cart-label}}" data-ds-part="cart"></ds-button>{{#if cart-count}}<ds-badge size="sm" label="{{cart-count}}"></ds-badge>{{/if}}</span>'
      '<ds-slot name="actions"></ds-slot></nav></header>'
      '{{else}}<header class="topbar topbar--app"><span class="title-paragraph">{{title}}</span><span class="topbar__spacer"></span><ds-slot name="actions"></ds-slot></header>{{/if}}',
      [{"title": "App", "props": {"title": "Portfolios"}, "slots": {"actions": '<ds-button variant="outline" label="Filter"></ds-button><ds-button label="New"></ds-button>'}},
       {"title": "Marketing", "props": {"look": "marketing", "brand": "Brand", "links": ["Product", "Solutions", "Customers", "Pricing"]},
        "slots": {"actions": '<ds-button variant="text" label="Sign in"></ds-button><ds-button label="Start free"></ds-button>'}},
       {"title": "Store: categories, search, cart", "props": {"look": "store", "brand": "Brand Store", "search": "Search the shop", "cart-count": "2",
                                                            "links": [{"label": "All", "active": True}, "Apparel", "Gear", "Home", "Sale"]}}],
      props={"look": enum(["app", "marketing", "store"], "app"), "title": s("App look: the screen title."), "brand": s(default="Brand"), "brand-href": s(default="#"),
             "links": js_("Marketing look: the site links; store look: the category pills. Labels, or [{label, href?, active?}]."),
             "search": s("Store look: the search box placeholder; leave out to hide the box."),
             "cart-label": s(default="Cart", desc="Store look: the cart button label."),
             "cart-count": s("Store look: items in the cart, shown as a badge on the cart button.")},
      slots={"actions": {"accepts": ["button", "link", "avatar", "input-icon"]}},
      parts={"search": "Store look, the search input: search:oninput, search:id.", "cart": "Store look, the cart button: cart:onclick, cart:id."},
      roots=["topbar", "cart-btn"], class_roots=["cart-btn"], contains=["container", "logo", "button", "icon", "badge"],
      css="""
.topbar__spacer{flex:1;}
.topbar__brand .logo{height:32px;}
.topbar--store .topbar__brand .logo{height:28px;}
.topbar__search .icon{width:16px;height:16px;flex:none;}
.topbar--store .cart-btn{margin-left:var(--space-s);}
.topbar__cats + .cart-btn{margin-left:auto;}
/* the cart count stays a filled counter in every style */
.topbar .cart-btn .badge{background:var(--secondary-surface);color:var(--on-secondary);}
""")

block("footer", "components", "organism", "Footer",
      "Site footer: a marketing footer with brand blurb, link columns and a legal bar, or a shop's single row.",
      "The bottom of every marketing page (look=marketing) or shop page (look=store), in the site shell's footer slot.",
      "App screens (no footer) and login pages (ds-site-footer).",
      '{{#if look == "store"}}<footer class="footer footer--store"><div class="shell-wrap footer__in"><span class="footer__brand-name"><ds-logo label="{{brand}}" size="s"></ds-logo>{{brand}}</span>'
      '<span class="footer__legal">{{legal}}</span>{{#each links as l}}<a href="#">{{l}}</a>{{/each}}<ds-slot name="bar"></ds-slot></div></footer>'
      '{{else}}<footer class="footer footer--marketing"><div class="shell-wrap"><div class="footer__cols"><div class="footer__brand"><span class="footer__brand-name"><ds-logo label="{{brand}}" size="s"></ds-logo>{{brand}}</span>{{#if tagline}}<p>{{tagline}}</p>{{/if}}</div>'
      '{{#each columns as c}}<div class="footer__col"><h4>{{c.title}}</h4>{{#each c.links as l}}<a href="#">{{l}}</a>{{/each}}</div>{{/each}}</div>'
      '<div class="footer__bar"><span>{{legal}}</span><ds-slot name="bar"></ds-slot></div></div></footer>{{/if}}',
      [{"title": "Marketing", "props": {"brand": "Brand", "tagline": "The calm home for your team's best work.", "legal": "© 2026 Your organisation",
                                        "columns": [{"title": "Product", "links": ["Features", "Pricing", "Changelog"]}, {"title": "Company", "links": ["About", "Careers"]}, {"title": "Help", "links": ["Docs", "Contact"]}]}},
       {"title": "Store, one row", "props": {"look": "store", "brand": "Brand Store", "legal": "© 2026 Brand Store", "links": ["Shipping", "Returns", "Help"]}}],
      props={"look": enum(["marketing", "store"], "marketing"), "brand": s(default="Brand"), "tagline": s("Marketing look: the line under the brand."),
             "columns": js_("Marketing look: [{title, links: [labels]}]."), "links": lst("Store look: the row of links."), "legal": s()},
      slots={"bar": {"accepts": ["link"]}}, roots=["footer"], contains=["container", "logo"],
      css="""
.footer__brand-name{display:flex;align-items:center;gap:var(--space-xs);font-weight:var(--w-semibold);color:var(--fg-default);}
.footer__brand-name .logo{height:26px;}
.footer--store .footer__brand-name .logo{height:22px;}
.footer__in .footer__legal{margin-left:auto;}
""")

block("site-footer", "components", "organism", "Site footer",
      "Dark footer with links and a legal line, for login and public utility pages.",
      "Login, exception and other public pages in the auth shell.",
      "Marketing sites (ds-footer).",
      '<footer class="site-footer"><div class="site-footer__top"><div><div class="site-footer__brand">{{brand}}</div>{{#if blurb}}<p class="site-footer__blurb">{{blurb}}</p>{{/if}}</div>'
      '<nav class="site-footer__links">{{#each links as l}}<a href="#">{{l}}</a>{{/each}}</nav></div>'
      '<div class="site-footer__bottom"><span>{{legal}}</span><span>{{note}}</span></div></footer>',
      [{"title": "Default", "props": {"brand": "Brand", "blurb": "Use an up-to-date browser for the best experience.",
                                      "links": ["Privacy", "Terms of use", "Contact"], "legal": "© 2026 Your organisation", "note": "Last updated 01 Jan 2026"}}],
      props={"brand": s(default="Brand"), "blurb": s(), "links": lst(), "legal": s(), "note": s()},
      roots=["site-footer"],
      css="""
.site-footer__brand{font-size:var(--text-base);font-weight:var(--w-semibold);color:var(--on-dark);}
.site-footer__blurb{margin:var(--space-2xs) 0 0;max-width:480px;font-size:var(--text-s);}
.site-footer__links{display:flex;gap:var(--space-m);flex-wrap:wrap;font-size:var(--text-s);}
/* styles that invert the grey ramp in dark would light the footer under white text */
.ds-scheme-dark .site-footer{background:var(--surface-default);}
""")

block("login-card", "components", "organism", "Login card",
      "Centered sign-in card: brand, title, fields, primary action and alternatives.",
      "Sign-in, sign-up and verification screens, inside the auth shell.",
      None,
      '<div class="login-card"><ds-logo label="{{brand}}" tile></ds-logo><div><h1 class="title-overlay login-card__title">{{title}}</h1>{{#if sub}}<p class="text-s text-muted login-card__sub">{{sub}}</p>{{/if}}</div>'
      '<ds-slot></ds-slot>{{#if @slot.alt}}<div class="login-divider">{{divider}}</div><ds-slot name="alt"></ds-slot>{{/if}}</div>',
      [{"title": "Sign in", "props": {"title": "Sign in", "sub": "Welcome back"}, "frame": {"height": 460},
        "slots": {"default": '<ds-field label="Email"><ds-input type="email" placeholder="you@example.com"></ds-input></ds-field><ds-field label="Password"><ds-input-affix type="password" reveal></ds-input-affix></ds-field><ds-button label="Sign in"></ds-button>',
                  "alt": '<ds-button variant="outline-mono" label="Continue with SSO"></ds-button>'}}],
      props={"brand": s(default="Brand"), "title": s(required=True), "sub": s(), "divider": s(default="or")},
      slots={"default": {"accepts": "any"}, "alt": {"accepts": ["button", "link"]}},
      roots=["login-card", "login-divider"], class_roots=["login-divider"], contains=["logo", "field", "button"],
      css="""
.login-card .logo{margin:0 auto;height:48px;}
.login-card__title{margin:0;}
.login-card__sub{margin:var(--space-3xs) 0 0;}
""")

block("exception", "components", "organism", "Exception",
      "Status card for 404, no access, session timeout and maintenance.",
      "Error and unavailable pages; page=true fills the viewport.",
      "Empty lists inside a page (ds-empty-state).",
      '{{#if page}}<div class="exception-bg"><div class="exception exception--{{tone}}"><span class="exception__badge"><ds-icon name="{{icon}}"></ds-icon></span><h1 class="exception__title">{{title}}</h1>{{#if sub}}<p class="exception__sub">{{sub}}</p>{{/if}}<ds-slot name="actions"></ds-slot></div></div>'
      '{{else}}<div class="exception exception--{{tone}}"><span class="exception__badge"><ds-icon name="{{icon}}"></ds-icon></span><h1 class="exception__title">{{title}}</h1>{{#if sub}}<p class="exception__sub">{{sub}}</p>{{/if}}<ds-slot name="actions"></ds-slot></div>{{/if}}',
      [{"title": "Not found", "props": {"title": "Page not found", "sub": "The page you are looking for does not exist or was moved.", "icon": "search", "tone": "info"},
        "slots": {"actions": '<ds-button label="Go to home"></ds-button>'}},
       {"title": "Session timeout", "props": {"title": "Your session has timed out", "sub": "Sign in again to continue.", "icon": "clock", "tone": "attention"},
        "slots": {"actions": '<ds-button label="Sign in again"></ds-button>'}},
       {"title": "No access", "props": {"title": "You do not have access", "sub": "Ask an administrator to grant you access.", "icon": "lock", "tone": "error"}}],
      props={"title": s(required=True), "sub": s(), "icon": dict(ICON, default="info-mark"), "tone": enum(["info", "attention", "error"], "info"), "page": b("Full-viewport grey background.")},
      slots={"actions": {"accepts": ["button", "link"]}}, roots=["exception", "exception-bg"], class_roots=["exception-bg"], contains=["icon", "button"],
      css="""
.exception--info .exception__badge{color:var(--info-500);}
.exception--attention .exception__badge{color:var(--attention-500);}
.exception--error .exception__badge{color:var(--error-500);}
""")

# ══════════════════════════════════════════════ data-dense and charts registers
TREND = enum(["none", "up", "down"], "none", "Colours the change: up green, down red.")
_trend_icon = '{{#if trend == "up"}}<ds-icon name="arrow-up"></ds-icon>{{/if}}{{#if trend == "down"}}<ds-icon name="arrow-down"></ds-icon>{{/if}}'
_trend_cls = '{{#if trend != "none"}} is-{{trend}}{{/if}}'
# shared by the chart and sparkline behaviors: numbers out of a list prop
_NUMS_JS = """var NS = "http://www.w3.org/2000/svg";
function mark(parent, tag, attrs) {
  var n = parent.ownerDocument.createElementNS(NS, tag);
  for (var k in attrs) n.setAttribute(k, attrs[k]);
  parent.appendChild(n);
  return n;
}
function nums(list) {
  var out = [];
  for (var i = 0; i < (list || []).length; i++) { var v = Number(list[i]); if (!isNaN(v)) out.push(v); }
  return out;
}
function r1(v) { return Math.round(v * 10) / 10; }
"""

block("kpi-strip", "components", "organism", "KPI strip",
      "A flat row of compact figures (label, value, change) split by hairlines, no card.",
      "The top of data-dense screens: market indices, ops counters, a dashboard's secondary metrics.",
      "One flagship number (ds-stat-hero). Tiles in a grid (ds-metric-tile).",
      '<div class="kpi-strip">{{#each items as it}}<div class="kpi"><span class="kpi__label">{{it.label}}</span><span class="kpi__value">{{it.value}}</span>'
      '{{#if it.delta}}<span class="kpi__delta{{#if it.trend}} is-{{it.trend}}{{/if}}">{{it.delta}}</span>{{/if}}</div>{{/each}}</div>',
      [{"title": "Market strip", "props": {"items": [{"label": "Top 500", "value": "5,447.82", "delta": "+38.41  +0.71%", "trend": "up"},
                                                    {"label": "Industrials", "value": "38,834.86", "delta": "-92.51  -0.24%", "trend": "down"},
                                                    {"label": "10Y yield", "value": "4.281%", "delta": "-0.034", "trend": "down"},
                                                    {"label": "Open portfolios", "value": "7", "delta": "unchanged"}]}}],
      props={"items": js_("[{label, value, delta?, trend?: up | down}].")},
      roots=["kpi-strip", "kpi"], class_roots=["kpi"])

block("stat-hero", "components", "organism", "Stat hero",
      "The flagship figure of a dashboard: label, big value, change pill and a trend line under it.",
      "One headline metric per screen (revenue, balance, published items).",
      "Several equal metrics (ds-metric-tile, ds-kpi-strip).",
      '<div class="stat-hero"><p class="stat-hero__label">{{label}}</p><p class="stat-hero__value">{{value}}</p>'
      '{{#if delta}}<span class="stat-hero__delta' + _trend_cls + '">' + _trend_icon + '{{delta}}</span>{{/if}}'
      '{{#if spark}}<span class="stat-hero__spark">{{#if spark-fill}}<ds-sparkline values="{{json spark}}" fill label="{{label}}"></ds-sparkline>'
      '{{else}}<ds-sparkline values="{{json spark}}" trend="{{trend}}" label="{{label}}"></ds-sparkline>{{/if}}</span>{{/if}}</div>',
      [{"title": "Rising, trend line", "props": {"label": "Components published, last 30 days", "value": "12,847", "delta": "18.2% vs. prior period", "trend": "up",
                                                 "spark": [3, 6, 5, 11, 9, 14, 12, 18, 15, 20, 22]}},
       {"title": "Brand area under the line", "props": {"label": "Total balance", "value": "$12,840.55", "delta": "+4.2% this week", "trend": "up",
                                                        "spark": [16, 24, 20, 38, 32, 50, 56], "spark-fill": True}},
       {"title": "Falling", "props": {"label": "Open incidents", "value": "14", "delta": "-6 since Monday", "trend": "down", "spark": [20, 19, 17, 18, 16, 15, 14]}},
       {"title": "Figure only", "props": {"label": "Active reviewers", "value": "318"}}],
      props={"label": s(required=True), "value": s(required=True), "delta": s("The change, e.g. +4.2% this week."), "trend": TREND,
             "spark": lst("Numbers for the trend line under the figure (oldest first)."),
             "spark-fill": b("Draw the trend as a brand-coloured area instead of a trend-coloured line.")},
      roots=["stat-hero"], contains=["icon", "sparkline"], copy={"label": {"maxWords": 8}},
      css=".stat-hero__spark .sparkline__line{stroke-width:2;} .stat-hero__spark .sparkline__dot{stroke-width:7;}",
      js="""DS.behavior("stat-hero", {
  // A figure too long for its card (a balance in a phone column) steps down from
  // the display size until it fits, instead of spilling out of the card.
  init: function (root) {
    var v = root.querySelector(".stat-hero__value");
    if (!v || typeof ResizeObserver === "undefined") return;
    var last = -1;
    function fit() {
      v.style.fontSize = "";
      var w = v.clientWidth, sw = v.scrollWidth;
      if (w && sw > w) v.style.fontSize = Math.max(20, Math.floor(parseFloat(getComputedStyle(v).fontSize) * w / sw * 0.96)) + "px";
    }
    new ResizeObserver(function (entries) {
      var w = Math.round(entries[0].contentRect.width);
      if (w !== last) { last = w; fit(); }
    }).observe(root);
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(fit);
  }
});""")

block("metric-tile", "components", "molecule", "Metric tile",
      "Compact KPI for dashboard grids: small caps label, figure and trend.",
      "Grids of three to six equal metrics.",
      "The headline metric (ds-stat-hero). A flat strip of figures (ds-kpi-strip).",
      '<div class="metric-tile"><p class="metric-tile__label">{{label}}</p><p class="metric-tile__value">{{value}}</p>'
      '{{#if delta}}<span class="metric-tile__trend' + _trend_cls + '">' + _trend_icon.replace("arrow-", "chevron-") + '{{delta}}</span>{{/if}}</div>',
      [{"title": "Up", "props": {"label": "Fill rate", "value": "98.4%", "delta": "+0.6 pts", "trend": "up"}},
       {"title": "Down", "props": {"label": "Avg. spread", "value": "0.02", "delta": "-12%", "trend": "down"}},
       {"title": "Flat", "props": {"label": "Venues", "value": "14", "delta": "no change"}}],
      props={"label": s(required=True), "value": s(required=True), "delta": s(), "trend": TREND},
      roots=["metric-tile"], contains=["icon"], copy={"label": {"maxWords": 4}})

block("sparkline", "components", "atom", "Sparkline",
      "A tiny trend line with no axis, drawn from a list of numbers.",
      "Trends inside text, table cells (look=cell) and tiles.",
      "Charts with axes or several series (ds-chart).",
      '{{#if look == "cell"}}<span class="spark' + _trend_cls + '" role="img" aria-label="{{label}}"><svg viewBox="0 0 72 22" preserveAspectRatio="none" fill="none" aria-hidden="true"></svg></span>'
      '{{else}}<svg class="sparkline' + _trend_cls + '" viewBox="0 0 80 24" preserveAspectRatio="none" role="img" aria-label="{{label}}"></svg>{{/if}}',
      [{"title": "Default", "props": {"values": [4, 10, 8, 16, 13, 21]}},
       {"title": "Up", "props": {"values": [3, 6, 5, 11, 9, 14, 12, 18, 15, 20, 22], "trend": "up"}},
       {"title": "Down", "props": {"values": [18, 16, 17, 13, 11, 12, 8, 6, 3], "trend": "down"}},
       {"title": "Area", "props": {"values": [16, 24, 20, 38, 32, 50, 56], "fill": True}},
       {"title": "Table cell", "props": {"values": [4, 6, 5, 11, 10, 15, 13, 18, 20], "look": "cell", "trend": "up"}}],
      props={"values": lst("The numbers, oldest first (at least two)."), "trend": TREND,
             "look": enum(["default", "cell"], "default", "cell: the muted 72 x 22 line for dense table cells."),
             "fill": b("Shade the area under the line (default look)."), "label": s(default="Trend", desc="Accessible name.")},
      roots=["sparkline", "spark"], class_roots=["spark"],
      css="""
/* the trend tint recolours the line's stroke only: a polyline never fills */
.sparkline.is-up .sparkline__line,.sparkline.is-down .sparkline__line{fill:none;}
/* the box stretches to its container: strokes and the end dot keep their pixel size */
.sparkline .sparkline__line{vector-effect:non-scaling-stroke;}
.sparkline .sparkline__dot{fill:none;stroke:var(--series-1);stroke-width:5;stroke-linecap:round;vector-effect:non-scaling-stroke;}
""",
      js="""/* sparkline: draws the line (and the area or end dot) from the values,
   scaled to the box. Runs again whenever DS.update changes the props. */
""" + _NUMS_JS + """DS.behavior("sparkline", {
  init: function (root, props) {
    var svg = root.localName === "svg" ? root : root.querySelector("svg");
    if (!svg) return;
    while (svg.firstChild) svg.removeChild(svg.firstChild);
    var v = nums(props.values);
    if (v.length < 2) return;
    var cell = props.look === "cell", W = cell ? 72 : 80, H = cell ? 22 : 24, pad = 2, i;
    var lo = Math.min.apply(null, v), span = (Math.max.apply(null, v) - lo) || 1, pts = [];
    for (i = 0; i < v.length; i++) pts.push([r1(i * W / (v.length - 1)), r1(pad + (1 - (v[i] - lo) / span) * (H - 2 * pad))]);
    var line = pts.map(function (p) { return p.join(","); }).join(" "), last = pts[pts.length - 1];
    if (cell) {
      mark(svg, "polyline", { points: line, stroke: "currentColor", "stroke-width": 1.5, "stroke-linecap": "round", "stroke-linejoin": "round", "vector-effect": "non-scaling-stroke" });
      return;
    }
    if (props.fill) mark(svg, "path", { "class": "sparkline__fill", d: "M" + line.split(" ").join(" L") + " L" + W + "," + H + " L0," + H + " Z" });
    mark(svg, "polyline", { "class": "sparkline__line", points: line });
    // the end dot is a round cap on a zero-length stroke, so it stays round
    // when the box stretches the line (preserveAspectRatio none)
    if (!props.fill) mark(svg, "path", { "class": "sparkline__dot", d: "M" + last[0] + "," + last[1] + "h0" });
  }
});""")

_chart_frame = ('{{#if type == "donut"}}<svg class="chart chart--donut" viewBox="0 0 120 120" role="img" aria-label="{{label}}"><circle class="chart__track" cx="60" cy="60" r="42"/>'
                '<g class="chart__marks"></g>{{#if center}}<text class="chart__center" x="60" y="60">{{center}}</text>{{/if}}</svg>'
                '{{else}}<svg class="chart chart--{{type}}" viewBox="0 0 200 120" role="img" aria-label="{{label}}">'
                '<line class="chart__grid" x1="0" y1="30" x2="200" y2="30"/><line class="chart__grid" x1="0" y1="60" x2="200" y2="60"/><line class="chart__grid" x1="0" y1="90" x2="200" y2="90"/>'
                '<g class="chart__marks"></g><line class="chart__axis" x1="0" y1="110" x2="200" y2="110"/></svg>{{/if}}')
block("chart", "components", "organism", "Chart",
      "Bar, line, area or donut chart drawn from numbers, in the chart series colours of the active style.",
      "Trends and comparisons on dashboards; place it in ds-chart-card for a title and legend.",
      "A trend inside text or a table cell (ds-sparkline). Exact figures (ds-table, ds-kpi-strip).",
      _chart_frame,
      [{"title": "Bars, one colour per category", "props": {"type": "bar", "values": [62, 86, 44, 96], "colors": "category", "label": "Submissions by category"}},
       {"title": "Bars, one series", "props": {"type": "bar", "values": [40, 55, 48, 70, 66, 82], "label": "Weekly orders"}},
       {"title": "Grouped bars", "props": {"type": "bar", "series": [[40, 62, 55, 80], [30, 44, 50, 61]], "label": "This year and last"}},
       {"title": "Line, two series", "props": {"type": "line", "series": [[18, 40, 32, 70, 58, 90], [6, 14, 26, 22, 46, 38]], "label": "Signups and activations"}},
       {"title": "Area", "props": {"type": "area", "values": [20, 44, 38, 72, 60, 86], "label": "Active reviewers per week"}},
       {"title": "Donut with centre figure", "props": {"type": "donut", "values": [44, 28, 28], "center": "72%", "label": "Review outcomes"}}],
      props={"type": enum(["bar", "line", "area", "donut"], "bar"),
             "values": lst("The numbers of one series (bars left to right, line points, donut slices)."),
             "series": js_("Several series for bar (grouped), line or area: an array of number arrays. Overrides values."),
             "max": num("Top of the y scale (bar, line, area). Default: the largest value."),
             "colors": enum(["single", "category"], "single", "Bars: one series colour, or a colour per bar. Donut slices always take one colour each."),
             "center": s("Donut: the figure in the hole."), "label": s(default="Chart", desc="Accessible name: what the chart shows.")},
      roots=["chart"],
      css="""
.chart--area .chart__fill--4{fill:var(--series-4);} .chart--area .chart__fill--5{fill:var(--series-5);}
.chart--area .chart__stroke--4{stroke:var(--series-4);} .chart--area .chart__stroke--5{stroke:var(--series-5);}
.chart--donut .chart__arc--5{stroke:var(--series-5);}
.chart--donut{margin-inline:auto;}
/* strokes keep their pixel width however wide the chart grows: hairline grid
   and baseline, 2.5px series; the end dot is two round caps (ring and hole) */
.chart .chart__grid,.chart .chart__axis{vector-effect:non-scaling-stroke;}
.chart--line .chart__series,.chart--area .chart__stroke{stroke-width:2.5;vector-effect:non-scaling-stroke;}
.chart--line .chart__dot{fill:none;stroke-width:10;stroke-linecap:round;vector-effect:non-scaling-stroke;}
.chart--line .chart__dot-hole{fill:none;stroke:var(--surface);stroke-width:5;stroke-linecap:round;vector-effect:non-scaling-stroke;}
""",
      js="""/* chart: draws the marks (bars, lines, areas, donut slices) into the frame
   the template renders. Data: values (one series) or series (several); the y
   scale runs from 0 to max (default: the largest value). Runs again whenever
   DS.update changes the props. */
""" + _NUMS_JS + """function seriesOf(props) {
  var s = props.series, out = [];
  if (Array.isArray(s)) for (var i = 0; i < s.length; i++) out.push(nums(Array.isArray(s[i]) ? s[i] : (s[i] && s[i].values)));
  return out.length ? out : [nums(props.values)];
}
function points(vals, n, y) {
  var out = [];
  for (var i = 0; i < vals.length; i++) out.push(r1(n > 1 ? i * 200 / (n - 1) : 100) + "," + y(vals[i]));
  return out;
}
DS.behavior("chart", {
  init: function (root, props) {
    var g = root.querySelector(".chart__marks");
    if (!g) return;
    while (g.firstChild) g.removeChild(g.firstChild);
    var data = seriesOf(props), type = props.type || "bar", i, j;
    if (type === "donut") {
      var slices = data[0], total = 0, C = 2 * Math.PI * 42, at = 0;
      for (i = 0; i < slices.length; i++) total += Math.max(0, slices[i]);
      for (i = 0; total && i < slices.length; i++) {
        var len = Math.max(0, slices[i]) / total * C;
        mark(g, "circle", { "class": "chart__arc chart__arc--" + (i % 5 + 1), cx: 60, cy: 60, r: 42, transform: "rotate(-90 60 60)",
                            "stroke-dasharray": r1(len) + " " + r1(C - len), "stroke-dashoffset": r1(-at) });
        at += len;
      }
      return;
    }
    var max = Number(props.max) > 0 ? Number(props.max) : 0, n = 0;
    for (i = 0; i < data.length; i++) {
      n = Math.max(n, data[i].length);
      if (!(Number(props.max) > 0)) for (j = 0; j < data[i].length; j++) max = Math.max(max, data[i][j]);
    }
    if (!max || !n) return;
    function y(v) { return r1(110 - Math.min(max, Math.max(0, v)) / max * 100); }
    if (type === "bar") {
      var slot = 200 / n, group = slot * 0.56, bw = group / data.length;
      for (j = 0; j < data.length; j++) for (i = 0; i < data[j].length; i++) {
        var tone = data.length > 1 ? j : (props.colors === "category" ? i : 0), top = y(data[j][i]);
        mark(g, "rect", { "class": "chart__bar" + (tone ? " chart__bar--" + (tone % 5 + 1) : ""), x: r1(i * slot + (slot - group) / 2 + j * bw), y: top,
                          width: r1(bw), height: r1(110 - top), rx: bw > 8 ? 3 : 1 });
      }
      return;
    }
    for (j = 0; j < data.length; j++) {
      var pts = points(data[j], n, y), k = j % 5 + 1;
      if (type === "area") {
        mark(g, "path", { "class": "chart__fill chart__fill--" + k, d: "M" + pts.join(" L") + " L" + pts[pts.length - 1].split(",")[0] + ",110 L0,110 Z" });
        mark(g, "path", { "class": "chart__stroke chart__stroke--" + k, d: "M" + pts.join(" L") });
      } else {
        mark(g, "polyline", { "class": "chart__series chart__series--" + k, points: pts.join(" ") });
      }
    }
    if (type === "line" && data[0].length) {
      var end = points(data[0], n, y).pop().split(",");
      mark(g, "path", { "class": "chart__dot", d: "M" + end[0] + "," + end[1] + "h0" });
      mark(g, "path", { "class": "chart__dot-hole", d: "M" + end[0] + "," + end[1] + "h0" });
    }
  }
});""")

block("chart-card", "components", "organism", "Chart card",
      "A titled card around a chart, with an optional legend under it.",
      "Every chart on a dashboard.",
      "A headline number with a small trend (ds-stat-hero).",
      '<div class="chart-card"><h3 class="chart-card__title">{{title}}</h3><div class="chart-card__body"><ds-slot></ds-slot></div>'
      '{{#if legend}}<div class="chart-card__legend"><ds-legend marker="swatch" items="{{json legend}}"></ds-legend></div>{{/if}}</div>',
      [{"title": "Bar chart with legend", "props": {"title": "Submissions by category", "legend": [{"label": "Icons", "series": 1}, {"label": "Layouts", "series": 2},
                                                                                                {"label": "Tokens", "series": 3}, {"label": "Patterns", "series": 4}]},
        "slots": {"default": '<ds-chart type="bar" colors="category" values="62,86,44,96" label="Submissions by category"></ds-chart>'}},
       {"title": "Donut", "props": {"title": "Review outcomes", "legend": [{"label": "Approved", "series": 1}, {"label": "In review", "series": 2}, {"label": "Rejected", "series": 3}]},
        "slots": {"default": '<ds-chart type="donut" values="44,28,28" center="72%" label="Review outcomes"></ds-chart>'}}],
      props={"title": s(required=True), "legend": js_("Legend items under the chart: [{label, series: 1 to 5}] (ds-legend items).")},
      slots={"default": {"accepts": ["chart", "sparkline"]}}, roots=["chart-card"], contains=["legend", "chart"],
      copy={"title": {"maxWords": 6}})

block("toolbar", "components", "organism", "Dense toolbar",
      "A compact flat bar of filters and actions with a hairline under it; controls inside shrink to its 28px rhythm.",
      "Above flat and dense tables: search, segmented scope, filter chips, then actions pushed to the end.",
      "The searchable filter panel over a card table (ds-filter-bar).",
      '<div class="toolbar toolbar--dense" role="toolbar"><ds-slot></ds-slot>{{#if @slot.end}}<span class="toolbar__spacer"></span><ds-slot name="end"></ds-slot>{{/if}}</div>',
      [{"title": "Search, scope, filters and export", "props": {},
        "slots": {"default": '<ds-input-icon placeholder="Search symbols"></ds-input-icon><ds-segmented options="Equities,FX,Crypto" value="Equities"></ds-segmented>'
                             '<ds-filter-chip label="Sector"></ds-filter-chip><ds-filter-chip label="Exchange"></ds-filter-chip>',
                  "end": '<ds-button variant="outline" size="s" label="Export"></ds-button>'}}],
      slots={"default": {"accepts": "any"}, "end": {"accepts": "any"}},
      roots=["toolbar"], contains=["input", "select", "button", "segmented", "input-icon", "filter-chip"],
      css="""
.toolbar--dense > .input-icon{width:240px;max-width:100%;}
/* wraps onto a second row instead of widening the page */
.toolbar--dense{flex-wrap:wrap;row-gap:var(--space-2xs);}
""")

block("grid-badge", "components", "atom", "Grid badge",
      "Square-cornered label for data-grid cells: plan, tier, segment.",
      "Categorical values inside table rows.",
      "Counts (ds-badge). Process state (ds-status).",
      '<span class="dg-badge dg-badge--{{color}}">{{label}}</span>',
      [{"title": "Primary", "props": {"label": "Enterprise"}}, {"title": "Secondary", "props": {"label": "Team", "color": "secondary"}},
       {"title": "Tertiary", "props": {"label": "Trial", "color": "tertiary"}}],
      props={"label": s(required=True), "color": enum(["primary", "secondary", "tertiary"], "primary")},
      roots=["dg-badge"], copy={"label": {"maxWords": 2}})

block("grid-legend", "components", "molecule", "Grid legend",
      "Key for the glyphs a data grid uses, on a soft panel.",
      "Under or beside a table whose cells carry icons (data confidence, sync state).",
      "Chart colour keys (ds-legend).",
      '<div class="dg-legend">{{#if label}}<span class="dg-legend__label">{{label}}</span>{{/if}}{{#each items as it}}{{#if @first}}{{else}}<span class="dg-legend__sep"></span>{{/if}}'
      '<span class="dg-legend__item"><ds-icon set="solid" name="{{#if it.icon}}{{it.icon}}{{else}}signal{{/if}}" class="legend-{{#if it.level}}{{it.level}}{{else}}hi{{/if}}"></ds-icon>{{it.label}}</span>{{/each}}</div>',
      [{"title": "Data confidence", "props": {"items": [{"label": "90% or more data confidence", "level": "hi"}, {"label": "Under 90% data confidence", "level": "lo"}]}}],
      props={"label": s(default="Legend:"), "items": js_("[{label, level: hi | lo, icon?}]: hi is green, lo amber; icon is a solid icon name (default signal).")},
      roots=["dg-legend", "legend-hi", "legend-lo"], class_roots=["legend-hi", "legend-lo"], contains=["icon"])

# ═════════════════════════════════════════════════════════ document register
block("doc", "components", "organism", "Document",
      "A boxless writing canvas: a centred reading column with an editable title, and an optional outline or comments rail.",
      "Specs, notes and briefs edited in place. Fill it with ds-doc-block.",
      "Forms with labelled boxes (ds-section-card with ds-field).",
      '<article class="doc{{#if @slot.rail}}{{else}} doc--solo{{/if}}"><div class="doc__main">{{#if @slot.toolbar}}<div class="doc__toolbar"><ds-slot name="toolbar"></ds-slot></div>{{/if}}'
      '<h1 class="doc__title"{{#if editable}} contenteditable="true"{{/if}}>{{title}}</h1><ds-slot></ds-slot></div>'
      '{{#if @slot.rail}}<aside class="doc-rail"><ds-slot name="rail"></ds-slot></aside>{{/if}}</article>',
      [{"title": "Title, blocks and a rail", "props": {"title": "Boxless editor, product spec"},
        "slots": {"default": '<ds-doc-block text="Every value is plain text, editable on click."></ds-doc-block><ds-doc-block kind="h2" text="Goals"></ds-doc-block>'
                             '<ds-doc-block kind="list" items="Reads as a document at rest,Focus shows one underline"></ds-doc-block>',
                  "rail": '<p class="text-xs text-subtle">On this page</p><ds-link label="Goals" href="#"></ds-link>'}},
       {"title": "Empty title, no rail", "props": {"title": ""}, "slots": {"default": '<ds-doc-block kind="placeholder"></ds-doc-block>'}}],
      props={"title": s("The document title; empty shows Untitled."), "editable": b("Title (and blocks) edit in place.", True)},
      slots={"default": {"accepts": "any"}, "toolbar": {"accepts": ["doc-toolbar"]}, "rail": {"accepts": "any"}},
      roots=["doc", "doc-rail"], class_roots=["doc-rail"], contains=["doc-block", "doc-toolbar"],
      css="""
.doc--solo{grid-template-columns:minmax(0,720px);}
.doc__toolbar{margin-bottom:var(--space-l);}
""")

_db_edit = '{{#if editable}} contenteditable="true"{{/if}}'
block("doc-block", "components", "molecule", "Document block",
      "One block of a document: paragraph, heading, list, quote or an empty line, with drag and add handles on hover.",
      "Each paragraph, heading or list inside ds-doc.",
      "Labelled form fields (ds-field bare for boxless fields).",
      '<div class="doc-block">{{#if handles}}<span class="doc-block__handle" aria-hidden="true"></span><span class="doc-block__add" aria-hidden="true"></span>{{/if}}'
      '{{#if kind == "h1"}}<h2 class="doc-h1"' + _db_edit + '>{{text}}</h2>'
      '{{else if kind == "h2"}}<h3 class="doc-h2"' + _db_edit + '>{{text}}</h3>'
      '{{else if kind == "h3"}}<h4 class="doc-h3"' + _db_edit + '>{{text}}</h4>'
      '{{else if kind == "list"}}<ul class="doc-block__list"' + _db_edit + '>{{#each items as it}}<li>{{it}}</li>{{/each}}</ul>'
      '{{else if kind == "quote"}}<blockquote class="doc-block__quote"' + _db_edit + '><ds-slot>{{text}}</ds-slot></blockquote>'
      '{{else if kind == "placeholder"}}<p class="doc-placeholder"' + _db_edit + ' data-placeholder="{{placeholder}}"></p>'
      '{{else}}<p' + _db_edit + '><ds-slot>{{text}}</ds-slot></p>{{/if}}</div>',
      [{"title": "Paragraph with inline markup", "props": {}, "slots": {"default": 'This page describes the <strong>boxless editing</strong> surface.'}},
       {"title": "Heading 1", "props": {"kind": "h1", "text": "Boxless editor"}},
       {"title": "Heading 2", "props": {"kind": "h2", "text": "Summary"}},
       {"title": "Heading 3", "props": {"kind": "h3", "text": "Open questions"}},
       {"title": "Bulleted list", "props": {"kind": "list", "items": ["Reads as a document at rest", "Hover shows a faint pad", "Focus shows one underline"]}},
       {"title": "Quote", "props": {"kind": "quote", "text": "The form should disappear."}},
       {"title": "Empty line with a hint", "props": {"kind": "placeholder"}},
       {"title": "Paragraph, no handles", "props": {"text": "Plain paragraph without the gutter affordances.", "handles": False}}],
      props={"kind": enum(["paragraph", "h1", "h2", "h3", "list", "quote", "placeholder"], "paragraph"), "text": s("The text, when no child content is given."),
             "items": lst("List kind: the bullet lines."), "placeholder": s(default="Type '/' for commands", desc="Placeholder kind: the hint on the empty line."),
             "editable": b("Edits in place (contenteditable).", True), "handles": b("Drag and add handles in the gutter on hover.", True)},
      slots={"default": {"accepts": "text"}},
      roots=["doc-block", "doc-h1", "doc-h2", "doc-h3", "doc-placeholder", "slash-hint"],
      class_roots=["doc-h1", "doc-h2", "doc-h3", "doc-placeholder", "slash-hint"],
      css="""
.doc-block__list{margin:0;padding-left:var(--space-base);outline:none;}
.doc-block > p{outline:none;caret-color:var(--primary-fg-emphasis);}
.doc-block__quote{margin:0;padding:var(--space-s) var(--space-base);border-radius:var(--radius-base);font-size:var(--text-s);outline:none;}
/* the empty line's hint shows while the block is hovered or focused */
.doc-placeholder:empty::before{opacity:0;transition:opacity var(--motion-state);}
.doc-block:hover .doc-placeholder:empty::before,.doc-placeholder:focus:empty::before{opacity:1;}
""")

block("doc-toolbar", "components", "molecule", "Document toolbar",
      "A small floating bar of formatting buttons for a document.",
      "Above a ds-doc (its toolbar slot) or floating over a text selection.",
      "Page or table actions (ds-toolbar, ds-page-head actions).",
      '<div class="doc-toolbar" role="toolbar">{{#each items as it}}{{#if it.divider}}<ds-separator vertical></ds-separator>'
      '{{else}}<ds-button variant="text" icon="{{it.icon}}" icon-only label="{{it.label}}" data-value="{{it.label}}"></ds-button>{{/if}}{{/each}}</div>',
      [{"title": "Formatting", "props": {"items": [{"icon": "bold", "label": "Bold"}, {"icon": "italic", "label": "Italic"}, {"icon": "underline", "label": "Underline"},
                                                   {"divider": True}, {"icon": "bullets", "label": "Bulleted list"}, {"icon": "quote", "label": "Quote"},
                                                   {"icon": "link", "label": "Link"}]}}],
      props={"items": js_("[{icon, label}] buttons (label is the accessible name), or {divider: true}.")},
      events=["ds:action"], roots=["doc-toolbar"], contains=["button", "separator", "icon"],
      js="""DS.behavior("doc-toolbar", {
  on: {
    "mousedown .btn": function (e) { e.preventDefault(); },
    "click .btn": function (e, root) { DS.emit(root, "ds:action", { value: e.target.closest(".btn").getAttribute("data-value") }); }
  }
});""")

# ═══════════════════════════════════════════════════════════ mobile register
_lead = ('{{#if lead == "back"}}<button type="button" class="appbar__icon-btn" data-value="back" aria-label="Back"><ds-icon name="arrow-left"></ds-icon></button>{{/if}}'
         '{{#if lead == "menu"}}<button type="button" class="appbar__icon-btn" data-value="menu" aria-label="Menu"><ds-icon name="menu"></ds-icon></button>{{/if}}')
block("appbar", "components", "organism", "App bar",
      "A phone screen's top bar: optional back or menu button, title, icon actions. Sticks to the top of the screen.",
      "The first child of every ds-phone screen.",
      "Desktop headers (ds-topbar).",
      '<header class="appbar">' + _lead + '<span class="appbar__title{{#if center}} appbar__title--center{{/if}}">{{title}}</span>'
      '{{#if actions}}<span class="appbar__action">{{#each actions as a}}<button type="button" class="appbar__icon-btn" data-value="{{a.label}}" aria-label="{{a.label}}"><ds-icon name="{{a.icon}}"></ds-icon></button>{{/each}}</span>{{/if}}</header>',
      [{"title": "Title and an action", "props": {"title": "Aster", "actions": [{"icon": "bell", "label": "Notifications"}]}},
       {"title": "Back, centred title", "props": {"title": "Profile", "lead": "back", "center": True, "actions": [{"icon": "settings", "label": "Settings"}]}},
       {"title": "Menu", "props": {"title": "Activity", "lead": "menu", "actions": [{"icon": "search", "label": "Search"}, {"icon": "more", "label": "More"}]}}],
      props={"title": s(required=True), "lead": enum(["none", "back", "menu"], "none", "Leading button."), "center": b("Centre the title."),
             "actions": js_("Trailing icon buttons: [{icon, label}] (label is the accessible name).")},
      events=["ds:action"], roots=["appbar"], contains=["icon"], copy={"title": {"maxWords": 3}},
      css="""
.appbar__title:first-child{padding-left:var(--space-s);}
.appbar__icon-btn .icon{width:22px;height:22px;stroke-width:1.8;}
""",
      js="""DS.behavior("appbar", {
  on: { "click .appbar__icon-btn": function (e, root) { DS.emit(root, "ds:action", { value: e.target.closest(".appbar__icon-btn").getAttribute("data-value") }); } }
});""")

block("tabbar", "components", "organism", "Tab bar",
      "A phone's bottom navigation: three to five icon tabs with labels.",
      "The tabbar slot of ds-phone.",
      "Sibling views inside one screen (ds-segmented block). Desktop navigation (ds-sidebar).",
      '<div class="tabbar">{{#each items as it}}<a class="tabbar__item{{#if it.active}} is-active{{/if}}" href="{{#if it.href}}{{it.href}}{{else}}#{{/if}}"{{#if it.active}} aria-current="page"{{/if}}>'
      '<span class="tabbar__icon"><ds-icon name="{{it.icon}}"></ds-icon></span><span class="tabbar__label">{{it.label}}</span></a>{{/each}}</div>',
      [{"title": "Four tabs", "props": {"items": [{"label": "Home", "icon": "home", "active": True}, {"label": "Activity", "icon": "list"},
                                                  {"label": "Cards", "icon": "card"}, {"label": "Profile", "icon": "user"}]}}],
      props={"items": js_("[{label, icon, href?, active?}].")}, events=["ds:change"], states=["is-active"],
      roots=["tabbar"], contains=["icon"],
      css=".tabbar__icon .icon{stroke-width:1.8;}",
      js="""DS.behavior("tabbar", {
  on: {
    "click .tabbar__item": function (e, root) {
      var item = e.target.closest(".tabbar__item");
      if (item.getAttribute("href") !== "#") return;
      e.preventDefault();
      var all = root.querySelectorAll(".tabbar__item");
      for (var i = 0; i < all.length; i++) {
        all[i].classList.toggle("is-active", all[i] === item);
        if (all[i] === item) all[i].setAttribute("aria-current", "page"); else all[i].removeAttribute("aria-current");
      }
      DS.emit(root, "ds:change", { value: item.querySelector(".tabbar__label").textContent });
    }
  }
});""")

block("mobile-list", "components", "organism", "Mobile list",
      "Large-touch rows for phone screens: avatar or icon, title, subline and a figure or chevron.",
      "Transactions, contacts, settings rows on ds-phone screens.",
      "Desktop lists (ds-list, ds-feed).",
      '<div class="list-mobile">{{#each items as it}}<a class="list-mobile__row" href="{{#if it.href}}{{it.href}}{{else}}#{{/if}}">'
      '{{#if it.icon}}<ds-avatar icon="{{it.icon}}" tone="{{#if it.tone}}{{it.tone}}{{else}}primary{{/if}}"></ds-avatar>{{else if it.initials}}<ds-avatar initials="{{it.initials}}" tone="{{#if it.tone}}{{it.tone}}{{else}}primary{{/if}}"></ds-avatar>{{/if}}'
      '<span class="list-mobile__body"><span class="list-mobile__title">{{it.title}}</span>{{#if it.sub}}<span class="list-mobile__sub">{{it.sub}}</span>{{/if}}</span>'
      '{{#if it.meta}}<span class="list-mobile__meta{{#if it.positive}} list-mobile__meta--positive{{/if}}">{{it.meta}}</span>{{/if}}'
      '{{#if it.chevron}}<span class="list-mobile__chevron"><ds-icon name="chevron-right"></ds-icon></span>{{/if}}</a>{{/each}}<ds-slot></ds-slot></div>',
      [{"title": "Transactions", "props": {"items": [{"title": "Northbank Market", "sub": "Groceries, 8:12 AM", "icon": "cart", "meta": "-$48.20"},
                                                     {"title": "Jules Rivera", "sub": "Transfer received", "initials": "JR", "meta": "+$120.00", "positive": True},
                                                     {"title": "Aster Pro", "sub": "Subscription, yesterday", "icon": "card", "tone": "neutral", "meta": "-$9.99"}]}},
       {"title": "Settings rows", "props": {"items": [{"title": "Personal details", "sub": "Name, email, phone", "icon": "user", "chevron": True},
                                                      {"title": "Security", "sub": "Passcode, Face ID", "icon": "lock", "chevron": True},
                                                      {"title": "Notifications", "icon": "bell", "chevron": True}]}}],
      props={"items": js_("[{title, sub?, icon? | initials?, tone? (avatar tone), meta?, positive? (green meta), chevron?, href?}].")},
      slots={"default": {"accepts": "any", "ownClasses": True}},
      roots=["list-mobile"], contains=["avatar", "icon"],
      css="""
.list-mobile__meta{flex:none;font-size:var(--text-s);color:var(--fg-subtle);font-variant-numeric:tabular-nums;}
.list-mobile__meta--positive{color:var(--success-700);}
""")

# ════════════════════════════════════════════════════════════════════ shells
block("app", "shells", "shell", "App shell",
      "Side-rail app layout: the rail, then a main column with a top bar and padded content.",
      "Every signed-in app screen.",
      "Marketing pages (ds-site). Sign-in pages (ds-auth).",
      '<div class="app{{#if collapsed}} is-collapsed{{/if}}"><ds-slot name="rail"></ds-slot><div class="main"><ds-slot name="topbar"></ds-slot><div class="content"><ds-slot></ds-slot></div></div></div>',
      [{"title": "Shell", "props": {}, "frame": {"height": 520},
        "slots": {"rail": '<ds-sidebar brand="Brand" title="Workspace" items=\'[{"label":"Portfolios","icon":"list","active":true},{"label":"Requests","icon":"grid"},{"label":"Settings","icon":"settings"}]\'></ds-sidebar>',
                  "topbar": '<ds-topbar title="Portfolios"><ds-button slot="actions" label="New"></ds-button></ds-topbar>',
                  "default": '<ds-page-head title="Portfolios" sub="3 active"></ds-page-head><ds-empty-state kind="nodata" title="No records yet."></ds-empty-state>'}}],
      props={"collapsed": b("Collapses the rail to icons.")},
      slots={"rail": {"accepts": ["sidebar"]}, "topbar": {"accepts": ["topbar", "topnav"]}, "default": {"accepts": "any"}},
      roots=["app", "main", "content"], class_roots=["main", "content"], contains=["sidebar", "topbar", "topnav"])

block("site", "shells", "shell", "Site shell",
      "Marketing page layout: masthead, main content, footer.",
      "Landing pages, marketing sites, product homepages.",
      "Signed-in app screens (ds-app).",
      '<div class="site"><ds-slot name="header"></ds-slot><main class="site__main"><ds-slot></ds-slot></main><ds-slot name="footer"></ds-slot></div>',
      [{"title": "Shell", "props": {}, "frame": {"height": 460},
        "slots": {"header": '<ds-topbar look="marketing" brand="Brand" links=\'["Product","Pricing","Docs"]\'><ds-button slot="actions" label="Start free"></ds-button></ds-topbar>',
                  "default": '<ds-container><ds-page-head title="Hello"></ds-page-head></ds-container>',
                  "footer": '<ds-footer brand="Brand" legal="© 2026 Your organisation"></ds-footer>'}}],
      slots={"header": {"accepts": ["topbar", "notice-banner"]}, "default": {"accepts": "any"}, "footer": {"accepts": ["footer", "site-footer"]}},
      roots=["site"],
      css="""
.site{min-height:100vh;display:flex;flex-direction:column;}
.site__main{flex:1;}
""")

block("auth", "shells", "shell", "Auth shell",
      "Full-bleed sign-in layout: optional notice, brand gradient stage, footer.",
      "Sign-in, sign-up, password reset and verification pages.",
      "Signed-in app screens (ds-app).",
      '<div class="auth"><ds-slot name="header"></ds-slot><div class="login-bg"><ds-slot></ds-slot></div><ds-slot name="footer"></ds-slot></div>',
      [{"title": "Shell", "props": {}, "frame": {"height": 560},
        "slots": {"default": '<ds-login-card title="Sign in"><ds-field label="Email"><ds-input type="email"></ds-input></ds-field><ds-button label="Continue"></ds-button></ds-login-card>',
                  "footer": '<ds-site-footer brand="Brand" links="Privacy,Terms" legal="© 2026 Your organisation"></ds-site-footer>'}}],
      slots={"header": {"accepts": ["notice-banner"]}, "default": {"accepts": ["login-card", "exception"]}, "footer": {"accepts": ["site-footer"]}},
      roots=["auth", "login-bg"], class_roots=["login-bg"], contains=["login-card"],
      css=".auth{min-height:100vh;display:flex;flex-direction:column;}")

# status-bar glyphs (signal, wifi, battery) from the template's mobile samples
_phone_glyphs = ('<svg viewBox="0 0 20 14" fill="currentColor" aria-hidden="true"><rect x="0" y="9" width="3" height="5" rx="1"/><rect x="5" y="6" width="3" height="8" rx="1"/>'
                 '<rect x="10" y="3" width="3" height="11" rx="1"/><rect x="15" y="0" width="3" height="14" rx="1"/></svg>'
                 '<svg viewBox="0 0 18 14" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" aria-hidden="true"><path d="M1 4.5C3.2 2.5 6 1.5 9 1.5s5.8 1 8 3"/>'
                 '<path d="M3.5 7.5C5.1 6.1 7 5.4 9 5.4s3.9.7 5.5 2.1"/><path d="M6 10.5c.9-.8 1.9-1.2 3-1.2s2.1.4 3 1.2"/><circle cx="9" cy="13" r="1" fill="currentColor" stroke="none"/></svg>'
                 '<svg viewBox="0 0 26 14" fill="none" stroke="currentColor" stroke-width="1.4" aria-hidden="true"><rect x="1" y="1" width="21" height="12" rx="3"/>'
                 '<rect x="3" y="3" width="14" height="8" rx="1.5" fill="currentColor" stroke="none"/><path d="M24 5v4" stroke-width="2" stroke-linecap="round"/></svg>')
block("phone", "shells", "shell", "Phone shell",
      "Frames a mobile screen as a phone: status bar, scrolling screen, bottom tab bar.",
      "Every mobile app screen: an app bar first, then the screen content; the tab bar in its slot.",
      "Desktop and responsive web pages (ds-app, ds-site).",
      '<div class="phone"><div class="phone__status"><span class="phone__time">{{time}}</span><span class="phone__glyphs">' + _phone_glyphs + '</span></div>'
      '<div class="phone__screen"><ds-slot></ds-slot></div>{{#if @slot.tabbar}}<nav class="phone__tabbar"><ds-slot name="tabbar"></ds-slot></nav>{{/if}}</div>',
      [{"title": "Screen", "props": {}, "frame": {"height": 900},
        "slots": {"default": '<ds-appbar title="Aster" actions=\'[{"icon":"bell","label":"Notifications"}]\'></ds-appbar>'
                             '<ds-mobile-list items=\'[{"title":"Jules Rivera","sub":"Transfer received","initials":"JR","meta":"+$120.00","positive":true},{"title":"Aster Pro","sub":"Subscription","icon":"card","meta":"-$9.99"}]\'></ds-mobile-list>',
                  "tabbar": '<ds-tabbar items=\'[{"label":"Home","icon":"home","active":true},{"label":"Activity","icon":"list"},{"label":"Profile","icon":"user"}]\'></ds-tabbar>'}}],
      props={"time": s(default="9:41", desc="The status bar clock.")},
      slots={"default": {"accepts": "any"}, "tabbar": {"accepts": ["tabbar"]}},
      roots=["phone"], contains=["appbar", "tabbar"],
      css=".phone__glyphs svg{flex:none;}")
