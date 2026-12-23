# FINANCES_SPEC.md — Finances

> **Status:** faze 1–3 urađene 2026-12-17 (ručni unos, stranica, jobovi, agent). Slijedi faza 4.
> Kod na `/finances` i u `backend/app/services/finances/` je još **stara verzija**. Šta se u njemu mijenja: sekcija 11.
> Pravilo: kod, komentari i tekst u interfejsu su na engleskom.

## 1. Cilj

Finances pokazuje koliko novca imam, koliko je već zauzeto i koliko smijem potrošiti. Počinje od nule **1. januara 2027**. Sve se prvo unosi ručno; telefon kasnije puni istu tabelu.

**Vodeće pravilo:** tabela je glavna. Svaki broj i grafikon se računa iz nje. Agent nikad ne računa brojeve.

## 2. Pojmovi

| Pojam | Značenje |
|---|---|
| `income`, `expense`, `savings` | jedine glavne kategorije, enum u kodu |
| Podkategorija | red u bazi, pripada jednoj glavnoj kategoriji; dodjeljuje je agent |
| Monthly | unos koji se ponavlja svaki mjesec: `subscription` ili `recurring` |
| Yearly | isto kao monthly, ali jednom godišnje (npr. osiguranje, domena) |
| `subscription` | naplaćuje se sam (i plata je ovdje); datum je bitan |
| `recurring` | plaćam sam, npr. parking ili kredit; bitan je samo mjesec |
| `planned` | jednokratan budući trošak, npr. registracija; nije monthly |
| `expected` / `completed` / `skipped` | status unosa |

Savings nije trošak, nego raspodjela: novac je i dalje moj. Trošak nastaje tek kad se nešto kupi.

## 3. Računanje

Sve važi za **tekući mjesec**.

```text
received  = completed income
spent     = completed expense
reserved  = expected expense (monthly i planned kojima je ovaj mjesec rok)
set_aside = savings redovi koje je agent planirao za ovaj mjesec
available = received - spent - reserved - set_aside
```

- Očekivani prihod **ne postoji** dok ne legne. Prikazuje se, ali se ne može raspodijeliti.
- Plaćanje monthly stavke smanjuje ukupno, a dostupno ostaje isto (ako je iznos kao očekivani).
- Stvarni iznos uvijek pregazi očekivani. Očekivani je zadnji stvarni.
- Ako `available` padne ispod nule prije plate, razlika se pokriva iz savings.
- Na kraju mjeseca kod ostatak prebacuje u savings ("extra money"). Agent pita da li iznos odgovara stvarnom. Ispravka tu pokriva i zaboravljene troškove u kešu.
- Agenti planiraju samo iz `available`.

Primjer: plata 2000, monthly 500. Dostupno je 1500. Plaćen Spotify 20: ukupno 1980, rezervisano 480, dostupno i dalje 1500.

**Keš:** keš i kartica se ne razdvajaju. Podizanje i uplata na račun nisu ni prihod ni rashod. Kad dođe automatika, SMS o tome se samo evidentira kao transfer i ne ulazi ni u jedan zbir.

## 4. Stranica

```text
[ + Manual entry ]  [ Monthly ]  [ Yearly ]   12 kolona, samo dugmad-kartice
CASH FLOW 7d 30d 90d  6   OVERVIEW  6  grafikon + lista
THIS MONTH     Expenses | Income | Savings
               grafikon + liste pored njega, 12 kolona
TRANSACTIONS   < March 2027 >   pretraga
```

- **Cash flow:** prihod i rashod po danu. Samo na njega utiče 7d / 30d / 90d.
- **Overview i tabovi:** uvijek tekući mjesec, ne može se prebaciti na drugi.
- **Boje:** prihod zelena, rashod crvena, savings plava. Očekivano ima istu boju na 50%.

| Prikaz | Grafikon | Liste pored grafikona |
|---|---|---|
| Overview (pored cash flow, nije tab) | uvijek ista četiri dijela: Spent, Reserved, Savings, Left; u sredini `Left` (`available`). Očekivani prihod piše samo u tekstu ispod | jedna |
| Income | samo glavne grupe | Categories, Monthly, Yearly (kad ga ima), po jedna za svaku domenu |
| Expenses (početni tab) | samo glavne grupe, svaka u svojoj boji | Categories, Monthly, Yearly (kad ga ima), po jedna za svaku domenu |
| Savings | samo glavne grupe | Extra money, Planned, po jedna za svaku domenu |

Svaki red se broji **tačno jednom**: monthly i yearly su u svojoj listi i ne ulaze u Categories. Kad se poveže domena, njeni redovi prelaze u njenu listu.

Boju ima grupa (Categories, Monthly, Yearly, domena u boji svog agenta), a ne pojedinačan unos. Ono što se tek očekuje je dio iste grupe na 50%. Iznos i procenat uvijek pišu i u listi, boja nije jedini znak.

## 5. Unos i tabela

**Manual entry** (modal): income ili expense, title, iznos, vrijeme (početno sada), notes. Podkategorije nema u formi.

**Tabela:** prikazuje jedan mjesec; strelice mijenjaju mjesec, početno tekući. Ima pretragu. Kolone: datum, title, podkategorija, tip, vrsta, status, iznos (zlatni ton), akcije.

Akcije u redu: ponavljaj (monthly ili yearly), izmijeni, obriši (dva klika). Pri izmjeni se podkategorija **može** ispraviti. Ta ispravka je pravilo za agenta i on je ne smije pregaziti.

**Monthly:**
- dodaje se samo iz tabele, iz postojećeg unosa. Za trošak se bira subscription ili recurring; prihod je uvijek subscription na početku, a može se promijeniti;
- dugme Monthly otvara listu: Mark paid, Skip, promjena vrste i prekid ponavljanja;
- prvog u mjesecu za svaku stavku nastaje `expected` red. Ako je računar bio ugašen, red se pravi pri prvom sljedećem pokretanju, bez duplikata;
- dok nema telefona, i subscription se označava ručno. Kasnije to radi SMS;
- neplaćeno na kraju mjeseca: agent pravi event (plaćeno, još dugujem, preskočeno).

**Yearly:**
- dodaje se isto kao monthly: Repeat u tabeli, pa Every year;
- `expected` red nastaje tek u mjesecu dospijeća i tek tada ulazi u reserved. Do tada se stavka vidi samo u listi Yearly, s datumom;
- iznos se uči iz zadnjeg stvarnog plaćanja, kao kod monthly;
- za staro plaćanje se propuštene godine ne duguju, računa se sljedeća godišnjica;
- u bazi je to ista tabela, kolona `cadence` (migracija `0032_finance_yearly_cadence`).

## 6. Agent i jobovi

Domena `finances` ima svog agenta. Provideri rade kao u Body: prvo dodijeljeni, pa sljedeći aktivni. Korisnik je to potvrdio i za finansijske podatke.

| Job | Šta radi |
|---|---|
| daily | svrstava nove unose, prati neplaćene stavke, pokriva sve dane od zadnjeg pokretanja |
| weekly | pregleda sedmicu i predlaže bolje podkategorije |
| monthly | izvještaj, zatvaranje mjeseca, pitanje o savings |
| opinion | dublje mišljenje; **isključen** jednom konstantom u kodu dok nema oko 3 mjeseca podataka |

Podkategorije:
- U bazu se odmah upisuje početnih 10. Expense: Food & Drinks, Groceries, Fuel, Home & Bills, Health, Entertainment, Shopping. Income: Salary, Side hustle, Loan.
- Dok agent ne svrsta unos, piše **Other**.
- Agent sam svrstava u postojeće podkategorije i smije dodati novu, **jednu po jednu**.
- Kad nije siguran, pravi pitanje u Briefingu. Slična pitanja se grupišu po trgovcu. Odgovor postaje pravilo, pa se isto ne pita ponovo.
- Python priprema podatke i upisuje provjeren rezultat. Grupisanje po smislu radi model.

## 7. Povezivanje domena (implementirano 2026-12-18, migracija `0012_finance_domains`)

- `finance_domain_links`: po jedna zastavica po domeni (`body`, `goals`,
  `car`, `schedule`); uključuje se iz kartice "Connected domains" na
  Finances stranici. Isključivanje samo skriva forme i chart grupe —
  redovi zadržavaju `domain` oznaku i ostaju u ukupnim ciframa.
- Povezana domena dobija `DomainFinanceForm` na svojoj strani: type
  (income/expense/savings), kind (one-time `planned`, `subscription`,
  `recurring`), title, amount, datum (opciono, default danas), notes.
  Upis ide u istu `transactions` tabelu preko
  `services/finances/links.py::create_domain_entry`: monthly vrste
  prave/rekoriste monthly stavku sa domenom, planned je jedan red
  (expected dok je datum u budućnosti, completed kad prođe).
- Chartovi: domain redovi se izuzimaju iz kategorija/subscriptions/
  recurring grupa i dobijaju svoju grupu po domeni — svaki iznos se u
  donut grafikonu broji tačno jednom. Planned redovi se pojavljuju u
  Monthly modalu (grupa Planned) i status im se mijenja istim dugmadima
  kao monthly redovima.
- Schedule događaj sa iznosom: finance daily job (`create_due_schedule_expenses`)
  jednom po pojavljivanju (oznaka u notes) pravi expected planned trošak
  u njegovom mjesecu — samo kad je Schedule povezan.
- Ostaje kasnije: uslovi iz teksta kao pravila ("1000 km prije servisa")
  i dugme/formular tačno po domeni iznad forme.

- Povezivanje se uključuje iz Finances. Sav novac ostaje u tabeli Finances, a red dobija oznaku domene. Isključivanje skriva prikaz, podaci ostaju.
- Povezana domena dobija dugme koje otvara unos: glavna kategorija (obavezno), podkategorija (opciono), pa `subscription`, `recurring` ili `other`.
- `other` ima opcioni datum, notes i opciju "plan for it". Agent tada pravi plan štednje, a u mjesecu roka se pojavljuje očekivani trošak.
- Uslov iz teksta (npr. "1000 km prije servisa") agent jednom pretvori u pravilo, korisnik ga potvrdi, a dalje ga prati kod.
- Goals: agent predlaže koliko mjesečno izdvojiti. Novac je u savings do kupovine, a onda kupovina postaje expense. Savings se vodi kao jedan iznos; agent ne pogađa za šta je koji dio.

## 8. Podaci (migracija `0007_finances_monthly`)

| Polje reda (`transactions`) | Vrijednosti |
|---|---|
| `type` | `income`, `expense`, `savings` |
| `kind` | `subscription`, `recurring`, `planned` ili prazno |
| `status` | `expected`, `completed`, `skipped` |
| `title`, `notes`, `amount_bam`, `occurred_at` | unos |
| `category_id`, `category_locked` | podkategorija; `locked` kad ju je odredio korisnik |
| `monthly_id`, `period_month` | stavka koja se ponavlja i mjesec kojem red pripada |
| `domain` | oznaka domene porijekla (prazno za ručne unose u Finances) |
| `closes_month` | samo na savings redu koji nosi ostatak tog mjeseca |
| `source` | `manual`, `sms`, `system` |

`kind` i `status` su po jedno polje umjesto više boolova, da red ne može istovremeno biti i subscription i recurring.

`finance_monthly_items` čuva stavke koje se ponavljaju; svaka ima jedan red po mjesecu u `transactions`. Kategorija ima tip (`income` ili `expense`). Tabela `finance_settings` je ostala u bazi, ali se ne koristi. Kolona `domain` dolazi tek s fazom 7.

Pitanja agenta su `agent_proposals` vrste `finance_question` (teme `category`, `overdue`, `savings`); odgovor ide uz `accept`.

## 9. Faze

1. Dogovor (urađeno).
2. Mockup i odobrenje izgleda (urađeno).
3. Ručni unos: baza, API, stranica, jobovi (urađeno).
4. Test automatskog unosa: SMS parser i webhook.
5. Auth i zaštita; backend na server, frontend na Vercel.
6. Telefon šalje podatke u pozadini.
7. Povezivanje s drugim domenama.

Faza 6 ne počinje prije auth-a iz faze 5.

## 10. Otvoreno

- Dodatni skriveni CRUD i flag: odgođeno, korisnik ga objašnjava na samom kraju.
- `[TO CONFIRM]` Tačni tekstovi SMS poruka, uključujući podizanje i uplatu (s maskiranim podacima).

## 11. Pravila koja važe u kodu

- Opinion job gasi konstanta `OPINION_JOB_ENABLED` u `services/finances/reviews.py`; uključuje se kad bude oko tri mjeseca podataka.
- Dani i mjeseci se računaju po vremenu Europe/Sarajevo.
- Daily job gleda šta je otvoreno ili nesortirano, pa pokriva i dane kad je računar bio ugašen. Propušteni sedmični i mjesečni job se nadoknade.
- SMS parser prepoznaje podizanje gotovine, ali ga ne upisuje (gotovina se bilježi tek kad se potroši).
- Instrukcije agenta su u bazi; polazni tekst je `agents_specs/finance.md`.
