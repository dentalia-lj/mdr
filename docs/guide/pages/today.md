# Today

**In one sentence:** the screen you land on, listing everything waiting for you
right now and nothing else.

**Status:** Live. Checked against the code on 2026-12-15.

**Almost everything here only opens a list.** Three buttons do more: the two
under *Failed tasks*, which ask the system to try some work again, and **Send
now** under *Business Central fields*, which corrects one item in Business
Central. None of them sends anything to a supplier and none changes a document.

---

## What this is

The first screen after you log in, and the one to come back to when you have
finished something. It answers one question: what is waiting for me?

It replaced the machine's own dashboard here on 14 September 2026. That board
still exists as [System status](status.md), in the **Operator** block at the
bottom of the menu, and almost nothing on it was ever your work.

Every number on this page is counted fresh each time you open it, and every
number is the same number the screen or list behind it shows. If Today says 34
documents are waiting for review, Review lists 34. A number counts only what you
can act on: what waits for a sync or for the developer is said in words.

---

## When you use it

- First thing in the morning.
- After finishing a queue, to see what is next.
- When someone asks how coverage is doing: the sentence under the tiles is the
  figure to quote.

---

## Before you start

Nothing. Being logged in is enough.

---

## What you do

Every kind of work is one tile: a name, a number and one line. A tile is always
in the same place, and a tile at zero turns pale. There are four across on a
normal screen and two on a narrow one.

The first four open the screen where the work is done:

| Tile | What is in it | Opens |
|---|---|---|
| **Documents to review** | Documents the system found and will not publish without your decision. Shows the date the oldest one has been waiting, and the three suppliers with the most | **Start reviewing** → [Review](review.md) |
| **Missing documents** | Items it searched for and found nothing for. Shows the oldest and the three suppliers with the most | **Open the list** → [Missing documents](missing.md) |
| **Expiring certificates** | Certificates that have lapsed or are about to, one line per certificate however many documents cite it. Both windows are named on the tile: the next 30 days, and the last 180 | **See which** → [Expiry](expiry.md) |
| **Renewal emails to send** | Renewal mails the system wrote from what is expiring. It never sends them | **Open drafts** → [Renewal emails](drafts-out.md) |

The others open their list under the tiles:

| Tile | What is in it |
|---|---|
| **Links to check** | Published links that look wrong: another manufacturer's item, or a document with no confirmed manufacturer |
| **Printed, not linked** | Items whose number is printed on a published document that is not linked to them |
| **Filed, but maybe ours** | Documents On file that print a number close to one of ours |
| **Business Central fields** | Items whose link in Business Central points at another item |
| **Failed tasks** | Work that failed and that you can send again. Shown only when there is some |

Press **Show the list** to open one. Opening another closes the first; **Close**,
or the tile again, closes it. If you open a document from a list and press Back,
the list is still open. A tile with nothing to show says **Nothing waiting** and
does not open.

---

## What happens then

### Links to check

The system checks every published link against Business Central each time the
screen opens. Normally the tile says **All N published links match their
manufacturer**, which means nothing to do. Otherwise the list names each
document:

| What looks wrong | What it means | What you do |
|---|---|---|
| **N linked items belong to X in Business Central** | A published document counts for an item that BC files under a different manufacturer. A subcontractor's document on the items of a brand that lists it (Woodpecker's on Komet's ENFILL) is not counted here | Open the document. If the item is wrong, use **Remove** on it. If BC files the item under the wrong manufacturer, tell whoever keeps BC |
| **N items are linked, but the document has no confirmed manufacturer** | A published document counts for items but no manufacturer was ever confirmed for it | Open the document and tell a developer |

It cannot see a document from the right brand but the wrong maker, such as a
contract maker's certificate counted for the brand's whole range. That needs
Business Central's maker field, which the system does not read yet.

### Printed, not linked

A moment after the screen opens, this tile checks every item number a published
document prints. Until it has, it says **Checking…**. The number is the items;
the line says on how many published documents.

A published document that covers specific items prints the number of one of its
manufacturer's items, the same or close, but does not count for that item.
Usually the item reached Business Central after the document was read. The
labels say how close, as in the table under *Filed, but maybe ours* below.
**Already covered** means the item has a current document of this type.

Press **Open** and use **Add items this document covers…**: the picker lists
these items first, under **Close to a number this document prints**. Tick the
item if it is the product printed. Check the name: a number with letters at the
end can be another product. A line that is not ours stays in the list: there is
no way yet to set it aside.

**Newer document, not linked** comes first in the list when there is any: an
item printed on a newer document than its current one. The document prints the
number exactly, or with zeros in front, and would be the item's current document
of its type: an MDR document over an MDD one, then the later issue date. A
document with no issue date never counts as newer. Add the item, and the newer
document becomes its current one.

An item that is linked to the document in any way, even one a person removed or
refused, is never listed again. The list does not see the numbers on a published
document the system never read numbers from (96 text and 191 scanned documents on
14 Dec 2026), or a number the reading missed.

### Business Central fields

Staff sometimes create a new item in Business Central by copying the card of a
similar one. The copy keeps the original item's link to its documents and its
DoC and CE ticks, so Business Central says the new item is covered by documents
it may not have. The weekly sync from Business Central reads every item's link;
an item whose link points at another item is listed here, and the system writes
its own link back, with DoC and CE as "no" while it holds no documents for it.

The number counts only the rows that need you: **Refused by BC** and **Not
sent**. Rows already sent or queued are named on the line under it.

| Column | What it means |
|---|---|
| **Link in Business Central points at** | The item the link was copied from |
| **BC shows** | The DoC and CE ticks Business Central held at the sync |
| **Our values** | What the system writes: the item's own link, and DoC and CE from the documents it holds |
| **Status** | **Queued for the next push**, **Sent**, which waits for the next sync to confirm, **Refused by BC** with the code, or **Not sent** |

**Send now** sends the correction at once. A row leaves the list when the next
sync reads the item's own link back from Business Central. For a wrong value
the sync did not catch, use **Update Business Central** on the item's page.

### Filed, but maybe ours

A document is **On file** when none of the article numbers it prints is a
Business Central number of its manufacturer. It stays in the registry but counts
for no item, and no other screen lists it. This list looks again, more loosely,
and lists the documents On file that print a number the same as, or close to, a
number of the same manufacturer. It only suggests: nothing changes until you add
an item.

Each row says what was printed, the Business Central item it is close to (with
**+N more** when several items match the same way), and how close, in colour:

| Label | What it means | How sure |
|---|---|---|
| **Same number** (green) | The same number once spaces, dots and dashes are dropped: `606.20.110` and `60620110` | Very likely ours. A number that is a word, such as `S-tip`, can match by chance |
| **Prefix** (amber) | One number is the other with something in front: `0541` and `6050541`, `9331` and `UP-9331` | Probably ours: check the item name. GC's newer eight-digit numbers (`10` and six digits) are not matched this way: they only look like our six-digit ones |
| **Suffix** (purple) | One number is the other with one to three letters added at the end: `135.113-ET` and `135.113`, `613813AN` and `613813` | Check with care. Some manufacturers add letters for a market or a pack, others for a different product. Ask the manufacturer if you are not sure |
| **Leading zeros** (blue) | The numbers differ only by zeros in front: `000529397` and `529397` | Probably ours. A short number such as `017` matches many items: check carefully |

**Already covered** on a row means the item has a current document of the same
type, so nothing is missing for it. When every item on a row is already covered,
the document is often about another version of the product: leave it On file
unless you know it is the same one.

The first 12 documents show, in the order of the labels above; **See all N
documents** opens the rest in place.
Press **Open**: the document's page lists the same items above **Add items
this document covers…**, and the picker shows them first, unticked (see
[Documents](documents.md)). Adding an item publishes the document, and it leaves
the list. Rejecting it also takes it off. A row marked **no issue date** cannot
take items yet: a developer has to set the date first.

### Failed tasks

Shown only when there is something you can send again.

| Line | What it means | What you do |
|---|---|---|
| **N supplier websites took too long to answer** | A supplier's site was slow or unreachable | Press **Try the N again**. It asks once, naming the number. Usually it works |
| **N document addresses no longer work** | The page a document used to live at is gone | Press **Search again**. The system looks for where each document lives now |

These counts are only the failures that still need someone. Work you have
already sent back drops out of them and shows on the Failed screen as *trying
again* or *searching again*.

**N technical faults are waiting for the developer** is a line at the bottom of
the page: something broke that retrying will not fix. Nothing to do. **What are
they?** opens [Failed tasks](failed.md) if you want to look.

### The declarations sentence

**Declarations on file for X of Y medical-device items (Z%)** is the figure to
quote to Dentalia, and the line under it says exactly what it counts: items
Business Central marks as medical devices, and, where there are any, how many
items BC has not classified at all and so are not counted. The link opens
[Coverage gaps](coverage.md), where the **No Declaration of Conformity** count
is always the same number.

### The week's report

The line under the sentence links the latest [weekly report](reports.md) by name
(*Week 37 (7–13 Sep)*) and the one before it, plus **all reports** for the rest.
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
| **Links to check** | Published links to an item another manufacturer makes, or under a document with no confirmed manufacturer |
| **Newer document, not linked** | An item printed on a published document newer than the one it counts on, but not linked to it. In the **Printed, not linked** list |
| **Printed, not linked** | An item printed on a published document of its manufacturer, but not linked to it |
| **Filed, but maybe ours** | Documents On file, counting for no item, that print a number close to one of their manufacturer's Business Central numbers |
| **Declarations on file** | A published Declaration of Conformity, linked to the item itself. See [Coverage gaps](coverage.md) |

---

## Related

- [Your daily round](../01-daily-work.md) — the order to work these lists in
- [Review](review.md) — where most of your time goes
- [System status](status.md) — the machine's own board, for operators
- [Glossary](../glossary.md) — every word in one place
