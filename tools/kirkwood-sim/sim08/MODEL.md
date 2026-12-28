# SIM-08 · Distribuzione del lavoro di check

## Piano del modello prima del calcolo

La verifica riguarda un RAID1 sano, check esplicito sequenziale, senza bitmap o settori saltati. I due membri leggono entrambi 64 KiB per richiesta logica. Per pagina di 4 KiB il confronto di velocità cade ogni 128 KiB. La profondità del rilevatore di contesa e la capacità della coda del dispositivo sono parametri separati. La versione congelata di SIM-07B si conserva per il tempo medio del servizio. Qui l'uscita è una successione di emissioni e completamenti, da poter sovrapporre al lavoro dei client.

**Previsioni da confutare.** Con capacità 96 MiB/s, limite 32, HZ 100, il denominatore intero deve generare una prima sospensione quando il progresso completato raggiunge 32 MiB, entro una finestra di verifica. L'istante di ripresa può superare il secondo per l'attesa discreta. Passare da 500 a 100 ms senza cambiare denominatore dovrebbe lasciare un picco superiore a 6 MiB in 100 ms. A pari capacità un budget di emissione con credito limitato dovrebbe ridurre il massimo dei completamenti in 100 ms almeno del 30%, conservando entro il 5% la velocità media nativa sulla dose intera. Il margine di velocità assorbe la fase iniziale e il drenaggio su 1.536 MiB. Il vincolo di picco distingue una vera riduzione dal semplice spostamento del lavoro. Non si presume un guadagno CPU. Controllo negativo con capacità 10 MiB/s e tetto 32, nessuna sospensione per eccesso. Cambiare la rotazione delle mark non deve avere effetto prima della prima sostituzione di un riferimento diverso da quello iniziale a parità di traiettoria.

Confronti deterministici, senza inferenza statistica. Variazioni indipendenti di capacità, tetto, timer, profondità, contesa ordinaria, costo di servizio e latenze. Separare le ipotesi rappresentative dagli accertamenti sui sorgenti. Nessuna taratura sulle finestre della 96. Le varianti si applicano esclusivamente al modello del check.

### Trasferimento alla geometria B05, previsione prima del calcolo dedicato

Conferma da cercare sui completamenti fra 5 e 11 secondi **dall'inizio del check**, finestra comune, senza riallineamento sui massimi delle READ. Con 1.048.448 settori, limite 32 MiB/s, ruota dei timer e capacità ipotetiche di 48, 64, 96 e 128 MiB/s, mi aspetto che almeno una delle quattro produca un raggruppamento alla frequenza di 1 Hz anche senza Samba. Dal solo denominatore non discende una cadenza esatta. Un'accumulazione anche debole viene cercata con il modulo della media di `exp(2πift)` per ogni completamento, un numero fra zero e uno. Confronto descrittivo alle frequenze 0,5, 1, 2 Hz su sei secondi interi. Per chiamarlo raggruppamento pongo come soglia 0,25 a 1 Hz, senza soglia di significatività. A parità di capacità il credito limitato dovrebbe tenere il modulo a 1 Hz sotto 0,05. Attesa fissa e denominatore si incrociano nelle quattro combinazioni del guest. Per le varianti con solo timer ridotto o solo risoluzione fine resta possibile un picco di lavoro istantaneo, anche se la fase rispetto al secondo si disperde. Un controllo con capacità 30 verifica l'assenza del ritmo artificiale senza limitazione effettiva.

## Come riprodurre le condizioni

Metodo Revival 1.1 di main `6e61704`, laboratorio su base `6c2b431`. Il digest in [PLAN](PLAN.md) corrisponde alle prime nove righe di questo file. L'estensione alla geometria B05 precede le tabelle dei risultati. Le prime tredici righe hanno SHA-256 `068fae6f1dbe5834e7319adbb488d55bfc682b0121f6c58bbad1cfdd01cad78b`.

Da `tools/kirkwood-sim` eseguire senza dati privati o dipendenze esterne

```sh
python3 -B -m unittest sim08.test_governor
python3 -B -m sim08.governor
head -n 9 sim08/MODEL.md | sha256sum
head -n 13 sim08/MODEL.md | sha256sum
```

[governor.py](governor.py) espone `report()` per i confronti e `simulate()` per i singoli casi. Ogni esecuzione è deterministica. I risultati di `simulate(cap=32, capacity=96, array_sectors=1048448, wheel=True)` sono utilizzabili così.

| Chiave | Significato delle colonne |
|---|---|
| events | emissione µs, completamento µs, KiB logici |
| suspensions | ingresso µs, uscita µs, KiB completati ed emessi all'ingresso |
| rotations | tick, KiB completati, tick e KiB del riferimento sostituito |
| summary | contabilità dal primo istante al drenaggio finale |

`size` è la dose intera in MiB, sostituita da `array_sectors` se presente. Il massimo ammesso è 16 GiB, con blocchi logici interi da 64 KiB. I MiB/s sono per singolo membro, il campo `member_KiB` somma le due letture. La durata del thread è ripartita esattamente fra attese di profondità, drenaggi per contesa, checkpoint, sospensioni e coda finale. Il lavoro di completamento procede in parallelo e può sovrapporsi a quelle attese. La CPU del completamento è un costo imposto. Le attese del modello contano occasioni di risveglio, la schedulazione effettiva richiede la sonda. Il modulo [workloads](workloads.py) usa gli istanti di emissione in un secondo calcolo di servizio su core condiviso. L'accoppiamento è unidirezionale.

## Che cosa deriva dal kernel?

- Linux 6.12.119 del guest, `drivers/md/md.c`, in particolare `md_do_sync`, `md_sync_may_continue` e `md_done_sync`. Il modello usa anche [la patch depth 4](../../../buildroot/board/ts419/patches/linux/0009-md-check-depth-4.patch). Si assume da zero fino al termine, `resync_max` illimitato. Completati = emessi meno attivi. Il confronto cade dopo ogni coppia di emissioni da 64 KiB, salvo fine array, e si ripete dopo il sonno. Per ARM32 si tronca il delta in settori a 32 bit prima di dividere per due. Dati K KiB dal riferimento e J tick, la velocità intera è `K // (J // HZ + 1) + 1`. Il test è strettamente superiore sia al minimo 1.000 KiB/s sia al massimo configurato. `cap=None` imposta 200.000 KiB/s. La contesa ordinaria si valuta sopra il minimo, dopo il controllo del massimo.
- Dieci riferimenti iniziali uguali. Ad ogni rotazione dopo almeno tre secondi si recupera il valore precedente dello slot successivo **prima** di sovrascriverlo. Il primo riferimento diverso da quello iniziale arriva all'undicesima rotazione, dopo almeno 33 s. H4 non può spiegare i picchi iniziali di un check nuovo tramite lo spostamento del denominatore. Resta distinto il costo del passaggio di rotazione.
- Il checkpoint drena l'attivo appena il progresso supera strettamente 1/16 della dimensione o sono trascorsi cinque minuti. Per 1.048.448 settori il primo drenaggio cade a 32 MiB emessi, per 1.048.576 a 32 MiB + 64 KiB. A 96 MiB/s ipotetici e limite 32 il primo stop trova rispettivamente 32.768 o 32.832 KiB completati, sempre 32.896 KiB emessi. A 1 GiB di array il primo stop trova 32.832 completati ma 34.816 emessi. **La prossimità fra checkpoint e stop dipende dall'array.** Non sommare due attese che possono drenare gli stessi blocchi.
- `kernel/time/timer.c`, `msleep`, `calc_wheel_index`, `calc_index`. Per separare i due fattori, il confronto di base usa attese nominali arrotondate a tick. `wheel=True` ricostruisce il bucket immediatamente successivo alla scadenza, con tick e clock della base allineati e origine zero. Per HZ 100 il ritardo da 500 ms scade a J+51, quello da 750 a J+76…83. `wake_us` aggiunge una latenza di ripresa ipotetica. Non si simulano overflow del clock, ritardi del gestore timer o risvegli anticipati.
- `drivers/md/raid1-10.c` e `raid1.c` per la richiesta da 64 KiB e le barriere. Il parametro `depth` limita globalmente le richieste logiche pendenti, con 31 per scenario di finestra piena. Le barriere reali lavorano per regione, con vincoli aggiuntivi di allocazione. La capacità seriale, la latenza sovrapponibile `latency_us` e il costo seriale `cpu_us_per_mib` sono ipotesi distinte, arrotondate per eccesso al µs per operazione. I membri sono identici e si suppone avanzino insieme. Sono esclusi scarti, errori, disomogeneità dei componenti e writeback.
- `busy=True` rappresenta attività I/O ordinaria continuamente rilevabile. `io_depth` imposta la soglia per drenare l'attivo. I valori 1, 4 e 16 confrontano il solo effetto della soglia. Mancano contatori reali di partizione e storia delle operazioni normali necessarie a emulare integralmente rilevatori di diverse versioni. Un costo CPU puro può rallentare i completamenti senza attivare quel controllo.

## Che cosa cambia con altri regolatori?

`fine` usa `K * HZ // (J + 1) + 1` e conserva il sonno fisso. `fine100` nel rapporto corrisponde a `variant="fine", sleep_ms=100`, profilo `smooth` del guest. La sola variante `proportional` riprende al primo tick teoricamente utile a completamenti invariati, cioè `J = K * HZ // max(minimo, massimo)`, poi ripete il calcolo. Nuovi completamenti possono far rinviare la ripresa. Per queste formule una divisione larga su ARM32 è un costo da quantificare.

`budget` controlla l'ammissione prima di emettere 128 KiB. Il credito è in KiB × HZ, cresce per tick al maggiore fra minimo e massimo e ha un tetto di un tick più meno di una finestra di resto. Il primo tick è anticipato. La variante tiene i controlli di contesa e sostituisce la sospensione per velocità. Un cambio di limite in `changes=[(tempo_us, MiB_s), ...]` azzera il credito residuo. Un ritardo lungo non finanzia una successiva raffica arbitraria. Le attese a scadenza calcolata usano tick ideali, senza la ruota di `msleep`. I test controllano caduta e ripresa del tetto e interruzione durante l'attesa. `cancel_us` viene osservato ai confini del modello, con drenaggio del già emesso. Ogni azione diversa dal check viene rifiutata. Queste proprietà valgono nel calcolo isolato. Restano da verificare sulle implementazioni concorrenti prima di ogni trasferimento.

Con 1.536 MiB, capacità 96 MiB/s, tetto 32, tempi nominali e nessuna attività ordinaria, la prova produce i seguenti valori.

| Variante | MiB/s a dose intera | Picco completato in 100 ms, KiB | Sospensioni |
|---|---:|---:|---:|
| Nativa | 32,131 | 9.856 | 65 |
| Solo 100 ms | 32,458 | 9.856 | 320 |
| Solo 250 ms | 32,300 | 9.856 | 129 |
| Solo 750 ms | 32,206 | 9.856 | 43 |
| Solo fine | 31,561 | 9.856 | 68 |
| Fine e 100 ms | 31,976 | 6.912 | 400 |
| Proporzionale | 32,026 | 4.736 | 2.072 |
| Credito limitato | 32,004 | 3.328 | 4.799 |

Il primo stop nativo cade a 334.476 µs con 32.832 KiB completati, 64 KiB oltre il primo gradino. Fra 834.476 e 1.334.476 µs serve un secondo sonno senza un'altra emissione intermedia. La mediana fra inizi di gruppi di stop separati da emissioni è 826.652 µs. Questo intervallo può differire dalla frequenza dominante delle consegne. Il credito soddisfa i criteri congelati sulla dose e sul picco, con 4.734 sospensioni aggiuntive, circa 3,08 per MiB. Anche a velocità media favorevole resta aperto il bilancio CPU. Con soli 20 ms di CPU imposti per MiB, nel riferimento il picco scende a 5.120 KiB e servono 30,72 s di CPU per i completamenti. La riduzione del picco può quindi riflettere **una strozzatura**.

Il confronto `busy_d1/d4/d16` con 1 ms aggiuntivo di latenza riduce i drenaggi da 12.224 a 6.100 e 1.517 ma aumenta i picchi da 6.912 a 7.936 e 9.216 KiB. Le versioni storiche vanno confrontate a parità di meccanismo e contatori. A capacità 10 MiB/s e tetto 32 non interviene il massimo nativo. Su 512 MiB il credito aggiunge 116 sospensioni senza miglioramento di picco o banda. Un candidato futuro dovrebbe evitare quel lavoro quando il tetto è inattivo. Con un array breve a capacità 96 e tetto 32 la velocità media nativa può arrivare a 33,405 MiB/s, effetto della fase e del drenaggio.

Le righe a capacità 10 e 30 rappresentano ordini di grandezza di [r3](../../../wiki/docs/testing/evidence/phy01/v1/md.json), check parziale precedente a depth 4. Con limite nativo la velocità passava da 29,48 prima dei client a 10,44 MiB/s sotto carico, con limite 32 da 29,61 a 9,80. Queste velocità effettive possono celare capacità istantanee superiori. Usarle come stime dirette della capacità fisica invaliderebbe il confronto.

## La fase di un secondo richiede Samba?

Completamenti a geometria B05 e ruota attiva, prima delle rotazioni efficaci. Intensità a 1 Hz nella finestra fissata. Nel rapporto si conservano anche i controlli a 0,5 e 2 Hz.

| Capacità ipotetica MiB/s | Nativa | 100 ms | Fine | Fine e 100 ms | Credito |
|---:|---:|---:|---:|---:|---:|
| 30 | <0,001 | <0,001 | <0,001 | <0,001 | <0,001 |
| 48 | 0,275 | 0,410 | 0,078 | 0,002 | <0,001 |
| 64 | 0,636 | 0,622 | 0,636 | 0,023 | <0,001 |
| 96 | 0,523 | 0,822 | 0,075 | <0,001 | <0,001 |
| 128 | 0,636 | 0,881 | 0,057 | 0,022 | <0,001 |

La concentrazione a 1 Hz supera la soglia in tutti e quattro i profili sopra il tetto, anche senza servizio. A 64 MiB/s la risoluzione fine da sola conserva il segnale. La coppia di interventi può ridurlo pur mantenendo picchi su scale più corte. H1 e H2 sono meccanismi sufficienti in questi scenari per produrre una concentrazione temporale. Non identificano la causa delle pause di singole READ. Per distinguerle occorrono le cronologie del guest, la verifica delle alternative e il confronto con le attese del servizio.
