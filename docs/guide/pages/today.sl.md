# Today

**V enem stavku:** zaslon, na katerem pristanete, in na njem vse, kar trenutno
čaka na vas, in nič drugega.

**Stanje:** Deluje. Preverjeno po kodi 15. 12. 2026.

**Skoraj vse tukaj le odpre seznam.** Več naredijo trije gumbi: dva pod *Failed
tasks*, ki sistem prosita, naj neko delo poskusi znova, in **Send now** pod
*Business Central fields*, ki popravi en artikel v Business Centralu. Nobeden ne
pošlje ničesar dobavitelju in nobeden ne spremeni dokumenta.

---

## Kaj je to

Prvi zaslon po prijavi in tisti, na katerega se vrnete, ko nekaj končate.
Odgovarja na eno vprašanje: kaj čaka name?

14. septembra 2026 je nadomestil nadzorno ploščo sistema. Ta še vedno obstaja
kot [System status](status.sl.md), v bloku **Operator** na dnu menija, in skoraj
nič na njej ni bilo kdaj vaše delo.

Vsaka številka na tej strani se prešteje znova, vsakič ko stran odprete, in
vsaka je ista številka, kot jo pokaže zaslon ali seznam za njo. Če Today pravi,
da 34 dokumentov čaka na pregled, jih Review našteje 34. Številka šteje samo
tisto, kar lahko rešite vi: kar čaka na sinhronizacijo ali na razvijalca, je
povedano z besedami.

---

## Kdaj to uporabite

- Prva stvar zjutraj.
- Ko končate eno vrsto in želite videti, kaj je naslednje.
- Ko kdo vpraša, kako gre pokritost: stavek pod ploščicami je številka za navedbo.

---

## Preden začnete

Nič. Dovolj je, da ste prijavljeni.

---

## Kaj storite

Vsaka vrsta dela je ena ploščica: ime, številka in ena vrstica. Ploščica je vedno
na istem mestu, ploščica s številom nič pa zbledi. Na običajnem zaslonu so štiri
v vrsti, na ozkem dve.

Prve štiri odprejo zaslon, kjer se delo opravi:

| Ploščica | Kaj je v njej | Odpre |
|---|---|---|
| **Documents to review** | Dokumenti, ki jih je sistem našel in jih brez vaše odločitve ne bo objavil. Pokaže datum, od kdaj čaka najstarejši, in tri dobavitelje z največ dokumenti | **Start reviewing** → [Review](review.sl.md) |
| **Missing documents** | Artikli, za katere je sistem iskal in ni našel ničesar. Pokaže najstarejšega in tri dobavitelje z največ postavkami | **Open the list** → [Missing documents](missing.sl.md) |
| **Expiring certificates** | Certifikati, ki so potekli ali bodo kmalu potekli; ena vrstica na certifikat, ne glede na to, koliko dokumentov se nanj sklicuje. Obe okni sta navedeni na ploščici: naslednjih 30 dni in zadnjih 180 | **See which** → [Expiry](expiry.sl.md) |
| **Renewal emails to send** | Dopisi za podaljšanje, ki jih je sistem napisal iz tega, kar poteka. Nikoli jih ne pošlje | **Open drafts** → [Renewal emails](drafts-out.sl.md) |

Druge odprejo svoj seznam pod ploščicami:

| Ploščica | Kaj je v njej |
|---|---|
| **Links to check** | Objavljene povezave, ki so videti napačne: artikel drugega proizvajalca ali dokument brez potrjenega proizvajalca |
| **Printed, not linked** | Artikli, katerih številka je natisnjena na objavljenem dokumentu, ki z njimi ni povezan |
| **Filed, but maybe ours** | Dokumenti On file, ki natisnejo številko, podobno eni od naših |
| **Business Central fields** | Artikli, katerih povezava v Business Centralu kaže na drug artikel |
| **Failed tasks** | Delo, ki ni uspelo in ga lahko pošljete znova. Prikazano le, ko kaj takega je |

Seznam odprete z **Show the list**. Ko odprete drugega, se prvi zapre; zaprete ga
s **Close** ali s ponovnim klikom na ploščico. Če iz seznama odprete dokument in
pritisnete Nazaj, je seznam še odprt. Ploščica, ki nima česa pokazati, pove
**Nothing waiting** in se ne odpre.

---

## Kaj se zgodi nato

### Links to check

Sistem ob vsakem odprtju zaslona preveri vse objavljene povezave glede na
Business Central. Običajno ploščica pravi **All N published links match their
manufacturer**, kar pomeni, da ni treba storiti nič. Sicer seznam imenuje vsak
dokument:

| Kaj je videti narobe | Kaj pomeni | Kaj storite |
|---|---|---|
| **N linked items belong to X in Business Central** | Objavljen dokument šteje za artikel, ki ga BC vodi pod drugim proizvajalcem. Dokument podizvajalca na artiklih znamke, ki ga našteva (Woodpeckerjev na Kometovem ENFILL), se tu ne šteje | Odprite dokument. Če je artikel napačen, na njem uporabite **Remove**. Če BC artikel vodi pod napačnim proizvajalcem, povejte tistemu, ki ureja BC |
| **N items are linked, but the document has no confirmed manufacturer** | Objavljen dokument šteje za artikle, proizvajalec zanj pa ni bil nikoli potrjen | Odprite dokument in povejte razvijalcu |

Ne vidi dokumenta prave blagovne znamke, a napačnega izdelovalca, na primer
certifikata podizvajalca, ki šteje za celoten program blagovne znamke. Za to je
potrebno polje izdelovalca v Business Centralu, ki ga sistem še ne bere.

### Printed, not linked

Trenutek po odprtju zaslona ta ploščica preveri vse številke artiklov, ki jih
natisne objavljen dokument. Dokler tega ne konča, piše **Checking…**. Številka so
artikli; vrstica pove, na koliko objavljenih dokumentih.

Objavljen dokument, ki pokriva določene artikle, natisne številko enega od
artiklov svojega proizvajalca, enako ali podobno, a za ta artikel ne šteje.
Običajno je artikel prišel v Business Central po tem, ko je bil dokument
prebran. Oznake povedo, kako podobna je številka, kot v tabeli pod *Filed, but
maybe ours* spodaj. **Already covered** pomeni, da ima artikel trenutni dokument
te vrste.

Pritisnite **Open** in uporabite **Add items this document covers…**: izbirnik
te artikle navede prve, pod **Close to a number this document prints**. Označite
artikel, če je to natisnjeni izdelek. Preverite ime: številka s črkami na koncu
je lahko drug izdelek. Vrstica, ki ni naša, ostane na seznamu: odstraniti je še
ni mogoče.

**Newer document, not linked** je na seznamu prvi, kadar kaj takega je: artikel,
natisnjen na novejšem dokumentu od svojega trenutnega. Dokument natisne številko
natanko ali z ničlami spredaj in bi bil trenutni dokument artikla te vrste:
dokument MDR pred dokumentom MDD, nato kasnejši datum izdaje. Dokument brez
datuma izdaje nikoli ne šteje za novejšega. Dodajte artikel in novejši dokument
postane njegov trenutni dokument.

Artikel, ki je z dokumentom kakorkoli povezan, tudi če ga je nekdo odstranil ali
zavrnil, se nikoli več ne navede. Seznam ne vidi številk na objavljenem
dokumentu, s katerega sistem številk nikoli ni prebral (96 dokumentov z besedilom
in 191 skeniranih 14. 12. 2026), ali številke, ki jo je branje izpustilo.

### Business Central fields

Sodelavci nov artikel v Business Centralu včasih ustvarijo tako, da kopirajo
kartico podobnega. Kopija obdrži povezavo izvirnega artikla do njegovih
dokumentov in njegovi kljukici DoC in CE, zato Business Central trdi, da nov
artikel pokrivajo dokumenti, ki jih morda nima. Tedenska sinhronizacija iz
Business Centrala prebere povezavo vsakega artikla; artikel, katerega povezava
kaže na drug artikel, je naveden tukaj, sistem pa zapiše nazaj njegovo lastno
povezavo, DoC in CE pa kot "ne", dokler zanj nima dokumentov.

Številka šteje samo vrstice, ki potrebujejo vas: **Refused by BC** in **Not
sent**. Že poslane vrstice in tiste v vrsti so navedene v vrstici pod njo.

| Stolpec | Kaj pomeni |
|---|---|
| **Link in Business Central points at** | Artikel, s katerega je bila povezava kopirana |
| **BC shows** | Kljukici DoC in CE, ki ju je imel Business Central ob sinhronizaciji |
| **Our values** | Kaj sistem zapiše: lastno povezavo artikla ter DoC in CE glede na dokumente, ki jih ima |
| **Status** | **Queued for the next push** (v vrsti), **Sent** (poslano, čaka, da naslednja sinhronizacija potrdi), **Refused by BC** s kodo (zavrnjeno) ali **Not sent** (ni poslano) |

**Send now** popravek pošlje takoj. Vrstica izgine s seznama, ko naslednja
sinhronizacija iz Business Centrala prebere lastno povezavo artikla. Za napačno
vrednost, ki je sinhronizacija ni ujela, uporabite **Update Business Central**
na strani artikla.

### Filed, but maybe ours

Dokument dobi stanje **On file**, kadar nobena od kataloških številk, ki jih
natisne, ni številka njegovega proizvajalca v Business Centralu. Ostane v
registru, a ne šteje za noben artikel, in noben drug zaslon ga ne navaja. Ta
seznam pogleda znova, ohlapneje, in navede dokumente On file, ki natisnejo
številko, enako ali podobno številki istega proizvajalca. Samo predlaga: nič se
ne spremeni, dokler ne dodate artikla.

Vsaka vrstica pove, kaj je natisnjeno, kateremu artiklu v Business Centralu je
podobno (z **+N more**, kadar se enako ujema več artiklov) in kako podobno, z
barvo:

| Oznaka | Kaj pomeni | Kako zanesljivo |
|---|---|---|
| **Same number** (zelena) | Ista številka, ko odstranimo presledke, pike in pomišljaje: `606.20.110` in `60620110` | Zelo verjetno naš. Številka, ki je beseda, na primer `S-tip`, se lahko ujame po naključju |
| **Prefix** (oranžna) | Ena številka je druga z nečim spredaj: `0541` in `6050541`, `9331` in `UP-9331` | Verjetno naš: preverite ime artikla. Novejše osemmestne številke proizvajalca GC (`10` in šest števk) se tako ne primerjajo: našim šestmestnim so podobne le na videz |
| **Suffix** (vijolična) | Ena številka je druga z eno do tremi črkami na koncu: `135.113-ET` in `135.113`, `613813AN` in `613813` | Preverite skrbno. Nekateri proizvajalci s črkami označijo trg ali pakiranje, drugi drug izdelek. Če niste prepričani, vprašajte proizvajalca |
| **Leading zeros** (modra) | Številki se razlikujeta le po ničlah spredaj: `000529397` in `529397` | Verjetno naš. Kratka številka, na primer `017`, se ujema z mnogimi artikli: preverite natančno |

Napis **already covered** v vrstici pomeni, da artikel že ima veljaven dokument
iste vrste, torej mu nič ne manjka. Kadar so pokriti vsi artikli v vrstici, se
dokument pogosto nanaša na drugo različico izdelka: pustite ga v stanju On file,
razen če veste, da gre za isti izdelek.

Prikaže se prvih 12 dokumentov, v vrstnem redu oznak zgoraj; **See all N
documents** odpre ostale na mestu. Pritisnite **Open**: stran dokumenta navede iste artikle nad **Add items
this document covers…**, izbirnik pa jih pokaže prve, neoznačene (glejte
[Documents](documents.sl.md)). Dodan artikel dokument objavi in ta izgine s
seznama. Tudi zavrnitev ga odstrani. Vrstici z oznako **no issue date** artiklov
še ni mogoče dodati: razvijalec mora najprej nastaviti datum.

### Failed tasks

Prikazano le, ko je kaj, kar lahko pošljete znova.

| Vrstica | Kaj pomeni | Kaj storite |
|---|---|---|
| **N supplier websites took too long to answer** | Stran dobavitelja je bila počasna ali nedosegljiva | Pritisnite **Try the N again**. Vpraša enkrat in navede število. Običajno uspe |
| **N document addresses no longer work** | Naslova, na katerem je dokument prej živel, ni več | Pritisnite **Search again**. Sistem poišče, kje dokument živi zdaj |

Ta števila so samo napake, ki še potrebujejo koga. Delo, ki ste ga že poslali
nazaj, izpade iz njih in se na zaslonu Failed pokaže kot *trying again* ali
*searching again*.

**N technical faults are waiting for the developer** je vrstica na dnu strani:
nekaj se je pokvarilo in ponovni poskus tega ne popravi. Storiti ni treba nič.
**What are they?** odpre [Failed tasks](failed.sl.md), če želite pogledati.

### Stavek o izjavah

**Declarations on file for X of Y medical-device items (Z%)** je številka za
navedbo Dentalii, vrstica pod njo pa pove točno, kaj šteje: artikle, ki jih
Business Central označi kot medicinske pripomočke, in, če takšni so, koliko
artiklov BC sploh ni razvrstil, zato niso šteti. Povezava odpre
[Coverage gaps](coverage.sl.md), kjer je število **No Declaration of
Conformity** vedno isto.

### Tedensko poročilo

Vrstica pod stavkom poveže zadnje [tedensko poročilo](reports.sl.md) po imenu
(*Week 37 (7–13 Sep)*) in tisto pred njim, poleg tega pa **all reports** za vsa
ostala. To je edina pot do tega zaslona iz menija.

---

## Kaj lahko gre narobe

| Kaj vidite | Kaj pomeni | Kaj storite | Dobro ali slabo |
|---|---|---|---|
| **Documents to review** iz dneva v dan narašča | Sistem najde več, kot zmorete pregledati | Namenite čas zaslonu Review. Če vas še naprej prehiteva, povejte razvijalcu: običajno je en dobavitelj spremenil način objave | Vaše delo |
| Datum najstarejšega čakajočega je star več tednov | Nekaj na dnu vrste se vsak dan preskoči | Odprite Review in delajte od najstarejšega, kar je vrstni red, v katerem so našteti | Vredno enega dopoldneva |
| **N supplier websites took too long** vsak dan, isto število | Ponovni poskus tega ne odpravlja | Nehajte pritiskati gumb in povejte razvijalcu, navedite dobavitelja | Razvijalčevo |
| Številka izjav pada | Manj vaših medicinskih pripomočkov ima izjavo | Običajno so iz Business Centrala prišli novi artikli brez papirjev. Vredno vprašanja | Slabo, ni nujno |
| **No weekly report yet** | Tedensko poročilo na tem računalniku ni teklo | Če tako ostane več kot teden dni, povejte razvijalcu | Razvijalčevo |

---

## Besede, ki jih uporablja zaslon

| Zaslon pravi | Pomeni |
|---|---|
| **Documents to review** | Vrsta Review. Isto število kot **Review** v meniju |
| **Missing documents** | Artikli, za katere je sistem iskal in ni našel ničesar. Isto število kot **Missing documents** v meniju |
| **Expiring certificates** | Certifikati, ki potekajo ali so potekli znotraj obeh navedenih oken. Isto število kot **Expiring** v meniju |
| **Renewal emails to send** | Osnutki, ki jih nihče ni označil kot *sent* ali arhiviral. Isto število kot **Renewal emails** v meniju |
| **Failed tasks** | Delo, ki ga je sistem večkrat poskusil in obupal. Glejte [Failed tasks](failed.sl.md) |
| **Links to check** | Objavljene povezave do artikla, ki ga izdeluje drug proizvajalec, ali pod dokumentom brez potrjenega proizvajalca |
| **Newer document, not linked** | Artikel, natisnjen na objavljenem dokumentu, novejšem od tistega, za katerega šteje, a z njim ni povezan. Na seznamu **Printed, not linked** |
| **Printed, not linked** | Artikel, natisnjen na objavljenem dokumentu svojega proizvajalca, a z njim ni povezan |
| **Filed, but maybe ours** | Dokumenti s stanjem On file, ki ne štejejo za noben artikel in natisnejo številko, podobno številki njihovega proizvajalca v Business Centralu |
| **Declarations on file** | Objavljena izjava o skladnosti, povezana s samim artiklom. Glejte [Coverage gaps](coverage.sl.md) |

---

## Sorodno

- [Vaš dnevni krog](../01-daily-work.sl.md) — v kakšnem vrstnem redu delati te sezname
- [Review](review.sl.md) — kjer porabite največ časa
- [System status](status.sl.md) — nadzorna plošča sistema, za operaterje
- [Glossary](../glossary.sl.md) — vse besede na enem mestu
