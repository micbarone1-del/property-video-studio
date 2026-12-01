# Registro operativo (dal blocco 70)

I blocchi precedenti sono nel progetto claude.ai (`claude/registro-operativo.md`). Append-only.
Dal 2026-12-01 questo file e' `docs/registro.md` (prima `registro-operativo.md`). Ogni LETTURA va scritta qui, completa, e pubblicata sul branch PRIMA del codice, cosi' Opus puo' rivederla.
Il repository e' pubblico: qui non vanno IP, chiavi, indirizzi email, dati dei clienti o dettagli sulla sicurezza degli accessi.
I blocchi sono riassunti: i comandi e gli output completi sono nella chat di Claude Code del 2026-11-30 e, per i test, in `/home/pvsdev/pvs_fake/`.

## Blocco 70 - 2026-11-30 - lettura iniziale (pvsdev, sola lettura, spesa 0)
- Eseguiti: lettura di ARCHITECTURE.md, ultime sezioni di status.md e backlog.md, codice dell'istanza finta; `sudo pvs-status`; controllo di account, venv, porte e percorsi.
- Esito: produzione HTTP 200, commit 3503b7c, nessun job in corso; job 4724f243 ora `interrupted` (status.md lo dava `running`). Il venv di produzione non e' eseguibile da pvsdev. P11 solo proposto.

## Blocco 71 - 2026-11-30 - verifica amministrativa degli accessi (root, Michele, sola lettura)
- Output visto in chat. Dettagli fuori dal repository pubblico.

## Blocco 72 - 2026-11-30 - LETTURA P11 (nessun codice scritto), approvata da Opus con condizioni
- Esiste gia': `start_fake.sh` (avvio); `fake_providers.py` `_patch_requests` e `install` (blocco di `requests`, provider finti); `api_server.py` righe 123-139 (cartelle separate obbligatorie), 52-60 e 717-743 (chiave UI); `fake_failure_paths.py` righe 15-23, da cui gli altri tre script `fake_*` importano i percorsi. `fake_webhook_fail.py` riavvia `start_fake.sh`. `start_test.sh` usa provider veri: non usato.
- Cercati per nome, in backend e frontend: `start_fake`, cartelle finte, `UI_ACCESS_KEY`, `PVS_JOBS_DIR`, `PVS_FAKE_DIR`, `PVS_DATA_DIR`. Flussi manuale, URL e partner, vecchi e nuovi: non modificati.
- Si estendono `start_fake.sh` e `fake_failure_paths.py` con variabili gia' esistenti. Nessun modulo e nessuna variabile PVS_ nuova: una seconda copia degli script sarebbe logica parallela.
- Unico parametro nuovo nello script: `UVICORN_HOST` (predefinito 0.0.0.0; pvsdev usa 127.0.0.1). Motivo: l'indirizzo era fisso e, senza chiave UI, l'app accetta tutti.
- File nuovo nel repository: questo registro (condizione 6 di Opus). Punto di ritorno della LETTURA: 2fd3801; base del branch: 139a82c (in piu' solo documenti).
- Condizioni di Opus, riportate da Michele: (1) predefinito 0.0.0.0 invariato per root, 127.0.0.1 per pvsdev; (2) log spostato anche per root, correggere le citazioni nei documenti; (3) versioni del venv di produzione, senza toccare requirements.txt ne' quel venv, numpy nel backlog; (4) agency_logo nel backlog, niente loghi nei test, nessun PASS per i test che dipendono da Whisper se manca il modello; (5) branch e pull request unita da Michele, AUTOMATION_TEST_PLAN.md nello stesso commit, spesa zero, nessun rilascio; (6) registro nel repository dal blocco 70, senza dati sensibili.

## Blocco 73 - 2026-11-30 - intervento amministrativo sugli accessi (root, Michele)
- Riuscito, output visto in chat; nessun file cancellato. Dettagli fuori dal repository pubblico.

## Blocco 74 - 2026-11-30 - branch e venv (pvsdev)
- Branch `p11-fake-instance-pvsdev`, allineato a origin/main 139a82c. La nuova voce DOC-2026-11-30e del backlog conferma il contenuto di P11.
- Venv in `venv/` (ignorato da git): 71 versioni lette dal venv di produzione e installate con `pip install --no-deps`. Confronto: identiche; `pip check`: nessun conflitto.
- `test_data_dir.py` PRIMA delle modifiche: 4/5 (D3 FAIL).

## Blocco 75 - 2026-11-30 - modifiche approvate
- Modificati `start_fake.sh` e `fake_failure_paths.py`. `bash -n` e `py_compile`: ok. `test_data_dir.py`: 4/5, come prima.
- In una prima versione il messaggio di avvio perdeva il link alla UI: ripristinato prima dei test, con in piu' l'indirizzo di ascolto.
- Il vecchio percorso del log era citato solo in `start_fake.sh`: nessun altro documento da correggere.

## Blocco 76 - 2026-11-30 - T1-T4 e T8
- Creato `/home/pvsdev/pvs_fake/env.sh` (modo 600, nessuna chiave vera, avvio automatico spento, download di Whisper bloccato).
- T1, T2, T3 (due casi) e T4: PASS. T8: PASS sui valori predefiniti; avvio come root non provato. Nulla e' scrivibile da pvsdev in /var/www.

## Blocco 77 - 2026-11-30 - primo giro degli scenari: NON VALIDO
- failure_paths 17 PASS / 4 FAIL, partial_clips 8/4, idempotency 8/2.
- Causa, vista nel log e nel codice: mancavano `LUMA_DIRECT`, `FAL_FALLBACK_ENABLED` e il login della posta. Risultato: nessuna chiamata a Luma diretto (passaggio a fal/Veo finti) e mail saltate. Anche alcuni PASS erano vuoti. Risultati conservati in `results_run1_missing_settings/`.

## Blocco 78 - 2026-11-30 - secondo giro
- Cambiato solo `env.sh`: `LUMA_DIRECT=true`, `FAL_FALLBACK_ENABLED=false`, login di posta finto. Codice e script degli scenari invariati. Fonti: FAL_FALLBACK_ENABLED=false e' documentato per la produzione, Luma diretto per l'istanza di test; il valore attuale di LUMA_DIRECT in produzione non e' stato letto.
- failure_paths 17 PASS / 4 FAIL (T1a, T1b, T1c, T1g: il job resta awaiting_approval; T1 = rischio accettato il 2026-11-20). partial_clips 11/1 (P1e, difetto noto del test). idempotency 10/10. webhook 10/10, con riavvio.
- T5, primo tentativo: FAIL per un errore nello script usa e getta (nome del file video sbagliato, qualita' Kling). Il job era `done` e il video esisteva.
- Connessioni esterne, lette ogni 0,5 s: nessuna vista (quelle molto brevi possono sfuggire). Nessun Traceback. Controlli Whisper: NON ESEGUITI. Loghi: non usati.

## Blocco 79 - 2026-11-30 - T5 ripetuto e spegnimento
- Prima di ripetere T5: istanza riavviata con `env.sh`, perche' il test webhook l'aveva riavviata con l'avvio automatico acceso.
- T5: PASS (job finto 5cf8647e `done`, video 1920x1080 di 27,5 s, 6 chiamate finte a Luma, nessuna connessione esterna vista leggendo ogni 0,2 s, nessun Traceback).
- Istanza spenta. T7: PASS (commit, processo e HTTP 200 della produzione invariati; nessun file di pvsdev in /var/www).
- Spesa 0. `pvs-deploy` non lanciato. Nulla cancellato in nessuna cartella `jobs/`.

## Blocco 80 - 2026-11-30 - documenti, commit e pull request
- Aggiornati AUTOMATION_TEST_PLAN.md, status.md e backlog.md (DOC-2026-11-30f) e creato questo registro, nello stesso commit del codice. La pull request verso main la unisce Michele. L'esito di push e apertura e' riportato in chat.

## Blocco 81 - 2026-12-01 - registro in docs/, backlog, regola degli avvisi (pvsdev, solo documenti, spesa 0)
- Richieste di Michele: registro e ogni LETTURA in `docs/registro.md`; tre voci di backlog a bassa priorita', senza codice; destinatario degli avvisi confermato; leggere con attenzione i documenti principali prima di ogni altro passo.
- Letti: CLAUDE.md e ARCHITECTURE.md interi; di status.md le regole di lavoro all'inizio, le protezioni fisse, la parte sulle notifiche del 2026-10-06 e le sezioni dal 2026-11-16 in poi (quella del 2026-11-20/23 solo in parte); di backlog.md le parti su notifiche, 3D e scelta delle foto e le voci dal 2026-11-17 in poi (una parte, fra il 2026-11-24 e il 2026-11-25, solo a tratti); di AUTOMATION_TEST_PLAN.md mappa, requisiti, parte del piano di controllo e ultime sezioni; QUALITY_CRITERIA.md e LEARNING_LOOP.md. Le sezioni piu' vecchie di status.md e backlog.md NON sono state rilette per intero: solo ricerca per parole.
- Trovato: gli avvisi passano gia' da un punto solo (`maintenance_scheduler.send_notification`: cruscotto, mail, push) e i destinatari sono letti da `load_alert_emails`. La lista in produzione e quella del repository coincidono (confronto senza mostrarla). Non avevo usato questa informazione: errore mio.
- Fatto: `git mv registro-operativo.md docs/registro.md`; riferimento corretto in CLAUDE.md; DOC-2026-12-01a aggiunto a status.md e backlog.md. Le citazioni nelle sezioni vecchie restano (append-only) e sono corrette dalla sezione nuova.
- Nessun codice modificato, nessun avviso inviato, `pvs-deploy` non lanciato. Commit nello stesso branch della pull request n. 1, ancora aperta: la unisce Michele.

## Blocco 82 - 2026-12-01 - merge della pull request n. 1 e nuova regola di revisione (pvsdev, spesa 0)
- Michele ha unito la pull request n. 1 (merge 080b471). Controllo: ac147e4 e' in main e il contenuto del branch e' uguale a main, quindi il branch `p11-fake-instance-pvsdev` si puo' cancellare da GitHub.
- `sudo pvs-status`: produzione al commit 3503b7c, HTTP 200, nessun job in corso; draft 39, done 51, awaiting_approval 6, failed 8, interrupted 1. Differenza tra produzione e main: documenti e due script dell'istanza finta. Nessun rilascio.
- Regola di revisione di Michele e Opus aggiunta a CLAUDE.md (sezione "Review rule"). Restano validi: ok di Michele per ogni spesa e per ogni `pvs-deploy`, LETTURA prima del codice, requisito confermato.
- GitHub (solo lettura): nessuna regola di protezione attiva su main. La pull request n. 1 risulta aperta dall'account proprietario. I permessi letti sono quelli dell'account, quindi i limiti del token NON sono stati verificati.

## Blocco 83 - 2026-12-01 - letture sulla produzione (pvsdev, sola lettura, spesa 0)
- Errore nel log: un solo evento (righe 4557-4566), `KeyError: 'RGBA'` durante `POST /jobs/`. Le righe non hanno data. Dopo ci sono 5 avvii del server (4700, 6191, 6204, 6586, 6659) e nessun nuovo Traceback. Corrisponde all'errore corretto il 2026-11-27 in photo_format.py. Che sia proprio quello resta molto probabile, non provato.
- R2 (righe del log di 4724f243): avvio 2%, 5%; `POST /stop` 200 (riga 6259); miglioramento della foto finito e 20% (6435-6436); "Cancellation requested" e 35% "Fermato dall'utente" (6437-6438); dopo il riavvio `running->interrupted`, avviso inviato (email e push True, righe 6581-6583). Causa: vedi LETTURA A.
- Job in attesa di approvazione (nessuno modificato):
  - 0fb0ec48, 10e6e3b5, a49a2b7d: senza partner, 3 scene, nessun video finale.
  - 3fcff5a9, 50472245: source relinx ma callback locale e riferimento di prova "T-"; nome del partner non trovato nell'elenco letto. 6 scene, nessun video finale, keep=True.
  - 748be538: job REALE di Relinx, 6 scene, 12 clip, video finale del 2026-11-17 08:55, 3 rework, `released=True` ma stato `awaiting_approval`. Il rilascio richiede lo stato `done` (`release_job`), quindi lo stato e' cambiato dopo. Dal codice, GET /v1/videos risponde `in_review` e il download del partner risponde 400. Non verificato con una richiesta vera. Data del rilascio ed esito del webhook non sono nel job (l'esito si salva dal 2026-11-20). `reject_job` rifiuta un job gia' rilasciato.
- R3 (verdetti QC salvati in job_meta.json, clip video): 58 job, 323 verdetti: 246 pass, 63 flag, 14 reject; tutti con motore claude, nessun errore. Ottobre: 41/9/4. Novembre: 205/54/10 (per data di creazione del job).
  - Segnali sui flag: nuova struttura 55, geometria 1, altro 8. Sui reject: nuova struttura 12, spazio diverso 3, persone 2, geometria 2. Una clip puo' avere piu' segnali.
  - Limiti: un rework sostituisce il risultato precedente; ci sono anche job di prova e possono esserci copie; non ci sono etichette umane. NON misura la precisione del QC. La definizione completa di R3 e' in `controlli-opus.md`, che da qui non si legge: Opus deve dire se basta.
- Registro del giudice (`standard_shadow_events.jsonl`): 102 eventi, 58 con `plan_check`. Dall'accensione delle domande extra: 18 eventi, 18 clip diverse di 3 job (575efc11: 8, da983c2e: 6, 1f6eb67f: 4). Tutte le 18 risposte contengono anche `plan_check`.

## Blocco 84 - 2026-12-01 - LETTURA A: "stop" durante la prima generazione (NESSUN codice scritto)
- Tocca lo stato dei job: servono il requisito confermato da Michele, un sotto-agente nuovo sul diff e la revisione di Opus con il numero della pull request. Punto di ritorno: 080b471 (main); produzione 3503b7c.
- Esiste gia' (api_server.py):
  - `stop_job` (2832-2845) scrive `cancel_requested` e salva. Lo chiama solo ui.html (riga 608).
  - `run_pipeline` (4614-5018): la sua `update` (4632-4634) cambia lo stato solo in memoria. Il controllo dello stop (4807-4812) chiama `update("stopped")` e poi fa `return`. I salvataggi (4908, 4944, 4958, 4976, 5001, 5010) vengono tutti dopo e non c'e' un `finally`.
  - La seconda `update` (4162-4165) salva gia' con `_save_job`.
  - `_save_job` (568-578) e' l'unico punto che scrive job_meta.json e registra lo stato (`status_log.note_status`).
  - La ripresa (686-711) accetta gia' `interrupted` e `stopped` e toglie `cancel_requested`.
  - `job_recovery.py`: `ORPHAN_STATES` = running, queued. Per questo, dopo il riavvio, lo stop diventa `interrupted`.
- Flussi: `run_pipeline` e' l'unica pipeline della prima generazione (chiamate alle righe 711, 1237 e 1294: ripresa, nuovo job, avvio di una bozza). Il rework ha il suo percorso e non viene toccato. Da rivedere prima del codice: i chiamanti nei flussi URL e partner. "stopped" compare solo in api_server.py (cercato anche in ui.html e operator_page.html).
- Estensione proposta: una riga, `_save_job(job_id)`, tra `update("stopped", ...)` e `return`. Usa la funzione esistente: nessuna funzione, modulo, interruttore o costante nuovi. Non si fa salvare sempre la `update` della pipeline, perche' aggiungerebbe scritture a ogni passo e cambierebbe piu' del necessario.
- Non cambia: il controllo avviene solo prima di ogni clip. Uno stop durante foto o voce aspetta la fine di quei passi, che possono costare; uno stop durante l'ultima clip non viene letto da questo ciclo.
- Fuori da questa LETTURA, da decidere: (1) `stopped` e `interrupted` non sono nella mappa del partner, quindi Relinx vede `processing`; (2) i job davvero bloccati e il rinvio dello stesso external_ref; (3) un job gia' rilasciato che torna in revisione (caso 748be538).
- Test proposti sull'istanza finta (NON ESEGUITI): S1 stop prima della prima clip: stato `stopped` su disco; S2 riavvio: resta `stopped`; S3 ripresa: arriva a `done`, `cancel_requested` tolto; S4 stop dopo almeno una clip: le clip restano; S5 job senza stop: stesso esito di prima. AUTOMATION_TEST_PLAN.md va aggiornato nello stesso commit del codice.

## Blocco 85 - 2026-12-01 - LETTURA B: `plan_check` nel prompt del giudice (NESSUN codice scritto)
- Esiste gia' (clip_standard.py): `plan_lines` (205-212) aggiunge la domanda; `evaluate` (riga 265) costruisce un prompt solo: testo del giudice, con le domande extra se accese, piu' la riga geometrica e `plan_lines`; `record` (riga 302) salva `plan_check`. Fuori da questo file lo citano solo i test (S26, S28) e vecchi script di patch o documenti. Nei file .py non ho trovato una decisione che lo legga.
- Dati: 58 risposte. past_target: 6 si', 52 no. direction_matches_plan: 35 si', 23 no. more_than_planned: 30 a_lot, 24 a_little, 4 no. Senza etichette umane questi numeri non dicono se la domanda e' utile.
- Rischio: le 18 clip con le domande extra usano lo stesso prompt con `plan_check`. Toglierlo prima della fine della misura (40 clip o 14/12) potrebbe cambiare le risposte e renderebbe le clip prima e dopo non confrontabili.
- Proposta: spostare la rimozione a dopo la lettura della misura. Richiede una decisione di Michele, perche' la scadenza attuale e' il 7/12. Togliere allora solo la domanda; per i campi salvati e il parametro `plan` (usato anche per registrare il piano) servira' una nuova ricerca dei chiamanti. Nessuna soglia del QC cambia.

## Blocco 86 - 2026-12-01 - documenti (pvsdev, spesa 0)
- Aggiornati CLAUDE.md, status.md, backlog.md (DOC-2026-12-01b) e questo registro sul branch `docs-review-rule-and-readings`. Nessun codice dell'app modificato, quindi vale il punto 1 della regola: nessun sotto-agente. Nessun file di produzione modificato, nessun avviso inviato, `pvs-deploy` non lanciato. Push e pull request riportati in chat.

## Blocco 87 - 2026-12-01 - LETTURA A completata PRIMA del codice, requisito confermato
- Requisito confermato da Michele il 2026-12-01: se si preme stop durante la prima generazione, il job resta "fermato" anche dopo un riavvio, conserva le clip gia' pronte e puo' riprendere.
- CORREZIONE al blocco 84: "stopped" NON compare solo in api_server.py. La ricerca usava solo le virgolette doppie. `ui.html` (riga 1004) mostra gia' il pulsante "Riprendi" per `interrupted` e `stopped`. `gial_start.py` ferma la serie per qualunque stato imprevisto. Nessuna modifica serve in questi due punti.
- Chiamanti verificati: `create_job` (riga 1237), `start_generation_for_draft` (1294; bozze manuali, URL e partner, e anche l'avvio automatico, riga 3283), `resume_interrupted_job` (711). Usano tutti `run_pipeline`, quindi basta il suo unico ramo di stop.
- Differenza visibile: dopo un riavvio il job fermato resta `stopped`. Non diventa `interrupted`, non parte l'avviso di recupero e il job non compare tra quelli in attesa (`isPendingApproval`, ui.html riga 904, comprende solo `interrupted`). Il pulsante "Riprendi" resta.
- Conservazione: `retention_policy.is_protected` protegge running e queued. `stopped` e `interrupted` hanno la stessa protezione (provato con la funzione pura su una cartella temporanea: entrambi non protetti se fermi da oltre 14 giorni e senza keep). `/diagnostics`, che cancella, passa gli stati in memoria: li' il job e' gia' `stopped`. `maintenance_scheduler` legge dal disco, ma in quel punto controlla soltanto. Quindi nessun caso nuovo di cancellazione da `/diagnostics`.
- Nota separata: la cancellazione automatica dei job oltre la soglia del disco esiste gia' (decisione del 2026-11-02) e non viene toccata.
- Unica modifica all'app: `_save_job(job_id)` nel ramo di stop di `run_pipeline`. Serve anche un test che esegua il ramo vero, piu' S1-S5 sull'istanza finta. Regola 3: sotto-agente nuovo sul diff e revisione di Opus.

## Blocco 88 - 2026-12-01 - codice e test della LETTURA A (pvsdev, istanza finta, spesa 0)
- Risposte di Michele: il nuovo canale delle notifiche funziona; requisito dello stop confermato; per il giudice servono dati e, se mancano, va preparata una simulazione, altrimenti si rimanda; 748be538 era quasi certamente una prova e il problema dei corridoi dovrebbe essere gia' corretto nel codice.
- Modifica: una riga in `run_pipeline` (commit 58c35a0). Nuovo script di prova `fake_stop_resume.py`.
- Prima versione: 11 PASS / 4 FAIL senza correzione, ma S2b passava anche con il difetto (controllava troppo presto e cercava l'id del job). Corretto S2b: 10/5 senza e 15/0 con la correzione.
- Versione finale, dopo la revisione (blocco 89), stesso script nelle due prove: 11 PASS / 5 FAIL senza la riga (tolta solo per la prova, poi rimessa identica al commit) e 16 PASS / 0 FAIL con la riga. Nessun Traceback nel log dopo l'ultimo riavvio. Risultati in `/home/pvsdev/pvs_fake/results_stop/`. Istanza spenta, produzione HTTP 200.

## Blocco 89 - 2026-12-01 - revisione del sotto-agente nuovo: APPROVE WITH NOTES, nessun blocco
- Ha letto il commit 58c35a0 senza il contesto del lavoro e senza eseguire gli scenari. Le modifiche successive a test e documenti NON sono state riviste di nuovo. La riga dell'app e' rimasta identica.
- Accolti nel test: conteggio dei modelli video di fal, orario dei file delle clip, cambio di processo a ogni riavvio, stato anche in memoria in S4c, controlli su cartelle, indirizzo e chiave, controllo positivo S6. Corrette le frasi troppo ampie nel piano di test. Righe FMEA proposte, senza punteggi.
- Da decidere (punto 1): dopo un riavvio, un job partner fermato non manda piu' l'avviso e non compare tra quelli in attesa. Relinx continua a vedere `processing`, il rinvio con lo stesso external_ref restituisce il job fermato e "Rifiuta" non accetta `stopped`. I problemi con il partner esistevano gia'; la perdita degli avvisi nasce da questa modifica. Il messaggio sui possibili doppioni suggerisce proprio di fermare il job.
- CORREZIONE al blocco 87 ("nessun caso nuovo di cancellazione"): la protezione dello stato e' la stessa, ma il recupero dopo un riavvio salva il job e fa ripartire i 14 giorni. Un job gia' `stopped` salta quel salvataggio, quindi puo' diventare cancellabile PRIMA, solo se il disco supera la soglia e il job non ha keep. Verificato in `recover_orphans` e `last_activity`. Da valutare con Opus prima del rilascio.
- Note non risolte: salvataggi sovrapposti tra `/stop` e la pipeline (simulati dal revisore forzando la sovrapposizione: 12 casi su 400, NON e' la frequenza in produzione); i job senza `cost_actual` non contano nel tetto di spesa delle 24 ore; la prima generazione puo' restare `queued` su disco. La seconda e la terza esistevano gia'; per la prima questa modifica aggiunge una scrittura concorrente.

## Blocco 90 - 2026-12-01 - corridoi, giudice e cancellazioni in `_test_scratch` (sola lettura, spesa 0)
- Corridoi: in produzione ci sono la regola `hall` (5a2d022, 2026-11-17: esclude anche le foto scattate in un passaggio con piu' aperture) e la protezione per un'apertura al centro (b835c1a, 2026-11-16, nata da 748be538 scena 4). status.md riporta corridoi esclusi su fd52a881 e da983c2e. NON provato: la stessa foto di 748be538 con il codice attuale. Il partner del job risulta "Relinx", con callback esterno: che fosse una prova non si vede dai dati. Job non modificato.
- LETTURA C (giudice, NESSUN codice scritto, NESSUNA spesa). Esistono `clip_standard.evaluate` (accetta `plan`, misura e chiama il giudice senza scrivere nel registro), `exp_validate.py rejudge` (solo clip 360p delle prove) ed `exp_judge.py` (prompt senza domande extra). Nessuno rifa' il giudice su clip di produzione con e senza il piano, quindi serve uno script di esperimento che chiami `evaluate`. Non scrive nei job ne' nel registro di produzione.
  - Dati: 38 clip di produzione di 7 job, con il piano salvato e il file non cambiato dopo l'evento; 40 clip di prova leggibili nella copia del 2026-11-26. Etichette trovate solo per le 20 del secondo giro (5 bad, 15 ok). I documenti si contraddicono: il 23/11 dicono 40 clip etichettate da Michele, il 24/11 nessuna etichetta umana. L'origine delle 20 va confermata. Un file del backup non era leggibile e non e' stato aperto.
  - Analisi gratuita delle risposte salvate (18 leggibili su 20; versione iniziale delle domande): N 3/4 difetti e 2/14 falsi allarmi; X 3/4 e 2/14; (N o X) e new_max>0.05: 2/4 e 0/14. Campione troppo piccolo per decidere.
  - Prova proposta: 38 clip x 3 chiamate (due uguali con il piano, per misurare il rumore, e una senza) + 20 clip etichettate x 2 chiamate senza piano = 154 chiamate. Con il costo gia' misurato (1,24 EUR per 120 chiamate, senza il piano) circa 1,6 EUR; tetto 3 EUR. Serve l'ok di Michele alla spesa; chi esegue e con quale chiave e' da definire (pvsdev non ha chiavi).
  - Le 18 risposte di produzione restano separate: le clip rigiudicate non contano per arrivare a 40.
- LETTURA D (cancellazioni, NESSUN codice scritto): `maintenance_scheduler.clean_test_scratch` (438-452) cancella da `jobs/_test_scratch` gli elementi piu' vecchi di 3 giorni. La chiama solo il giro di manutenzione quando esegue `test_scratch_size` (608-609, ogni 360 minuti). Esiste dal 2026-07-08. Contrasta con la regola di non cancellare mai nulla sotto `jobs/`. La cartella e' vuota e la sua data di modifica e' il 2026-11-30 18:30. La causa e' coerente con il codice; un registro delle cancellazioni non e' stato trovato.
  - Le copie giornaliere (conservate 30 giorni) hanno ancora file della cartella: 115 il 23/11, 301 il 26/11, 24 il 30/11, 0 il 1/12. Non e' dimostrato che contengano tutto. Nessun ripristino fatto.
  - Da decidere: fermare la cancellazione e lasciare solo l'avviso sulla dimensione, che esiste gia' (`check_test_scratch`). Prima del codice vanno cercati tutti gli usi di `cleanup`. Per il blocco 89 resta aperta anche la cancellazione dei job oltre la soglia del disco (decisione del 2026-11-02), che pure contrasta con la regola.
- Il passaggio di produzione al nuovo canale delle notifiche e' stato dato a Michele come blocco di comandi. L'esito non e' ancora arrivato.

## Blocco 91 - 2026-12-01 - risposte di Michele, notifiche, controllo di 748be538 (spesa 0)
- Notifiche: Michele ha eseguito il blocco 3. Output: un solo canale attivo, quello nuovo; produzione HTTP 200. Un avviso inviato dall'app di produzione sul nuovo canale NON e' ancora stato visto: il vecchio canale resta nell'app di Michele fino ad allora.
- Decisioni di Michele: il partner vede "in lavorazione" fino a rilascio o fallimento (LETTURA E); la pulizia dei file di prova deve restare automatica e con pochi avvisi (LETTURA F); "Ok" alla prova del giudice con tetto di 3 EUR. Dalla risposta non si capisce se le 20 etichette sono sue, quindi l'origine resta da confermare. La proposta di tenere i job fermati tra quelli in attesa non ha avuto una risposta esplicita.
- 748be538 (sola lettura): nel log dell'app non c'e' nessuna richiesta partner per questo job. Le 61 GET riuscite per id su /v1/videos riguardano da983c2e. Il log parte da circa il 2026-11-20, quindi non copre i giorni del job. I log di nginx non sono leggibili e non sono stati aperti. Il job usa la chiave Relinx attiva, un external_ref "crm" e un callback su relinx.it con token, come gli altri job di questo partner (da 2026-10-29 a 2026-11-16). Nei dati NON c'e' traccia di una simulazione; non si puo' escludere una prova fatta da Relinx. Job non modificato, nessuna richiesta inviata a Relinx.

## Blocco 92 - 2026-12-01 - script della prova del giudice (LETTURA C), spesa 0
- Nuovo `exp_rejudge_prod.py` (strumento di esperimento, non importato dalla produzione) con `test_exp_rejudge_prod.py`. Usa `clip_standard.evaluate` cosi' com'e'. I moduli clip_standard, vision_analysis e listing_scraper sono stati confrontati con la produzione (esito in chat).
- Sicurezza: senza `--go` non chiede nulla. Il tetto non puo' superare 3 EUR e vale anche tra piu' esecuzioni. Ogni chiamata viene registrata con il costo massimo (0,05 EUR) prima di partire; un costo sconosciuto conta 0,05; si ferma dopo 3 errori di fila o se una chiamata costa piu' di 0,05. Scrive solo il file OUT (mai nell'app, nella cartella delle etichette o in una cartella jobs/) e i fotogrammi temporanei.
- Test: RJ1-RJ15 PASS. Giro sui dati veri senza spesa: 38 clip di produzione (114 chiamate) e 20 etichettate (40), in tutto 154, circa 1,59 EUR.
- Prova con il codice vero, le clip vere e il client Claude FINTO: 154 risposte su 154. 76 prompt con il piano e 78 senza, tutti con le domande extra e 6 immagini. La risposta valida era aggiunta dalla prova, quindi le differenze stampate NON sono risultati. Un giro precedente, con le risposte finte normali, si e' fermato dopo 3 risposte non utilizzabili, come previsto. Misura geometrica disponibile per 32 clip di produzione su 38 e per tutte le 20 etichettate. Nessun file nuovo sotto jobs/; registro di produzione identico.
- NON ESEGUITO: la prova vera (a pagamento). pvsdev non ha chiavi: la lancia Michele come root.

## Blocco 93 - 2026-12-01 - LETTURA E: stati che vede il partner (NESSUN codice scritto)
- Requisito di Michele (2026-12-01): il partner vede "in lavorazione" finche' il video e' rilasciato o il job e' fallito, anche se il job e' fermo. Le scadenze per i job in lavorazione da troppo tempo si decidono dopo.
- Esiste gia' (api_server.py): `_map_internal_status_to_partner_status` (2106-2124) e' l'unica mappa. La usano `_partner_status_payload` (2147), la risposta a un external_ref ripetuto (2215) e la creazione (2299). Oggi draft, awaiting_approval e done non rilasciato diventano `in_review`; gli stati sconosciuti, compresi stopped e interrupted, diventano gia' `processing`. `video_url` compare solo con done e released.
- Estensione proposta: solo quella funzione. failed -> failed; done e rilasciato -> completed; tutto il resto -> processing. Nessuna funzione, costante o interruttore nuovi. Va aggiornato anche il commento alle righe 2073-2080. I webhook non cambiano.
- Da aggiornare insieme, perche' aspettano `in_review` e altrimenti andrebbero avanti fino al tempo massimo: `relinx_pilot_check.py` (215), `prod_post_payload.py` (73), `prod_dryrun.py` (96); poi `exp_volume.py` (65-67, legge quel testo dal log) con il suo test, e `test_partner_failure.py` (P7, P8). Prima del codice: ricerca completa negli script e nei flussi vecchi e nuovi.
- Contratto: `in_review` fa parte dei 5 stati concordati il 2026-09-30. `processing` esiste gia', ma Relinx potrebbe usare `in_review`: va avvisato PRIMA del rilascio (lo fa Michele).
- Caso aperto: un job gia' rilasciato che torna in revisione (748be538) tornerebbe `processing`, non `completed`. Da decidere a parte: il download oggi richiede lo stato `done`.
- Regola 3 (Relinx): requisito confermato, sotto-agente nuovo, revisione di Opus.

## Blocco 94 - 2026-12-01 - LETTURA F: pulizia automatica dei file di prova (completa la LETTURA D; NESSUN codice scritto)
- Requisito di Michele: niente cancellazioni sotto jobs/, ma pulizia automatica, pochi avvisi e un sistema il piu' possibile autonomo.
- Esiste gia': `clean_test_scratch` (cancella dopo 3 giorni), `check_test_scratch` (stato "warn" da 500 MB; non e' in `WARN_ALERT_CHECKS`, quindi da solo non manda avvisi) e ui.html (3663-3672), che mostra il risultato. La cartella e' usata da 17 strumenti `exp_*` e da altri (tra cui clip_pace, sync_preview, video_library, learning_seed, /test-scratch/): cambiarle posto li romperebbe.
- Proposta: estendere `clean_test_scratch`, senza un secondo meccanismo. (1) Gli elementi vecchi vengono SPOSTATI in una cartella di recupero FUORI da jobs/ (regola di ARCHITECTURE.md: "Move to a recovery folder instead"), sullo stesso disco e senza sovrascrivere. (2) Dalla cartella di recupero vengono cancellati dopo una scadenza. Sotto jobs/ non si cancella nulla. Avviso solo se lo spostamento o la pulizia fallisce.
- Valori PROPOSTI, da confermare: spostamento dopo 14 giorni (oggi la cancellazione avviene dopo 3), cancellazione dopo altri 30. Servono un percorso e una costante nuovi. Per ogni elemento spostato va salvata la data, altrimenti i 30 giorni partirebbero dalla data del file.
- Controlli nei test: link simbolici, nomi uguali, date, errori a meta', percorso di recupero sbagliato o dentro jobs/, e il fatto che la cancellazione non possa mai entrare in jobs/. Serve la revisione di un sotto-agente; chiederei anche quella di Opus.
- Non cambia la cancellazione automatica dei job quando il disco supera la soglia: anche questa contrasta con la regola e va decisa a parte. Spostare i job sullo stesso disco non libererebbe spazio.
- Recupero dai backup (solo piano): nelle copie dal 2026-11-23 al 2026-11-30 ci sono 351 versioni diverse dei file (percorso + dimensione), circa 331 MB. In tre copie (24, 25 e 26/11) 2 file non sono leggibili da pvsdev. Proposta: root COPIA le copie diverse in una cartella fuori da jobs/ e dai backup, una sottocartella per data, senza sovrascrivere, e confronta numero e dimensione. Le copie di backup non si toccano. La prima scade intorno al 2026-12-23.

## Blocco 95 - 2026-12-01 - documenti e pull request
- Aggiunte al backlog le tre voci sugli agenti chieste da Michele (DOC-2026-12-01d). Aggiornato status.md. Nessuna modifica al codice dell'app (punto 1 della regola), nessun rilascio. Push e pull request riportati in chat.
