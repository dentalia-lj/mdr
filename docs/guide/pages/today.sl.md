# Today

**V enem stavku:** zaslon, na katerem pristanete, in na njem vse, kar trenutno
čaka na vas, in nič drugega.

**Stanje:** Deluje. Preverjeno po kodi 15. 9. 2026.

**Ta zaslon je samo za branje, z dvema izjemama**: gumba pod *Failed tasks*, ki
sistem prosita, naj neko delo poskusi znova. Nobeden ne pošlje ničesar
dobavitelju in nobeden ne spremeni dokumenta. To sta edina gumba na strani, in
to namenoma: gumb tukaj pomeni, da pritisk nekaj spremeni. Vse drugo je
povezava, ki le odpre seznam.

---

## Kaj je to

Prvi zaslon po prijavi in tisti, na katerega se vrnete, ko nekaj končate.
Odgovarja na eno vprašanje: kaj čaka name?

14. septembra 2026 je nadomestil nadzorno ploščo sistema. Ta še vedno obstaja
kot [System status](status.sl.md), v bloku **Operator** na dnu menija, in skoraj
nič na njej ni bilo kdaj vaše delo.

Vsaka številka na tej strani se prešteje znova, vsakič ko stran odprete, in
vsaka je ista številka, kot jo pokaže zaslon za njo. Če Today pravi, da 34
dokumentov čaka na pregled, jih Review našteje 34.

---

## Kdaj to uporabite

- Prva stvar zjutraj.
- Ko končate eno vrsto in želite videti, kaj je naslednje.
- Ko kdo vpraša, kako gre pokritost: stavek pri dnu je številka za navedbo.

---

## Preden začnete

Nič. Dovolj je, da ste prijavljeni.

---

## Kaj storite

Štirje seznami so na vrhu strani drug ob drugem, na običajnem zaslonu dva v
vrsti, na ozkem oknu pa eden. Vsak ima število, en stavek, kaj to je, in eno
povezavo, ki ga odpre.

| Seznam | Kaj je v njem | Odpre |
|---|---|---|
| **Documents to review** | Dokumenti, ki jih je sistem našel in jih brez vaše odločitve ne bo objavil. Pokaže datum, od kdaj čaka najstarejši, in tri dobavitelje z največ dokumenti | **Start reviewing** → [Review](review.sl.md) |
| **Missing documents** | Artikli, za katere je sistem iskal in ni našel ničesar. Pokaže najstarejšega in tri dobavitelje z največ postavkami | **Open the list** → [Missing documents](missing.sl.md) |
| **Expiring certificates** | Certifikati, ki so potekli ali bodo kmalu potekli; ena vrstica na certifikat, ne glede na to, koliko dokumentov se nanj sklicuje. Obe okni sta navedeni v vrstici: naslednjih 30 dni in zadnjih 180 | **See which** → [Expiry](expiry.sl.md) |
| **Renewal emails to send** | Dopisi za podaljšanje, ki jih je sistem napisal iz tega, kar poteka. Nikoli jih ne pošlje | **Open drafts** → [Renewal emails](drafts-out.sl.md) |

Seznam, na katerem ni ničesar, pove **Nothing waiting** in obdrži svojo povezavo.

---

## Kaj se zgodi nato

### Failed tasks

Pod štirimi seznami so do tri vrstice o delu, ki ni uspelo. **Vrstica, ki je ne
vidite, je vrstica s številom nič** — celoten razdelek izgine, ko ni nič
spodletelo.

| Vrstica | Kaj pomeni | Kaj storite |
|---|---|---|
| **N supplier websites took too long to answer** | Stran dobavitelja je bila počasna ali nedosegljiva | Pritisnite **Try the N again**. Vpraša enkrat in navede število. Običajno uspe |
| **N document addresses no longer work** | Naslova, na katerem je dokument prej živel, ni več | Pritisnite **Search again**. Sistem poišče, kje dokument živi zdaj |
| **N technical faults are waiting for the developer** | Nekaj se je pokvarilo in ponovni poskus tega ne popravi | Nič. **What are they?** odpre [Failed tasks](failed.sl.md), če želite pogledati |

Ta števila so samo napake, ki še potrebujejo koga. Delo, ki ste ga že poslali
nazaj, izpade iz njih in se na zaslonu Failed pokaže kot *trying again* ali
*searching again*.

### Link checks

Trenutek po odprtju zaslona ta kartica preveri vse objavljene povezave glede na
Business Central in vse številke artiklov, ki jih natisne objavljen dokument.
Dokler tega ne konča, piše **Checking…**. Običajno kartica pravi **All N
published links match the manufacturer Business Central gives each item** in
**No published document prints the number of an item of its manufacturer
without being linked to it**, kar pomeni, da ni treba storiti nič. Ko kaj najde,
naslov pokaže **N to look at**, kartica pa imenuje vsak dokument:

| Vrstica | Kaj pomeni | Kaj storite |
|---|---|---|
| **N published links reach an item another manufacturer makes in Business Central** | Objavljen dokument šteje za artikel, ki ga BC vodi pod drugim proizvajalcem. Vrstica pove, katerim in koliko artiklov. Dokument podizvajalca na artiklih znamke, ki ga našteva (Woodpeckerjev na Kometovem ENFILL), se tu ne šteje | Odprite dokument. Če je artikel napačen, na njem uporabite **Remove**. Če BC artikel vodi pod napačnim proizvajalcem, povejte tistemu, ki ureja BC |
| **N published links sit under a document with no confirmed manufacturer** | Objavljen dokument šteje za artikle, proizvajalec zanj pa ni bil nikoli potrjen | Odprite dokument in povejte razvijalcu |
| **Newer document, not linked**: N artiklov je natisnjenih na novejšem dokumentu od trenutnega | Objavljen dokument natisne številko artikla natanko ali z ničlami spredaj in bi bil trenutni dokument artikla te vrste: dokument MDR pred dokumentom MDD, nato kasnejši datum izdaje. Dokument brez datuma izdaje nikoli ne šteje za novejšega. Vrstica imenuje novejši in trenutni dokument | Odprite novejši dokument in uporabite **Add items this document covers…**: izbirnik artikel navede prvega. Označite ga in novejši dokument postane trenutni dokument artikla |
| **Printed, not linked**: N artiklov je natisnjenih na objavljenem dokumentu njihovega proizvajalca, a z njim niso povezani | Objavljen dokument, ki pokriva določene artikle, natisne številko enega od artiklov svojega proizvajalca, enako ali podobno (oznake povedo, kako podobno, kot pri **Filed, but maybe ours**), a za ta artikel ne šteje. Običajno je artikel prišel v Business Central po tem, ko je bil dokument prebran. **Already covered** pomeni, da ima artikel trenutni dokument te vrste | Odprite dokument in uporabite **Add items this document covers…**: izbirnik te artikle navede prve, pod **Close to a number this document prints**. Označite artikel, če je to natisnjeni izdelek. Preverite ime: številka s črkami na koncu je lahko drug izdelek. Vrstica, ki ni naša, ostane na kartici: odstraniti je še ni mogoče |

Seznam dokumentov jih pokaže deset; **See all N documents** odpre ostale.
Artikel, ki je z dokumentom kakorkoli povezan, tudi če ga je nekdo odstranil ali
zavrnil, se nikoli več ne navede.

Ne vidi dokumenta prave blagovne znamke, a napačnega izdelovalca, na primer
certifikata podizvajalca, ki šteje za celoten program blagovne znamke. Za to je
potrebno polje izdelovalca v Business Centralu, ki ga sistem še ne bere. Prav
tako ne vidi številk na objavljenem dokumentu, s katerega sistem številk nikoli
ni prebral (96 dokumentov z besedilom in 191 skeniranih 14. 12. 2026), ali
številke, ki jo je branje izpustilo.

### Business Central fields

Prikazano le, ko je na njej kaj. Sodelavci nov artikel v Business Centralu
včasih ustvarijo tako, da kopirajo kartico podobnega. Kopija obdrži povezavo
izvirnega artikla do njegovih dokumentov in njegovi kljukici DoC in CE, zato
Business Central trdi, da nov artikel pokrivajo dokumenti, ki jih morda nima.
Tedenska sinhronizacija iz Business Centrala prebere povezavo vsakega artikla;
artikel, katerega povezava kaže na drug artikel, je naveden tukaj, sistem pa
zapiše nazaj njegovo lastno povezavo, DoC in CE pa kot "ne", dokler zanj nima
dokumentov.

| Stolpec | Kaj pomeni |
|---|---|
| **Link in Business Central points at** | Artikel, s katerega je bila povezava kopirana |
| **BC shows** | Kljukici DoC in CE, ki ju je imel Business Central ob sinhronizaciji |
| **Our values** | Kaj sistem zapiše: lastno povezavo artikla ter DoC in CE glede na dokumente, ki jih ima |
| **Status** | **Queued for the next push** (v vrsti), **Sent** (poslano, čaka, da naslednja sinhronizacija potrdi), **Refused by BC** s kodo (zavrnjeno) ali **Not sent** (ni poslano) |

**Send now** popravek pošlje takoj. Vrstica izgine s kartice, ko naslednja
sinhronizacija iz Business Centrala prebere lastno povezavo artikla. Za napačno
vrednost, ki je sinhronizacija ni ujela, uporabite **Update Business Central**
na strani artikla.

### Filed, but maybe ours

Dokument dobi stanje **On file**, kadar nobena od kataloških številk, ki jih
natisne, ni številka njegovega proizvajalca v Business Centralu. Ostane v
registru, a ne šteje za noben artikel, in noben drug zaslon ga ne navaja. Ta
kartica pogleda znova, ohlapneje, in navede dokumente On file, ki natisnejo
številko, enako ali podobno številki istega proizvajalca. Samo predlaga: nič se
ne spremeni, dokler ne dodate artikla. Kadar ni ničesar za predlagati, se kartica
ne prikaže.

Vsaka vrstica pove, kaj je natisnjeno, kateremu artiklu v Business Centralu je
podobno (z **+N more**, kadar se enako ujema več artiklov) in kako podobno, z
barvo:

| Oznaka | Kaj pomeni | Kako zanesljivo |
|---|---|---|
| **Same number** (zelena) | Ista številka, ko odstranimo presledke, pike in pomišljaje: `606.20.110` in `60620110` | Zelo verjetno naš. Številka, ki je beseda, na primer `S-tip`, se lahko ujame po naključju |
| **Prefix** (oranžna) | Ena številka je druga z nečim spredaj: `0541` in `6050541`, `9331` in `UP-9331` | Verjetno naš: preverite ime artikla |
| **Suffix** (vijolična) | Ena številka je druga z eno do tremi črkami na koncu: `135.113-ET` in `135.113`, `613813AN` in `613813` | Preverite skrbno. Nekateri proizvajalci s črkami označijo trg ali pakiranje, drugi drug izdelek. Če niste prepričani, vprašajte proizvajalca |
| **Leading zeros** (modra) | Številki se razlikujeta le po ničlah spredaj: `000529397` in `529397` | Verjetno naš. Kratka številka, na primer `017`, se ujema z mnogimi artikli: preverite natančno |

Napis **already covered** v vrstici pomeni, da artikel že ima veljaven dokument
iste vrste, torej mu nič ne manjka. Kadar so pokriti vsi artikli v vrstici, se
dokument pogosto nanaša na drugo različico izdelka: pustite ga v stanju On file,
razen če veste, da gre za isti izdelek.

Prikaže se prvih 12 vrstic, v vrstnem redu oznak zgoraj; **See all N** odpre ostale na
mestu. Pritisnite **Open**: stran dokumenta navede iste artikle nad **Add items
this document covers…**, izbirnik pa jih pokaže prve, neoznačene (glejte
[Documents](documents.sl.md)). Dodan artikel dokument objavi in ta izgine s
kartice. Tudi zavrnitev ga odstrani. Vrstici z oznako **no issue date** artiklov
še ni mogoče dodati: razvijalec mora najprej nastaviti datum.

### Stavek o izjavah

**Declarations on file for X of Y medical-device items (Z%)** je številka za
navedbo Dentalii, vrstica pod njo pa pove točno, kaj šteje: artikle, ki jih
Business Central označi kot medicinske pripomočke, in, če takšni so, koliko
artiklov BC sploh ni razvrstil, zato niso šteti. Povezava odpre
[Coverage gaps](coverage.sl.md), kjer je število **No Declaration of
Conformity** vedno isto.

### Tedensko poročilo

Zadnja kartica poveže zadnje [tedensko poročilo](reports.sl.md) po imenu —
*Week 37 (7–13 Sep)* — in tisto pred njim, poleg tega pa **All weekly reports**
za vsa ostala. To je edina pot do tega zaslona iz menija.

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
| **Newer document, not linked** | Artikel, natisnjen na objavljenem dokumentu, novejšem od tistega, za katerega šteje, a z njim ni povezan. Na kartici **Link checks** |
| **Printed, not linked** | Artikel, natisnjen na objavljenem dokumentu svojega proizvajalca, a z njim ni povezan. Na kartici **Link checks** |
| **Filed, but maybe ours** | Dokumenti s stanjem On file, ki ne štejejo za noben artikel in natisnejo številko, podobno številki njihovega proizvajalca v Business Centralu |
| **Declarations on file** | Objavljena izjava o skladnosti, povezana s samim artiklom. Glejte [Coverage gaps](coverage.sl.md) |

---

## Sorodno

- [Vaš dnevni krog](../01-daily-work.sl.md) — v kakšnem vrstnem redu delati te sezname
- [Review](review.sl.md) — kjer porabite največ časa
- [System status](status.sl.md) — nadzorna plošča sistema, za operaterje
- [Glossary](../glossary.sl.md) — vse besede na enem mestu
