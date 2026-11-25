"""Sample pages, the toast service and DESIGN.md for the component starter."""

HEAD = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>%s</title>
<link rel="stylesheet" href="../build/ds.css">
<script src="../build/ds-runtime.js"></script>
%s</head>
<body>
"""

SIDEBAR = ("<ds-sidebar slot=\"rail\" brand=\"Brand\" title=\"Workspace\" user=\"Marcus Vale\" items='["
           "{\"section\":\"Manage\"},{\"label\":\"Portfolios\",\"icon\":\"list\"%s},{\"label\":\"Applications\",\"icon\":\"file\"%s},"
           "{\"label\":\"Schedules\",\"icon\":\"clock\"},{\"label\":\"Reports\",\"icon\":\"chart\"},{\"section\":\"Admin\"},"
           "{\"label\":\"Settings\",\"icon\":\"settings\"}]'></ds-sidebar>")

LANDING = HEAD % ("Landing page", """<style>
  /* page layout only: page classes, never DS classes */
  .lp-hero{display:grid;grid-template-columns:1fr 1.05fr;gap:var(--space-2xl);align-items:center;padding-block:var(--space-2xl) var(--space-3xl);}
  .lp-title{margin:var(--space-base) 0 0;letter-spacing:-.02em;}
  .lp-title b{font-weight:var(--w-semibold);color:var(--primary-fg-emphasis);}
  .lp-sub{margin:var(--space-base) 0 var(--space-l);font-size:var(--text-h5);line-height:1.55;color:var(--fg-muted);max-width:40ch;}
  .lp-proof{display:flex;align-items:center;gap:var(--space-s);margin-top:var(--space-l);}
  .lp-art{display:grid;gap:var(--space-base);}
  .lp-kpis{display:grid;grid-template-columns:repeat(3,1fr);gap:var(--space-base);}
  .lp-section{padding-block:var(--space-3xl);}
  .lp-band{background:var(--surface-default);}
  .lp-head{max-width:54ch;margin:0 auto var(--space-2xl);text-align:center;}
  .lp-head h2{margin:var(--space-xs) 0 0;}
  .lp-head p{margin:var(--space-s) 0 0;color:var(--fg-muted);}
  .lp-trio{display:grid;grid-template-columns:repeat(3,1fr);gap:var(--space-l);}
  .lp-feat h3{margin:var(--space-s) 0 var(--space-2xs);}
  .lp-feat p{margin:0 0 var(--space-s);color:var(--fg-muted);}
  .lp-cta{display:flex;align-items:center;justify-content:space-between;gap:var(--space-l);flex-wrap:wrap;}
  .lp-cta h2{margin:0;}
  .lp-cta p{margin:var(--space-xs) 0 0;opacity:.85;}
  @media(max-width:900px){.lp-hero,.lp-trio,.lp-kpis{grid-template-columns:1fr;}}
</style>
""") + """<ds-site>
  <ds-topbar slot="header" look="marketing" brand="Brand" links='["Product","Solutions","Customers","Pricing","Docs"]'>
    <ds-button slot="actions" variant="text" label="Sign in"></ds-button>
    <ds-button slot="actions" label="Start free"></ds-button>
  </ds-topbar>

  <ds-container>
    <section class="lp-hero">
      <div>
        <ds-tag look="light" label="Workspace 2.0"></ds-tag>
        <h1 class="h1 lp-title">The calm home for your team's <b>best work</b>.</h1>
        <p class="lp-sub">Plan, build and ship from one fast surface. Docs, tasks and assets, finally in the same place.</p>
        <ds-stack>
          <ds-button size="l" label="Start free trial"></ds-button>
          <ds-button size="l" variant="outline" label="Book a demo"></ds-button>
        </ds-stack>
        <div class="lp-proof">
          <ds-avatar-stack>
            <ds-avatar initials="AL"></ds-avatar><ds-avatar initials="MK" tone="secondary"></ds-avatar><ds-avatar initials="JT" tone="tertiary"></ds-avatar>
          </ds-avatar-stack>
          <span class="text-s text-muted"><b>12,000+ teams</b> ship faster with Brand</span>
        </div>
      </div>
      <div class="lp-art">
        <div class="lp-kpis">
          <ds-card look="plain" value="48" caption="Open tasks"></ds-card>
          <ds-card look="plain" value="92%" caption="On time"></ds-card>
          <ds-card look="filled" value="6" caption="Shipping today"></ds-card>
        </div>
        <ds-table columns='["Task","Owner","Status"]'>
          <template slot="rows">
            <tr><td class="cell-title">Launch checklist<div class="cell-sub">Marketing site</div></td><td><ds-avatar initials="AL" size="sm"></ds-avatar></td><td><ds-status tone="success" size="sm" label="Done"></ds-status></td></tr>
            <tr><td class="cell-title">Pricing page copy<div class="cell-sub">Content</div></td><td><ds-avatar initials="MK" size="sm" tone="secondary"></ds-avatar></td><td><ds-status tone="attention" size="sm" label="In review"></ds-status></td></tr>
            <tr><td class="cell-title">Onboarding emails<div class="cell-sub">Lifecycle</div></td><td><ds-avatar initials="JT" size="sm" tone="tertiary"></ds-avatar></td><td><ds-status tone="info" size="sm" label="Draft"></ds-status></td></tr>
          </template>
        </ds-table>
      </div>
    </section>
  </ds-container>

  <section class="lp-section lp-band">
    <ds-container>
      <div class="lp-head">
        <ds-tag color="secondary" look="light" label="Why teams switch"></ds-tag>
        <h2 class="h2">Everything in one place</h2>
        <p>Three building blocks that replace a drawer full of tools.</p>
      </div>
      <div class="lp-trio">
        <ds-card look="plain" class="lp-feat"><ds-icon name="layers"></ds-icon><h3 class="h5">Docs and tasks together</h3><p class="text-s">Write the plan and track the work on the same page.</p><ds-link label="See how" href="#"></ds-link></ds-card>
        <ds-card look="plain" class="lp-feat"><ds-icon name="users"></ds-icon><h3 class="h5">Built for teams</h3><p class="text-s">Roles, reviews and approvals without the busywork.</p><ds-link label="See how" href="#"></ds-link></ds-card>
        <ds-card look="plain" class="lp-feat"><ds-icon name="chart"></ds-icon><h3 class="h5">Know where you stand</h3><p class="text-s">Live progress on every project, no status meetings.</p><ds-link label="See how" href="#"></ds-link></ds-card>
      </div>
    </ds-container>
  </section>

  <section class="lp-section">
    <ds-container>
      <ds-card look="filled">
        <div class="lp-cta">
          <div><h2 class="h3">Ready when you are</h2><p>Free for 14 days. No card needed.</p></div>
          <ds-button variant="light" size="l" label="Start free"></ds-button>
        </div>
      </ds-card>
    </ds-container>
  </section>

  <ds-footer slot="footer" brand="Brand" tagline="The calm home for your team's best work." legal="© 2026 Your organisation"
    columns='[{"title":"Product","links":["Features","Pricing","Changelog"]},{"title":"Company","links":["About","Careers","Press"]},{"title":"Help","links":["Docs","Contact","Status"]}]'></ds-footer>
</ds-site>
</body>
</html>
"""

APP = HEAD % ("App screen", """<style>
  .app-stack{display:flex;flex-direction:column;gap:var(--space-base);}
  .app-search{width:260px;}
</style>
""") + """<ds-app>
  """ + SIDEBAR % (",\"active\":true", "") + """
  <ds-topbar slot="topbar" title="Portfolios">
    <ds-input-icon slot="actions" class="app-search" placeholder="Search everything"></ds-input-icon>
    <ds-avatar slot="actions" initials="MV"></ds-avatar>
  </ds-topbar>

  <ds-page-head title="Portfolios" sub="12 active portfolios">
    <ds-button slot="actions" variant="outline" icon="download" label="Export" aria-haspopup="menu" aria-controls="export-menu"></ds-button>
    <ds-button slot="actions" icon="plus" label="New portfolio" aria-haspopup="dialog" aria-controls="new-portfolio"></ds-button>
  </ds-page-head>
  <ds-menu id="export-menu" hidden items='[{"label":"CSV file","icon":"download"},{"label":"PDF report","icon":"download"},{"divider":true},{"label":"Copy link"}]'></ds-menu>
  <ds-scrim id="new-portfolio" hidden>
    <ds-modal title="New portfolio" size="md">
      <ds-field label="Name" required><ds-input placeholder="Portfolio name"></ds-input></ds-field>
      <ds-field label="Owner"><ds-select placeholder="Select..." options="Avery Lin,Marcus Vale,Priya Shah"></ds-select></ds-field>
      <ds-button slot="actions" variant="outline" label="Cancel" onclick="DS.overlay.close('new-portfolio')"></ds-button>
      <ds-button slot="actions" label="Create" onclick="DS.overlay.close('new-portfolio'); DS.toast.show('Portfolio created', {tone: 'success'})"></ds-button>
    </ds-modal>
  </ds-scrim>

  <div class="app-stack">
    <ds-filter-bar placeholder="Search portfolios">
      <ds-filter-chip slot="chips" label="Status"></ds-filter-chip>
      <ds-filter-chip slot="chips" label="Owner"></ds-filter-chip>
      <ds-filter-chip slot="chips" label="Updated"></ds-filter-chip>
      <ds-filter-chip slot="chips" more></ds-filter-chip>
      <ds-button slot="actions" variant="text" label="Clear all"></ds-button>
      <ds-button slot="actions" variant="text" label="Apply filter"></ds-button>
    </ds-filter-bar>

    <ds-table selectable scroll columns='[{"label":"Name","sortable":true,"sort":"asc"},{"label":"Owner","sortable":true},"Status","Progress","Updated",""]'>
      <template slot="rows">
        <tr><td class="col-select"><ds-checkbox aria-label="Select row"></ds-checkbox></td><td class="cell-title">Field Service<div class="cell-sub">Asset maintenance</div></td><td><ds-avatar initials="AL" size="sm"></ds-avatar></td><td><ds-status tone="success" size="sm" label="Active"></ds-status></td><td><ds-progress value="70"></ds-progress></td><td>12 Jul 2026</td><td><span class="cell-navto"><ds-icon name="chevron-right"></ds-icon></span></td></tr>
        <tr><td class="col-select"><ds-checkbox aria-label="Select row"></ds-checkbox></td><td class="cell-title">Marlow Portfolio<div class="cell-sub">Customer programmes</div></td><td><ds-avatar-stack><ds-avatar initials="BK" size="sm" tone="secondary"></ds-avatar><ds-avatar initials="CM" size="sm" tone="tertiary"></ds-avatar></ds-avatar-stack></td><td><ds-status tone="attention" size="sm" label="Pending"></ds-status></td><td><ds-progress value="40" tone="pending"></ds-progress></td><td>09 Jul 2026</td><td><span class="cell-navto"><ds-icon name="chevron-right"></ds-icon></span></td></tr>
        <tr><td class="col-select"><ds-checkbox aria-label="Select row"></ds-checkbox></td><td class="cell-title">System<div class="cell-sub">Users and access</div></td><td><ds-avatar initials="JT" size="sm"></ds-avatar></td><td><ds-status tone="info" size="sm" label="Draft"></ds-status></td><td><ds-progress value="15"></ds-progress></td><td>02 Jul 2026</td><td><span class="cell-navto"><ds-icon name="chevron-right"></ds-icon></span></td></tr>
        <tr class="table__row--disabled"><td class="col-select"><ds-checkbox disabled aria-label="Select row"></ds-checkbox></td><td class="cell-title">Legacy Archive<div class="cell-sub">Read only</div></td><td>-</td><td><ds-status tone="disabled" size="sm" label="Terminated"></ds-status></td><td><ds-progress value="100" tone="error"></ds-progress></td><td>14 Jan 2026</td><td></td></tr>
      </template>
    </ds-table>

    <ds-pagination info="1 to 4 of 48 records" page="1" pages="12"></ds-pagination>
  </div>
</ds-app>
</body>
</html>
"""

FORM = HEAD % ("Form screen", """<style>
  .form-stack{display:flex;flex-direction:column;gap:var(--space-m);}
  .form-grid{display:grid;grid-template-columns:1fr 1fr;gap:var(--space-base) var(--space-m);}
  .form-span{grid-column:1 / -1;}
  @media(max-width:760px){.form-grid{grid-template-columns:1fr;}}
</style>
""") + """<ds-app>
  """ + SIDEBAR % ("", ",\"active\":true") + """
  <ds-topbar slot="topbar" title="Applications"><ds-avatar slot="actions" initials="MV"></ds-avatar></ds-topbar>

  <ds-page-head title="Application APP-2041" sub="Grant request, submitted 02 Jul 2026">
    <ds-back-link slot="crumbs" label="Back to applications"></ds-back-link>
    <ds-button slot="actions" variant="outline" label="Save draft"></ds-button>
    <ds-button slot="actions" label="Submit"></ds-button>
  </ds-page-head>

  <ds-lifecycle status="Pending review" tone="attention" callout="Your application is with the reviewer. You will hear back within 5 working days.">
    <span slot="meta" class="text-s text-muted">Last updated 09 Jul 2026</span>
  </ds-lifecycle>

  <div class="form-stack">
    <ds-section-card title="Applicant" desc="Pulled from your organisation profile." icon="building">
      <ds-kv-grid cols="4">
        <ds-kv label="Organisation" value="Sample organisation"></ds-kv>
        <ds-kv label="Contact" value="Avery Lin"></ds-kv>
        <ds-kv label="Email" value="avery@example.test" span="2"></ds-kv>
        <ds-kv label="Country" value="Singapore"></ds-kv>
        <ds-kv label="Phone" value="+65 6123 4567"></ds-kv>
        <ds-kv label="Founded" value="2014"></ds-kv>
        <ds-kv label="Company no." value="DEMO-0001"></ds-kv>
      </ds-kv-grid>
    </ds-section-card>

    <ds-section-card title="Request details" desc="Tell us what the grant is for." icon="file">
      <div class="form-grid">
        <ds-field label="Category" required><ds-select placeholder="Select..." options="Equipment,Training,Research"></ds-select></ds-field>
        <ds-field label="Amount" hint="Up to $10,000."><ds-input-affix prefix="$" value="4,200"></ds-input-affix></ds-field>
        <ds-field label="Start date"><ds-input-icon icon="calendar" position="right" placeholder="DD-Mmm-YYYY"></ds-input-icon></ds-field>
        <ds-field label="Recurring"><ds-switch value="No"></ds-switch></ds-field>
        <ds-field label="Justification" counter="0 / 2000" class="form-span"><ds-textarea placeholder="Max. 2000 characters"></ds-textarea></ds-field>
        <ds-field label="Supporting documents" class="form-span"><ds-upload hint="PDF, DOCX, max 3 MB"></ds-upload></ds-field>
      </div>
    </ds-section-card>

    <ds-alert tone="info" title="Before you submit" text="Check the amount and dates. You can edit the application until a reviewer picks it up."></ds-alert>
  </div>
</ds-app>
</body>
</html>
"""

LOGIN = HEAD % ("Sign in", "") + """<ds-auth>
  <ds-notice-banner slot="header" text="This is a sample sign-in page."></ds-notice-banner>
  <ds-login-card title="Sign in" sub="Welcome back to Brand">
    <ds-field label="Email" for="email"><ds-input type="email" id="email" placeholder="you@example.com"></ds-input></ds-field>
    <ds-field label="Password"><ds-input-affix type="password" reveal></ds-input-affix></ds-field>
    <ds-button label="Sign in" size="l" block></ds-button>
    <ds-link label="Forgot password?" href="#"></ds-link>
    <ds-button slot="alt" variant="outline-mono" label="Continue with SSO" size="l" block></ds-button>
  </ds-login-card>
  <ds-site-footer slot="footer" brand="Brand" blurb="Use an up-to-date browser for the best experience." links="Privacy,Terms of use,Contact" legal="© 2026 Your organisation" note="Last updated 01 Jan 2026"></ds-site-footer>
</ds-auth>
</body>
</html>
"""

def rail(items, user="Marcus Vale"):
    """A ds-sidebar for the app shell's rail slot; items as the block takes them."""
    import json
    return ("<ds-sidebar slot=\"rail\" brand=\"Brand\" title=\"Workspace\" user=\"" + user + "\" items='"
            + json.dumps(items, separators=(",", ":")) + "'></ds-sidebar>")


DASHBOARD = HEAD % ("Dashboard", """<style>
  .dash-band{display:grid;grid-template-columns:minmax(0,1.25fr) minmax(0,1fr) minmax(0,1fr) 220px;gap:var(--space-l);align-items:stretch;margin-bottom:var(--space-l);}
  .dash-strip{margin-bottom:var(--space-l);}
  .dash-work{display:flex;gap:var(--space-l);align-items:flex-start;}
  .dash-grow{flex:1;min-width:0;}
  .dash-foot{margin-top:var(--space-s);}
  @media(max-width:1180px){.dash-band{grid-template-columns:1fr 1fr;}}
  @media(max-width:1100px){.dash-work{flex-direction:column;align-items:stretch;}}
  @media(max-width:760px){.dash-band{grid-template-columns:1fr;}}
</style>
""") + """<ds-app>
  """ + rail([{"section": "Component manager"}, {"label": "Dashboard", "icon": "grid", "active": True}, {"label": "Portfolios", "icon": "list"},
              {"label": "Notifications", "icon": "bell"}, {"label": "Reports", "icon": "chart"}, {"section": "Admin"}, {"label": "Settings", "icon": "settings"}]) + """
  <ds-topbar slot="topbar" title="Dashboard"><ds-avatar slot="actions" initials="MV"></ds-avatar></ds-topbar>

  <div class="dash-band">
    <ds-stat-hero label="Components published, last 30 days" value="12,847" delta="18.2% vs. prior period" trend="up" spark="3,6,5,11,9,14,12,18,15,20,22"></ds-stat-hero>
    <ds-chart-card title="Submissions by category" legend='[{"label":"Icons","series":1},{"label":"Layouts","series":2},{"label":"Tokens","series":3},{"label":"Patterns","series":4}]'>
      <ds-chart type="bar" colors="category" values="62,86,44,96" label="Submissions by category"></ds-chart>
    </ds-chart-card>
    <ds-chart-card title="Active reviewers, weekly" legend='[{"label":"Reviewers active per week","series":1}]'>
      <ds-chart type="area" values="20,44,38,72,60,86" label="Active reviewers per week"></ds-chart>
    </ds-chart-card>
    <ds-chart-card title="Review outcomes" legend='[{"label":"Approved","series":1},{"label":"In review","series":2},{"label":"Rejected","series":3}]'>
      <ds-chart type="donut" values="44,28,28" center="72%" label="Review outcome breakdown"></ds-chart>
    </ds-chart-card>
  </div>

  <ds-kpi-strip class="dash-strip" items='[{"label":"Pending approval","value":"42","delta":"-6 vs. last week","trend":"down"},{"label":"Avg. review time","value":"3.4h","delta":"-22% faster","trend":"up"},{"label":"Contributors","value":"318","delta":"+14 this month","trend":"up"},{"label":"Approval rate","value":"91.2%","delta":"+1.8 pts","trend":"up"},{"label":"Open portfolios","value":"7","delta":"unchanged"}]'></ds-kpi-strip>

  <div class="dash-work">
    <ds-subnav active="Category 1" items='[{"label":"Category 1","count":12},{"label":"Category 2","count":99},{"label":"Category 3","count":8}]'></ds-subnav>
    <ds-section-card class="dash-grow" title="My tasks" desc="Reviews and approvals waiting on you.">
      <ds-split-button slot="actions" label="Upload"></ds-split-button>
      <ds-feed items='[{"title":"Review the team licence renewal","desc":"Requested by Daniel Brooks, Basic plan","status":"Pending approval","tone":"attention","meta":"2h ago","unread":true},{"title":"Approve new component submission","desc":"Submitted by Elena Marsh","status":"In review","tone":"info","meta":"Yesterday"},{"title":"Asset bundle, set 1","desc":"Auto-approved by system","status":"Approved","tone":"success","meta":"2w ago"},{"title":"Budget increase request","desc":"Reason: insufficient budget","status":"Rejected","tone":"error","meta":"3w ago"}]'></ds-feed>
      <ds-pagination class="dash-foot" info="1 to 4 of 65 records" page="1" pages="17"></ds-pagination>
    </ds-section-card>
  </div>
</ds-app>
</body>
</html>
"""

_ROW = ('<tr%s><td><strong>%s</strong></td><td>%s</td><td class="cell--num">%s</td><td class="cell--delta is-%s">%s</td><td class="cell--delta is-%s">%s</td>'
        '<td class="cell--num">%s</td><td class="cell--num">%s</td><td><ds-sparkline look="cell" trend="%s" values="%s"></ds-sparkline></td><td>%s</td></tr>')
_ACTIVE = '<ds-badge color="positive" look="light" label="Active"></ds-badge>'
_DENSE_ROWS = "\n        ".join(_ROW % r for r in [
    (' class="table__row--selected"', "EQ01", "Semiconductors", "131.88", "up", "+4.62", "up", "+3.63%", "412.7M", "3.24T", "up", "4,6,5,11,10,15,13,18,20", _ACTIVE),
    ("", "EQ02", "Devices", "214.29", "up", "+1.04", "up", "+0.49%", "58.1M", "3.29T", "up", "8,7,10,9,12,11,14,13,16", _ACTIVE),
    ("", "EQ03", "Software", "442.57", "up", "+2.81", "up", "+0.64%", "19.4M", "3.29T", "up", "6,8,7,11,10,13,12,15,17", _ACTIVE),
    ("", "EQ04", "Online retail", "186.10", "down", "-1.32", "down", "-0.70%", "31.7M", "1.94T", "down", "16,14,15,11,12,9,10,6,5", _ACTIVE),
    ("", "EQ05", "Search services", "178.35", "up", "+0.92", "up", "+0.52%", "22.9M", "2.20T", "up", "7,9,8,10,11,10,13,12,15", _ACTIVE),
    (' class="table__row--selected"', "EQ06", "Social media", "503.76", "up", "+6.18", "up", "+1.24%", "14.3M", "1.28T", "up", "4,7,6,10,12,14,13,17,19", _ACTIVE),
    ("", "EQ07", "Electric vehicles", "183.01", "down", "-5.74", "down", "-3.04%", "96.2M", "584.2B", "down", "18,16,17,13,11,12,8,6,3",
     '<ds-badge color="attention" look="light" label="Volatile"></ds-badge>'),
    ("", "EQ08", "Banking", "201.44", "up", "+0.37", "up", "+0.18%", "8.7M", "578.9B", "none", "10,11,9,11,10,12,11,12,11", _ACTIVE),
    ("", "EQ09", "Payments", "274.88", "up", "+1.61", "up", "+0.59%", "5.4M", "561.0B", "up", "7,8,10,9,12,13,12,14,15", _ACTIVE),
    ("", "EQ10", "Oil and gas", "113.62", "down", "-0.88", "down", "-0.77%", "17.0M", "452.1B", "down", "14,13,14,11,10,10,8,7,6",
     '<ds-grid-badge color="secondary" label="Watch"></ds-grid-badge>'),
])

DENSE = HEAD % ("Dense data", """<style>
  .dense-stack{display:flex;flex-direction:column;gap:var(--space-s);}
  .dense-lower{display:grid;grid-template-columns:minmax(0,1.4fr) minmax(0,1fr) minmax(0,.8fr);gap:var(--space-base);align-items:stretch;}
  .dense-tiles{display:grid;gap:var(--space-s);}
  .dense-foot{display:flex;align-items:center;justify-content:space-between;gap:var(--space-base);flex-wrap:wrap;}
  @media(max-width:1100px){.dense-lower{grid-template-columns:1fr;}}
</style>
""") + """<ds-app>
  """ + rail([{"section": "Markets"}, {"label": "Global equities", "icon": "chart", "active": True}, {"label": "Watchlists", "icon": "star"},
              {"label": "Orders", "icon": "list"}, {"label": "Alerts", "icon": "bell"}, {"section": "Admin"}, {"label": "Settings", "icon": "settings"}]) + """
  <ds-topbar slot="topbar" title="Markets"><ds-avatar slot="actions" initials="MV"></ds-avatar></ds-topbar>

  <ds-page-head title="Global equities" sub="Live, 20 Jun 2026 15:42:08 EDT">
    <ds-breadcrumbs slot="crumbs" items='[{"label":"Markets","href":"#"},{"label":"Global equities"}]'></ds-breadcrumbs>
    <ds-segmented slot="actions" options="1D,1W,1M,1Y" value="1D"></ds-segmented>
  </ds-page-head>

  <div class="dense-stack">
    <ds-kpi-strip items='[{"label":"Top 500","value":"5,447.82","delta":"+38.41  +0.71%","trend":"up"},{"label":"Technology","value":"17,721.59","delta":"+162.07  +0.92%","trend":"up"},{"label":"Industrials","value":"38,834.86","delta":"-92.51  -0.24%","trend":"down"},{"label":"10Y yield","value":"4.281%","delta":"-0.034","trend":"down"},{"label":"VIX","value":"12.87","delta":"-0.42  -3.16%","trend":"down"},{"label":"Crude WTI","value":"$80.42","delta":"+0.58  +0.73%","trend":"up"}]'></ds-kpi-strip>

    <ds-toolbar>
      <ds-input-icon placeholder="Search symbols"></ds-input-icon>
      <ds-segmented options="Equities,FX,Crypto,Futures" value="Equities"></ds-segmented>
      <ds-filter-chip label="Sector"></ds-filter-chip>
      <ds-filter-chip label="Exchange"></ds-filter-chip>
      <ds-tag size="sm" color="secondary" look="light" label="Movers"></ds-tag>
      <ds-filter-chip slot="end" label="Intraday"></ds-filter-chip>
      <ds-button slot="end" variant="outline" size="s" label="Export"></ds-button>
    </ds-toolbar>

    <ds-table look="dense" scroll columns='["Symbol","Industry",{"label":"Last","num":true,"sortable":true,"sort":"desc"},{"label":"Chg","num":true},{"label":"Chg %","num":true},{"label":"Volume","num":true},{"label":"Mkt cap","num":true},"1D trend","Status"]'>
      <template slot="rows">
        """ + _DENSE_ROWS + """
      </template>
    </ds-table>

    <div class="dense-foot">
      <ds-grid-legend items='[{"label":"90% or more data confidence","level":"hi"},{"label":"Under 90% data confidence","level":"lo"}]'></ds-grid-legend>
      <ds-pagination info="1 to 10 of 2,412 symbols" page="1" pages="242"></ds-pagination>
    </div>

    <div class="dense-lower">
      <ds-chart-card title="Intraday, EQ01 vs. index" legend='[{"label":"EQ01","series":1},{"label":"Top 500","series":2}]'>
        <ds-chart type="line" series="[[18,26,22,40,36,52,48,66,70],[20,22,24,23,28,30,29,33,35]]" label="EQ01 against the Top 500, intraday"></ds-chart>
      </ds-chart-card>
      <ds-chart-card title="Volume by sector" legend='[{"label":"Tech","series":1},{"label":"Energy","series":2},{"label":"Health","series":3},{"label":"Finance","series":4},{"label":"Retail","series":5}]'>
        <ds-chart type="bar" colors="category" values="88,42,55,61,37" label="Volume by sector"></ds-chart>
      </ds-chart-card>
      <div class="dense-tiles">
        <ds-metric-tile label="Fill rate" value="98.4%" delta="+0.6 pts" trend="up"></ds-metric-tile>
        <ds-metric-tile label="Avg. spread" value="0.02" delta="-12%" trend="down"></ds-metric-tile>
        <ds-metric-tile label="Venues" value="14" delta="no change"></ds-metric-tile>
      </div>
    </div>
  </div>
</ds-app>
</body>
</html>
"""

DOCUMENT = HEAD % ("Document", """<style>
  .spec-props{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:var(--space-2xs) var(--space-l);margin-left:var(--space-l);padding:var(--space-3xs) 0;}
  .spec-props__wide{grid-column:1 / -1;}
  .spec-note{margin:0 0 var(--space-2xs) var(--space-l);}
  .rail-head{margin:0 0 var(--space-2xs);text-transform:uppercase;letter-spacing:.06em;}
  .rail-links{display:flex;flex-direction:column;gap:var(--space-3xs);margin-bottom:var(--space-l);}
  .rail-comments{display:flex;flex-direction:column;gap:var(--space-base);}
  .rail-who{display:flex;align-items:center;gap:6px;margin-bottom:2px;color:var(--fg-default);}
  .rail-comments p{margin:0;}
</style>
""") + """<ds-app>
  """ + rail([{"section": "Private"}, {"label": "Spec, boxless editor", "icon": "file", "active": True}, {"label": "Meeting notes", "icon": "file"},
              {"label": "Roadmap", "icon": "file"}, {"section": "Shared"}, {"label": "Team wiki", "icon": "users"}, {"label": "Design reviews", "icon": "layers"}]) + """
  <ds-topbar slot="topbar" title="Spec, boxless editor">
    <ds-button slot="actions" variant="text" size="s" label="Share"></ds-button>
  </ds-topbar>

  <ds-doc title="Boxless editor, product spec">
    <ds-doc-toolbar slot="toolbar" items='[{"icon":"bold","label":"Bold"},{"icon":"italic","label":"Italic"},{"icon":"underline","label":"Underline"},{"divider":true},{"icon":"bullets","label":"Bulleted list"},{"icon":"quote","label":"Quote"},{"icon":"link","label":"Link"}]'></ds-doc-toolbar>
    <ds-doc-block>This document describes the <strong>boxless editing</strong> surface: a writing canvas where forms have no visible chrome. You click the text to edit it. Nothing reads as an input until you hover it.</ds-doc-block>
    <ds-doc-block kind="h2" text="Summary"></ds-doc-block>
    <ds-doc-block>We are replacing the bordered field grid on the project brief screen with a document register. Every value (owner, status, due date) is plain text inline, editable on click.</ds-doc-block>
    <ds-doc-block kind="quote"><strong>Principle.</strong> The form should disappear. If a teammate can read the page top to bottom without noticing a single control, the chrome did its job.</ds-doc-block>
    <ds-doc-block kind="h2" text="Goals"></ds-doc-block>
    <ds-doc-block kind="list" items='["Reads as a document at rest: no borders, no fills, no labels in boxes.","Hover reveals the editable region with a faint tinted pad.","Focus shows a single low-key underline; the box outline never returns.","Slash menu for inserting blocks; drag handle for re-ordering."]'></ds-doc-block>
    <ds-doc-block kind="h2" text="Project properties"></ds-doc-block>
    <p class="text-s text-subtle spec-note">These are real fields: click any value to edit. The whole row is the affordance.</p>
    <div class="spec-props">
      <ds-field bare label="Owner"><ds-input bare value="Elena Marsh" placeholder="Unassigned"></ds-input></ds-field>
      <ds-field bare label="Status"><ds-input bare value="In review" placeholder="Not started"></ds-input></ds-field>
      <ds-field bare label="Due date"><ds-input bare value="June 30, 2026" placeholder="No date"></ds-input></ds-field>
      <ds-field bare label="Priority"><ds-input bare value="High" placeholder="None"></ds-input></ds-field>
      <ds-field bare label="Description" class="spec-props__wide"><ds-textarea bare rows="3" placeholder="Add a short description" value="A boxless brief surface for product specs and meeting notes, chromeless until you reach for it."></ds-textarea></ds-field>
    </div>
    <ds-doc-block kind="placeholder"></ds-doc-block>
    <ds-doc-block kind="h2" text="Next steps"></ds-doc-block>
    <ds-doc-block>Marcus to prototype the slash menu by Thursday. Elena to spec the hover and focus tokens against every style. Review at next week's sync; see the open thread in the margin.</ds-doc-block>

    <div slot="rail">
      <p class="text-xs text-subtle rail-head">On this page</p>
      <div class="rail-links">
        <ds-link label="Summary" href="#"></ds-link>
        <ds-link label="Goals" href="#"></ds-link>
        <ds-link label="Project properties" href="#"></ds-link>
        <ds-link label="Next steps" href="#"></ds-link>
      </div>
      <p class="text-xs text-subtle rail-head">Comments</p>
      <div class="rail-comments">
        <div><div class="rail-who"><ds-avatar size="sm" initials="MV"></ds-avatar><strong>Marcus</strong></div><p>Should the underline animate in, or just appear on focus? Leaning toward instant.</p></div>
        <div><div class="rail-who"><ds-avatar size="sm" initials="EM" tone="secondary"></ds-avatar><strong>Elena</strong></div><p>Instant. Resolved on the due date row: we keep plain text, no calendar box.</p></div>
      </div>
    </div>
  </ds-doc>
</ds-app>
</body>
</html>
"""

MOBILE = HEAD % ("Mobile home", """<style>
  body{margin:0;min-height:100vh;background:var(--surface-strong);display:flex;align-items:center;justify-content:center;}
  .m-greet{padding:var(--space-base) var(--space-base) var(--space-2xs);}
  .m-greet p{margin:0;font-size:var(--text-s);color:var(--fg-muted);}
  .m-greet h1{margin:2px 0 0;font-size:var(--text-h4);font-weight:var(--w-semibold);color:var(--fg-default);}
  .m-pad{padding:0 var(--space-base);}
  .m-section{display:flex;align-items:center;justify-content:space-between;padding:var(--space-base) var(--space-base) var(--space-2xs);}
  .m-section__title{font-size:var(--text-s);font-weight:var(--w-semibold);text-transform:uppercase;letter-spacing:.05em;color:var(--fg-subtle);}
  .m-quick{display:grid;grid-template-columns:1fr 1fr;gap:var(--space-s);padding:0 var(--space-base);}
  .m-tile{display:flex;flex-direction:column;gap:var(--space-xs);}
  .m-tile__icon{display:inline-flex;align-items:center;justify-content:center;width:40px;height:40px;border-radius:var(--radius-m);background:color-mix(in srgb,var(--primary-fg-emphasis) 14%,var(--surface));color:var(--primary-fg);}
  .m-tile__label{font-size:var(--text-base);font-weight:var(--w-medium);color:var(--fg-default);}
  .m-tile__sub{font-size:var(--text-xs);color:var(--fg-subtle);}
  .m-end{height:var(--space-base);}
</style>
""") + """<ds-phone>
  <ds-appbar title="Aster" actions='[{"icon":"bell","label":"Notifications"}]'></ds-appbar>
  <div class="m-greet"><p>Good morning</p><h1>Ada Morgan</h1></div>
  <div class="m-pad">
    <ds-stat-hero label="Total balance" value="$12,840.55" delta="+4.2% this week" trend="up" spark="16,24,20,38,32,50,56" spark-fill></ds-stat-hero>
  </div>

  <div class="m-section"><span class="m-section__title">Quick actions</span></div>
  <div class="m-quick">
    <ds-card look="plain" compact><div class="m-tile"><span class="m-tile__icon"><ds-icon name="plus"></ds-icon></span><span class="m-tile__label">Add money</span><span class="m-tile__sub">Top up balance</span></div></ds-card>
    <ds-card look="plain" compact><div class="m-tile"><span class="m-tile__icon"><ds-icon name="send"></ds-icon></span><span class="m-tile__label">Send</span><span class="m-tile__sub">Pay a contact</span></div></ds-card>
    <ds-card look="plain" compact><div class="m-tile"><span class="m-tile__icon"><ds-icon name="card"></ds-icon></span><span class="m-tile__label">Cards</span><span class="m-tile__sub">Manage cards</span></div></ds-card>
    <ds-card look="plain" compact><div class="m-tile"><span class="m-tile__icon"><ds-icon name="trend"></ds-icon></span><span class="m-tile__label">Insights</span><span class="m-tile__sub">Spending trends</span></div></ds-card>
  </div>

  <div class="m-section"><span class="m-section__title">Recent activity</span><ds-button variant="tertiary" size="s" label="See all"></ds-button></div>
  <ds-mobile-list items='[{"title":"Northbank Market","sub":"Groceries, 8:12 AM","icon":"cart","meta":"-$48.20"},{"title":"Jules Rivera","sub":"Transfer received","initials":"JR","meta":"+$120.00","positive":true},{"title":"Aster Pro","sub":"Subscription, yesterday","icon":"card","meta":"-$9.99"},{"title":"Sami Khan","sub":"Split, dinner","initials":"SK","meta":"+$26.50","positive":true}]'></ds-mobile-list>

  <div class="m-section"><span class="m-section__title">Theme</span></div>
  <div class="m-pad"><ds-segmented block options="Light,Dark,Auto" value="Auto"></ds-segmented></div>
  <div class="m-end"></div>

  <ds-tabbar slot="tabbar" items='[{"label":"Home","icon":"home","active":true},{"label":"Activity","icon":"list"},{"label":"Cards","icon":"card"},{"label":"Profile","icon":"user"}]'></ds-tabbar>
</ds-phone>
</body>
</html>
"""

STORE = HEAD % ("Storefront", """<style>
  body{background:var(--surface-default);}
  /* the hero sits in a filled card: the card owns its fill and ink in every style */
  .st-hero-wrap{margin:var(--space-l) 0;}
  .st-hero{display:grid;grid-template-columns:1.2fr .8fr;align-items:center;gap:var(--space-base);padding:var(--space-base);}
  .st-hero h1{margin:var(--space-s) 0 0;font-size:clamp(2rem,4vw,var(--text-h1));font-weight:var(--w-light);line-height:1.05;letter-spacing:-.02em;}
  .st-hero p{margin:var(--space-s) 0 var(--space-l);font-size:var(--text-h5);opacity:.88;}
  .st-hero__art{display:flex;justify-content:center;}
  .st-hero__art svg{width:100%;max-width:300px;height:auto;}
  .st-values{display:grid;grid-template-columns:repeat(3,1fr);gap:var(--space-base);margin:var(--space-l) 0;}
  .st-value{display:flex;align-items:center;gap:var(--space-s);padding:var(--space-base);background:var(--surface);border:1px solid var(--border-subtle);border-radius:var(--radius-l);}
  .st-value__ico{display:flex;align-items:center;justify-content:center;flex:none;width:40px;height:40px;border-radius:var(--radius-m);background:color-mix(in srgb,var(--primary-fg-emphasis) 14%,var(--surface));color:var(--primary-fg);}
  .st-value b{display:block;font-size:var(--text-s);color:var(--fg-default);}
  .st-value span{font-size:var(--text-xs);color:var(--fg-subtle);}
  .st-head{display:flex;align-items:baseline;justify-content:space-between;margin:var(--space-l) 0 var(--space-base);}
  .st-head h2{margin:0;font-size:var(--text-h4);font-weight:var(--w-semibold);}
  .st-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:var(--space-base);margin-bottom:var(--space-2xl);}
  .st-card{display:flex;flex-direction:column;gap:6px;}
  .st-card__media{position:relative;display:flex;align-items:center;justify-content:center;aspect-ratio:5/4;margin-bottom:var(--space-xs);border-radius:var(--radius-m);background:var(--surface-default);color:var(--primary-fg);}
  .st-card__tag{position:absolute;top:var(--space-s);left:var(--space-s);}
  .st-card__name{font-weight:var(--w-semibold);color:var(--fg-default);}
  .st-card__desc{font-size:var(--text-xs);color:var(--fg-subtle);}
  .st-card__foot{display:flex;align-items:center;justify-content:space-between;margin-top:var(--space-2xs);}
  .st-card__price{font-weight:var(--w-semibold);font-variant-numeric:tabular-nums;}
  @media(max-width:860px){.st-hero,.st-values,.st-grid{grid-template-columns:1fr;}}
</style>
""") + """<ds-site>
  <ds-topbar slot="header" look="store" brand="Brand Store" search="Search the shop" cart-count="2" links='[{"label":"All","active":true},"Apparel","Gear","Home","Sale"]'></ds-topbar>

  <ds-container>
    <ds-card look="filled" class="st-hero-wrap"><section class="st-hero">
      <div>
        <ds-tag look="light" size="sm" label="New season"></ds-tag>
        <h1>The spring drop is live.</h1>
        <p>Considered goods, built to last. Free shipping over $80.</p>
        <ds-button variant="light" size="l" label="Shop the collection"></ds-button>
      </div>
      <div class="st-hero__art" aria-hidden="true">
        <svg viewBox="0 0 300 240" fill="none">
          <circle cx="160" cy="120" r="98" fill="currentColor" opacity=".08"/>
          <circle cx="160" cy="120" r="66" fill="currentColor" opacity=".10"/>
          <path d="M104 96 h112 l10 110 a10 10 0 0 1 -10 10 h-112 a10 10 0 0 1 -10 -10 Z" fill="currentColor"/>
          <path d="M126 98 c0 -22 14 -34 34 -34 s34 12 34 34" stroke="var(--secondary-400)" stroke-width="7" stroke-linecap="round"/>
          <path d="M138 144 c0 14 10 24 22 24 s22 -10 22 -24" stroke="var(--tertiary-500)" stroke-width="5" stroke-linecap="round"/>
          <circle cx="160" cy="134" r="9" fill="var(--secondary-500)"/>
          <path d="M250 70 l4 12 12 4 -12 4 -4 12 -4 -12 -12 -4 12 -4 Z" fill="currentColor" opacity=".9"/>
          <path d="M70 60 l3 8 8 3 -8 3 -3 8 -3 -8 -8 -3 8 -3 Z" fill="var(--secondary-300)"/>
        </svg>
      </div>
    </section></ds-card>

    <section class="st-values">
      <div class="st-value"><span class="st-value__ico"><ds-icon name="cart"></ds-icon></span><div><b>Free shipping</b><span>On all orders over $80</span></div></div>
      <div class="st-value"><span class="st-value__ico"><ds-icon name="reply"></ds-icon></span><div><b>60-day returns</b><span>No-questions-asked policy</span></div></div>
      <div class="st-value"><span class="st-value__ico"><ds-icon name="lock"></ds-icon></span><div><b>2-year warranty</b><span>Built to outlast the season</span></div></div>
    </section>

    <div class="st-head"><h2>Featured</h2><span class="text-s text-subtle">6 items</span></div>
    <div class="st-grid">
""" + "\n".join(
    '      <ds-card look="plain"><div class="st-card"><div class="st-card__media"><ds-icon name="%s"></ds-icon>%s</div><span class="st-card__name">%s</span>'
    '<span class="st-card__desc">%s</span><div class="st-card__foot"><span class="st-card__price">$%s</span><ds-button size="s" variant="outline" label="Add"></ds-button></div></div></ds-card>'
    % (icon, ('<ds-tag class="st-card__tag" size="xs" color="%s" label="%s"></ds-tag>' % tag) if tag else "", name, desc, price)
    for icon, name, desc, price, tag in [
        ("tag", "Heavyweight Tee", "14oz organic cotton, boxy fit.", "38", ("secondary", "Bestseller")),
        ("star", "6-Panel Cap", "Washed twill, brass clasp.", "28", None),
        ("layers", "Canvas Tote", "Roomy, structured, built to haul.", "24", ("tertiary", "New")),
        ("globe", "Insulated Bottle", "24h cold, 12h hot, 600ml.", "42", None),
        ("grid", "Ribbed Socks (3 pack)", "Cushioned heel, combed cotton.", "18", ("secondary", "Sale")),
        ("file", "Dot-Grid Notebook", "120gsm, lay-flat binding.", "16", None)]) + """
    </div>
  </ds-container>

  <ds-footer slot="footer" look="store" brand="Brand Store" legal="© 2026 Brand Store" links="Shipping,Returns,Help"></ds-footer>
</ds-site>
</body>
</html>
"""

PAGES = {
    "templates/landing.html": LANDING,
    "templates/store.html": STORE,
    "templates/app.html": APP,
    "templates/dashboard.html": DASHBOARD,
    "templates/dense.html": DENSE,
    "templates/document.html": DOCUMENT,
    "templates/form.html": FORM,
    "templates/mobile.html": MOBILE,
    "templates/login.html": LOGIN,
}

TEMPLATES = [
    {"id": "landing", "label": "Landing Page", "desc": "Site shell: marketing masthead, hero, feature cards, CTA, footer", "file": "templates/landing.html", "usesShell": "site"},
    {"id": "store", "label": "Storefront", "desc": "Site shell: store top bar with categories, search and cart, hero, product cards, one-row footer", "file": "templates/store.html", "usesShell": "site"},
    {"id": "app", "label": "App screen", "desc": "App shell: sidebar, top bar, page head, filter bar, selectable table, pagination", "file": "templates/app.html", "usesShell": "app"},
    {"id": "dashboard", "label": "Dashboard", "desc": "App shell: stat hero, bar, area and donut chart cards, KPI strip, sub navigation, task feed", "file": "templates/dashboard.html", "usesShell": "app"},
    {"id": "dense", "label": "Dense data", "desc": "App shell: KPI strip, dense toolbar, dense flat table with sparklines, grid legend, line and bar charts, metric tiles", "file": "templates/dense.html", "usesShell": "app"},
    {"id": "document", "label": "Document", "desc": "App shell: boxless document canvas, formatting toolbar, document blocks, bare fields, outline and comments rail", "file": "templates/document.html", "usesShell": "app"},
    {"id": "form", "label": "Form screen", "desc": "App shell: back link, lifecycle bar, section cards, label/value grid, form fields, alert", "file": "templates/form.html", "usesShell": "app"},
    {"id": "mobile", "label": "Mobile home", "desc": "Phone shell: app bar, stat hero with area trend, quick actions, mobile list, full-width segmented, tab bar", "file": "templates/mobile.html", "usesShell": "phone"},
    {"id": "login", "label": "Sign in", "desc": "Auth shell: notice banner, login card, site footer", "file": "templates/login.html", "usesShell": "auth"},
]

DESIGN_MD = """---
name: Template Component System
id: default
kind: component
genre: restrained institutional product UI (neutral product, Plus Jakarta Sans, pill controls)
font: Plus Jakarta Sans 300/400/500/600/700 (Google Fonts CDN)
---

# Template Component System

The template design system as **blocks you place**, not classes you retype. Every component,
pattern and shell is a folder with its own template, styles, props and examples. Pages write
`<ds-button variant="outline" label="Save">` (or `DS.html("button", {...})` from JS) and the
runtime swaps in the exact DS markup. Drift becomes a check error instead of a review comment.

Same look, tokens and class names as the document template (`editor/default-design-system`), so
the customizer's colours, roundness, type, spacing and styles apply to both kinds the same way.

## Build a page

1. In `<head>`: `<link rel="stylesheet" href="<ds>/build/ds.css">` and `<script src="<ds>/build/ds-runtime.js"></script>`.
2. Pick a shell: `ds-app` (signed-in app), `ds-site` (marketing or shop), `ds-auth` (sign-in),
   `ds-phone` (a mobile app screen).
3. Fill it with blocks from `build/CATALOG.md`. Every block lists its props, slots and when to use it.
4. Page CSS styles page classes only (layout grids, spacing between sections). It never selects a DS
   class, and blocks never get inline styles: use props.
5. Raw HTML that no block covers goes in `<ds-custom reason="why">`.

`templates/` holds nine reference pages that show the composition: landing, storefront, app,
dashboard, dense data, document, form, mobile home and sign in.

## Registers

- **Dashboard.** `ds-stat-hero` for the one headline figure, `ds-chart` inside `ds-chart-card`
  (bar, line, area, donut; the legend uses the same series colours), `ds-metric-tile` and
  `ds-kpi-strip` for the secondary figures.
- **Dense data.** `ds-table look="flat"` or `look="dense"` with `cell--num` and `cell--delta` cells,
  `ds-sparkline look="cell"` for row trends, `ds-toolbar` above the table, `ds-grid-badge` and
  `ds-grid-legend` for categorical cells and icon keys. `.tnum` locks tabular figures on any text.
- **Document.** `ds-doc` with `ds-doc-block` paragraphs, headings, lists and quotes; boxless fields
  are `ds-field bare` around `ds-input bare` or `ds-textarea bare`.
- **Mobile.** `ds-phone` with `ds-appbar` first in the screen, `ds-mobile-list` rows, a full-width
  `ds-segmented block`, and `ds-tabbar` in its tabbar slot.
- **Shop.** `ds-topbar look="store"` (categories, search, cart) and `ds-footer look="store"`.

## Principles

- **One primary action per view.** Outline for the rest, text or tertiary for low emphasis.
- **Colour carries meaning.** Brand colours (tag, badge) label things; semantic colours (status,
  alert, toast) report state. Never use a semantic colour for decoration.
- **Controls are pills, surfaces are soft squares.** Buttons, tags, tabs and switches ride the
  pill end of the radius scale; cards and inputs stay at 8 to 16px.
- **Quiet elevation.** 10 percent black shadows, used to lift overlays and section cards only.
- **Sentence case** everywhere; button labels up to four words.

## Tokens (tokens/tokens.css)

```
Ramps      --{primary|secondary|tertiary|error|success|attention|info|neutral}-{50..950}
Surfaces   --surface --surface-default --surface-medium --surface-strong --surface-inverse
Brand      --primary-surface --primary-surface-muted --primary-surface-subtle --primary-fg --primary-border
On-colour  --on-primary --on-secondary --on-tertiary
Text       --fg-default --fg-muted --fg-subtle
Type       --font --font-heading --font-mono; --text-display .. --text-xs; --w-light .. --w-semibold
Space      --space-3xs (2) .. --space-3xl (56), base 16
Radius     --radius-xs (2) .. --radius-2xl (32), --radius-pill
Shadow     --shadow-xs .. --shadow-xl, --shadow-hard
Motion     --duration-instant (70ms) .. --duration-slower (600ms); --ease-standard --ease-enter --ease-exit;
           --motion-state --motion-move --motion-enter --motion-exit --motion-enter-large --motion-exit-large
Charts     --series-1 .. --series-5, --chart-grid, --chart-axis
```

Typography utilities from `foundations/typography.css` (`.display`, `.h1` to `.h6`, `.text-s`,
`.text-muted`, `.title-page` ...) may be used on raw text elements.

## Motion

Motion is a token scale, like colour and space. A rule never writes a duration or a curve.

| Change | Write | Value |
|---|---|---|
| Hover, focus, selected, colour | `transition: <property> var(--motion-state)` | 120ms, standard |
| Something moves or resizes in place | `var(--motion-move)` | 200ms, standard |
| Something appears (menu, tooltip, toast) | `var(--motion-enter)` | 280ms, enter curve |
| Something goes away | `var(--motion-exit)` | 200ms, exit curve |
| A modal or slideout appears / goes | `var(--motion-enter-large)` / `var(--motion-exit-large)` | 400ms / 280ms |

- **The bigger the change, the longer it takes.** An exit is shorter than its enter.
- **Three curves, by role.** `--ease-standard` for what stays on screen, `--ease-enter` for what
  arrives (fast, then settles), `--ease-exit` for what leaves.
- **Enter and exit are presets, not keyframes per block.** `foundations/motion.css` defines fade,
  rise, drop, scale, slide-right and slide-left; a block names one in `component.json` (`"motion"`)
  and `DS.motion` plays it. A page plays one with `DS.motion.enter(el, "rise")`.
- **Reduced motion** is handled once, in `foundations/base.css` and `DS.motion`: every state change
  still happens, without the travel. Blocks and pages add nothing for it.
- **A style retimes the system through tokens** (claymorphism slows it and overshoots; neobrutalism
  snaps a press). A style never writes a literal duration in a rule.

## Behavior

Interaction is written once, in `services/`, and blocks call it. A page never writes focus,
Escape, outside-press or positioning code.

| Service | Does | Used by |
|---|---|---|
| `DS.overlay` | open and close a scrim: enter and exit, focus moves in, Tab stays in, Escape and the backdrop close, focus returns | scrim, modal, slideout |
| `DS.popup` | float a panel next to its button, keep it on screen, close on Escape, Tab or an outside press | menu, split button |
| `DS.focus` | the tabbable elements of a region, a focus trap, remember and restore focus | overlay, popup, tooltip |
| `DS.roving` | arrows, Home, End and type-ahead inside a list with one tab stop | menu, tabs |
| `DS.motion` | play a named enter or exit and tell the caller when it ended | overlay, popup, toast |
| `DS.toast` | show and dismiss a toast | toast |

- **Opening needs no page code.** A button with `aria-haspopup="dialog" aria-controls="<scrim id>"`
  opens that scrim; `aria-haspopup="menu" aria-controls="<menu id>"` toggles that menu. The scrim
  or menu starts with `hidden`. From JS: `DS.overlay.open(id)`, `DS.overlay.close(id)`.
- **A block that answers the keyboard says so** in `component.json` (`"keyboard"`: key, then what
  it does). The gallery prints it under the block; the build warns when a dialog, menu or tab strip
  has none.
- **A dialog with no close button** (a loading modal) ignores Escape and the backdrop.
- **`ds:close` can be cancelled** (`event.preventDefault()`), for example to keep a form with
  unsaved changes open. `event.detail.reason` is `close`, `escape`, `backdrop` or `api`.

## Styles and schemes

`themes/dark.css` is the dark scheme (`<html data-theme="dark">`). The other `themes/*.css` are the
style overlays the customizer offers; a project keeps only the style it picked, baked as its
default look. Glassmorphism and analog also carry a small runtime, which the bake moves into
`services/style.js` so it ships inside `build/ds-runtime.js`.

## Changing the design system

Edit a block's folder (`component.json`, `template.html`, `style.css`, `behavior.js`,
`examples.json`) or the tokens, then rebuild: `python3 editor/tools/ds/build_ds.py --ds-dir <ds>`.
Never hand-edit `build/`. The spec is `docs/features/component-ds-format.md`.
"""
