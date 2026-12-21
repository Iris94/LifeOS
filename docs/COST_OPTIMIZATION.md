# COST_OPTIMIZATION.md — trošak tokena i LLM poziva

> Analiza urađena 2026-12-20. **Odloženo:** implementirati tek kad korisnik
> eksplicitno zatraži (vidi `docs/ARCHITECTURE.md`, sekcija 12). Do tada je ovo
> backlog, ne zadatak.

## Presuda

Za namjenu — single-user lični OS, mali volumen, LLM kao tumač a ne kao
izvršilac — arhitektura je pogođena i token-trošak je pod kontrolom
**strukturno**: Python odrađuje brojke, gating i deduplikaciju, a LLM dobija
male, unaprijed izračunate činjenice. Ocjena za cost/token optimizaciju je
7,5/10. Slabost nije potrošnja nego što se cijena ne mjeri — optimizacija je
trenutno utisak, ne broj.

## Šta već štedi tokene

- **LLM se zove rijetko i samo kad ima posla.** Jobovi vraćaju `no_data`
  prije LLM poziva (npr. `backend/app/services/finances/reviews.py`),
  finance opinion je ugašen dok nema ~3 mjeseca podataka, sortiranje pita
  samo nove naslove — grupisane po naslovu, po jedan assignment po grupi —
  a kategorija koju je korisnik zaključao se nikad ne preispituje. Periodi
  se dedupuju u `job_runs`, pa isti period ne može platiti dvaput.
- **Kontekst je svugdje oivičen.** Reviews dobiju `previous_document` kao
  excerpt do 12.000 znakova (`services/documents.py`, `document_excerpt` —
  current-state blok + rep), chat 20 poruka + excerpt, Neuro briefing samo
  naslove/sažete od 10 reporta i 10 prijedloga, pod-agent Neurou vraća
  maks. 120 riječi. Gruba procjena: jedan review poziv je ~5–8k tokena
  ulaza, ne desetine hiljada.
- **Output je kontraktom skučen.** `TASK_CONTRACTS` u
  `services/agent_engine.py` traže kratki JSON; briefing ≤10 rečenica,
  food komentar ≤3 rečenice. Specovi su maleni (280–582 riječi), pa je i
  fiksni trošak po pozivu nizak.
- **Prompt caching je namješten kako treba, ali je benefit mali:** statički
  spec je prvi u system poruci, volatilni input zadnji
  (`agent_engine.py`, `run_agent`). Kod ovako malih specova štedi se na
  stotinama tokena po pozivu.
- Nema retryja na istom provideru (`max_retries=0`), pad jednog providera
  ne pali ponovne pozive; cooldown od 120 s je u memoriji procesa
  (`services/provider_fallback.py`).

## Rupe

1. **`cost_estimate` postoji u šemi (`models/agent_run.py`) ali se nigdje
   ne upisuje.** Tokeni se loguju (`tokens_in`/`tokens_out`), cijena
   nikad. Bez cijene po provideru/modelu u Settingsu ne može se reći
   koliko koji agent ili zadatak košta mjesečno.
2. **Nema `max_tokens` ni na jednom produkcijskom pozivu** (jedini je test
   konekcije u `services/llm_router.py`). Dužina odgovora je samo molba
   kontraktu; model koji brlja može isporučiti mnogo duži JSON od
   očekivanog, bez ikakve brane.
3. **Fallback redoslijed je po starosti providera, ne po cijeni/latenciji.**
   Najgori slučaj: N providera × puni input po turnu; neki provideri
   naplate i zahtjev prekinut prije prvog tokena. Za lični sistem šteta je
   mala, ali je trošak nasumičan.
4. **Model se bira po agentu, ne po zadatku.** Sortiranje naslova i
   ekstrakcije su lakši zadaci od Neuro sinteze, ali ne postoji tiering
   (sort/extract na najjeftinijem modelu, briefing na najboljem) osim
   ručnog per-agent providera/overridea u Settingsu.
5. **Hub-and-spoke plaća dvostruki poziv po rutiranom chatu** (worker
   sažetak + Neuro odgovor sa memorijom), a **food analiza dva poziva**
   (analiza + Neuro komentar koji je suštinski kozmetika). To je namjerna
   cijena povjerenja i personalnosti — najskuplja odluka u dizajnu.

## Backlog (prioritet po isplativosti)

1. **Popuniti `cost_estimate`:** cijena po modelu (input/output) u
   Settingsu, obračun u `LLMRouter.chat_completion`, pregled potrošnje po
   agentu/zadatku. Prije svake daljnje optimizacije.
2. **`max_tokens` po zadatku** u `LLMRouter`-u; kontrakte već znaju granice.
3. **Tiering po zadatku:** `finance_sort`, `*_extract`, `clarify_entry` →
   najbrži/jeftiniji model; reviewi → srednji; Neuro chat/briefing →
   najbolji.
4. **Deterministički prije LLM-a, još jedan sloj:** sortiranje kroz
   merchant rječnik prije LLM poziva (grupisanje po naslovu već postoji);
   food po danu batchati u jedan poziv umjesto po unosu.
5. **Fallback svjesno cijene:** ograničiti broj providera po agentu,
   redoslijed “agentov, pa najjeftiniji zdravi”; cooldown u bazu ako ikad
   bude više procesa.
6. **Kompaktacija workerskih dokumenata** periodično (kao što Neuro
   memorija radi svakih 10 poruka): živi dokumenti samo rastu, a excerpt
   krije sredinu od modela. Tek kad dokumenti narastu — kompaktacija sama
   košta pozive.

## Pravilo

Ne dirati ovu listu dok korisnik ne zatraži. Prvi korak kad zatraži:
stavke 1 i 2 (mjerenje + tvrdi limit na output), jer tek tada optimizacija
postaje inženjering umjesto utiska.
