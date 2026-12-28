# Perché due byte di budget spostano il primo invio?

**MEM-04 · 28 dicembre 2026 · QEMU ARM926, Linux 6.12.119.** Passando da 48.640 a 48.642 B di budget contabile, il primo invio di una scrittura da 64 KiB passa da 46.336 a 65.536 B. È un salto nell'ammissione del lavoro. **Quei due byte possono autorizzare decine di KiB ulteriori.** Il risultato non identifica una soglia di RAM fisica né una cura per le ritrasmissioni. [Decisioni e replica](mem04.md) · [Fonti](mem04-fonti.md).

## Come si ottengono 46.336 B e 2.304 B?

Il mittente del guest ha sul primo socket automatico un budget iniziale di 16.384 B, salito a 44.800 alla connessione. La finestra iniziale del peer è 65.160 B. Con MSS di 1.448 B, la mezza finestra consente un obiettivo di 22 MSS, ossia 31.856 B. Il mittente emette inizialmente 10 MSS, poi può ancora riempire il buffer di coda fino a quell'obiettivo. Solo al tentativo di aggiungere il buffer successivo interviene il controllo di memoria.

La [misura sulla build ARM](evidence/mem04/v1/layout.json) restituisce 176 B per sk_buff e 248 B per skb_shared_info, rispettivamente 192 e 256 dopo allineamento a 32. La cache delle teste piccole usa 576 B. Restano 320 B di spazio lineare, con 288 B riservati in testa. L'addebito iniziale è 320 + 192 + 256 = **768 B**. La [sonda nel kernel](evidence/mem04/v1/kernel.json) registra lunghezze e truesize di ogni SKB. Le sequenze sono relative al primo dato.

| Geometria osservata | Dati già emessi nell'albero TCP | Dati in attesa | Payload | Addebito |
| --- | --- | --- | --- | --- |
| 5 + 5 + 22 | 2 × 7.240 | 31.856 | 46.336 | 48.640 |
| 5 + 5 + 23 | 2 × 6.800 | 31.280 | 44.880 | 47.184 |
| 5 + 5 + 27 | 2 × 6.000 | 32.400 | 44.400 | 46.704 |
| Primo caso osservato a MSS 1.448 | 5 × 2.896 | 31.856 | 46.336 | 50.944 |

Nel primo gruppo le tre teste valgono 2.304 B. Nell'ultima riga sei teste valgono 4.608 B per lo stesso payload. Un SKB nell'albero di ritrasmissione può essere un originale in attesa di ACK. Il nome dell'albero non prova che sia già stato replicato. Le 92 fotografie dei 29 trasferimenti diagnostici chiudono i bilanci. In sei primi parziali su 23 il successivo campione nello spazio utente mostra già un addebito diverso.

## Quale limite ferma il produttore?

Per un nuovo SKB, con Q memoria contabilizzata e S budget di invio, il primo controllo richiede Q < S. Il secondo riguarda N byte non ancora emessi, con limite effettivo L. La notifica ordinaria di scrivibilità richiede anche S − Q ≥ floor(Q / 2) e, per il controllo specifico TCP in risveglio, 2 N < L. Si devono considerare spazio, opzioni e stato del socket alla decisione. La prima verifica in poll e il ritorno al processo avvengono in altri punti del percorso.

- **14 casi** con sola memoria bloccante, tre con entrambi i vincoli raggiunti e memoria valutata per prima, sei con solo LOWAT e sei senza blocco. Stessa ripartizione per il primo parziale e il primo EAGAIN. Il ramo interno restituisce quanto già copiato se c'è progresso. Nel primo caso la chiamata restituisce 46.336 B, la successiva con 19.200 B residui riceve EAGAIN.
- Con LOWAT a 16 KiB, perfino il budget da 2 MiB può fermare il primo invio allo stesso offset. Il produttore ha riempito la coda esistente prima del nuovo controllo. Lo stesso numero di byte può quindi derivare da limiti differenti.
- Nel guest diagnostico il default effettivo di LOWAT è 4.294.967.295 e tcp_shrink_window vale zero. La ricerca storica su 56.398 file testuali non recupera il valore effettivo sui sistemi fisici. I due campioni di B2 con notsent_bytes zero non informano sulla soglia o sul picco intermedio.

[Ispezione del codice 6.12.119 e delle condizioni](https://github.com/LoreXaI/Revival-OS/blob/0367b66c56f9554580c3dca9c0961e1456688aaa/tools/kirkwood-sim/mem04/SOCKET.md) e [controllo del layout](https://github.com/LoreXaI/Revival-OS/blob/0367b66c56f9554580c3dca9c0961e1456688aaa/tools/kirkwood-sim/mem04/LAYOUT.md). Le letture correnti del guest non ricostruiscono i sysctl del NAS, del Ryzen o dell'i3.

## Come prevedere il gradino successivo?

Per un invio nuovo nel dominio studiato, siano M l'MSS effettivo, W la massima finestra già osservata, C la cwnd iniziale in MSS e k il numero di SKB già in volo dopo l'emissione iniziale. Si suppongono C = 10, k = 2, credito stabile, dati pronti, sufficiente disponibilità del sistema e nessun limite più stretto. Per j = 1, 2, 3 e così via, finché restano dati da copiare, si calcolano

- l'obiettivo di aggregazione G = M × floor(W / (2 M))
- il payload ammesso al confine Xⱼ = C × M + j × G
- l'addebito Qⱼ = Xⱼ + (k + j) × 768.

Se la scrittura termina prima o esattamente sul confine, non occorre superare la guardia successiva. Altrimenti il primo budget esplicito pari che consente di superarla è 2 × (floor(Qⱼ / 2) + 1). Sottrarre il budget attuale e limitare inferiormente a zero per ottenere l'incremento minimo **condizionale**. L'uguaglianza blocca ancora. Linux raddoppia la richiesta SO_SNDBUF e limita quanto può essere richiesto. Ogni risultato qui usa il valore effettivo letto sul socket.

[STEP](evidence/mem04/v1/budget.json) conferma 18/18 ritorni dopo il riscaldamento. Per i tre MSS a budget Q−2 e Q il primo ritorno è rispettivamente 46.336, 44.880 e 44.400 B. A Q+2 sono sempre 65.536. L'MSS 1.360 smentisce il modello alternativo di una coda fissa da 32 KiB, che prevedeva 46.240 B. Riducendo la finestra effettiva a 47.784 B con S = 44.800 e MSS 1.448, il primo confine costa appena 39.952 B. Entra un secondo gruppo e il primo ritorno sale a **60.816 B**. Una finestra più stretta ha permesso di copiare più dati prima del primo arresto.

### Verifica fuori campione

Nella [mappa indipendente](evidence/mem04/v1/admission.json) ogni cella indica il payload al blocco seguito dal minimo budget pari per superarlo. Tutti i valori sono byte. Finestre del listener e MSS del mittente cambiano anche separatamente.

| W | M | Primo gradino | Secondo | Terzo |
| --- | --- | --- | --- | --- |
| 39.096 | 1.448 | 33.304 → 35.610 | 52.128 → 55.202 | 70.952 → 74.794 |
| 55.024 | 1.280 | 39.680 → 41.986 | 66.560 → 69.634 | 93.440 → 97.282 |
| 63.712 | 1.408 | 45.056 → 47.362 | 76.032 → 79.106 | 107.008 → 110.850 |
| 39.096 | 1.280 | 32.000 → 34.306 | 51.200 → 54.274 | 70.400 → 74.242 |
| 63.712 | 1.448 | 46.336 → 48.642 | 78.192 → 81.266 | 110.048 → 113.890 |

Esito **60/60** per scritture fino a 128 KiB, compresi X₁−1 e X₁+1. I due byte spostano il primo ritorno nelle 25 coppie previste su 30. Su quattro scritture consecutive dello stesso flusso solo 15/30 coppie richiedono meno tentativi e 11/30 meno poll. La differenza mediana dei picchi campionati è +2.751 B. Un ordine fisso Q poi Q+2 per combinazione non consente di isolare guadagni di tempo così piccoli. Le liste complete dei gradini sono in admission.levels del [rapporto](evidence/mem04/v1/report.json).

**Limite delle scritture lunghe.** Per 1.048.712 B la previsione riesce in 5/10. Con ACK ordinari anche il budget Q consente di completare il primo messaggio. Una [controprova nuova](evidence/mem04/v1/flight.json) ripete cinque coppie con e senza ritardo iniziale degli ACK. Con ritorno ordinario il primo campione vede già da 15.928 a 71.680 B confermati e la mappa resta a 5/10. Trattenendo i primi ACK fino a 25 ms dal primo dato, l'avanzamento è zero e la previsione sale a **10/10**. Si osserva una Loss Probe per caso ritardato e nessuna replica. La temporizzazione di ritorno spiega perché la previsione statica perde validità. Il test non isola quanto dipenda da memoria liberata, finestra, crescita di cwnd o nuovi tagli. Per le chiamate successive servirebbe la cronologia di questi stati, degli SKB ancora estensibili e dei completamenti.

## Quanto lavoro evita il mittente?

[Confronto sintetico](evidence/mem04/v1/budget.json) a dose utile 4 MiB, quattro messaggi da 1.048.712 B e stesso lettore. Nel guest si parificano i massimi fra bracci. Si distinguono crescita automatica, iniziale 256 KiB o 2 MiB e SO_SNDBUF fisso effettivo da 64, 128, 256, 512 KiB, 1 e 2 MiB. L'iniziale 2 MiB è già al massimo comune. Il profilo fisso da 2 MiB aumenta il massimo campionato di circa 1,5 MB per connessione e permette il primo messaggio con una chiamata in otto coppie su otto. Il costo di un messaggio privato ancora vivo può sovrapporsi a quello del socket.

| Controllo STEP senza campioni per invio | Pronto, auto → 2 MiB | Intermittente, auto → 2 MiB |
| --- | --- | --- |
| Tentativi sendmsg per MiB | 14,75 → 2,75 | 15 → 2,75 |
| Ritorni da poll per MiB | 6,375 → 0,75 | 6,5 → 0,75 |
| CPU processo TX ms/MiB | 12,40 → 8,12 | 10,70 → 7,90 |
| CPU guest TX ms/MiB, da tick | 38,75 → 35 | 36,25 → 42,50 |
| Banda al lettore, delta appaiato | +0,89% | +5,07% |
| Coda temporale dopo ultimo invio | 57,23 → 158,11 ms | 50,78 → 191,15 ms |

Il produttore si libera prima. Il lavoro residuo aumenta. I controlli CPU globali falliscono. Un ritorno da poll non equivale a un risveglio dello scheduler. Nel controllo LOOP, con 24 scadenze concorrenti, il p95 del servizio periodico peggiora di 2,47 ms a 2 MiB. Limitare la singola chiamata a 256 KiB riduce il massimo di occupazione della chiamata da 4,45 a 1,96 ms, ma lascia un peggioramento del p95 di 1,84 ms. La granularità di 10 ms del guest limita l'interpretazione.

Con lettore intermittente nella serie strumentata BUDGET, 28 delle 29 repliche con DSACK compaiono coi budget fissi da 64 a 256 KiB. Manca una replica indipendente a quegli stessi tre budget senza osservazione per invio. Questa concentrazione non spiega il caso fisico B2, che non presenta DSACK.

## La soglia produce le code da 376 e 912 B?

[LOWAT, variazione dell'MSS e controlli disallineati](evidence/mem04/v1/extra.json) mantengono le scritture a 64 KiB. Con lettore pronto, 2.290 su 2.290 interruzioni interne rilevate al poll coincidono con segmenti pieni. Cambia la frequenza dei segmenti corti. Negli invii senza ritardo imposto dal ponte, 59 dei 64 resti compatibili con 64 KiB sono al confine della scrittura. Nessuno dei tre compatibili con 32 KiB cade alla metà. I controlli +733 B non spostano sistematicamente la firma. I 60 flussi pronti non hanno Loss Probe. Nei 60 intermittenti ci sono 492 probe e una sola replica, da 328 B interna al blocco 28. Con blocco deliberato dell'ACK finale si ripete l'ultimo segmento con DSACK in 24/28 casi. Il contatore delle probe include anche invio di dati nuovi.

## Che cosa succede nel vero Samba cifrato?

[Server Samba 4.22.11 strumentato](evidence/mem04/v1/smb.json), QK-W02, SMB 3.1.1, RAID1 virtuale, una READ per volta, massimo negoziato 8 MiB. Il client chiede sei READ da 1 MiB e una terminale di 16 B. Contenuto, risposta cifrata e STATUS_PENDING verificati. Il pilota con wmem_max originario di 180.224 B limita a 360.448 B il risultato di una richiesta SO_SNDBUF da 1 MiB. Solo nel guest si alza il massimo a 1 MiB e lo si mantiene uguale nei due bracci.

- Nelle quattro coppie centrali, 24 READ per braccio, le chiamate sui dati passano da 38 a 24 e i ritorni corti da 14 a zero, 12 dei 14 sulla prima READ. Nessun EAGAIN nei due bracci. I vettori avanzano sul suffisso. Non c'è prova di ricifratura o di un risveglio fisico per parziale.
- Primo ritorno di 46.336 B in 6/6 automatici inclusi i controlli esterni. Intera risposta di 1.048.712 B in 4/4 a 2 MiB. La corrispondenza col guest TCP non equivale a una traccia interna del kernel sul socket Samba.
- Nella [replica senza osservatore](evidence/mem04/v1/plain.json), dieci avvii nuovi, controlli esterni ammessi. Banda +1,063%, CPU guest −0,713%, p95 −0,535 ms, concordanza di banda e CPU in 2/4 coppie. Mediane di 10,15 → 10,22 MiB/s e circa 110,83 → 110,00 ms CPU per MiB dei sei MiB principali, inclusa nel numeratore anche la terminale. Le percentuali sono mediane per coppia. Nessun vantaggio di servizio qualificato.
- Nelle 20 sessioni comparative dei due lotti il segmento corto da 375 B che termina a 65.535 B manca in 20/20 prime READ e compare in 100/100 successive. Vale anche a invio unico. Nessuna coda finale da 360 B nelle 120 risposte. Il pilota separato ne contiene una. Il confine di una chiamata può cadere persino dentro un segmento TCP.

Conservare la crescita automatica per questo profilo. Riaprire l'ipotesi solo per un servizio in cui il costo di ripresa risulti sostenuto, con pressione, profondità e interferenze rappresentative. [Decisioni per SCHED-01](mem04.md).
