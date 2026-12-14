# Documents

**V enem stavku:** vsak dokument, ki ga je sistem našel ali prejel, na enem
mestu, ne glede na to, v kateri fazi je.

**Stanje:** Deluje. Preverjeno glede na kodo, 15. 9. 2026.

---

## Ali lahko tu kaj pokvarim?

Skoraj nič — z eno izjemo, in ta je povrnljiva.

- Nič tukaj ne izbriše dokumenta, ga ne odobri in ne objavi. Odobritev se
  zgodi na [Review](review.sl.md).
- **Izjema: Reopen this document.** Pojavi se le pri dokumentu, ki ga je
  nekdo že zavrnil (ali pri dokumentu, ki ga je nadomestilo staro pravilo, glejte naslednjo točko), in ga vrne na [Review](review.sl.md) med čakajoče. Ga
  **ne** odobri in ne vrne izdelkov, na katere je bil vezan — ti ostanejo
  zavrnjeni, dokler ni vsak posebej ponovno odprt ali znova označen v izbirniku. Če ga po pomoti ponovno
  odprete, ga na Review preprosto znova zavrnite. Za ime vas vpraša zato, ker
  se razveljavitev tuje odločitve zabeleži.
- **Reopen for review pri nadomeščenem dokumentu.** Starejše pravilo je
  dokument umaknilo, kadar si je z novejšim delil družino izdelkov, tudi če sta
  pokrivala različne izdelke. Dokument, ki ga je umaknilo to pravilo, pokaže
  kartico **Reopen this document**. Ponovno odprtje ga vrne na
  [Review](review.sl.md) in ga umakne z vseh izdelkov, dokler ni znova
  odobren, zato ga odobrite takoj, v istem delovnem koraku. Z odobritvijo spet
  velja za izdelke, za katere je trenutni dokument svoje vrste (najprej MDR, nato najnovejši datum). Dokument,
  ki ga je sistem vložil kot že nadomeščen, ker je bil starejši od tistega, kar
  so vsi izdelki, ki jih navaja, že imeli, kartice nima. Dokument, ki kaže le
  opombo o starem pravilu in ni označen kot nadomeščen, ne potrebuje ničesar:
  oznaka ne velja več.
- **Look up in EUDAMED** le vpraša evropsko bazo podatkov, kaj ve o napravi
  tega dokumenta. Na dokumentu samem to nič ne spremeni.
- Če gumb vrne napako, se ni zgodilo nič. Poskusite znova ali vprašajte
  razvijalca.

---

## Kaj je to

Vsak dokument, ki ga sistem hrani — tak, ki šteje in je objavljen, tak, ki
čaka na odločitev, zavrnjen, nadomeščen z novejšim, ali dejansko od
dobavitelja, a ne pokriva ničesar, kar imate na zalogi. S tega seznama se nič
nikoli ne odstrani, tudi dokument, ki ga je nekdo zavrnil, ne.

Odprite en dokument in vidite: kaj trdi, da je, katere izdelke pokriva, od kod
je prišla datoteka, vsako dejstvo, ki ga je sistem prebral z njega, in stran,
s katere ga je prebral — ter, če je poteklo ali kmalu poteče, ali že kdo
poganja dobavitelja za novo različico.

---

## Kdaj to uporabite

- Želite preveriti en konkreten dokument — njegove datume, kaj pokriva ali od
  kod je prišel.
- Revizor vpraša, od kod je prišlo neko dejstvo. Vsaka vrednost tukaj nosi
  točno stran, s katere je bila prebrana.
- Brskate po proizvajalcu, vrsti dokumenta ali statusu, ne po izdelku.

---

## Preden začnete

Nič. Številko dokumenta, ime proizvajalca, številko certifikata ali del imena
datoteke potrebujete le, če želite po njem iskati — pustite iskalno polje
prazno, če želite brskati po vsem.

---

## Kaj storite

1. Kliknite **Documents** v meniju na levi.
2. Zožite seznam s **Type** ali **Status**, ali v **Search** vnesite ime
   proizvajalca, ime datoteke, številko certifikata, UDI ali številko
   dokumenta, nato pritisnite **Filter**. Pritisnite **Clear**, če želite
   začeti znova.
3. Kliknite številko dokumenta, da odprete njegovo stran.
4. Preberite identifikacijsko tabelo: kaj dokument je, pod katero regulativo
   spada, njegove datume in od kod je bil pridobljen.
5. Kliknite **archived file**, da odprete dejanski PDF, ali **stored text**,
   da vidite točno to, kar je sistem prebral iz njega.
6. Poglejte **Covered items** za to, katere izdelke pokriva, in odprite
   **Technical details** pod *Where every value came from* za vsako dejstvo, ki
   ga je sistem izluščil, s točno stranjo in besedilom, od koder izvira. Artikli,
   za katere dokument velja, so na vrhu; zavrnjene povezave so zložene pod
   **N rejected** na koncu, kjer jih **Re-open** vrne.
7. Če dokument še čaka na odločitev, kliknite **review this document**, da
   greste neposredno nanjo na [Review](review.sl.md).
8. Če dokument navaja Basic UDI-DI in želite hiter navzkrižni pregled,
   pritisnite **Look up in EUDAMED**.
9. Na objavljenem dokumentu, ki pokriva določene artikle, **Add items this
   document covers…** odpre isti izbirnik kot na [Review](review.sl.md):
   poiščite in označite artikle, nato pritisnite **Add these N items**. Vsak
   postane potrjena povezava pod vašim imenom v minuti. Uporabite ga, ko pride
   nov artikel, ki ga obstoječi dokument pokriva. Gumb je tudi na
   dokumentu s stanjem **On file**, ki ob branju ni navedel nobenega našega
   artikla: dodajanje artiklov ga objavi. Dokumentu On file brez datuma izdaje
   ni mogoče dodati artiklov: okvir in izbirnik to povesta in **Add** ostane
   izklopljen; razvijalcu povejte datum.
   Kadar tak dokument natisne številke, podobne številkam njegovega
   proizvajalca v Business Centralu, okvir **Close to a Business Central
   number** nad gumbom navede vsako: barvno oznako (glejte [Today](today.sl.md)),
   natisnjeno številko in artikel, z ujemajočim se delom v **krepkem**. Izbirnik
   iste artikle navede prve, pod **Close to a number this document prints**.
   Nič ni označeno namesto vas: preverite imena, označite, kar dokument
   pokriva, in dodajte.
   Na objavljenem dokumentu izbirnik enako navede artikle, ki jih natisne, a z
   njimi ni povezan (**Printed, not linked** na [Today](today.sl.md)): so prvi,
   pod istim naslovom, neoznačeni.
10. Na takem dokumentu **Remove** ob artiklu v **Covered items** artikel odstrani.
    Najprej vpraša in pove, če artikel ne bo imel več nobenega dokumenta te
    vrste. Business Central obdrži staro vrednost do naslednje posodobitve. Za
    razveljavitev pritisnite **Re-open**, nato **Covers this item**.

---

## Kaj se zgodi nato
- **Look up in EUDAMED** teče v ozadju. Sporočilo potrdi, da je bilo vloženo v
  vrsto, ali da je bilo že danes preverjeno. Rezultat se pojavi kot nova
  tabela na isti strani, ko je gotovo — osvežite, da ga vidite.
- **EUDAMED trenutno ne odgovarja na ta poizvedovanja.** Od novembra 2026
  zavrača samodejne zahteve, zato poizvedba ne uspe in tabela se ne pojavi. Z
  dokumentom ni nič narobe; razvijalec poizvedbo prenaša na uradni kanal
  EUDAMED.
- Če EUDAMED sredi velike skupine naprav neha odgovarjati, tabela pokaže
  naprave, ki so prišle, preden se je ustavil. Morda ni cela skupina.
- Vse drugo na tej strani je le za branje. Nič, kar tu kliknete, ne spremeni
  statusa dokumenta.

---

## Kaj lahko gre narobe

| You see | Pomeni | Kaj storiti | Dobro ali slabo |
|---|---|---|---|
| *EUDAMED lookup queued.* | Sistem bo kmalu preveril napravo tega dokumenta v EUDAMED | Nič — preverite pozneje | Dobro |
| *Already looked up today.* | Ta dokument je bil danes že preverjen | Nič — počakajte, da se konča | Dobro |
| *This document carries no Basic UDI-DI — nothing to look up.* | Dokument ne navaja kode, po kateri bi lahko iskali v EUDAMED | Ni kaj storiti — to je pogosto in ni napaka | Nevtralno |
| A document's manufacturer shows as plain text, not a link | Imena, natisnjenega na dokumentu, ni bilo mogoče ujemati z natanko enim od vaših dobaviteljev | Tu ni kaj storiti — to je zgolj informativno | Nevtralno |
| A document shows *— (none extracted)* for manufacturer | Sistem s strani sploh ni mogel prebrati imena proizvajalca | Odprite PDF in preverite, ali je čitljiv | Nevtralno, razen če bi moral biti resničen dokument |

---

## Besede, ki jih uporablja zaslon

| The screen says | Pomeni |
|---|---|
| The small coloured label next to a document (*Published*, *Waiting for review*, *On file*, *Replaced*, *Rejected*) | Glejte [status dokumenta](../glossary.sl.md) |
| **Type**, prikazano kot *Declaration of Conformity*, *EC certificate*, *Instructions for use*, *ISO certificate* | Za kakšno vrsto dokumenta gre. Kratke oznake, ki jih sistem shranjuje, niso prikazane |
| **Coverage scope**, shown as *group* | Ta dokument pokriva eno poimenovano skupino izdelkov |
| **Coverage scope**, shown as *manufacturer* | Ta dokument pokriva celoten program tega dobavitelja |
| **Cited certificate** | Certifikat priglašenega organa, na katerega se ta izjava sklicuje, če obstaja |
| A date marked *(review)* or *(inherited)* | Ni resničen datum poteka, natisnjen na dokumentu — glejte [petletno pravilo](../glossary.sl.md) |
| **Where every value came from** | Dokazi za vsako dejstvo, zloženi pod **Technical details** skupaj s prstnim odtisom datoteke in podlago, na kateri je bila narejena vsaka povezava do izdelka. Odprite, kadar vpraša presojevalec; pri vsakdanjem delu spreglejte. Stolpec **Confidence**: koliko je bil program, ki je prebral stran, po lastni oceni prepričan; ta ocena ni umerjena na dokumentih, ki jih je preveril človek. Kjer sta se dve ločeni branji ujemali glede vrednosti in je bilo vsako prepričano vsaj 0,70, združuje oceni obeh branj. Za predpis je 1,0, kadar natisnjeni sklic na predpis dokazuje vrednost |
| **Reopen this document** | Vrne na Review zavrnjen dokument ali dokument, ki ga je nadomestilo staro pravilo. Edini način, da se zavrnitev razveljavi |

---

## Sorodno

- [Items](items.sl.md) — isti dokumenti, razvrščeni po izdelku
- [Review](review.sl.md) — kjer se dokument, ki čaka, odobri ali zavrne
- [Manufacturers](manufacturers.sl.md) — celotna zgodovina dokumentov enega dobavitelja
- [Expiry](expiry.sl.md) — kateri dokumenti potekajo ali so že potekli
- [Glossary](../glossary.sl.md) — vse besede na enem mestu
