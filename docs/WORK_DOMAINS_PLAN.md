# LifeOS — plan: radne domene i integracije

Status: `projects`, okvir za integracije (GitHub, Exa, Tavily) i pretraga
interneta su u kodu od 2026-12-23. Ostalo je rasprava. Gradi se po fazama iz
[`ARCHITECTURE.md`](ARCHITECTURE.md); svaka domena dobija svoj `*_SPEC.md`
prije koda. Nepoznanice su označene [TO CONFIRM].

## 1. Domene

Nove fiksne domene u `backend/app/core/domains.py` (ključevi se nikad ne
preimenuju — izabrati konačna imena prije prve migracije) [TO CONFIRM imena]:

- **`projects`** — moji projekti. Radi kao Goals: Neuro iz chata delegira
  ideju, projekat ima status `idea → shaping → active → done`. Agent čita
  GitHub, sklapa dokumentaciju i prijedloge koraka; prijedlozi idu kroz
  postojeći `agent_proposals` u Briefing (ja odobravam).
- **`workshop`** — side hustle, prodaja računara (vidi §2). Prodaje su
  transakcije u Finances tagovane ovom domenom.
- **`work`** — posao (kasnija faza): Outlook sažeci, taskovi. Zasebna
  domena, ne tab u Projects, jer ima svoje podatke, mail i pravila
  privatnosti.

**Pretraga neta nije domena nego alat** (`services/research/`). Pravila
"jedan agent po domeni" i "jobs never call other agents" ostaju: agent u
JSON-u vrati upite koje želi, Python ih izvrši preko research servisa i
rezultate vrati istom agentu na interpretaciju. Svaka domena koristi isti
alat, nema delegacije među agentima ni petlji.

## 2. Workshop tok

1. **Redovne objave postojećih ponuda** — agent po rasporedu ponovo
   objavljuje ponude koje već imamo. [TO CONFIRM: gdje žive postojeće
   objave — čitaju se sa Meta stranice preko Graph API-ja ili su kod nas
   u bazi? Ako se slike brišu nakon objave (korak 4), ponovna objava ih
   mora uzeti sa Mete.]
2. **Nova ponuda od kolege** — kolega pošalje novu ponudu, agent napravi
   tekst ponude i od mene traži sliku (Telegram). [TO CONFIRM: kanal kojim
   kolega šalje — isti Telegram bot, mail, ručni unos?]
3. **Ja pošaljem sliku** → slika se privremeno sprema (preporuka: Supabase
   Storage bucket, ne `bytea` u Postgresu; Instagram ionako traži sliku na
   javnom URL-u). Objava čeka moje odobrenje (Briefing ili Telegram dugmad
   Approve/Reject — isti accept endpoint).
4. **Nakon objave** se slika briše kod nas; ostaje samo zapis objave
   (Meta post id, tekst, vrijeme) za ponovne objave i statistiku.

Odobrena objava je schedule event tagovan `workshop`; Python je objavi u
zakazano vrijeme (Facebook podržava zakazivanje, Instagram content
publishing [TO CONFIRM detalje]). Stock slike (Pexels/Unsplash) samo kao
opcija; slike iz search API-ja nemaju licencu i ne koriste se.

## 3. Integracije

### Sličnost — tri grupe

| Grupa | Integracije | Unos u Settings | Dodatni posao u kodu |
|-|-|-|-|
| 1. API ključ | Exa/Tavily, Pexels/Unsplash | samo ključ | skoro ništa (kao LLM provideri) |
| 2. Token + povezivanje | Telegram, GitHub | bot token; fine-grained PAT + odabir repoa | Telegram webhook/long polling i `chat_id`; GitHub provjera scopes |
| 3. OAuth | Meta (FB/IG), Outlook (MS Graph), agent mailbox (ako Gmail) | "Connect" → prijava → odobrenje | registracija aplikacije, callback endpoint, refresh tokena, `expires_at` |

### Okvir u kodu (jednom)

- Tabela `integrations`: `kind`, enkriptovane tajne (`FERNET_KEY`, kao
  provider ključevi), `config` (repoi, `chat_id`, `page_id`…), `status`,
  `last_tested_at`, `expires_at`.
- Adapter po vrsti: lista polja, `test()`, za OAuth `refresh()`. Settings
  forma se crta iz liste polja ("Test connection" s `CoreLoader`-om), pa
  nova integracija ne traži novi UI.
- Ulazne integracije (Telegram webhook, kao postojeći SMS webhook) idu na
  Hetzner backend (javni HTTPS, vidi [`DEPLOYMENT.md`](DEPLOYMENT.md)).

### Pojedinačno

- **Telegram** — bot token (BotFather). Kanal za odobravanje za sve
  domene, upload slika, obavijesti. [TO CONFIRM: i chat s Neurom ili samo
  odobravanje?]
- **GitHub** — fine-grained PAT samo za odabrane lične repoe (repoi firme
  se ne povezuju). Prvo čitanje, zatim commit odobrenih `.md` dokumenata
  direktno na `main`, samo u poseban folder (odluka 2026-12-23, vidi
  [`PROJECTS_SPEC.md`](PROJECTS_SPEC.md)).
- **Meta** — Meta app + dugotrajni Page token; dozvole za objavljivanje
  (za vlastitu stranicu u dev modu obično bez app reviewa [TO CONFIRM]).
  [TO CONFIRM: samo Facebook ili i Instagram?]
- **Pretraga** — vidi §4.
- **Outlook (posao)** — Microsoft Graph, Entra app, traži admin consent
  firme. Kasnija faza.
- **Agent mailbox** — zaseban mail + API za slanje; traženje klijenata i
  follow-up. Svaki odlazni mail je prijedlog koji odobravam.

## 4. Research servis (pretraga neta)

Sva tri primaju parametre i vraćaju JSON. Cijene iz izvora trećih strana
(okt–nov 2026) [TO CONFIRM na službenim stranicama]:

| API | Besplatno | Bez kartice | Jača strana | Slabija strana |
|-|-|-|-|-|
| Exa | ~$10 kredita/mj (do ~2.500 lite pretraga) | da | najbolji u nezavisnom testu (nov 2026), svježe vijesti, službeni izvori | malo skuplji po pozivu |
| Tavily | 1.000 kredita/mj | da | pretraga + izvlačenje teksta u jednom pozivu | više izvora niže kvalitete |
| Brave | $5 kredita/mj (~1.000 pretraga) | ne | vlastiti indeks, brz | web endpoint vraća kratke snippete |

Preporuka: **Exa glavni, Tavily rezervni**. Servis je provider-agnostičan
kao `LLMRouter`: prelazi na sljedećeg kad jedan padne ili potroši
kredite. Tačna imena parametara provjeriti u dokumentaciji.

## 5. Sidebar

Samo UI raspored — domene i dalje komuniciraju sve sa svima.

```
Dashboard
──────────
Body · Goals · Schedule · Finances · Car      (život)
──────────
Projects · Workshop · Work                    (rad)
──────────
Council · Briefing                            (Neuro, sve domene)
──────────
Settings · sat                                (podnožje, kao sada)
```

Grupe razdvaja `rule-fade`, bez naslova grupa (labele samo ako ih
izričito želim). `nav-config.test.ts` se ažurira zajedno s rasporedom.

## 6. Redoslijed faza

1. Okvir za integracije u Settings → Telegram (kanal za odobravanje).
2. `projects` + GitHub, po fazama iz [`PROJECTS_SPEC.md`](PROJECTS_SPEC.md).
3. `workshop` + Meta + privremeno spremanje slika.
4. Research servis (ranije ako `projects` treba pretragu).
5. `work`: Outlook + agent mailbox.

## 7. Rizici

- **Mail s posla u lični Supabase** — klijentski podaci firme završili bi
  u ličnoj bazi. Dogovoriti s firmom (IT, sigurnost, GDPR) prije
  implementacije; Microsoft Graph ionako traži njihov consent.
- **Hladni mailovi klijentima** — GDPR / anti-spam; preporučena stručna
  provjera prije automatizacije. Svaki mail ide kroz odobrenje.
- **Tokeni koji ističu** (Meta, Microsoft) — status i `expires_at` u
  Settings, obavijest prije isteka.
