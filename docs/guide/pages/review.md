# Review

**In one sentence:** this is where you decide whether a supplier document counts.

**Status:** Live. Checked against the code on 2026-09-11.

---

## Can I break anything here?

No.

- Nothing on this screen deletes a document. Ever. Every file the system has
  fetched stays on file, whatever you decide.
- **Approve** makes a document count. **Reject** means it does not count. That is
  the whole difference.
- You can only decide with a document open. A closed row has one button,
  **Open**, and nothing else.
- An approval that reaches a supplier's whole range asks you once first, and
  tells you how many items it will reach.
- Changed your mind? Open the document under **Documents** and decide again.
- Every decision is saved with your name and the time. A rejection also saves
  the reason you chose.

If a button gives you an error, nothing happened. The document is exactly as it
was. Try again, or ask a developer.

---

## What this screen is for

The system looks for supplier paperwork on its own — declarations of conformity,
certificates, instructions for use. Most of what it finds, it files by itself.

When it is not sure, it stops and puts the document here. It will not add anything
to your records until a person agrees.

So: an empty Review screen means the system is confident about everything it has
found. A full one means it needs you.

---

## The kinds of row

| What you see | What it is asking you |
|---|---|
| A **document** with an **Open** button, under its manufacturer's name | "I found this. Should it count?" |
| A **grouping suggestion** | "I think these two products are the same family. Am I right?" |
| **Links waiting for review on published documents**: an item and a document, with **Covers this item** and **Does not** | "This published document was matched to this item only weakly. Does it cover it?" |
| **Links waiting on documents that were never published** | Nothing. This list is for your information only. There is no button and nothing to decide. If a replaced document is reopened and approved again, its links matched in a trusted way are published with it |

Most days you will only touch the first kind.

---

## How to decide, in three questions

Open the PDF and ask yourself:

1. **Is this the right kind of document?** A declaration of conformity, a
   certificate, an instruction leaflet — and does it come from the supplier it
   claims to?
2. **Is it current?** Look at the dates. If you already hold a newer one for the
   same products, this one should not replace it.
3. **Does it cover the right products?** Either it names product numbers you
   recognise, or it says it covers the supplier's whole range.

Three yeses: approve. Any no: reject, or ask the supplier.

---

## Step by step

1. Click **Review** in the menu on the left.
2. The list is grouped by manufacturer. Each group starts with a line such as
   *GC 12 documents*, and the groups with the oldest waiting document come
   first. Documents nobody could put a manufacturer to come last, under
   **Manufacturer not known**. Inside a group, the oldest document is at the top.
   The number beside the title, *N waiting in all*, counts everything waiting,
   whatever you have filtered. When a reason button or a search is in force, a
   line above the list says how many of those it left, and the group counts and
   the page counter under the list count only those.
3. Each row names the document first, for example *GC · Declaration of
   Conformity (MDR)*. Under it: the file name, the date it was issued and the
   date it started waiting, then the grey sentence that says in one line why the
   system stopped. An expired document also says *expired* and the date. If some
   of the items linked to the document belong to a different supplier than the
   group it sits in, the row says so: *+1 other manufacturer among its items*.
   The row also says *filed under* and the supplier folder Dentalia kept the
   file in (the panel shows it as **Filed under**); a document that came by
   upload says *uploaded file, no folder*.
4. Press **Open** on the row (or click anywhere on it). The row opens in two
   halves. On the left is page 1 of the PDF itself; **Open full size ↗** opens
   the whole document in a new tab. On the right is what the system read from
   it: **Manufacturer** (as printed on the document), **Rules** (MDR or MDD),
   **Issued**, **Valid until** and the **Basic UDI-DI**. A date the document
   does not give reads *Not stated*.
5. Above the buttons, the panel says what approving will do: *Approving
   publishes it for these N items. It answers for an item only where it is
   the current one of its type (MDR first, then the newest date).*, followed by each item's number and name (the
   first ten; press **+ K more** for the rest) and how they were matched. An
   item that already has a newer document of the same type keeps that one; this
   document is kept as its history. For a document that covers a supplier's
   whole range it reads *Approving makes it count for all N ⟨supplier⟩ items*,
   or *…for the one ⟨supplier⟩ item* where the supplier has a single device
   item.
6. Compare the PDF with the facts beside it: the type of document, the dates,
   the items.
7. Press one button:

| Button | What it does |
|---|---|
| **Approve for these N items** (**Approve for this item** when there is one) | The document counts from now on, for exactly the items listed above the button. It appears under Documents, and each of those items now shows it |
| **Approve** | The same, where the approval reaches no item yet. The panel says why: nothing links the document to an item, or it is linked only by a weak match (see below) |
| **Reject…** | Asks why first. Pick one of the six reasons below, add a note if it helps, then press **Reject**. The document does not count. It stays on file, marked rejected, and can be reopened. Your name and the reason are recorded, and the reason shows on [Decisions](decisions.md). The system will keep looking for a better one. **Cancel** closes the reasons and changes nothing |
| **Correct a fact first** | Opens the fields for the rules, the dates and the certificate number. The document type is not here: change it with **Change type...**, which shows what the change does first. Change only what is wrong on the document; your corrections are saved when you approve. A document that states no issue date reads "Not stated. Enter it before approving." and cannot be approved until you enter the date here. A date the calendar has not got, such as 31.04, is refused before anything is sent: *The Issued date is not a real date (31.04 is not).* Correct it and approve again. On a whole-range document it offers the issue date only |
| **Approve for all N items** | Only appears when the document covers a supplier's whole range instead of named products. Choose the supplier from the list first, then press it. The list offers **every** supplier in the catalogue. Pressing it does not approve yet: the screen asks *Approve for all N ⟨supplier⟩ items?* and says what that means. Press **Yes, approve for N items** to go ahead, or **Cancel** to change nothing. If N is 0, it means every product we hold from that supplier has a blank device class in Business Central — approving still records the supplier, and the products attach themselves once someone fills that class in |

8. The counter at the top of the screen (*N waiting in all*) goes down by one.
   Move to the next row.

### When the panel says the items will not count yet

Some items are linked to a document only by a weak match: where the file was
found, a similar product name, or an article number with no manufacturer
confirmed. Approving the document does not make it count for those items. The
panel lists them apart and says *Approving publishes it, but it will not count
for any item yet* (or *It is also linked to N more items…* when some items do
count). After you approve, each of those items waits under **Links waiting for review on
published documents**, further down the Review screen: press **Covers this
item** or **Does not** for each one.

### When you do not know whose document it is

A document with no manufacturer shows **Find manufacturer and items** under
*Why it needs you*. Press it and the system reads the first pages of the
document and looks for our items in it. Reading takes a few seconds, up to
under a minute; the panel says *Reading the document* and you can open other
documents meanwhile.

The answer is one of three:

- **Looks like X: n of our items.** Each item shows its number and name, the
  words quoted from the document, and how sure the system is: *Article number
  printed* (the document prints our number), *Named* (it names the product and
  size) or *Described* (it describes the kind of product only). If the items
  belong to several manufacturers, each gets its own group. *read from a scan*
  next to a quote means the document is a scan, so the quote could not be
  checked against its text: open the PDF and find it yourself.
- **Nothing in our catalogue looks like it.** **Reject: not one of our items**
  opens the usual Reject form with that reason and the note *Reading the
  document found nothing in our catalogue.* filled in. You can change the note.
  You still press **Reject**.
- **We cannot tell which items.** The document names a product group, not
  products. If it points to one manufacturer, **Choose X below** fills the
  manufacturer choice already on the panel. Whether the document covers the
  whole range stays your decision.

Under a found answer, **Check these items** (or **Check this item**) opens the
item picker on that manufacturer, with nothing ticked. Tick what the quotes
support and press **Done**. A group whose manufacturer we do not hold yet
(only a BC code) has no such button. When you press **Approve**, the manufacturer is
recorded and the ticked items are linked. For a document filed as covering a
manufacturer's whole range, **Change to specific items** opens *Change type*
with *specific items* chosen; you confirm there, and the same answer is waiting
when the row comes back.

Nothing is linked until you approve. The answer is only help for your own
check. **Read again** asks for a new reading. If it says *We could not read this
document.* (the file is missing or will not open, or the reading came back
unusable), press **Read again**; if it still fails, decide by hand.

### Choosing the items a document covers

Some documents, often instructions for use, name no article numbers, so nothing
links them to an item. Open the row and press **Find items this document
covers…**.

- The manufacturer is locked to the document's. If the document has none
  confirmed, choose it first; only its items can be found. The list shows the
  Business Central name next to the legal one where they differ.
- The search starts with a word from the file name. Type an item number or a
  word from the name. A number lists the items whose number contains it, and
  below them the 10 numbers before and after it, which are often the same
  family: check each one. A word finds close spellings too ("varibase",
  "emax" for E.MAX). At most 200 items are listed; if more match, use a
  narrower word.
- **Similar** on any row lists the manufacturer's items with names like it. A
  published document of the same manufacturer, offered under the search box,
  lists the items it covers.
- Tick items one by one, or **Tick all** in a catalogue group. Nothing is ticked
  for you. An item refused earlier for this document shows **Refused earlier**. You
  can tick it on purpose, one at a time, which reverses the refusal when you
  approve. **Tick all** skips it.
- Each row shows whether Business Central marks the item as a medical device,
  which documents it already has (DoC, CE, IFU, ISO), and its newest document of
  this type with its date.
- **Done** closes the picker and the panel lists what approving will make the
  document count for. **Cancel** keeps what you had before.

Nothing is linked until you approve. Each ticked item then becomes a confirmed
link under your name. An item that already has a document of the same type
keeps it; the new one is added beside it.

### Taking a wrong item off

In the list *Approving publishes it for…*, each item the system matched has
**Remove**. The item moves to *Will not count*, and **Undo** brings it back.
Nothing is saved until you approve. Each one is then recorded as not covered,
and a later re-read of the document will not link it again. Use it when a
document prints another product's number, for example in an ordering table.

### Changing what kind of document it is

Sometimes the system read the document wrongly: a declaration filed as a
certificate, say. Under the facts on the right, above the buttons, press
**Change type...** (a small outlined button on a line of its own). It is on every
document waiting on Review, and a short line beside it says when to use it.

1. A small form opens, filled in with what the document is now: **Type**,
   **Rules** and **What it covers** (*specific items* or *whole range*). Change
   what is wrong. When you change **Type**, **What it covers** moves to what
   that type usually covers: declarations and instructions cover specific items,
   certificates (EC, ISO) the whole range. You can still change it back.
2. Press **Check what changes**. Nothing is saved yet. Under the form the screen
   lists every consequence, and only the ones that apply:
   - the type, the rules and what it covers, each as *before → after*, or
     *(unchanged)*;
   - *N items now linked will be taken off: …* (the first ten are named);
   - declarations that cite this document as their certificate and will no
     longer;
   - for a certificate, the declarations that will point to it; or *No
     declaration on file cites certificate ⟨number⟩ yet.* when none does; or
     *No declaration can point to it until a certificate number is entered.*
     when it has no number;
   - what happens to the certificate number and the expiry date. They stay as
     they are; correct them under **Correct a fact first** when you approve if
     they are wrong;
   - the last line: *It stays on Review. Nothing is published. You approve it
     next, in the specific items panel.* (or *whole range*).
3. Tick the box, *I have checked the document: it is a ⟨type⟩, for ⟨what it
   covers⟩.* The button **Yes, change the type** stays grey until you do.
   **Cancel** changes nothing.
4. Press **Yes, change the type**. The row is replaced by *The type change for
   this document is recorded. It comes back on Review in the specific items
   panel within a minute, and you approve it there. Nothing is published.*

The document does not leave Review and nothing counts because of the change.
After a minute it is back, in the panel that matches what it covers now, with
a line *Type changed by ⟨your name⟩ on ⟨date⟩.* in its reason. Then decide as
usual: approve or reject. Every type change is saved with your name and the
time. A later re-read of the document never changes what you set for **What it
covers**, and never links items to it. For a document that covers specific
items, add them yourself: here with **Find items this document covers…**, and
once it is published from **Documents** with **Add items this document
covers…**. A whole-range document whose type you changed counts for the items
it was approved for and no more: an item added to the catalogue later does not
join it, and items cannot be added to it by hand. Tell a developer when such a
certificate needs to cover a new item.

**A published document.** **Change type...** appears only on documents waiting
on Review. A published or replaced document has to leave first: reject it, then
open it again from **Documents** with **Reopen this document**. It comes back to
Review, and there you can change its type.

### A document from a subcontractor

Some products sold under a brand are made by another company, a
*subcontractor*: Komet's Procodile points are made by Sure Dent, its ENFILL and
ENPACK by Woodpecker. The brand's playbook lists them. A document a
subcontractor printed is never published by itself and never covers the
brand's whole range. It waits here, and **Why it needs you** says what to do:

- **A certificate:** *"Sure Dent Corporation is a known subcontractor of KOMET.
  A subcontractor's certificate cannot cover all of KOMET. Change type to
  specific items, then tick the items Sure Dent Corporation makes."* The
  **Approve for all ... items** button is not offered. Press **Change type...**,
  set *What it covers* to *specific items*, confirm, then tick the items in the
  picker (it opens on the brand) and press **Approve**.
- **A declaration:** *"Sure Dent Corporation is a known subcontractor of KOMET.
  Check the ticked items and approve."* The items whose article numbers the
  declaration prints are already ticked. Untick any that are wrong, tick any
  it names by product name only, and press **Approve**: only the ticked items
  are published.

The picker opens on the brand even when the document has no manufacturer of
its own yet, and says why: *"Sure Dent Corporation, named on the document, is
a known subcontractor of KOMET. Only KOMET's items can be found."* **Change**
offers the full list of manufacturers.

Woodpecker, Shofu and Becht are also brands of their own. Their documents are
treated as a subcontractor's only when they were found for Komet. A Shofu
certificate found for Shofu covers Shofu's items as before.

### Showing one kind of reason at a time

The buttons above the list show the documents waiting for one kind of reason.
**All reasons** shows everything again.

| Button | Shows the documents where |
|---|---|
| **Which items is unclear** | The system could not settle which of your items the document covers. This includes the documents whose grey sentence begins *Read without problems* |
| **Manufacturer unclear** | The system could not confirm whose document it is |
| **Covers a whole range** | The document covers everything a supplier makes |
| **Expired** | The *Valid until* date has passed |
| **Other** | Anything else: the kind of document, its dates, a certificate we do not hold |

A document with two messages can appear under two buttons. **Expired** is a
date and not a message, so it crosses all the others: an expired document is
under **Expired** as well as under the button its message belongs to, a
whole-range document included. A search in the box above keeps the button you
chose, and the button keeps your search.

### The six reasons for a rejection

| Reason | Use it when |
|---|---|
| **Wrong manufacturer** | The document comes from a different company than the row says |
| **Not one of our items** | It is a genuine document, but for products we do not stock |
| **Not a compliance document** | It is a brochure, a price list, a safety data sheet or anything else that is not a declaration, a certificate or instructions |
| **Out of date** | A newer version of it exists, or is already on file |
| **Duplicate of another document** | The same document is already on file |
| **Other** | None of the above. Say what in the note |

The note is optional and can be up to 500 characters long. Whatever you write
is saved next to the reason, for example *Out of date: newer 2025 version exists*.

---

## The messages you will see, and what to do

The grey sentence on each row is the system telling you why it stopped. There are
thirteen of them. They fall into three groups.

### Usually fine — read the PDF, then approve

| The screen says | What that means | What to do |
|---|---|---|
| *The document does not say which items it covers.* | Nothing on the page names a product number | Very common for range-wide declarations. Use **Approve for all N items** and pick the supplier |
| *This document names a certificate we do not have on file yet.* | It refers to a certificate we are not holding | Approve the document if it is sound. Chase the missing certificate separately |
| *This does not look like a medical device document, so it was held back from automatic filing.* | No MDR or MDD citation, and not a quality certificate — it may be a machinery, cosmetics or electrical declaration | Open the PDF. If it really is about a device, approve it; if not, file it so it stops appearing here |
| *The article numbers point at more than one group of items.* | One document covers products we keep in separate families | Approve if it genuinely covers them all |

### Look at the PDF carefully first

| The screen says | What that means | What to do |
|---|---|---|
| *We could not confirm which manufacturer issued this.* | The name on the document matches nothing in Business Central | Normal for a new supplier. Choose the right one from the list — it holds every supplier we know, so type into the box above it to narrow it — then approve. The list names each supplier by its legal name; where Business Central calls it something else, that name follows, e.g. *Chemichl AG · BC: JENSEN, MIYO*, and typing either name finds it. If the supplier is not in the list at all, add it under **Manufacturers** first |
| *Matched to your catalogue by article number alone.* | The product number matched, but the supplier was never confirmed | A product number on its own is not enough. Confirm the supplier before approving |
| *The expiry date is not written as an expiry anywhere on the page…* | A date was read as an expiry date, but the page never labels it one | Check the PDF. It may be a signing or issue date |
| *We cannot tell whether this is newer or older than the document on file.* | One of the two documents has no usable date | Compare the two PDFs yourself and decide |
| *This carries the same date as the document already on file for these items, so nothing says which one is current.* | Two documents for the same products carry the same issue date, usually two revisions signed on one day | Open both PDFs. Keep the later revision and reject the other; if both are genuinely needed, tell a developer |
| *The article numbers in the document do not match this group's items.* | The product numbers on the page belong to a different family | Do not approve without checking. It may have been filed against the wrong products |
| *The document lists article numbers, but we could not tie them to your catalogue.* | Product numbers were found, none of them ours | Check whether these are products you actually stock |
| *The article numbers belong to more than one manufacturer.* | The product numbers on the page span two suppliers | Unusual. Read the PDF before deciding |
| *Made by a subcontractor of the brand, so nothing was published by itself* | The company printed on the document makes some of the brand's products, for example Sure Dent for Komet. Its document never counts as the brand's own | Follow the sentence under **Why it needs you** (see *A document from a subcontractor* above) |
| *Printed by another company than the brand it was found for, so it was not bound to that brand's whole range* | The document was found for one brand, but another company we know issued it | Open the PDF. If it covers specific products, use **Change type...** and tick them; if it belongs to another brand, reject it as *Wrong manufacturer* |

### Usually reject

| The screen says | What that means | What to do |
|---|---|---|
| *This is older than the document already on file for these items.* | Its date is earlier than the one you already hold | Reject with the reason **Out of date**, unless you know the one on file is wrong. If this keeps happening, the source we are pulling from is stale — tell a developer |
| *Older than the document already on file for every item it names.* | This document is an older version of what is already on file. Approving keeps it as history; it does not replace the current one for any item | Reject it if it is only an old copy |
| *The dates on this document do not look right.* | A date is impossible, or wildly out of range | Usually a badly scanned page. Do not approve without reading it. A printed day past the end of its month (*April 31st, 2020*) is not flagged: it is recorded as the month's last day, 30 April 2020, and the evidence keeps what was printed |

### When a button refuses

A refusal means nothing happened. Each ends with *Nothing was changed.*

| The screen says | What that means | What to do |
|---|---|---|
| *A reading of this document is in progress, or another decision on it is waiting to apply. Try again later.* | The system is re-reading the document, or a decision on it has not been applied yet | Wait a minute and press again |
| *This document changed after you checked it. Reload the page and check again.* | Someone, or the system, changed the document after **Check what changes** showed its list | Reload the page, press **Change type...** again and read the new list |
| *This document is no longer on Review. Reload the page to see where it stands.* | It was decided or moved while your screen was open | Reload the page |
| *Nothing to change.* | The type, rules and what it covers are the ones it already has | Change one of them, or press **Cancel** |
| *This document is part of a chain of versions, so its type cannot be changed here.* | It has been replaced by, or replaces, another document | Tell a developer |
| *This document already counts for an item, so its type cannot be changed here. Ask the person who looks after the system.* | A link is already published | Tell a developer |
| *Tick the box to confirm.* | **Yes, change the type** was pressed without the tick | Tick the box, then press it again |
| *A change of type is waiting for this document. Wait for it to apply, then decide.* | You pressed **Approve** or **Reject**, or approved for all items, while a type change you confirmed is still being applied | Wait for the row to come back on Review (within a minute), then decide |
| *This document names specific items, so it cannot be approved for a whole manufacturer. Reload the page to see where it stands.* | You pressed **Approve for all N items** on a document that covers specific items, usually because its type was changed after the page opened | Reload the page. Use **Approve for these N items** |

---

## Words the screen uses

Some parts of this screen still show the words the system uses internally. Every
other screen says the word in the third column, and the
[glossary](../glossary.md#words-on-the-screen) carries both.

| The screen says | It means | Elsewhere |
|---|---|---|
| **Production** | Counts. Visible everywhere | **Published** |
| **Staged** | Waiting for a person. Does not count yet | **Waiting for review** |
| **Rejected** | Decided against. Kept on file, does not count | **Rejected** |
| **Superseded** | Filed behind a newer document. Kept, and it counts for an item only where no newer document of the same type covers that item | **Replaced** |
| **Filed** | A genuine document from a known supplier that covers none of the items you stock | **On file** |
| **Match basis** (e.g. *name-family*) | How the system matched a document to an item. Some ways of matching are trusted enough to publish on their own; others always need a person | **How it was matched** |
| **A link** | The connection between one document and one item. A document can have many | |
| **A group** | Items we treat as one family, because one document usually covers all of them | |
| **C5**, **C17** and similar codes | Internal rule numbers. Ignore them | |
| **Confidence**, under **Technical details** | Confidence is the model's own number and is not calibrated. Where two reads agreed on a value, each at least 0.70 sure, it combines the two. It is 1.0 for a regulation that the citation printed on the document proves | |

---

## What happens after you approve

- The document appears under **Documents** and counts towards your coverage figures.
- Every item listed above the button you pressed now shows it. Items linked
  only by a weak match wait under **Links waiting for review on published documents** for
  their own **Covers this item** or **Does not**.
- Approving never retires another document. Each item shows the document that
  answers for it: for each type of document, the newest one wins, and a
  document under MDR comes before one under MDD. An older document stays
  attached to the item as history. It is kept, not deleted, so you can still see
  it, and an auditor can still be shown it.
- Every fact the system read off the page — the type, the dates, the certificate
  number, the product numbers — is stored together with the page it was read from.
  If an auditor asks where a date came from, you can show them.

---

## Where to go next

- [Missing documents](missing.md) — the second queue in your daily round: the items the
  system searched for and found nothing for
- [Failed](failed.md) — the third
- [Manual](manual.md) — the same work as an operator sees it
- [Documents](documents.md) — everything you have approved
- [Manufacturers](manufacturers.md) — add a supplier before binding a document to it
- [Expiry](expiry.md) — what happens as a document nears its end date
- [Glossary](../glossary.md) — every word in one place
