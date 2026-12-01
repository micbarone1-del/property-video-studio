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
