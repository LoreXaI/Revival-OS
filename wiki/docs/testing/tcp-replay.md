# Replay TCP · Dove cade la pausa?

La [verifica sulla 96](phy01.md#quali-componenti-del-simulatore-vanno-rivisti) include una mappa separata per il diverso addebito delle teste TCP.

**La chiusura HTTP a zero byte è riproducibile nel guest. Le tre pause SMB di durata simile avvengono durante il GET.** Dopo quelle pause il client riceve ancora 7, 23 o 28 MiB. La chiusura finale non può spiegarle direttamente. L'origine fisica di B2 rimane aperta.

28 dicembre 2026 · Analisi retrospettiva sul ramo experimental/kirkwood-sim, base c692295, [codice 275b1c6](https://github.com/LoreXaI/Revival-OS/tree/275b1c6bef03c964db1e02f6793b601cbf90885e/tools/kirkwood-sim/tcp_replay). Metodo 1.1 di main 6e61704. Solo archivi, con letture indipendenti di TCP, Samba e contesa. Nessuna nuova prova fisica o virtuale. L'autotuning Linux resta il riferimento. Nessuna modifica alla candidata 96 o alle impostazioni dei servizi.

## Che cosa distingue le famiglie?

Le lettere valgono per questa classificazione. Una dimensione o una durata da sola non assegna una famiglia. Una finestra può contenere più episodi.

| Caso | Indizio discriminante | Cosa regge alla verifica |
| --- | --- | --- |
| A · Fine dei dati | Ultimi 376 B di 64 KiB, originale e replica, DSACK | [TLP spuria riprodotta](sim07c-meccanismi.md) anche senza Marvell. Il solo resto della divisione si osserva anche con perdita. |
| B · Fine del credito | 1.448 B pieni, il bordo si sposta con il credito del ricevitore, segue DSACK | [Stesso percorso di timer](sim07c.md) di A nei controlli. La dimensione piena non implica perdita. |
| C · Buchi interni | READ 47, gruppi da 9, 9 e 12 MSS al punto di osservazione pre-GRO, riempiti con TSval più recente | [Mancata consegna degli originali fortemente sostenuta](ritrasmissioni.md). Il punto della perdita resta ignoto. |
| D · Chiusura | Risposta completa, ACK dei dati prima del FIN visibile, +1 ritrasmissione, +1 Loss Probe, zero byte ripetuti e zero RTO | [Riprodotta su HTTP](mem04b.md) in ARM926 con 8139cp. Resta ignoto dove sia stato trattenuto o perso il primo tentativo. |
| B2 · Finestra aggregata | 526 × 1.448 B, 35 fuori ordine, un RTO e zero DSACK | [Due geometrie di perdita compatibili](sim07c-meccanismi.md). Nessuna assegnazione del +1 al timeout o al FIN, né dei 35 pacchetti ad altrettanti buchi. |

## Quale intervallo misura ciascuna prova?

| Serie | Posizione e orologio | Lavoro ancora da consegnare |
| --- | --- | --- |
| [B2](evidence/tcp-replay/v1/report.json) fisico P4 | 237,460 ms fra inizio e fine della risposta 42 al proxy. Fra le consegne locali 41 e 42 passano 307,429 ms | 7 READ da 1 MiB |
| [SIM-07 B04](evidence/sim07/v1/sim07-arm926-b04.json), tmpfs, check a 32 MiB/s, profondità 1 | 220,555 ms fra le consegne 25 e 26. Richiesta 26 presentata 0,240 ms dopo la 25 | 23 READ, ancora 3.086,727 ms fino a fine GET |
| [Turno 86 g1-3](evidence/eth06/f6-86-v1/smb.json) riusato da [SIM-07B](sim07.md), ext4 RAID1, picco 16 pendenti | 211,730 ms fra le consegne 20 e 21. La 21 era stata presentata a 437,512 ms e il callback arriva a 1.930,443 ms. Nel frattempo il client presenta la 36 | 28 READ, ancora 2.247,831 ms fino a fine GET |
| [MEM-04B HTTP](evidence/mem04b/v1/web.json), chiusura immediata | 224,506 ms mediani dall'ultimo byte del corpo all'EOF del lettore | 0 B |

Ogni GET SMB comprende 49 READ. Il callback locale di consegna ordinata può attendere richieste già in corso. L'intervallo fra due consegne e la durata di una singola richiesta sono misure diverse. Fra ultima consegna e fine GET restano appena 0,142 ms in B2, 0,149 in B04 e 0,144 in g1-3. Le ultime due serie non registrano i FIN o i contatori TCP necessari per riconoscere una probe interna.

**B2 è delimitato da due fotografie TCP distanti 6,922 s.** Il GET dura 4,208 s. Il campione finale sul PC segue di 2,384 s la fine del GET. L'EOF nella direzione server → client del proxy segue di 2,404 s la fine del GET, a 10,089 s dal primo frame osservato in quel verso. Dopo l'ultima READ il proxy vede ancora due messaggi da 180 e 124 B con incapsulamento. L'ultimo comincia dopo il secondo campione. Il totale del proxy supera di 124 B i byte già confermati al NAS. Questi tempi misurano il proxy e includono l'attività di controllo della prova. Manca una misura SYN → FIN.

Il NAS conta 36.071 segmenti dati in uscita, il PC 35.545 in ingresso. Lo scarto è 526 e i byte ripetuti sono 761.648. Assumendo al massimo 1.448 B per segmento logico, neppure un segmento a zero byte trova posto nel totale. La finestra non dice quando cadono le repliche o il timeout. Nessuna cronologia delle probe per socket. Non si può attribuire l'intera perdita alla READ 42.

## Che cosa si vede davvero alla chiusura?

[WEB e WEB-FIN](evidence/tcp-replay/v1/archive.json) usano 4 MiB più 103 B di intestazione. Mediane calcolate separatamente sul lettore, in ms. Le righe di controllo provengono da una seconda serie.

| Serie | Firma D | Fino al corpo completo | Corpo completo → EOF | Fino a EOF |
| --- | ---: | ---: | ---: | ---: |
| Immediata | 36/40 | 358,794 | 224,506 | 583,532 |
| Drenaggio prima di SHUT_WR | 0/40 | 359,002 | 5,969 | 364,951 |
| Immediata, TSO attivo | 14/16 | 358,710 | 223,656 | 583,925 |
| Immediata, TSO spento | 0/16 | 360,794 | 0,291 | 361,085 |

**Un solo FIN visibile per verso in 112/112 scambi**, compresi i 50 casi D. Nei 50 il ponte vede completarsi la risposta, poi l'ACK fino a 4.194.407, poi un FIN senza dati a quella sequenza. L'ACK avanza a 4.194.408. Fra ACK dei dati e FIN passano 224,765 ms mediani nei 36 casi D della prima serie. Il contatore del server cresce fra fine accodamento e campione finale. Questo non data la decisione TCP rispetto all'ultimo byte letto dal client. Non si vedono due FIN sul ponte. Il delta di Loss Probe è globale. Nessun byte del corpo o dell'intestazione è stato duplicato. Lo spegnimento di TSO aumenta il costo CPU del mittente in questa fixture e resta un controllo diagnostico.

In [ETH-06](eth06-f6.md) il lettore chiude per primo in 12 connessioni TCP del turno 92 e 8 SMB del 93 con TAP completo. Un FIN per verso senza payload, nessun RST. Le otto SMB terminano con 124 B per verso prima dello scambio dei FIN. Sul [Ryzen fisico, igb ON](evidence/eth06/physical-94-v1/igb.json), altro GET rispetto a B2, il dato finale del NAS da 124 B arriva a +18,233 ms rispetto all'ultimo campione PC. Seguono FIN del PC a +18,391 ms, FIN del NAS a +18,705 e ACK del PC a +18,714. I due avanzamenti di un'unità confermano i FIN senza richiedere alcuna replica. La READ 47 appartiene alla fase dati.

## Quanto coprono i contatori storici?

La ricerca seleziona incrementi positivi delle ritrasmissioni con **zero incremento dei byte ritrasmessi**. Un singolo evento di controllo misto ad altri eventi con payload sfugge a questo filtro. La colonna probe conta righe con almeno un incremento globale, anche quando il socket osservato non ripete dati.

| Estratto | Righe | Con ritrasmissioni | Positive a zero B | Con probe | Con probe e zero ritrasmissioni locali |
| --- | ---: | ---: | ---: | ---: | ---: |
| Endpoint fisici, 96 intervalli × 2 versi | 192 | 84 | 0 | n.d. | n.d. |
| ETH-06 TX, inclusi 8 controlli PC | 264 | 148 | 0 | 146 | 2 |
| QK piloti | 23 | 12 | 0 | 5 | 0 |
| QK secondo lotto | 74 | 47 | 0 | 27 | 0 |
| SIM-07C | 378 | 215 | 0 | 177 | 21 |
| MEM-04 | 629 | 42 | 0 | 201 | 159 |
| MEM-04B fuori da WEB | 306 | 9 | 0 | 68 | 59 |

Non sommare per stimare un'incidenza. Il censimento include diagnostiche, controlli condivisi, righe con errori di ricezione e piloti QK. Il confronto sui 96 file endpoint di ETH-06, SYS-01 e chiusura MEM-03 esclude quattro file con una sola foto. In tutti i 21 con proxy resta almeno un frame dopo l'ultimo campione. Nelle 264 coppie ETH-06 il mittente svuota la coda e campiona **prima** di shutdown. Anche nel censimento guest il controllo dei byte sovrapposti riguarda i dati. Questi zeri non escludono una D successiva. Una probe può inoltre inviare dati nuovi o riguardare un altro flusso.

## Quali ricorrenze restano durante il GET?

In [B05](evidence/sim07/v2/sim07b-arm926-b05.json) con check a 32 MiB/s e profondità 1, raggruppando le consegne consecutive distanti almeno 150 ms emergono sei terne con massimi alle READ **7, 15, 23, 31, 39 e 47**. Il massimo di questa serie è 222,044 ms alla 7. A 200 ms si perde la 31. In B04 superano 200 ms le READ 10, 18, 26, 34, 42 e anche la 45. A riposo nessuna delle tre finestre da 1 MiB di B04 e B05 raggiunge 150 ms. In B05 con check a 8 e 16 MiB/s il passo non è stabile. La cadenza è compatibile con lavoro periodico durante il check. Manca la cronologia congiunta di MD e TCP per attribuirla.

Nel GET g1-3, oltre all'avvio, superano 150 ms le consegne 6, 21 e 36. Con buffer client da 1 MiB e profondità 1, g1-6 resta sotto 107 ms. Il passo di 15 **richieste** in un solo GET non dimostra lotti di 15 segmenti. Soglie scelte a posteriori. Una verifica discriminante richiederebbe tracce sincronizzate della fase di manutenzione, delle READ pendenti e dei riscontri TCP. Nessuna riapertura del banco.

## Come riutilizzare il modello?

La [mappa di MEM-04B](mem04b.md) prevede il primo ritorno non bloccante. Sulle 66 prove EDGE indipendenti la versione statica centra 41 casi (62,1%) e la dinamica 62 (93,9%). Sulle sole richieste da 1.048.712 B il confronto è 13/24 contro 22/24. I quattro errori si concentrano sul ritardo intermedio di 1,2 ms.

A 544 KiB la previsione senza storia osservata rimane 556.032 B. Con ACK nativi si misurano 584.992 B. Sono **20 MSS aggiuntivi a fronte di 10 MSS confermati**. Il cambio di finestra da 65.160 a 93.056 B porta l'obiettivo da 31.856 a 46.336 B. La coda già presente si allunga di 14.480 B e anche il gruppo successivo cresce di 14.480 B. Il replay condizionato riproduce 30/30 decisioni sotto le ipotesi di suddivisione di MEM-04B. Sono ricostruzioni con stato osservato, separate dalle previsioni EDGE.

Dalla directory tools/kirkwood-sim, con Python 3.11 o successivo, senza rete.

```sh
python3 -B -m tcp_replay predict 1448 65160 557056 1048712
python3 -B -m tcp_replay verify
python3 -B -m unittest tcp_replay.test_replay
```

[Rapporto](evidence/tcp-replay/v1/report.json) · [Estratto anonimo e impronte degli ingressi privati](evidence/tcp-replay/v1/archive.json) · [Manifesto](evidence/tcp-replay/v1/manifest.json) · [SHA-256](evidence/tcp-replay/v1/SHA256SUMS.txt). La riduzione pubblica ricontrolla gli estratti. La [procedura completa](https://github.com/LoreXaI/Revival-OS/tree/275b1c6bef03c964db1e02f6793b601cbf90885e/tools/kirkwood-sim/tcp_replay) richiede gli archivi privati per decodificare di nuovo i pacchetti e verificare le fotografie originali. Nessun adattamento ai tempi del NAS.
