# Today

**In one sentence:** the screen you land on, listing everything waiting for you
right now and nothing else.

**Status:** Live. Checked against the code on 2026-09-15.

**This screen is read-only, with two exceptions**: the two buttons under
*Failed tasks*, which ask the system to try some work again. They are the only
buttons on the page, and that is deliberate: a button here means the press
changes something. Everything else is a link that just opens a list. Neither sends
anything to a supplier and neither changes a document.

---

## What this is

The first screen after you log in, and the one to come back to when you have
finished something. It answers one question: what is waiting for me?

It replaced the machine's own dashboard here on 14 September 2026. That board
still exists as [System status](status.md), in the **Operator** block at the
bottom of the menu, and almost nothing on it was ever your work.

Every number on this page is counted fresh each time you open it, and every
number is the same number the screen behind it shows. If Today says 34
documents are waiting for review, Review lists 34.

---

## When you use it

- First thing in the morning.
- After finishing a queue, to see what is next.
- When someone asks how coverage is doing: the sentence near the bottom is the
  figure to quote.

---

## Before you start

Nothing. Being logged in is enough.

---

## What you do

The four lists sit side by side at the top of the page, two across on a normal
screen and one across on a narrow window. Each has a count, one sentence saying
what it is, and one link that opens it.

| List | What is in it | Opens |
|---|---|---|
| **Documents to review** | Documents the system found and will not publish without your decision. Shows the date the oldest one has been waiting, and the three suppliers with the most | **Start reviewing** → [Review](review.md) |
| **Missing documents** | Items it searched for and found nothing for. Shows the oldest and the three suppliers with the most | **Open the list** → [Missing documents](missing.md) |
| **Expiring certificates** | Certificates that have lapsed or are about to, one line per certificate however many documents cite it. Both windows are named on the line: the next 30 days, and the last 180 | **See which** → [Expiry](expiry.md) |
| **Renewal emails to send** | Renewal mails the system wrote from what is expiring. It never sends them | **Open drafts** → [Renewal emails](drafts-out.md) |

A list with nothing in it says **Nothing waiting** and keeps its link.

---

## What happens then

### Failed tasks

Under the four lists, up to three lines about work that failed. **A line you
cannot see is a line whose count is zero** — the section disappears entirely
when nothing has failed.

| Line | What it means | What you do |
|---|---|---|
| **N supplier websites took too long to answer** | A supplier's site was slow or unreachable | Press **Try the N again**. It asks once, naming the number. Usually it works |
| **N document addresses no longer work** | The page a document used to live at is gone | Press **Search again**. The system looks for where each document lives now |
| **N technical faults are waiting for the developer** | Something broke that retrying will not fix | Nothing. **What are they?** opens [Failed tasks](failed.md) if you want to look |

These counts are only the failures that still need someone. Work you have
already sent back drops out of them and shows on the Failed screen as *trying
again* or *searching again*.

### Link checks

A moment after the screen opens, this card checks every published link against
Business Central, and every item number a published document prints. Until it
has, it says **Checking…**. Normally the card says **All N published links
match the manufacturer Business Central gives each item** and **No published
document prints the number of an item of its manufacturer without being linked
to it**, which means nothing to do. When it finds something, the heading shows
**N to look at** and the card names each document:

| Line | What it means | What you do |
|---|---|---|
| **N published links reach an item another manufacturer makes in Business Central** | A published document counts for an item that BC files under a different manufacturer. The line says which, and how many items. A subcontractor's document on the items of a brand that lists it (Woodpecker's on Komet's ENFILL) is not counted here | Open the document. If the item is wrong, use **Remove** on it. If BC files the item under the wrong manufacturer, tell whoever keeps BC |
| **N published links sit under a document with no confirmed manufacturer** | A published document counts for items but no manufacturer was ever confirmed for it | Open the document and tell a developer |
| **Newer document, not linked**: N items are printed on a newer document than their current one | A published document prints the item's number exactly, or with zeros in front, and would be the item's current document of its type: an MDR document over an MDD one, then the later issue date. A document with no issue date never counts as newer. The line names the newer document and the current one | Open the newer document and use **Add items this document covers…**: its picker lists the item first. Tick it, and the newer document becomes the item's current one |
| **Printed, not linked**: N items are printed on a published document of their manufacturer but not linked to it | A published document that covers specific items prints the number of one of its manufacturer's items, the same or close (the chips say how close, as on **Filed, but maybe ours**), but does not count for that item. Usually the item reached Business Central after the document was read. **Already covered** means the item has a current document of this type | Open the document and use **Add items this document covers…**: its picker lists these items first, under **Close to a number this document prints**. Tick the item if it is the product printed. Check the name: a number with letters at the end can be another product. A line that is not ours stays on the card: there is no way yet to set it aside |

The list of documents shows ten; **See all N documents** opens the rest. An item
that is linked to the document in any way, even one a person removed or
refused, is never listed again.

It cannot see a document from the right brand but the wrong maker, such as a
contract maker's certificate counted for the brand's whole range. That needs
Business Central's maker field, which the system does not read yet. Nor does it
see the numbers on a published document the system never read numbers from
(96 text and 191 scanned documents on 14 Dec 2026), or a number the reading
missed.

### Business Central fields

Shown only when there is something on it. Staff sometimes create a new item
in Business Central by copying the card of a similar one. The copy keeps the
original item's link to its documents and its DoC and CE ticks, so Business
Central says the new item is covered by documents it may not have. The weekly
sync from Business Central reads every item's link; an item whose link
points at another item is listed here, and the system writes its own link
back, with DoC and CE as "no" while it holds no documents for it.

| Column | What it means |
|---|---|
| **Link in Business Central points at** | The item the link was copied from |
| **BC shows** | The DoC and CE ticks Business Central held at the sync |
| **Our values** | What the system writes: the item's own link, and DoC and CE from the documents it holds |
| **Status** | **Queued for the next push**, **Sent**, which waits for the next sync to confirm, **Refused by BC** with the code, or **Not sent** |

**Send now** sends the correction at once. A row leaves the card when the next
sync reads the item's own link back from Business Central. For a wrong value
the sync did not catch, use **Update Business Central** on the item's page.

### Filed, but maybe ours

A document is **On file** when none of the article numbers it prints is a
Business Central number of its manufacturer. It stays in the registry but counts
for no item, and no other screen lists it. This card looks again, more loosely,
and lists the documents On file that print a number the same as, or close to, a
number of the same manufacturer. It only suggests: nothing changes until you add
an item. When there is nothing to suggest, the card does not show.

Each row says what was printed, the Business Central item it is close to (with
**+N more** when several items match the same way), and how close, in colour:

| Label | What it means | How sure |
|---|---|---|
| **Same number** (green) | The same number once spaces, dots and dashes are dropped: `606.20.110` and `60620110` | Very likely ours. A number that is a word, such as `S-tip`, can match by chance |
| **Prefix** (amber) | One number is the other with something in front: `0541` and `6050541`, `9331` and `UP-9331` | Probably ours: check the item name |
| **Suffix** (purple) | One number is the other with one to three letters added at the end: `135.113-ET` and `135.113`, `613813AN` and `613813` | Check with care. Some manufacturers add letters for a market or a pack, others for a different product. Ask the manufacturer if you are not sure |
| **Leading zeros** (blue) | The numbers differ only by zeros in front: `000529397` and `529397` | Probably ours. A short number such as `017` matches many items: check carefully |

**Already covered** on a row means the item has a current document of the same
type, so nothing is missing for it. When every item on a row is already covered,
the document is often about another version of the product: leave it On file
unless you know it is the same one.

The first 12 rows show, in the order of the labels above; **See all N** opens the rest in place.
Press **Open**: the document's page lists the same items above **Add items
this document covers…**, and the picker shows them first, unticked (see
[Documents](documents.md)). Adding an item publishes the document, and it leaves
the card. Rejecting it also takes it off. A row marked **no issue date** cannot
take items yet: a developer has to set the date first.

### The declarations sentence

**Declarations on file for X of Y medical-device items (Z%)** is the figure to
quote to Dentalia, and the line under it says exactly what it counts: items
Business Central marks as medical devices, and, where there are any, how many
items BC has not classified at all and so are not counted. The link opens
[Coverage gaps](coverage.md), where the **No Declaration of Conformity** count
is always the same number.

### The week's report

The last card links the latest [weekly report](reports.md) by name — *Week 37
(7–13 Sep)* — and the one before it, plus **All weekly reports** for the rest.
This is the only way into that screen from the menu.

---

## What can go wrong

| You see | It means | What to do | Good or bad |
|---|---|---|---|
| **Documents to review** climbing day after day | The system is finding more than you can clear | Spend time in Review. If it keeps outpacing you, tell a developer: usually one supplier changed how they publish | Yours to work through |
| The oldest waiting date is weeks old | Something at the bottom of the queue has been skipped every day | Open Review and work oldest first, which is the order it lists them in | Worth a morning |
| **N supplier websites took too long** every day, same number | Trying again is not fixing it | Stop pressing the button and tell a developer, naming the supplier | A developer's |
| The declarations figure falling | Fewer of your medical-device items have a declaration on file | Usually new items arrived from Business Central with no paperwork yet. Worth asking about | Bad, not urgent |
| **No weekly report yet** | The weekly report has not run on this machine | Tell a developer if it stays that way for more than a week | A developer's |

---

## Words the screen uses

| The screen says | It means |
|---|---|
| **Documents to review** | The Review queue. Same count as **Review** in the menu |
| **Missing documents** | Items searched for without finding anything. Same count as **Missing documents** in the menu |
| **Expiring certificates** | Certificates lapsing or lapsed inside the two named windows. Same count as **Expiring** in the menu |
| **Renewal emails to send** | Drafts nobody has marked *sent* or archived. Same count as **Renewal emails** in the menu |
| **Failed tasks** | Work the system tried several times and gave up on. See [Failed tasks](failed.md) |
| **Newer document, not linked** | An item printed on a published document newer than the one it counts on, but not linked to it. On the **Link checks** card |
| **Printed, not linked** | An item printed on a published document of its manufacturer, but not linked to it. On the **Link checks** card |
| **Filed, but maybe ours** | Documents On file, counting for no item, that print a number close to one of their manufacturer's Business Central numbers |
| **Declarations on file** | A published Declaration of Conformity, linked to the item itself. See [Coverage gaps](coverage.md) |

---

## Related

- [Your daily round](../01-daily-work.md) — the order to work these lists in
- [Review](review.md) — where most of your time goes
- [System status](status.md) — the machine's own board, for operators
- [Glossary](../glossary.md) — every word in one place
