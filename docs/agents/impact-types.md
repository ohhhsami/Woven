# Impact types - what kind of change this is, and what it makes someone check

A change to what a product keeps or lets a person do rarely stops at the
screen the request names. Each kind of change below comes with the places and
duties it reaches. Impact QA (`impact-qa.md`) and Triage mode walk this whole
list for every change; the person reading the result sees only the part that
applies.

Never use em dashes anywhere you write.

## How to use it

1. **Walk every type, quietly.** For each change, go down the whole list and
   ask of each type: is this change one of these? Most changes are one to
   three types. Each type also covers its reverse: removing a detail is the
   reverse of a new detail, several back to one is the reverse of one becomes
   several. The walk is your own work: never list it, and never name a type
   that does not apply.
2. **Read the data, not only the words.** A request names the step it wants
   ("let a person add a second address") and not the duties that come with it.
   Compare what the product keeps before and after: the version history of
   `data.js`, the entities and the stored keys for a change already made, or
   what the product would have to keep for a request not built yet. These
   signals point to a type the request does not name:
   - a single value becomes a list: One becomes several
   - a new list or map keyed by an existing item's id: A link gets its own details, or One becomes several
   - a lookup key gains a second part: A link gets its own details, or What makes it unique
   - a value gains a start or end date: Valid from a date
   - a new status or stage value: A new status or stage
   - a field gains or loses "required": Required becomes optional
   - a stored value becomes calculated, or the reverse: Worked out or typed in
   - entries added to or taken from a list, a dropdown, a menu or the
     navigation, or their order changes: The order of a list
3. **Run every check of each type that applies.** Mark each check:
   - `covered`: the product already does it, and you looked at the screen or
     code that does it;
   - `gap`: a person can reach this situation, and nobody built or decided
     what happens;
   - `n/a`: it cannot happen here, with the reason. A prototype is a mock, so
     a check whose place the product does not have (no export, no second
     role, no audit log) is `n/a`, not a gap.

   A check with no mark is not done.
4. **Show only what applies.** The types that apply, by their name below,
   and the checks marked `gap`. Covered checks go in one short "checked, no
   change" line. Types that do not apply and `n/a` checks are never shown.

**One becomes several** and **A link gets its own details** slip most often:
the request names only the add step, and edit and remove become new duties
nobody asked for.

The checks below use words like record and field. In a report for a person
who is not technical (Triage), say each one as what a person sees: the
screen, the list, the button, the message.

## Core types

| Type | Example | What to check |
|---|---|---|
| Wording or value | Rename a button label | Every place that shows the text |
| Add or remove one item | Add an item to a list | Add, remove, where it lands in the list's order, the empty state, the count |
| New detail on an existing item | A product gets a "Weight" field | The create form, the edit form, the read-only view, the list column, the review step, existing records that have no value yet |
| One becomes several | A user has one address, then several | Each place that reads "the one" value, how to show many, remove one of many, the most allowed, the none case, which one is the main one |
| A link gets its own details | "User is in group" becomes "user is in group with a role" | Every action on the link itself: change it after create, remove one part vs remove all, and each other place that reads the link (counts, lists, guards) |
| A new kind of item | Add "Suppliers" to a system | Add, view, edit and delete; navigation; who can see it; the empty state |
| A new rule | An order needs a minimum value | Each place the value is entered or imported, the error message, existing records that break the rule |
| A new status or stage | A new "On hold" status | Each list, filter, button and report that depends on the status, and every way in and out of it |

## Shape of the data

| Type | Example | What to check |
|---|---|---|
| Many on both sides | Products and categories, each side has many of the other | Edit from both sides, links left behind when one side is deleted, the same pair twice |
| Required becomes optional | A field goes from required to optional, or the reverse | How "no value" shows, filters and sorts on empty values, old records with no value |
| What makes it unique | Email becomes the unique key in place of a username | Duplicate checks, merging duplicates, lookups and links that used the old key |
| One splits, or two merge | "Name" splits into "First name" and "Last name" | Every reader of the old field, search, sort, export, moving the old data |
| Kinds with different details | A payment is a card or a bank transfer, and each has different fields | Fields that show by kind, a change of kind after create, lists that mix kinds |
| The order of a list | A country dropdown shows two countries first, then the rest A to Z | Which kind of order it is (set by hand, one rule, or some first and then a rule), where a new entry lands, ties, entries with no value, whether the first ones show again lower down, the same order everywhere the list shows (a dropdown, a menu, the navigation), a reorder control when it is set by hand, what happens to the order when an entry is removed |

## Time and history

| Type | Example | What to check |
|---|---|---|
| Valid from a date | A price is valid from a date | The "as of" read, overlapping periods, gaps between periods, future vs current |
| Keeps old versions | Edits must keep the old version | The version list, compare, restore, which version other records point to |
| Worked out or typed in | A total becomes calculated, or a calculated value can now be overridden | Where the override shows, what happens when the inputs change, how a value that is out of date shows |

## Spread and side effects

| Type | Example | What to check |
|---|---|---|
| Removing something in use | Deleting a customer with open orders | The "in use" guard, remove everything vs block, the warning message |
| Totals and reports | A new field must appear in totals | Dashboards, counts, reports, exports, search, filters |
| Acting on many at once | An action that worked on one record now works on a selection | Selection, some succeed and some fail, confirmation, undo |
| Side effects | A change must send a notification or write an audit entry | The notification, the audit log, emails, connected systems |
| Import and export | A new field exists | Import mapping, export columns, what other systems receive |

## People and access

| Type | Example | What to check |
|---|---|---|
| Who can see or change it | A field becomes editable by one role only | Each role's view of the same screen, read-only states |
| Another person's view | An admin change shows in the end user's view | The other role's screens, wording that fits that audience |
| Two people at once | Two people can edit the same record | The conflict message, last save wins vs a lock, views that are out of date |
| Undo | An action that could not be undone now can be, or the opposite | Undo, how strong the confirmation is, what undo brings back |
