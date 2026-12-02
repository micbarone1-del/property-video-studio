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

## Blocco 96 - 2026-12-01 - risposte di Michele, prova del giudice avviata, origine delle etichette
- Risposte: (1) ok agli stati per il partner (LETTURA E); (2) si' alla pulizia 14 + 30 giorni, ma solo dopo aver controllato la coerenza con tutte le routine e i tempi di conservazione, da confermare anche con Relinx; (3) Michele non ricorda chi ha dato le etichette; (4) ok a tenere i job fermati nella lista di quelli in attesa, senza nuovi avvisi.
- Prova del giudice avviata da Michele (blocco 4; lo script parte solo se la sua impronta e' quella provata). Lettura intermedia: 9 risposte, 0,170 EUR contati, compresi 0,05 riservati alla chiamata in corso. Media circa 0,013 EUR per chiamata, quindi circa 2 EUR in tutto se resta uguale (la stima era 1,59; tetto 3). Nessun risultato ancora.
- Etichette del secondo giro (`labels_1123_181131.json`, scritto da root il 2026-11-23 alle 19:35 UTC): ORIGINE NON PROVATA. Il documento della sera del 23/11 dice "etichettate da Michele". Il documento principale dello stesso giorno riporta che Michele aveva chiesto di farlo senza la sua revisione e status.md del 24/11 dice "nessuna etichetta umana". Confronto con la lettura automatica (`rotq`): "leggera" compare sia tra le difettose (4 su 5) sia tra le buone (12 su 15) e `extended_scene` e' vero in 3 difettose su 5, quindi le etichette non coincidono con nessuno dei due campi. Questo non prova che siano di Michele. Le clip HYF e SDL, riviste da Michele, sono del PRIMO giro. Finche' non c'e' conferma, questi risultati non bastano per una decisione.

## Blocco 97 - 2026-12-01 - LETTURA G: tempi di conservazione (sola lettura, NESSUN codice scritto)
| Cosa | Durata attuale | Dove |
|---|---|---|
| File di prova in `jobs/_test_scratch` | 3 giorni, poi cancellati | `clean_test_scratch`, controllo ogni 360 minuti |
| Job (foto, clip, video) | nessuna scadenza; con disco >= 80%, fino al 65%, i job fermi da almeno 14 giorni senza keep e non running/queued | `retention_policy`, `/diagnostics` |
| Backup giornalieri di jobs/ (con `_test_scratch`) | 30 giorni | backup_v2 |
| Backup settimanale completo | 28 giorni | backup_v2 |
| Configurazione nei backup | 30 giorni | backup_v2 |
| `jobs_2026-11-23_0300.tar.gz` | nessuna: il nome non rientra tra quelli cancellati da backup_v2 | scelta manuale di Michele |
| Campioni di salute; finestra dei doppioni; media per i costi fissi | 31 giorni; 30 giorni; 30 giorni | `health_kpi`, `partner_duplicates`, `api_server` |
| Istanza di test (3,5 GB), istanza finta (396 MB), libreria (137 MB), pvs_ab, pvs_eval | nessuna pulizia trovata nel codice letto | cartelle fuori da jobs/ di produzione |
| Copie cifrate inviate per posta | non gestita dall'app | casella di posta |
Valori letti nel codice e nello script di backup. Le variabili PVS_RETENTION_* e PVS_BK_* possono cambiarli: i valori attivi non sono stati letti. I crontab di root non sono leggibili, quindi l'elenco puo' essere incompleto.
- Testi per il partner, NON applicati dal codice: backlog voce 48 (foto 30 giorni dopo la fine, video 90 giorni, link con scadenza 7 giorni rinnovabili); DPA_DRAFT.md (bozza: foto e video dei test entro [30] giorni dalla FINE della fase di test, backup inclusi); R05 (video disponibile per almeno 30 giorni, proposta). RELINX_QUESTIONS Q2 chiede la durata del link: risposta non trovata.
- INCOERENZE:
  1. Con il disco pieno un job puo' essere cancellato dopo 14 giorni, prima dei 30 (foto) e 90 (video). Senza pressione sul disco resta senza scadenza.
  2. I backup possono conservare i dati per altri 28-30 giorni dopo la cancellazione dalla cartella di produzione. Il tar del 23/11 non ha scadenza. La bozza del DPA dice che i backup seguono la stessa scadenza.
  3. Il link di download attuale non mostra una scadenza nel codice letto (la voce 48 ne prevede 7). I video cancellati rendono inutilizzabile il link.
  4. File di prova con 14 + 30 giorni: circa 44 in tutto (14 in jobs/ + 30 nel recupero). I backup giornalieri arrivano circa alla stessa data, perche' l'ultima copia che li contiene dura 30 giorni. E' coerente con i backup, ma supera 30 giorni dalla creazione; la bozza del DPA pero' parte dalla fine dei test. Se contengono foto o video di agenzie, la durata va confermata con Relinx. Una copia recuperata dai backup in una cartella separata allungherebbe i tempi: deve avere una scadenza.
  5. I job cancellati escono dai calcoli a 30 giorni (costi, doppioni, KPI): se un job viene cancellato prima, i dati sono incompleti.
- CONCLUSIONE: la condizione di Michele (coerenza) NON e' soddisfatta. Il codice della LETTURA F resta fermo: prima una tabella unica dei tempi, decisa da Michele e confermata da Relinx dove riguarda i loro dati. Niente e' stato cambiato, cancellato o ripristinato.

## Blocco 98 - 2026-12-01 - LETTURA E aggiornata e lista dei job fermati, PRIMA del codice
- Requisiti confermati da Michele il 2026-12-01: (E) il partner vede `completed` solo con il video finito e rilasciato, `failed` se il job fallisce, `processing` in ogni altro caso; (lista) i job fermati restano tra quelli in attesa, senza nuovi avvisi. Le scadenze restano nel backlog.
- E, ricerca completa: la mappa e' una sola (LETTURA E, blocco 93). I webhook inviano solo `completed` o `failed`: nessuna modifica. Un job partner nasce `queued` e diventa `draft` quando la bozza e' pronta. Le tre attese di `in_review` sono in `relinx_pilot_check.py`, `prod_post_payload.py` e `prod_dryrun.py`; il testo del log letto da `exp_volume.py` (e dal suo test) cambia.
- Una sola funzione nuova negli STRUMENTI di prova, non nell'app: `partner_wait_over(stato, cartella, id)` in `relinx_pilot_check.py`, usata anche dagli altri due. L'attesa termina con completed o failed, oppure quando lo stato interno e' draft, awaiting_approval o done (gli stessi casi di `in_review` di oggi). Serve perche' `processing` non distingue piu' una bozza pronta. Per `prod_post_payload.py` legge la cartella di produzione solo se il server e' quello locale di produzione (127.0.0.1:8000); con un altro server conta solo la risposta del partner.
- Lista: `isPendingApproval` in ui.html (904) e' l'unica definizione per contatore, riga in evidenza e apertura automatica dei gruppi della libreria; si aggiunge `stopped`. Il cruscotto operatore usa una regola diversa (`j.stops || j.needs_operator`) e non conta nemmeno `interrupted`: NON viene cambiato. Nessun avviso nuovo.
- Nell'app nessuna funzione, modulo, interruttore o costante nuovi. Punto di ritorno: il branch della pull request 3 (f648e7a); produzione 3503b7c.
- Test: mappa con tutti gli stati, anche sconosciuti e con rilascio; attesa degli script; testo del log; lista. Aggiornare le aspettative P7/P8 e AUTOMATION_TEST_PLAN.md nello stesso commit. Regola 3 (Relinx): sotto-agente nuovo e revisione di Opus; Relinx va avvisato prima del rilascio. Un job gia' rilasciato che torna in revisione (748be538) diventa `processing`: caso ancora aperto.

## Blocco 99 - 2026-12-01 - codice, test e revisione di stati partner e lista (pvsdev, istanza finta, spesa 0)
- Commit dd0bf09 dopo la LETTURA (a57e429). Test scritti prima del codice: 8 FAIL piu' PL1; dopo la modifica PASS. PS9 aveva un errore (leggeva anche i commenti), corretto. Regressione: 7 file con exit 0, piu' test_partner_failure e test_exp_volume.
- Istanza finta: T3 e T2 15 PASS / 0 FAIL; LV1 PASS (23 job partner); LV2 PASS (video finito: `processing`, poi dopo il rilascio `completed`, link e download). Script LV1/LV2 usa e getta; il suo output e' in `/home/pvsdev/pvs_fake/results_states/`. Nessun Traceback dopo LV1 e LV2, istanza spenta.
- Sotto-agente nuovo: APPROVE WITH NOTES, nessun blocco introdotto. Ha eseguito i quattro test consentiti e provato tre difetti volontari insieme in una copia: i primi test non li vedevano. Non ha eseguito gli scenari dell'istanza finta.
- Accolti: PS9 piu' rigoroso, PS11, PS12, PL6 (i tre difetti, ripetuti uno alla volta in una copia, ora falliscono); `prod_post_payload.py` mostra lo stato interno e segnala il tempo scaduto; il registro dello strumento pilota salva lo stato interno quando termina l'attesa; nel piano di test sono segnate come superate le due voci con `in_review`. api_server.py e ui.html non sono cambiati dopo la revisione. Le modifiche successive non sono state riviste di nuovo.
- Non cambiati: il testo di aiuto della riga "job da rivedere" non cita i job fermati; il cruscotto operatore conta in modo diverso; "Rifiuta" non accetta `stopped`; con indirizzi diversi da `http://127.0.0.1:8000`, `prod_post_payload.py` usa solo la risposta del partner.

## Blocco 100 - 2026-12-01 - LETTURA H: cosa puo' ottenere il partner rispetto al rilascio (NESSUN codice scritto)
Difetti gia' presenti, trovati dal sotto-agente e controllati nel codice:
1. Un difetto nel controllo della consegna al partner, gia' presente e provato sull'istanza finta. I dettagli restano FUORI dal repository pubblico finche' non e' corretto (file privato di pvsdev, riassunto a Michele in chat). La LETTURA completa verra' pubblicata qui insieme alla correzione; prima del codice, Michele la passa a Opus.
2. Rework dopo il rilascio. `released` si scrive solo in `release_job` (4376) e non viene mai tolto. Un job rilasciato e rifatto torna `processing` e poi `completed`, con il NUOVO video mai rilasciato; `release_job` lo rifiuta perche' "already released". La correzione del punto 1 da sola non lo risolve. Tocca stato, consegna e webhook: requisito da decidere (per esempio un nuovo rilascio per il nuovo video, e cosa vede il partner nel frattempo). Riguarda anche 748be538.
3. Ricerca per external_ref. `find_video_by_external_ref` (2566-2581) prende il primo job `relinx`. Dopo un fallimento e un nuovo tentativo con lo stesso external_ref puo' rispondere con il vecchio job fallito. `_resolve_real_relinx_job` usa la stessa scelta del primo. Una richiesta ripetuta (2193-2203) puo' restituire un duplicato non fallito. Da leggere insieme, con una sola regola di scelta.
- Ordine proposto: 1 prima del prossimo rilascio che tocca Relinx; 2 e 3 subito dopo, come LETTURE separate. Per ognuno: requisito confermato, test che prima fallisce, sotto-agente nuovo e Opus.

## Blocco 101 - 2026-12-01 - documenti e pull request
- Aggiornati status.md, backlog.md (DOC-2026-12-01e) e AUTOMATION_TEST_PLAN.md. Pull request in bozza, perche' il branch contiene le precedenti. Nessun rilascio. Push e numero riportati in chat.

## Blocco 102 - 2026-12-01 - risposte di Michele e parere di Opus (sola lettura, spesa 0)
- Michele ha unito la pull request 2 (main: ffa9e71).
- Risposte: (1) si' alla correzione della LETTURA H, punto 1; (2) ok a un nuovo rilascio dopo un rework, con una domanda: se il partner ha gia' ricevuto un video, il nuovo va gestito con un altro nome? (LETTURA I, blocco 104); (3) Opus solo nei casi della regola; (4) il terminale si e' chiuso durante la prova del giudice.
- Parere di Opus, riportato da Michele (parere, non decisione): un job fermato resta nella lista, con UN avviso se e' di un partner; oltre una scadenza passa a uno stato finale e il partner puo' richiedere lo stesso annuncio; per la Fase B conta come successo solo un video `completed` entro il tempo concordato, mentre fallito, scaduto e fermo in revisione contano contro. Il messaggio NON contiene un ok alla pull request 3. L'avviso e' diverso da "nessun nuovo avviso" confermato prima da Michele: decide Michele. Niente di questo e' nel codice.
- Nuove regole: la mappa degli stati torna com'era; ogni cambio che Relinx vede (stati, campi, webhook, tempi) va proposto a Michele spiegando l'effetto e si fa solo dopo l'accordo di Relinx; le decisioni si chiedono a Michele; per la revisione di Opus tutto sta nella pull request. CLAUDE.md e' aggiornato in una pull request separata.
- Prova del giudice: pvsdev non vede nessun processo della prova, ma non puo' leggere i risultati. Non si sa ancora se sia finita o si sia interrotta. Preparato il blocco 6 per Michele (sola lettura, nessuna spesa).

## Blocco 103 - 2026-12-01 - mappa degli stati riportata al contratto (SOSTITUISCE la parte E dei blocchi 93, 98 e 99)
- `api_server.py` ripreso dal branch della pull request 4: la mappa e' identica a quella di produzione, e l'unica differenza da main e' la riga dello stop (pull request 3). L'errore di metodo: il codice era stato scritto prima dell'accordo di Relinx.
- Resta `isPendingApproval` con `stopped` (ui.html), non cambiata dopo la revisione del sotto-agente.
- Strumenti: una sola attesa, `relinx_pilot_check.partner_wait_over(stato)`, che termina con in_review, completed o failed. La usano anche `prod_post_payload.py` (che segnala ancora il tempo scaduto) e `prod_dryrun.py`. Tolta la lettura dello stato interno, che non serve piu'. `exp_volume.py`, `test_exp_volume.py` e `test_partner_failure.py` sono tornati come prima.
- Test: `test_partner_states.py` riscritto (PS1-PS6, 8 controlli): ora blocca la mappa del contratto. 8 PASS. test_partner_failure 21 PASS, test_pending_list PL0-PL6 PASS; payload, rate_limit, messages, webhook, narration_log, release_rule, rework_safety, relinx_loader ed exp_volume: exit 0. Il primo giro di tre test e' fallito solo perche' mancavano le librerie nel Python usato; ripetuti con il venv di pvsdev.
- Quattro errori volontari, uno alla volta in una copia: tutti trovati (PS1, PS1+PS2, PS4, PS5).
- Nessuna nuova revisione: l'unica modifica all'app in questa pull request, rispetto alla 4, e' quella di ui.html, gia' rivista. Strumenti e test riscritti NON sono stati rivisti. NON ESEGUITI: istanza finta dopo il ripristino, produzione, browser, strumenti su un server vero.
- Questa pull request non cambia piu' niente per Relinx e non rientra nella regola 3: non serve Opus. Resta in bozza dopo la 3 e la 4, perche' il branch contiene anche quelle modifiche.

## Blocco 104 - 2026-12-01 - LETTURA I: nuovo rilascio dopo un rework (NESSUN codice; da approvare da Michele, poi Relinx)
- Letto: il riassemblaggio riscrive il video con lo STESSO nome di file (`output_path` in `run_reassemble_only`), quindi la versione consegnata viene sostituita. Il link (`_partner_status_payload`, `_partner_webhook_payload`) dipende dall'id del job: e' lo stesso per la prima e la seconda versione. `released` si scrive solo in `release_job` e non viene mai tolto, e un secondo rilascio viene rifiutato. Dopo il rework il partner vede `completed` senza un nuovo webhook.
- Un nuovo id o un nuovo external_ref romperebbe il collegamento con l'annuncio nel CRM e potrebbe creare un doppione. Proposta: STESSO id, external_ref e link, con una versione interna (v1, v2). La v1 rilasciata resta salvata e disponibile finche' Michele rilascia la v2. Poi lo stesso link da' la v2 e parte un nuovo webhook `completed`.
- Durante il rework Relinx continuerebbe a vedere `completed` con la v1. Questo cambia la proposta precedente ("in lavorazione" durante il rework): Michele deve scegliere.
- Effetto per Relinx: oggi durante il rework vede processing o in_review e non ha il link. Con la proposta terrebbe `completed` e la v1, poi riceverebbe un secondo `completed` per lo stesso id. Da chiedere a Relinx: copiano il video o usano il link? Gestiscono un secondo `completed`? Vogliono vedere la versione nel nome del file scaricato? Un campo nuovo non e' proposto.
- Da leggere prima del codice: tutti i percorsi che riassemblano, la conservazione della v1, spazio e tempi di conservazione, duplicati, webhook in attesa. Poi serve la regola 3.

## Blocco 105 - 2026-12-01 - LETTURA H, punto 1: lettura completata (NESSUN codice)
- La lettura del percorso dell'operatore ha mostrato che la correzione prevista, da sola, non soddisfa del tutto il requisito confermato. Dettagli nel file privato e in chat, fuori dal repository pubblico.
- Il log disponibile (circa dal 20/11) non contiene richieste di download del partner. Non copre il periodo precedente e nginx non e' stato letto.
- La correzione cambia una risposta che Relinx puo' ricevere: per la nuova regola serve prima il suo accordo. Il codice non e' stato scritto.

## Blocco 106 - 2026-12-01 - risultati del giudice, accessi a da983c2e, decisioni (sola lettura; spesa gia' approvata)
- Blocco 6 (Michele, root): "Prova terminata". 154 risposte su 154, nessun errore, 1,956 EUR contati (tetto 3). Fine alle 10:15. Chiudere il terminale non l'ha fermata.

| Confronto (38 clip di produzione) | verdetto | N | X | regola combinata |
|---|---|---|---|---|
| stesso prompt due volte (rumore) | 4/38 | 4/38 | 1/38 | 2/32 |
| con il piano -> senza | 14/38 | 7/38 | 6/38 | 1/32 |

- Lettura: senza il piano il verdetto cambia in 14 clip su 38, contro 4 con lo stesso prompt. Il piano sembra influenzarlo oltre il rumore misurato (un solo giro). NON si sa ancora in quale direzione (piu' severo o piu' permissivo), ne' quale risposta sia giusta. La regola combinata cambia 1 volta su 32, entro il rumore (2 su 32).
- Etichette (20, origine NON confermata: non usate per decidere): N 3/5 difetti in entrambi i giri, X 3/5 e 2/5, regola combinata 2/5 e 2/5; falsi allarmi 1/15, 1/15 e 0/15.
- `plan_check` resta. Per conoscere la direzione servono le singole risposte in `out.json`, leggibile solo da root: blocco 7, copia in una cartella privata di pvsdev, senza spesa.
- da983c2e, CORREZIONE: non e' un job di Relinx. Passa dal percorso partner (`source` relinx), ma appartiene al partner "TEST prod-dryrun", diverso da quello di 748be538, e ha un callback locale. Le aperture dell'anteprima arrivano dalla pagina operatore, subito dopo richieste riuscite che chiedono la chiave, dallo stesso indirizzo (quello con piu' richieste riuscite con la chiave). Nel log sono tra la creazione del job (25/11) e quella di 575efc11 (26/11). Nessun segno di accesso esterno per questo job. Il log non dice chi usava la chiave.
- Un secondo indirizzo ha usato la chiave in due brevi sessioni (42 richieste, uso normale dell'app). Potrebbe essere un'altra rete dell'operatore: da confermare.
- Opus ha APPROVATO la pull request 3 (riferito da Michele). La pull request 5 e' gia' basata sul suo codice e ha gia' gli stati del 30/09.
- Decisioni di Michele: (1) link temporanei per download e anteprima dell'operatore: prima la LETTURA; (2) v1/v2 con `completed` durante il rework, e il download solo dopo il rilascio; (3) un avviso solo quando si ferma un job di un partner; (4) 7 giorni fermo, poi `failed`; (5) Fase B: conta solo `completed` in tempo. Il tempo per (5) NON e' stato indicato. Le parti di (2) e (4) che Relinx vede, e il download, aspettano il suo accordo: nessun codice.

## Blocco 107 - 2026-12-01 - LETTURA J: un avviso quando si ferma un job di un partner (PRIMA del codice)
- Requisito di Michele (decisione 3 del blocco 106): un avviso quando un job di un partner viene fermato; nessuno per gli altri job. Relinx non vede nessun cambio: stato, campi, webhook e tempi restano uguali.
- Ricerca di `stopped` (con i due tipi di virgolette) e di `cancel_requested` (file di test e `fake_*` esclusi). `stopped` viene scritto SOLO nel ramo di stop di `run_pipeline` (circa 4806-4813). Il flag viene scritto da `/stop` (2840), letto in quel ramo (4807) e tolto da `resume-interrupted` (704). Rework e riassemblaggio non leggono il flag. Uno stop che il ramo non legge (per esempio durante l'ultima clip) non ferma il job, quindi non manda avvisi.
- Esiste gia': `_notify_operator` (4016) -> `maintenance_scheduler.send_notification` (mail ai destinatari di `load_alert_emails`, push, casella "Da fare"). `source == "relinx"` e' gia' usato in `release_job` e `reject_job` per riconoscere un job partner.
- Estensione: nel ramo di stop, DOPO il salvataggio, una chiamata a `_notify_operator` solo se `source == "relinx"`. Nessuna funzione, modulo, costante o interruttore nuovi. `_notify_operator` non solleva errori: se l'avviso fallisce, il job resta fermato e salvato.
- "Un avviso" = uno per ogni fermata. Un job ripreso e poi fermato di nuovo ne manda un altro. Nessun ripetitore.
- Limiti: la voce nella casella "Da fare" si chiude da sola con il rilascio, il rifiuto o la cancellazione del job, non con la ripresa (`operator_inbox.is_resolved`, non cambiato). I vecchi duplicati (`relinx_duplicate_retry...`) non mandano avvisi.
- Revisione: un sotto-agente nuovo. Non serve Opus: cambia solo un avviso interno, non lo stato, la consegna, i costi o cio' che Relinx vede. Punto di ritorno: la pull request 5 (ca6bd93); produzione 3503b7c.
- Test: prima del codice il test deve fallire. Poi istanza finta: job partner fermato = una mail, job manuale fermato = nessuna, ripresa fino a `done` senza altri avvisi di fermata. AUTOMATION_TEST_PLAN.md nello stesso commit del codice.

## Blocco 108 - 2026-12-01 - avviso per i job partner fermati: codice, test, revisione (pvsdev, istanza finta, spesa 0)
- Test scritti prima del codice: SA1, SA2 e SA4 FAIL; T4 2 PASS / 3 FAIL. Dopo il codice: SA0-SA4 PASS e T4 5 PASS. Poi fake_stop_resume 17 PASS / 0 FAIL (con il nuovo S1d) e T3+T2 15 PASS / 0 FAIL. Nove file Python collegati: exit 0; test_pending_list.js senza errori. Istanza finta spenta; produzione HTTP 200. Output in `/home/pvsdev/pvs_fake/results_stop_alert/`.
- Sotto-agente nuovo, sul diff non ancora salvato in un commit: APPROVE WITH NOTES, nessun difetto trovato nel codice dell'app. Ha rilanciato `test_stop_alert.py` (5 PASS) e provato 12 errori volontari: 8 fanno fallire il test, 4 no. Non ha usato l'istanza finta.
- Accolti: il piano dei test nello stesso commit del codice; test piu' rigorosi (SA1-SA3, SA5, SA6). I 4 errori sfuggiti ora fanno fallire il test, e anche un avviso mandato per tutti i job. Il codice dell'app NON e' cambiato dopo la revisione; i test piu' rigorosi non sono stati rivisti di nuovo.
- Non cambiati: la frase "Le clip gia' pronte restano" (vera alla fermata, ma la pulizia del disco puo' cancellare un job senza `keep` dopo 14 giorni); la voce resta nella casella dopo la ripresa; nessun nuovo tentativo se l'avviso si perde. Esistevano gia': nome della proprieta' non filtrato nella mail, nessun limite di tempo esplicito per la mail, `/stop` accettato in ogni stato.
- Opus non serve: cambia solo un avviso interno.
- LETTURA K (link temporanei per l'operatore) e' scritta, ma resta privata insieme ai dettagli della LETTURA H. Nessun codice.

## Blocco 109 - 2026-12-01 - direzione dei cambi del giudice e risposte di Michele (sola lettura, spesa 0)
- Blocco 7 (Michele, root): "Copia PRONTA". Le 154 risposte sono in una cartella privata di pvsdev, fuori dal repository.

| 38 clip di produzione | pass | review | fail |
|---|---|---|---|
| con il piano, primo giro (P1) | 12 | 10 | 16 |
| con il piano, secondo giro (P2) | 10 | 14 | 14 |
| senza il piano (Q) | 6 | 17 | 15 |

- Cambi di verdetto: P1 -> P2 2 piu' severi e 2 meno; P1 -> Q 9 piu' severi e 5 meno; P2 -> Q 8 e 4. Delle 34 clip con lo stesso verdetto nei due giri con il piano, 11 cambiano senza: 7 piu' severi e 4 meno.
- Domande extra, clip segnalate in P1, P2 e Q: N 14, 14 e 19; X 10, 9 e 14.
- Lettura: senza il piano il giudice e' tendenzialmente piu' severo (meno pass, piu' segnalazioni), ma i cambi vanno in entrambe le direzioni. NON si sa quale versione abbia ragione: manca il giudizio di una persona. Un solo giro senza piano, quindi il suo rumore non e' misurato.
- Effetto sul prodotto, letto nel codice: lo standard lavora in modalita' di osservazione. Il verdetto del giudice viene solo registrato e non decide quali clip passano; la parte che puo' cambiare un verdetto usa solo la misura geometrica (spenta se non attivata). Le sue registrazioni sono lette anche dal ciclo di apprendimento, quindi cambiare la domanda renderebbe i dati vecchi e nuovi non confrontabili.
- Proposta: `plan_check` resta e non si cambia niente. Per decidere serve che una persona guardi le 11 clip, senza vedere le risposte. Dice quale versione ha ragione su quelle clip, non la precisione generale. Non urgente, nessuna spesa.
- Risposte di Michele: il messaggio per Relinx e' messo da parte e NON inviato (testo fuori dal repository); Fase B: 1 giorno se il flusso e' automatico e Michele non interviene, altrimenti 2-3 giorni; Michele ha usato l'app dal telefono alcune volte, e probabilmente lo fara' anche il futuro operatore. Per il secondo indirizzo e' la spiegazione probabile, non provata. Link temporanei: Michele ha chiesto una spiegazione, quindi durata e ambito non sono confermati.

## Blocco 110 - 2026-12-01 - LETTURA L: il controllo della chiave operatore usa un indirizzo sbagliato (PRIMA del codice)
- Trovato da un sotto-agente durante un'altra revisione e confermato sull'istanza finta. Pubblicato insieme alla correzione.
- Requisito di Michele: le funzioni dell'operatore richiedono la chiave, comunque sia scritta la richiesta. La chiave NON va chiesta a ogni azione: resta salvata nel browser (`pvs_access`) e le pagine la mandano da sole, come oggi. Restano libere le pagine gia' previste; /v1/ usa la chiave del partner.
- Causa: `auth_middleware` (api_server.py, 720) decide con `request.url.path`, che Starlette 0.38.6 ricostruisce usando anche l'intestazione Host. Il router sceglie la funzione con `request.scope["path"]`. Con un Host alterato i due indirizzi possono essere diversi, e il controllo salta.
- Ricerca di `request.url`: oltre al middleware compare solo in `get_current_partner`, per log e avvisi (nessuna decisione di accesso). Li' un Host non valido puo' dare un errore invece di un 401: non cambiato, va nel backlog. `_check_access` e le rotte non cambiano.
- Estensione: una sola riga, `request.scope["path"]`. Nessuna funzione, costante, modulo o interruttore nuovi. L'elenco dei percorsi liberi non cambia (video, clip e foto restano come oggi: LETTURA K, a parte). Nessun effetto per Relinx.
- Regola 3: non riguarda Relinx, consegna, costi o stato dei job, quindi basta il sotto-agente nuovo. Punto di ritorno: main 2b297c9; produzione 3503b7c.
- Test: `test_auth_path.py` (il middleware vero su tutte le rotte dichiarate in api_server.py, prima del codice), poi istanza finta con richieste che non cambiano nulla.

## Blocco 111 - 2026-12-01 - controllo della chiave operatore: codice, test, revisione (pvsdev, istanza finta, spesa 0)
- Una riga in `auth_middleware`: `request.url.path` -> `request.scope["path"]`. LETTURA L (blocco 110) scritta prima del codice in un commit locale e pubblicata solo ora insieme alla correzione, per non mostrare il problema prima.
- `test_auth_path.py`, scritto prima del codice: 66 percorsi protetti e 14 liberi, 18 valori di Host. Prima: AP2 (1122 casi), AP4 e AP5 FAIL. Dopo: AP0-AP6 PASS.
- Istanza finta, stesso script usa e getta prima (copia di main) e dopo. Con Host alterato e senza chiave: 12 letture da 200 a 403; 4 comandi su un job inesistente da 404 (funzione raggiunta) a 403. Con la chiave: 200 e 404, come prima. Pagine 200; /v1/ senza chiave partner 401. T3 e T2: 15 PASS / 0 FAIL. Nessun Traceback nel log dopo la correzione; istanza spenta. Output in `/home/pvsdev/pvs_fake/results_auth_path/`.
- 13 file di test Python collegati: exit 0; test_pending_list.js senza errori. test_preview_proxy 24/25: M5 fallisce anche su main.
- Sotto-agente nuovo: APPROVE WITH NOTES, nessuna regressione trovata. Il codice dell'app non e' cambiato dopo. Con la vecchia riga il test fallisce. Un errore volontario non e' stato trovato (`raw_path` al posto di `path`; il sotto-agente non ha trovato un modo per sfruttarlo). Non ha provato le funzioni vere, l'istanza finta o la produzione.
- Il requisito del blocco 110 NON e' ancora completo: restano casi gia' presenti, con i dettagli fuori dal repository finche' non sono corretti (LETTURA K).
- Non eseguito: produzione, browser veri, iPad e telefono.
- Decisione di Michele: il download del partner funziona solo dopo il rilascio, senza aspettare Relinx. Sara' una PR separata, con sotto-agente e Opus. Le altre parti che Relinx vede aspettano il suo accordo.

## Blocco 112 - 2026-12-01 - rilascio 3503b7c -> 8e5c29b in produzione (ok di Michele: "Unita, ok al rilascio"; spesa 0)
- Prima: main 8e5c29b contiene le PR 1-8, e il codice unito e' uguale al ramo della PR 8. `test_auth_path.py` su quel codice: AP0-AP6 PASS. pvs-status: nessun job in corso o in coda.
- `pvs-deploy` (18:29:51 UTC), una volta sola: py_compile e node --check PASS, processo nuovo 738595, health ok, 0 Traceback nuovi, "OK: deployed 3503b7c -> 8e5c29b". Punto di ritorno: 3503b7c, ma tornare indietro riaprirebbe il problema del blocco 110.
- Dopo: commit 8e5c29b; `api_server.py` e `ui.html` uguali a main, e il processo e' partito dopo che i file erano stati aggiornati. Stati dei job uguali a prima. Nessun errore nel log dopo il riavvio, fino al controllo. Modalita' di rilascio ancora `manual`.
- Richieste normali dal server: `/health` e `/` 200; `/jobs` e `/diagnostics` senza chiave 403. Questi 403 c'erano anche prima: NON provano la correzione. La provano i test e l'istanza finta (blocco 111), insieme al codice identico in produzione.
- Rilasciati anche: salvataggio dello stato alla fermata (PR 3), lista dei job fermati (PR 5), avviso per i job partner fermati (PR 7). Gli stati per Relinx restano quelli del 30/09.
- Non eseguito in produzione: richieste con Host alterato, una fermata vera, un avviso vero, un job dall'inizio alla fine. Non eseguito: controllo da iPad e telefono (Michele).
- Restano aperti i casi citati nel blocco 111.

## Blocco 113 - 2026-12-01 - LETTURA K: video, clip e foto solo con la chiave o con un link temporaneo (scritta PRIMA del codice, pubblicata con la correzione)
- Requisito di Michele: video finale, clip e foto si aprono solo con la chiave operatore o con un link valido 1 ora. La password NON va chiesta a ogni azione, e l'accesso non va legato all'IP (iPad e telefono). Nessun effetto previsto per Relinx: usa /v1/, che non cambia.
- Prima: cinque rotte GET erano aperte a tutti (`/jobs/{id}/download`, `/preview`, `/clip/{n}`, `/clip/{n}/preview`, `/image/{n}`). L'eccezione in `auth_middleware` guardava solo se l'indirizzo "contiene" o "finisce con" certe parole, per OGNI metodo. Altri comandi con indirizzi simili passavano quindi senza chiave: e' il resto del requisito del blocco 110. Trovato da un sotto-agente e riprodotto solo con funzioni finte.
- Dove si usano: ui.html (libreria, anteprima, clip, risultato), operator_page.html (Guarda, Scarica, clip, foto), clip_review.html. Le foto di `editJob` usano gia' la chiave (`authFetch`). Mail, webhook e `video_url` non usano queste rotte. Nessun altro uso trovato nel repository.
- Cosa esiste e cosa si estende: `_check_access`, `auth_middleware` (resta l'unico controllo) e la chiave gia' salvata nel browser (`pvs_access`). `hmac` oggi firma solo i webhook: non c'era un link con scadenza da estendere.
- Nuovo, con il motivo (idea e durata approvate da Michele): `POST /media-links` (con la chiave), perche' video, img e a non possono mandare la chiave; una costante per 1 ora; un segreto casuale in memoria, nuovo a ogni avvio (nessuna impostazione, nessuna firma ricavata dalla chiave; un solo processo uvicorn); un solo script condiviso dalle tre pagine, `media_links.js`.
- Controllo: chiave, oppure firma HMAC-SHA256 di scadenza + percorso esatto, solo GET/HEAD, sui cinque percorsi esatti, con `request.scope["path"]`. Le altre pagine e rotte libere restano quelle di prima. Cache da `public` a `private`.
- NON cambia: /v1/ (il download del partner e' una PR separata), /test-scratch/, istanze senza UI_ACCESS_KEY.
- Regola 3 (consegna): sotto-agente nuovo e Opus. Punto di ritorno: 8e5c29b, ma tornare indietro riaprirebbe il problema.

## Blocco 114 - 2026-12-01 - link temporanei: codice, test e tre revisioni (pvsdev, istanza finta, spesa 0)
- Prima versione: su cinque file aperti senza chiave sull'istanza finta, dopo la modifica tutti 403. Prima revisione: CHANGES NEEDED (15 errori volontari trovati su 34). Il problema urgente trovato li' e' stato rilasciato a parte (blocchi 110-112).
- Seconda versione. Seconda revisione: CHANGES NEEDED, solo nelle pagine. Riprodotti sulla pagina simulata, tra gli altri: richieste senza fine se un file si carica e poi si rompe; dopo una rework senza risposta, il video vecchio resta come risultato; ripresa lenta dopo un'interruzione; clip_review fa partire tutte le clip insieme. Server: 18 errori volontari trovati su 18.
- Terza versione. Terza revisione (sotto-agente nuovo): CHANGES NEEDED per due righe. Server: nessun modo trovato per saltare il controllo, 7 errori trovati su 7; in totale 43 su 56. Le due righe: `load()` per i video con `preload=auto` (clip_review su iPhone e iPad: motivo letto, non provato); un link nuovo anche con il job A, poi B, poi di nuovo A (indirizzo riusato riprodotto). Applicate come proposte, con i test che prima fallivano.
- Lo stesso revisore, sul codice finale: APPROVE. I file delle pagine e del server sono identici a quelli rivisti; in `media_links.js` sono cambiate solo le due righe. 16 errori volontari su quelle righe: 12 trovati, 4 no. Due erano controlli mancanti nei test, aggiunti dopo (MJ68 piu' rigoroso, MJ71) e non rivisti di nuovo; gli altri due non hanno effetto sul risultato (solo piu' richieste, o nessun effetto oggi). Il codice dell'app NON e' cambiato dopo.
- Codice finale: test_media_links.py 37 PASS, test_auth_path.py 7 PASS (72 rotte chiuse), test_media_links.js 94 PASS (esegue anche il vero ciclo di clip_review), test_pending_list.js 7 PASS. 118 errori volontari dell'autore, 118 trovati (compresi quelli scelti dopo le revisioni: non misura gli errori a cui nessuno ha pensato). Corretto anche un difetto del test: se si fermava a meta', usciva con successo.
- Istanza finta, codice finale: fake_media_links 12 PASS / 0 FAIL (stesso file del percorso con la chiave, Range 206, riavvio); richieste con Host alterato tutte 403; 0 Traceback; istanza spenta. Il codice del server non e' cambiato dopo fake_failure_paths: 17 PASS / 4 FAIL, come nel registro (T1, rischio accettato il 2026-11-20).
- Altri 16 file Python collegati: 14 exit 0. test_data_dir (D3) e test_batch_redo (manca `.env` nella copia di pvsdev) falliscono allo stesso modo su una copia di main. test_preview_proxy 24/25: M5 fallisce anche su main. Output in `/home/pvsdev/pvs_fake/results_media_links_2/` e `_3/`.
- Fuori dai limiti, riferito dai sotto-agenti: il primo ha eseguito un test non consentito; il secondo ha scritto e cancellato `/dev/shm/x` senza controllare se esisteva; il terzo ha fatto un `ls` di `node_modules` fuori dalla sua copia.
- NON provato: browser veri, iPad e telefono, produzione, cache del browser, comandi senza chiave sull'app vera (solo funzioni finte). La pagina dei test e' simulata.

## Blocco 115 - 2026-12-01 - PR 10 e rilascio 8e5c29b -> 152dbe1 in produzione (ok di Michele: "Ok rilascio")
- PR 10 pubblicata dopo "Pubblica", approvata da Opus (lettura del codice; test con l'app vera non rifatti da Opus) e unita da Michele. main 152dbe1 e' identico al codice approvato (dfb5c55). "approvato il merge" non e' stato considerato un ok al rilascio: chiesto di nuovo, risposta "Ok rilascio".
- Prima: su una copia di main test_media_links.py, test_auth_path.py e test_media_links.js senza errori. pvs-status: nessun job in corso o in coda.
- `pvs-deploy` (21:12:18 UTC), una volta sola: py_compile e node --check PASS, processo nuovo 1315567, health ok, 0 Traceback nuovi, "OK: deployed 8e5c29b -> 152dbe1". Punto di ritorno: 8e5c29b, ma tornare indietro riaprirebbe il problema del blocco 113.
- Dopo: `api_server.py`, le tre pagine e `media_links.js` uguali a main. Impostazioni, stati dei job e modalita' `manual` come prima. 0 errori nel log dopo il riavvio, fino al controllo.
- Richieste normali senza chiave, dirette e in HTTPS: le cinque rotte di video, clip e foto del job c032532b rispondono 403; `POST /media-links` e `/jobs/` 403; health, le tre pagine e lo script 200. Nessun comando, nessun Host alterato e nessuna richiesta a /v1/ inviati in produzione.
- Non eseguito: i 4 controlli su iPad e telefono. Quelli fatti da Michele alle 22:05 (ora dell'iPad) erano sulla versione precedente. La prova di un'ora parte dopo il rilascio.
- Errore del log del 27/11 (foto con trasparenza, gia' corretto): Claude lo aveva indicato per sbaglio come nuovo, perche' un controllo precedente mostrava solo le prime 30 righe.
- 748be538, prima del rilascio: dalla pagina e' partito il rifacimento della scena 4 (`/approve`, redo=[3]), poi `/stop`. La fermata non ha effetto su un rifacimento: `cancel_requested` si legge solo nella generazione completa. La clip Luma e' stata completata alle 21:08:09 UTC. Costo registrato 1,113 EUR. QC: reject (major). Video finale del 17/11 non riassemblato; 0 righe sui webhook. La nuova clip ha sostituito la vecchia; in `video_before_trim_20261117_1819` c'e' un file con la stessa data e dimensione dell'ultima anteprima servita (contenuto non confrontato). Stato di nuovo `awaiting_approval`; `cancel_requested` resta salvato. Claude non ha modificato niente.
- "Dettagli": le foto dell'annuncio non si vedono (riferito da Michele anche in precedenza). Sono indirizzi esterni, non cambiati dalla PR 10; per 748be538 sono 16, https, senza parametri. Non aperti: causa non nota.

## Blocco 116 - 2026-12-01 - LETTURA H, punto 1: download del partner solo dopo il rilascio (scritta PRIMA del codice, pubblicata con la correzione; spesa 0)
- Requisito di Michele: "Decido io, il link e' attivo solo dopo il rilascio." Non aspetta Relinx, che va avvisato (messaggio non inviato). SUPERSEDES l'attesa di Relinx del blocco 105, solo per questo punto.
- Problema: `download_video_for_partner` controllava il partner e lo stato `done`, non `released`. Sull'istanza finta si scaricavano 2 video non rilasciati su 2. Il testo del 400 mostrava lo stato interno.
- Esiste gia': `_partner_status_payload` da' `video_url` solo se il job e' `done` e rilasciato. `released` si scrive solo in `release_job` (a mano o da `_auto_release_tick`), prima del webhook `completed`; gli altri invii sono `failed`.
- Estensione: la rotta usa la stessa regola (si scarica solo se la risposta di stato da' il link), altrimenti 400 "Video not ready". Nessuna funzione, impostazione o costante nuova. Non cambiano stati, campi, link, webhook, rotte operatore, 401, 403 e 404.
- Effetto per Relinx: 400 invece di 200 se scarica un video finito e non rilasciato, e un testo fisso. Produzione (sola lettura): il partner di 748be538 ha 2 job finiti, entrambi rilasciati. Altri due partner ne hanno 37 e 2 finiti e non rilasciati, creati dal 28/10, dopo l'introduzione del rilascio. Nel log disponibile, 0 richieste di download /v1/. Un primo conteggio era nullo per un nome di file sbagliato, poi corretto.
- Test: prima della correzione `test_partner_download.py` falliva (6 controlli), dopo 9 PASS; altri 14 file collegati exit 0. Istanza finta, con la chiave partner finta: 4 finiti e non rilasciati su 4 danno 400; senza chiave 401; job assente 404; download operatore 200. Dopo il rilascio di un job finto: `completed`, link e 200, stesso file dell'operatore. 0 Traceback, istanza spenta. Output: `/home/pvsdev/pvs_fake/results_partner_download/probe.txt`.
- Sotto-agente nuovo: APPROVE, nessun difetto bloccante. 19 errori volontari trovati su 29 (19 sui 26 che cambiano il comportamento). Test rafforzato dopo: 15 PASS, 29 su 29, piu' 13 su 13 dell'autore. I controlli aggiunti conoscono quegli errori e non sono stati rivisti. Il codice dell'app e' quello approvato. Dopo il rafforzamento rifatti, degli altri, solo test_partner_states, test_partner_failure e test_release_rule (exit 0).
- Limite: il sotto-agente non doveva cancellare file, ma il test fornito cancella la propria cartella temporanea. E' successo solo nella sua copia; nessun `jobs/` coinvolto.
- Rischio raro, letto e non riprodotto: `_save_job` registra un errore ma non lo segnala. Se il salvataggio del rilascio e quelli successivi falliscono e l'app riparte, `released` si perde: il partner, che ha gia' il link, ora riceve 400 (prima 200). Lo stato tornava gia' a `in_review`. Se il job e' ancora `done`, un nuovo rilascio lo risolve. Dati non validi (per esempio uno stato salvato come lista) possono dare 500 invece di 400, senza mostrare video.
- NON risolve: il rework dopo il rilascio (LETTURA I) e la scelta del job per external_ref (LETTURA H, punto 3).
- Regola 3 (consegna): serve Opus. Punto di ritorno: 152dbe1.
- NON provato: produzione e Relinx.

## Blocco 117 - 2026-12-01 - PR 11 unita (non rilasciata) e prime prove dopo il rilascio 152dbe1 (sola lettura, spesa 0)
- "Pubblica 2": PR 11 aperta, approvata da Opus (lettura del codice, test non rilanciati), unita da Michele. main 7b1d2e0 e' identico a 9596793. Produzione ancora 152dbe1: il rilascio aspetta la prova di un'ora e un ok nuovo.
- Prove riferite da Michele, tutte su iPad: punti 1 e 2 fatti; clip 1, 2 e 3 di c032532b "giusto". Poi: "Dettagli" senza immagini ne' video, "Guarda" ancora lento, le 3 clip piu' veloci alla seconda apertura. NON fatte: prova di un'ora e telefono.
- "Dettagli": nel log l'ultima scheda aperta e' 22f7a0f5, `failed` (insufficient_photos), senza cartelle images e clips. Prima, 0fb0ec48: le 3 foto delle scene con risposta 200. Foto dell'annuncio: indirizzi esterni. Con richieste GET a 2 foto per job, 22f7a0f5 e 748be538 (stesso host) danno 4 volte 404; per c032532b la connessione a un altro host non riesce. Gli altri job e il momento in cui le foto sono sparite non sono stati controllati. Non dipende dalla PR 10.
- Lentezza delle clip: prima dei link validi, 8 richieste POST /media-links con risposta 403. La pagina riprova ogni 10 secondi (circa 70 secondi se era una sola pagina). Poi la pagina operatore e le clip caricate: compatibile con la chiave mancante alla prima apertura, non dimostrato. Le copie leggere delle 3 clip esistevano gia'.
- Lentezza di "Guarda": letta nel codice, non misurata. La pagina rinnova il link ogni minuto, quindi l'indirizzo cambia e il browser puo' non riusare la copia salvata (anteprima finale 2-2,4 MB). Anche il passaggio a HTTPS non e' stato misurato. Proposta a Michele, in attesa: stesso link per piu' aperture (30-60 minuti, mai piu' di 1 ora), con la versione del file nell'indirizzo. Nessun codice.

## Blocco 118 - 2026-12-01 - LETTURA M: fermare un rifacimento (NESSUN codice; requisito da confermare con Michele)
- Oggi: `/jobs/{id}/stop` (`stop_job`) scrive e salva `cancel_requested` per QUALUNQUE job, anche se non e' in corso. Lo legge solo `run_pipeline`, prima di ogni scena della prima generazione; lo toglie solo la ripresa (`resume-interrupted`).
- I rifacimenti passano da `_run_redo` e `scene_rework.redo_scenes`: QC della pagina e "Rifai" (`run_redo_scenes_batch`), scena aggiunta, solo voce, rework automatico, foto alternativa. Nessuno legge la richiesta: continuano le scene dopo, le riprove (PVS_REWORK_NOGEN_RETRIES), la foto alternativa e, se il QC passa, il riassemblaggio.
- La pagina dice "fermato" e smette di aggiornare: in quel caso e' sbagliato. Il messaggio "quelli in corso verranno persi" non e' vero per una clip gia' mandata a Luma: in questo caso e' arrivata e il costo e' stato registrato.
- Richiesta salvata e rimasta li': su 748be538 e' ancora presente. Se i rifacimenti cominciassero a leggerla senza pulirla all'inizio, il rifacimento successivo si fermerebbe subito. Va tolta quando parte un'operazione nuova, NON nei passaggi dello stesso rifacimento (riprove, foto alternativa, rework automatico).
- Cosa si estende: `cancel_requested`, `stop_job`, `redo_scenes` (un solo controllo prima di ogni scena, e subito prima di chiedere la clip), `_run_redo` (niente riprove, foto alternativa o riassemblaggio dopo la fermata), budget e costi esistenti (`_rwp`, `record_rework_cost`). Nessun secondo meccanismo, modulo, impostazione o costante. L'eventuale parametro che porta il controllo in `redo_scenes` segue le `deps` esistenti.
- Proposta: la clip gia' inviata a Luma finisce, si paga, si tiene e passa dal QC. Le scene non iniziate non partono, non contano come tentativi e non si pagano. Niente riassemblaggio automatico. La pagina dice la verita': "richiesta inviata, la clip in corso finisce e si paga".
- Stato dopo la fermata, da decidere. A: in attesa dell'operatore (`awaiting_approval`, come quando il QC scarta una clip). B: come prima del rifacimento. B e' difficile se una clip e' gia' cambiata: il video finale non corrisponde piu' alle clip.
- Effetto per Relinx: con A un video rilasciato, rifatto e fermato resta `in_review` finche' l'operatore non decide; oggi, se il QC passa, torna `completed` da solo. Nessuno stato, campo o webhook nuovo, ma cambia quando Relinx vede gli stati: serve il suo accordo (regola 4). Una prima parte senza effetti per Relinx: correggere solo i testi della pagina e rifiutare la fermata quando non c'e' niente in corso; un rifacimento in corso continuerebbe, e la pagina lo direbbe. Alternativa da valutare: il controllo solo per i job non partner, se Michele lo vuole.
- Da leggere prima del codice: `scene_rework.py` e i suoi test, `alt_photo_rework`, il lock, il recupero dopo un riavvio, i costi quando si salta una scena e il pulsante in tutte le pagine.
- Test previsti: fermata prima, durante e dopo una clip; piu' scene; riprove; foto alternativa; rework automatico; scena aggiunta; solo voce; job che non era in corso; richiesta vecchia; riavvio; costi e tentativi; stati partner con e senza rilascio; istanza finta. FMEA: riga proposta nel blocco DOC-2026-12-01m.
- Regola 3 (costi e stato dei job): sotto-agente nuovo e Opus.

### Blocco 119 - 2026-12-02 - verifiche di Michele su 152dbe1 e risposte su LETTURA M
- Michele, iPad, pagina tenuta aperta dalla sera prima (HTTPS): link funzionanti dopo oltre un'ora, "Scarica" funziona, "Guarda" piu' veloce di ieri sera. Non misurato da noi. Telefono: non ancora provato.
- "Dettagli" di c032532b: anteprima della scena 3 parte; le 6 foto delle scene (sezione Output) si vedono; le 22 foto dell'annuncio (sezione Input) restano vuote. Causa letta nel codice: la sezione Input carica le foto dal sito dell'annuncio esterno (`operator_page.html`, `inputBlock`); sul server ci sono solo le 6 foto usate (`images/scene_000..005.jpg`). Non e' un effetto della PR 10.
- LETTURA M: Michele approva il primo passo (testi della pagina veri, fermata rifiutata se non c'e' niente in corso). Per la fermata vera chiede se, per un video gia' rilasciato, Relinx possa continuare a vedere il video precedente finche' non si decide uno stato definitivo. E' la stessa idea v1/v2 gia' decisa da Michele e in attesa di Relinx (messaggio NON inviato).
- PR 11 (7b1d2e0): ancora NON rilasciata, nessun ok al rilascio scritto. Produzione resta 152dbe1.
- Nessun comando sul server in questo blocco, solo lettura di file.

### Blocco 120 - 2026-12-02 - rilascio PR 11 (152dbe1 -> 7b1d2e0)
- Ok di Michele in chat: "Ok rilascio" (solo questo rilascio). Prima: main remoto 7b1d2e0, nessun job in corso o in coda (39 draft, 51 done, 6 awaiting_approval, 8 failed, 1 interrupted).
- `pvs-deploy` lanciato una volta alle 08:55:26 UTC, uscita 0: py_compile PASS, health ok, 0 nuovi Traceback, punto di ritorno 152dbe1.
- Dopo: produzione a 7b1d2e0, nuovo processo avviato alle 08:55:29 UTC, HTTP 200, conteggi dei job invariati; `api_server.py`, `operator_page.html`, `ui.html`, `media_links.js` identici a main; Traceback nel log ancora 2 (gli stessi di prima).
- Richieste senza chiave: health 200, `/jobs/...` 403, download partner 401. La regola "download solo dopo il rilascio" non e' provata in produzione (servirebbe la chiave di un partner): la prova e' nei test PD1-PD13 e sull'istanza finta (blocchi 115-116).
- Risposte di Michele: 1 link stabili rinviati (riparlarne se "Guarda" torna lento); 2 si' alla scritta "foto non piu' disponibile"; 3 si' alla fermata vera per tutti i job tranne i video partner gia' rilasciati, senza avvisare Relinx perche' per Relinx non cambia nulla; i video partner gia' rilasciati restano con v1/v2 (in attesa di Relinx).

### Blocco 121 - 2026-12-02 - "foto non piu' disponibile" (punto 2 di Michele)
- LETTURA breve: le foto dell'annuncio si vedono solo nella sezione Input di "Dettagli" (`operator_page.html`, `inputBlock`); nessun'altra pagina le mostra (ricerca di `photo_audit`, `referrerpolicy`, `onerror` in tutte le pagine e gli script). Prima una foto che il sito dell'agenzia non serve piu' veniva solo nascosta (`visibility:hidden`). Si estende la stessa funzione: nessun modulo, interruttore o costante nuovi.
- Modifica: una foto dell'annuncio che non si carica viene sostituita da un riquadro della stessa misura con "foto non più disponibile". Le foto delle scene (copie nostre, link firmati di `media_links.js`) restano come prima. Nessun cambio lato server, niente che Relinx veda.
- Test: `node test_missing_photo.js` 7 PASS / 0 FAIL; sulla pagina di prima il test fallisce (MP0). `test_operator_inbox.py` 23 PASS / 0 FAIL.
- Revisione: sotto-agente nuovo, APPROVE, nessuna modifica richiesta (nota estetica: il riquadro di una foto scartata non e' attenuato, la ragione in rosso resta).
- Non provato in un browser vero: Michele lo vede in "Dettagli" di c032532b dopo il rilascio.

### Blocco 122 - 2026-12-02 - LETTURA M2: la fermata durante un rifacimento (seguito del blocco 118)
Requisito confermato da Michele il 2026-12-02 ("3 ok fermata"; "se relinx non se ne accorge non c'e' bisogno di informarlo"):
1. La pagina dice cosa succede davvero; `/stop` e' rifiutato se il job non e' in corso (stato diverso da `queued`/`running`).
2. Fermata vera durante un rifacimento, per tutti i job TRANNE i video partner gia' rilasciati: la clip gia' inviata finisce (si paga), resta salvata e passa dal QC; le scene non iniziate non partono, non contano come tentativo e non costano; niente riprove, foto alternativa o rimontaggio automatico; il job va a `awaiting_approval` (opzione A del blocco 118) e aspetta l'operatore.
3. Video partner gia' rilasciato (`source == "relinx"` e `released`): `/stop` durante il rifacimento e' rifiutato con un messaggio chiaro; il rifacimento continua come oggi. Arriva con v1/v2, dopo l'accordo di Relinx.
4. Richieste vecchie: una fermata rimasta salvata non deve fermare la prossima operazione.

Effetto per Relinx (job partner NON rilasciato): oggi durante il rifacimento vede `processing`, poi `in_review` (done non rilasciato o awaiting_approval). Con la fermata vede `processing`, poi `in_review` prima. Nessuno stato, campo o webhook nuovo; nessun webhook parte (completed solo al rilascio, failed mai da questo percorso). Video gia' rilasciati: nessun cambio.

Codice gia' esistente (main 7b1d2e0 + PR 12):
- `stop_job` (`api_server.py`, `/jobs/{id}/stop`): salva `cancel_requested` su qualsiasi job, anche fermo. Si estende questa funzione (controllo dello stato e del partner rilasciato, testo vero).
- Lettura del flag: solo nel ciclo della prima generazione (`run_pipeline`); cancellato solo da `resume-interrupted`.
- Rifacimenti: UN solo esecutore `_run_redo` (scene aggiunta, "Rifai"/approvazione QC, solo voce, rework automatico, foto alternativa), e UN solo ciclo per scena `scene_rework.redo_scenes`. Il controllo si mette li', una volta: in `redo_scenes` prima di ogni scena (tramite una funzione opzionale nelle `deps` gia' iniettate, `should_stop`; i test con deps finte senza di essa restano validi), in `_run_redo` prima delle riprove, prima del QC/foto alternativa e prima del rimontaggio.
- Parcheggio: `_rework_qc_gate` parcheggia a `awaiting_approval` solo se il QC scarta o segnala; `_park_after_rework_crash` torna a `done` se c'e' un video. Per la fermata serve un parcheggio diverso (sempre `awaiting_approval`, con messaggio "fermato"), che riusa `scene_rework.qc_redone`, `_awaiting_payload`, `rework_policy.give_back`/`end` e `alt_photo_rework.record_outcome`: nessuna logica di QC o budget nuova.
- Budget: `_rwp.count` conta tutte le scene all'inizio; le scene non iniziate si restituiscono con `give_back` (stessa aritmetica gia' usata per le scene senza clip).
- Costi: `record_rework_cost` conta solo le scene rifatte e `lost_generations` le clip pagate senza file: invariati.
- Richieste vecchie: si cancella `cancel_requested` dove l'operatore (o l'avvio automatico) chiede una nuova operazione che spende: avvio generazione (`start_generation_for_draft`, usato anche dall'avvio automatico), approvazione QC con rifacimento, scena aggiunta, solo voce, "Rifai" in blocco. NON nel rework automatico ne' nella foto alternativa (sono il seguito della stessa operazione). Non nel lock: la prima generazione rilascia il lock subito, quindi un'altra azione presa durante la generazione cancellerebbe una fermata valida.
- Pagina: unico pulsante `ui.html` `stopCurrentJob`. Oggi non guarda la risposta (dice "fermato" anche se rifiutato), smette di aggiornare e dice che le clip in corso "verranno perse" (falso: la clip gia' inviata finisce e si paga). La pagina operatore non ha un pulsante di fermata.

Nuove funzioni: `_park_after_rework_stop` (parcheggio della fermata) e `_rework_should_stop` (la regola in un posto solo, usata anche da `stop_job`). Nessun modulo, interruttore o costante nuovi.
Limiti noti: una fermata che arriva durante il QC delle clip rifatte puo' lasciar partire la foto alternativa (se attiva, default spenta): il secondo giro si ferma prima della prima scena, senza spesa. Una clip gia' inviata non si annulla.
Revisione: regola 3 (costi e stato dei job): sotto-agente nuovo e Opus. Punto di ritorno: 7b1d2e0.

### Blocco 123 - 2026-12-02 - fermata durante un rifacimento: codice e prove (ramo `rework-stop`, NON rilasciato)
- Correzione al blocco 122: in produzione la foto alternativa e' ATTIVA (`PVS_AUTO_ALT_PHOTO=1`, come nell'istanza finta), non spenta. Il QC dei rifacimenti ora non la avvia se e' stata chiesta una fermata (`_rework_qc_gate`), quindi il limite del blocco 122 sulla foto alternativa non c'e' piu'.
- Avviso partner per la fermata di un rifacimento: oggetto proprio, "Rifacimento partner fermato" (l'avviso della prima generazione resta scritto in un posto solo, `test_stop_alert` SA6). Nessun avviso per i job manuali. Una fermata non va tra i "rework non riusciti" della pagina operatore.
- La pagina principale: conferma con il testo vero; se il server rifiuta lo mostra; dopo il clic continua ad aggiornarsi; la generazione fermata (`stopped`) chiude l'aggiornamento.
- Prove: `test_rework_stop.py` 47 PASS / 0 FAIL (sul codice vecchio si interrompe); istanza finta `fake_rework_stop.py` 15 PASS / 0 FAIL, sul codice vecchio 8 PASS / 7 FAIL (3 clip pagate dopo la fermata, video rimontato, tentativi non restituiti). Nove test correlati: uscita 0. Risultati in `/home/pvsdev/pvs_fake/results_rework_stop/`. Istanza finta fermata alla fine. Spesa: zero.
- Non provato: produzione, fornitori veri, browser vero, riavvio durante un rifacimento fermato.
- Prossimo: sotto-agente nuovo, poi PR e revisione di Opus (regola 3: costi e stato dei job). Punto di ritorno: 7b1d2e0.

### Blocco 124 - 2026-12-02 - revisione del sotto-agente sulla fermata: REQUEST CHANGES, correzioni
- Sotto-agente nuovo, senza contesto: REQUEST CHANGES, 1 punto bloccante. Dopo una fermata la lista da rivedere conteneva solo il QC delle clip rifatte: le scene non partite sparivano e la pagina poteva dire "Tutte le scene hanno passato il QC" e permettere il montaggio di clip scartate o mancanti (rework automatico, approvazione QC, scena aggiunta, foto alternativa). Il test RW20 confermava l'errore.
- Correzione (`_stop_review_payload`, una funzione, stessa forma `_awaiting_payload`): la scena rifatta prende il nuovo verdetto; una scena chiesta e non rifatta tiene il verdetto di prima ed e' almeno "segnalata"; una scena senza clip e' "clip non generata"; le altre voci di prima restano.
- Altri punti, non bloccanti, corretti: una scena gia' provata e fermata prima della riprova resta "senza clip", cosi' una generazione pagata senza file viene ancora contata nei costi; dopo la restituzione dei tentativi il segno "rifacimento in corso" tiene solo le scene rifatte (un riavvio non li restituisce due volte); `/stop` e' `async` (gira nello stesso ciclo degli altri salvataggi); la risposta dice che montaggio e voce gia' avviati non si interrompono.
- Non corretto, scritto come limite: se il parcheggio dopo la fermata andasse in errore, il parcheggio d'errore restituirebbe di nuovo i tentativi (stessa debolezza gia' presente per "nessun clip").
- Prove dopo le correzioni: `test_rework_stop.py` 54 PASS / 0 FAIL (nuovi RW36-RW42: rework con scene scartate, scena aggiunta, solo voce, fermata durante una riprova, segno dopo la restituzione, stati visti da Relinx); undici test correlati uscita 0; istanza finta 15 PASS / 0 FAIL (`run2_after_review.txt`). Spesa zero, istanza finta fermata.

### Blocco 125 - 2026-12-02 - seconda revisione (sotto-agente nuovo): REQUEST CHANGES, correzioni
- Bloccante 1: `test_failed_clips.py` si interrompeva (`approve_job` ora chiama `_clear_old_stop`, assente nel suo spazio di prova). Corretto il test: 20/20.
- Bloccante 2: dopo un "Rifai" in blocco che toglie o sposta scene, la lista da rivedere usava le posizioni vecchie: poteva nascondere una scena scartata o segnare quella sbagliata (e farla rifare e pagare). Correzione: `_review_list_by_ids` sposta la lista sulle posizioni nuove tramite `scene_id`, prima che la lista delle scene venga sostituita; una scena tolta esce dalla lista.
- Non bloccanti corretti: una scena gia' approvata dall'operatore non torna "rifiutata" dopo una fermata; una lista vecchia rimasta su un job finito (dopo un parcheggio d'errore o un riavvio) viene tolta quando si chiede una nuova operazione (`_clear_old_stop`, chiamata prima che lo stato cambi); parametro inutile tolto.
- Non corretti, scritti come limiti (test plan): doppia restituzione in caso di errore nel parcheggio o di riavvio in un intervallo brevissimo (stessa debolezza del caso "nessun clip"); fermata durante la preparazione della foto alternativa (la foto viene consumata, nessuna clip). Da sapere: un job avviato da `gial_start` con rework automatico fermato finisce in attesa dell'operatore e il lotto continua col job successivo (una fermata nella prima generazione invece ferma il lotto).
- Prove: `test_rework_stop.py` 63 PASS / 0 FAIL; tutti gli altri test Python (tranne `test_batch_redo`, che spende): uscita 0 salvo 6 che falliscono identici sul codice vecchio; istanza finta 15 PASS / 0 FAIL (`run3_after_review2.txt`). Spesa zero.

### Blocco 126 - 2026-12-02 - terza revisione (sotto-agente nuovo): APPROVE WITH NOTES
- Nessun punto bloccante; le correzioni delle due revisioni precedenti sono giudicate corrette e complete.
- Corretti due punti: una scena che ha gia' passato il QC nello stesso rifacimento (giro con foto alternativa, ATTIVA in produzione) non torna in lista; una vecchia lista di scene senza `scene_id` tiene le posizioni se la lunghezza non cambia. Test RW50-RW51.
- Limiti scritti, non corretti: dopo uno spostamento di scene la pagina principale puo' mostrare didascalia o testo QC di un'altra scena (gia' cosi' prima; clip, decisione e approvazione usano la posizione giusta); l'approvazione "tutto ok" (solo montaggio, nessuna spesa) non cancella una vecchia fermata; doppia restituzione dei tentativi se il parcheggio stesso va in errore.
- Prove: `test_rework_stop.py` 65 PASS / 0 FAIL, undici test correlati uscita 0. Istanza finta NON ripetuta dopo queste due piccole modifiche (ultima: 15 PASS / 0 FAIL, blocco 125).

### Blocco 127 - 2026-12-02 - verifica di Michele dal telefono (7b1d2e0)
- Michele, telefono Android, Chrome, indirizzo HTTPS: la pagina funziona, i video si caricano veloci; a volte la riproduzione si ferma e riparte dopo circa un secondo (probabile riempimento del buffer). Non misurato da noi; nessuna modifica. Da misurare piu' avanti: peso del video di "Guarda" e utilita' di una copia piu' leggera per il telefono.
- PR 12 (foto non piu' disponibili) e PR 13 (fermata durante un rifacimento) aperte, nessuna rilasciata.

### Blocco 128 - 2026-12-02 - rilascio PR 12 e 13 (7b1d2e0 -> 042b4f8); dimensione di api_server.py
- Ok di Michele in chat: "ok PR 12-13 da opus, fatti il merge, ok al rilascio" (solo questo rilascio). Prima: main 042b4f8 uguale al codice approvato (8fddaf3), nessun job in corso o in coda.
- `pvs-deploy` una volta alle 09:43 UTC, uscita 0: py_compile e node --check PASS, health ok, 0 nuovi Traceback, punto di ritorno 7b1d2e0. Dopo: produzione 042b4f8, nuovo processo 09:43:10 UTC, HTTP 200, conteggi dei job invariati, file dell'app identici a main, `/stop` senza chiave 403. La fermata durante un rifacimento NON e' provata in produzione (servirebbe una spesa).
- Michele sulla nota gial_start: va bene perche' riguarda solo le fermate manuali; senza fermata il flusso automatico resta tale e non coinvolge l'operatore. Confermato dal codice: la fermata esiste solo come azione dell'operatore (`/stop`).
- `api_server.py`: 5228 righe, 172 funzioni, 85 rotte; le piu' lunghe `run_pipeline` 413 righe, `_prepare_url_draft_work` 250, `_build_relinx_job_in_background` 238, `create_job` 175, `run_reassemble_only` 168. 62 commit dal 1/11. Proposta, non fatta: nessuna divisione ora; spostare per parti, una per PR, a partire dalle rotte partner `/v1/` e dal ciclo dei rifacimenti, solo con test gia' esistenti che passano prima e dopo.
- Costo reale dei video partner finiti (42 con costo non stimato): mediana 8,70 EUR, da 8,50 a 10,93 EUR.

### Blocco 129 - 2026-12-02 - prova completa del flusso partner sull'istanza finta (042b4f8)
- Nuovo `fake_partner_e2e.py` (solo prova, nessun codice dell'app): richiesta `POST /v1/videos` con callback locale, ricerca per external_ref, avvio dall'operatore, video finito, prima del rilascio (in_review, nessun link, download 400, nessun webhook), rilascio, UN webhook `completed` con id/external_ref/link, stato completed, download con la chiave partner (stessi byte del file dell'operatore), download senza chiave o con la chiave di un altro partner rifiutato, nulla uscito dalla macchina.
- Primo giro: 10 PASS / 1 FAIL. Il FAIL era della prova, non dell'app: la prima risposta a Relinx e' `processing` (lo stato interno "queued" si mostra come "processing", cosi' dal 6/11), la prova si aspettava `queued`. Corretta la prova. Secondo giro: 11 PASS / 0 FAIL (`/home/pvsdev/pvs_fake/results_partner_e2e/run2.txt`). Spesa zero, istanza finta fermata.
- Michele: dopo la fase pilota il rilascio sara' automatico; Relinx sa che oggi il rilascio e' manuale, quindi "download solo dopo il rilascio" non cambia cio' che vede (il link arriva solo col webhook `completed`, al rilascio). Il messaggio a Relinx si scrive dopo le prove; se serve, si spende per una prova vera del flusso completo.

### Blocco 130 - 2026-12-02 - decisione (b) e prove partner gia' esistenti sull'istanza finta (042b4f8)
- Michele: "Inizia con B e poi vediamo se fare a": nessuna spesa ora; il primo video vero di Relinx fa da prova completa; la prova pagata (circa 8,70 EUR, ok di Michele + Opus) si valuta dopo.
- Istanza finta, codice 042b4f8: `fake_idempotency` 10 PASS / 0 FAIL; `fake_failure_paths` T3 T1 T2 T4 22 PASS / 4 FAIL (T1a T1b T1c T1g: il job resta awaiting_approval, rischio accettato il 2026-11-20, test da allineare); `fake_partial_clips` 11 PASS / 1 FAIL (P1e, difetto noto del test dal 2026-11-20). Stessi esiti delle volte precedenti; T4 (fermata di un job partner: un avviso, nessun webhook) PASS. `fake_webhook_fail` (20 minuti, con riavvio) NON rifatto. Spesa zero, istanza finta fermata. Risultati in `/home/pvsdev/pvs_fake/results_partner_e2e/`.

### Blocco 131 - 2026-12-02 - tempi reali dei video partner (sola lettura) e PR 15
- La PR 14 e' stata unita con il solo blocco 128 (15f7e94); i commit dei blocchi 129-130 sono arrivati dopo. Proposti nella PR 15 (ramo `partner-e2e-record`).
- Lettura di `jobs/*/job_meta.json` in produzione, 53 job partner (nessuna modifica). Gli orari di rilascio non sono salvati, quindi si misura solo fino al video finale (ora del file).
- Tempo macchina (prima clip -> video finale), 27 job senza rifacimenti: mediana 14 minuti, 20 su 27 entro 19 minuti; i valori alti (1-72 ore) sono attese dell'operatore. Con rifacimenti (15 job): mediana circa 2,5 ore, quasi tutto attesa dell'operatore.
- Dalla richiesta all'avvio: da pochi minuti a 7 giorni, sempre per l'avvio manuale (fase pilota, prove in gruppo).
- 7 job su 53 `failed` prima della generazione (0 scene), nessuno durante la generazione.
- Volumi gia' decisi (backlog): 2 video al giorno per agenzia, 1 agenzia nel pilota, poi 4; massimo 2 job in generazione insieme; tetto di avvio automatico 30 EUR al giorno. Con 4 agenzie (8 video, fino a 10,93 EUR l'uno, circa 87 EUR) il tetto di 30 EUR ferma la coda dopo circa 3 video: va alzato prima di passare a 4 agenzie. Con 1 agenzia (circa 22 EUR) non serve.
- Michele: i video sono dell'agenzia, che li paga; la liberatoria esistente la manda Relinx, data non nota.

### Blocco 132 - 2026-12-02 - decisioni di Michele e LETTURA per i tempi per passaggio
- Decisioni di Michele: punto 8 del messaggio a Relinx = consegna "entro 2 giorni lavorativi" finche' il rilascio e' manuale (messaggio tenuto da Claude, Michele lo manda in forma breve quando il flusso e' sicuro). Pilota: 1 agenzia, 2 video al giorno, tetto di avvio automatico invariato. Prova pagata (a) approvata da Michele ("facciamola"): serve ancora la revisione di Opus (spesa sopra 5 EUR), da fare dopo questa modifica cosi' la prova misura anche i tempi. Tempi da salvare con i passaggi principali come numeri separati, per distinguere tempo automatico e tempo di intervento manuale.
- LETTURA (ricerca dei nomi nudi `status_log`, `released`, `release_job`, `auto_start`, `gen_minutes`, in backend, pagina, flussi manuali e partner):
  - Gia' esiste: `status_log.note_status` (dal 24/11, in produzione) chiamata dall'unico punto che salva un job (`_save_job`); scrive `status_log` [{s, t}] a ogni cambio di stato, per i job nuovi. Esempio reale da983c2e: queued 16:10 -> draft 16:13 -> queued 16:13 -> running 16:28 -> done 16:30. `kpi_stats.gen_minutes` usa solo il primo avvio e la prima fine.
  - Manca solo il rilascio: non cambia lo stato (resta `done`, si mette `released` True), quindi non lascia orario. Un solo punto lo fa: `release_job` (riga 4546), usato anche dal rilascio automatico (`_auto_release_tick`, "the SAME path"). L'avvio automatico lascia gia' `auto_start` {state "started", at}.
  - Relinx non vede campi aggiunti: `_partner_status_payload` costruisce la risposta campo per campo; il webhook usa lo stesso schema.
  - Modifica proposta, nessun modulo, interruttore o costante nuovi: (1) `release_job` scrive `released_at` (ora UTC, come `status_log`) prima del salvataggio che gia' fa; (2) `_auto_release_tick` segna `released_by` "auto" dopo il rilascio; (3) in `kpi_stats.py` (calcoli puri gia' esistenti) una funzione `step_times(job)` che divide il tempo per passaggio usando `status_log` + `released_at`: preparazione bozza, attesa avvio (automatico o operatore), generazione, revisione dell'operatore, attesa rilascio (automatico o operatore), con totale automatico e totale manuale; e una lettura da riga di comando nello stesso file, in sola lettura, per i job partner. Nessuna modifica alla pagina ora.
  - Limite noto: i job creati prima del 24/11 non hanno `status_log`; i job rilasciati prima di questa modifica non hanno `released_at`: mostrati come incompleti, mai stimati.

### Blocco 133 - 2026-12-02 - tempi per passaggio: codice, prove, revisione; strumento per la prova pagata
- Codice (ramo `step-times`): `release_job` scrive `released_at`; `_auto_release_tick` scrive `released_by` "auto" dopo un rilascio riuscito; `kpi_stats.step_times` (preparazione, attesa_avvio, generazione, revisione, attesa_rilascio; totale automatico e manuale; `complete`, `released`) e lettura da riga di comando in sola lettura (`python3 kpi_stats.py CARTELLA_JOBS [--all]`; le mediane usano solo i video rilasciati completi).
- Test scritti prima del codice: `test_kpi_stats.py` K25-K43, prima AttributeError, dopo 0 FAIL. `test_partner_download.py` estrae `release_job` senza `datetime`: aggiunto `datetime` al suo spazio dei nomi, FAILS 0. Altri test con exit 0: release_rule, partner_states, partner_webhook, partner_payload, partner_failure, rework_stop, failed_clips, delivery_block, auto_start, operator_inbox, scene_rework.
- Istanza finta: `fake_partner_e2e.py` 11 PASS / 0 FAIL (job 421332f9: `released_at` salvato, step_times completo). `prod_post_payload.py --until-release` (nuova opzione, solo strumento di prova) provato sull'istanza finta con un driver nella cartella temporanea: P1-P6 PASS (`/home/pvsdev/pvs_fake/results_step_times/`). Spesa zero, istanza finta fermata.
- Produzione, sola lettura: solo i job dal 24/11 hanno i tempi per stato; nessuno ha l'ora del rilascio, quindi nessun dato completo prima della prossima consegna. Esempio da983c2e: preparazione 3 min, generazione 16 min.
- Revisione indipendente (nuovo sub-agente): APPROVE WITH NOTES. Corretti: tempo in `failed` seguito da un nuovo tentativo contato come operatore (K40); mediane solo sui video rilasciati (K42); registro troncato a 40 voci = incompleto (K41); stato mancante non blocca la lettura; K38 ora controlla la riga esatta e l'ordine. Scelte scritte nella funzione: `interrupted` conta come operatore; una bozza avviata a mano dopo un'attesa dell'avvio automatico conta come operatore; i tempi sono quelli dei salvataggi; un rifacimento dopo il rilascio rende il job incompleto (K43). Il webhook parte prima di `released_by`: se il processo muore in mezzo, il rilascio risulta manuale (nessun effetto per il partner).
- CORREZIONE del blocco 131: il tetto di avvio automatico in produzione e' 100 EUR al giorno (pvs-status: PVS_AUTO_START_CAP_EUR=100), non 30. Con 4 agenzie (circa 87 EUR al giorno) non ferma la coda. Nota: il limite partner per agenzia in produzione e' 20 al giorno (PVS_PARTNER_AGENCY_LIMIT_24H), alzato per il pilota; il valore concordato con Relinx e' 2.

### Blocco 134 - 2026-12-02 - rilascio 4952821, prova pagata completa del flusso partner, prova delle filigrane
- Rilascio: ok di Michele "ok rilascio PR 16". `pvs-deploy` 13:42 UTC: 042b4f8 -> 4952821, py_compile PASS, health ok, 0 Traceback nuovi, pid 1358442. Punto di ritorno 042b4f8. Il primo lancio della prova da parte di Michele, prima del rilascio, non ha inviato nulla (nessuna richiesta `/v1/videos` nel log, nessun job, nessuna spesa).
- Istanza finta, codice 4952821 (prima del rilascio): `fake_webhook_fail.py` 10 PASS / 0 FAIL (avviso non consegnato, riavvio a meta', tentativi ripresi, un solo messaggio all'operatore).
- Prova pagata (ok di Michele "1 - facciamola", PR 16 approvata da Opus): annuncio Thrinakie 4 (villa a Orvinio, 45 foto pubbliche 1024x768 dal sito, nome agenzia "THRINAKIE GROUP"), partner di prova, callback su 127.0.0.1 (nessuna chiamata a Relinx), `prod_post_payload.py --until-release` lanciato da Michele. Job 0ad424d8. P1-P6 PASS, 0 FAIL: avviso `completed` unico con id, external_ref e link; download con la chiave = stesso file; senza chiave 401; `released_at` salvato. Costo reale 8,948 EUR. Michele: "Video completo e sembra ok".
- Tempi per passaggio (primo dato completo): preparazione 4,0 min, attesa avvio 1,1 min (avvio automatico), generazione 18,1 min, revisione 0, attesa rilascio 4,5 min (operatore). Automatico 23,2 min, manuale 4,5 min.
- Limiti della prova: P1 e' stato controllato quando la bozza era in revisione (anche `draft` si mostra `in_review`), non dopo la generazione; le foto erano le copie del sito, non gli originali che manda Relinx; su disco il job e' restato `queued` durante la generazione fino a 14:05 (limite gia' noto), quindi in `status_log` la generazione comincia a 13:48 come `queued`.
- Foto del job 0ad424d8: 3 foto segnate "watermark o logo" (11, 17, 30) senza filigrana visibile (guardate a 1024x768 da Claude e da Michele): falsi allarmi. Nessun effetto sul video (tutte le stanze trovate), ma con una sola foto per stanza la stanza si perde (gia' successo con una cucina il 17/11).
- Prova delle filigrane (ok di Michele, sotto 0,20 EUR): annuncio Thrinakie 2 (trilocale, 17 foto, marchio "idealista" su 15) sull'istanza di prova con servizi veri, solo bozza. Job de5c7e79: 15 foto escluse "watermark o logo" (tutte con il marchio, compresa la cucina con un marchio leggero al centro), 2 escluse "parcheggio". Nessuna foto marcata e' passata. Esito `failed` con il messaggio "Annuncio non idoneo al video standard: 0 foto utilizzabili...", un webhook `failed` al ricevitore locale. Istanza di prova fermata.
- Michele: per ora resta la regola che scarta le foto con filigrana o logo (la rimozione aveva dato problemi di qualita'); la gestione di banner e filigrane nella generazione va nel backlog (la voce "watermark/logo come funzione" esiste dal 17/11).
- Note di Michele da sistemare (prossima PR, codice della pagina e dei messaggi): (1) la pagina operatore non si aggiorna mentre e' aperto "Dettagli" di un job (pausa voluta il 9/11 per le revisioni, ma blocca anche la sola visione); (2) i messaggi di avanzamento contano da 0 e con totale n-1 ("clip 3 of 5" = clip 4 di 6), anche per audio e QC. Michele chiede di nuovo le barre colorate START/END in ogni blocco di comandi.
