# RAID1-BBL-01 · Quando il RAID appare completo ma resta una sola copia valida

**Candidata 1.91, da `experimental/raid1-bbl-01`, 30 dicembre 2026.** La nuova p1 ordinaria riconosce i settori esclusi da MD anche dopo un riavvio a due membri sincronizzati. Qualifica funzionale ARM926 completata sul caso di regressione. La [composizione H3](h3-191.md) riporta la revisione indipendente, il completamento LCD e lo stato della prova fisica. La [1.90](v1.90.md) e le immagini diagnostiche restano invariate.

## Che cosa fare davanti all'avviso?

In **Archiviazione → SMART**, verificare quale copia ha anomalie e controllare il backup prima di intervenire sui dischi. Se entrambe segnalano problemi negli stessi settori, alcuni dati potrebbero essere illeggibili. Evitare scritture e tentativi di riparazione improvvisati. Conservare la diagnostica e chiedere assistenza. Un ruolo MD può cambiare baia dopo la sostituzione.

| Indicazione | Significato |
| --- | --- |
| Regolare | Nessuna anomalia nota nelle verifiche disponibili. La capacità di registrare difetti può mancare sugli array storici. |
| Ridondanza a rischio | Almeno una copia ha intervalli segnalati, errori di scrittura o richiesta di sostituzione. L'array può rimanere montato. |
| Settori a rischio su entrambe le copie | Sovrapposizione dimostrata nella stessa regione logica. La perdita di contenuto è possibile, da accertare. |
| Settori da verificare | Osservazione incompleta, illeggibile o incoerente. Se c'è già evidenza di rischio, prevale l'avviso più specifico. |
| Degradato o sincronizzazione in corso | Resta visibile lo stato operativo. La fine del lavoro MD da sola non certifica l'integrità. |

I dettagli riportano settori da 512 byte per ruolo, inclusi quelli in attesa di conferma. La diagnostica distingue gli errori di scrittura dalle richieste di sostituzione. La scomparsa dell'avviso indica la fine della condizione osservata. Conservare una verifica separata dei contenuti.

## Quale falso positivo è stato eliminato?

Nella [regressione Health originaria](https://github.com/LoreXaI/Revival-OS/tree/258e5d8422b94901dc077da18a8e95a4d0bef497/tools/kirkwood-sim/diagv3/health) il percorso termico poteva delegare alla shell in presenza di flag anomali. Dopo il riavvio entrambi i percorsi vedevano `healthy`. La protezione calcolava una tolleranza di un membro e la chiusura del ricambio poteva passare. Il controllo dei metadati in avvio e per specifiche ammissioni in scrittura era già più restrittivo.

Linux 6.12.119 mostra `U` sulla base di `In_sync` in [raid1_status](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/raid1.c#L1722-L1740). [MD](https://github.com/gregkh/linux/blob/v6.12.119/drivers/md/md.c#L10116-L10138) può escludere singoli intervalli, servendoli dall'altra copia. Nel caso Virtio-SCSI G13 l'errore effettivamente consegnato lascia 15 tratti da 128 settori, poi quattro da 512, 512, 512 e 384. Coprono sempre **[32768, 34688)**, cioè 960 KiB sul ruolo 0. La lettura valida da MD coesiste con un confronto di 4 KiB fallito sul ricambio. Un contatore di mismatch a zero prima di un check è solo il valore esposto in quel momento.

| Fase G13 con p1 finale | Risultato del classificatore |
| --- | --- |
| Avvio 1, prima del guasto | Nessun rischio visibile |
| Dopo recupero, [UU] | 1.920 settori, errore di scrittura e sostituzione richiesta |
| Riassemblaggio in sola lettura | 1.920 settori, flag transitori spariti |
| Avvio 2, prima RO e poi RW in laboratorio | 1.920 settori in entrambi i casi, sempre rischio |
| Dopo un ricambio sintetico distinto | Elenchi vuoti sui membri attivi |
| Avvio 3, RO, RW e verifica finale | Elenchi vuoti, letture e controllo filesystem superati |

Il guest usa un kernel di prova ARM926 separato da H3, la p1 come root in sola lettura e l'eseguibile installato verificato contro l'estratto. Le azioni della fixture isolano MD e non autorizzano la stessa transizione sulla candidata. La prova non cancella le registrazioni sul dispositivo rimosso. I test su topologia ATA sintetica esercitano separatamente i due campionatori e i consumatori.

## Come si valuta la copia?

`storage-bbl.h` condivide un solo algoritmo tra Health, inventario e protezione. La CLI già inclusa nel campionatore ARM serve alla shell e ai controlli puntuali. Per RAID1 a due ruoli confronta due letture delle liste e ricontrolla stato, slot, directory, collegamenti ai dispositivi e identità dell'array. Una finestra sysfs non è atomica. Letture tronche, dati mancanti, overflow, ruoli duplicati e cambi osservati impediscono di attestare una coppia sana.

Il kernel [espone](https://github.com/gregkh/linux/blob/v6.12.119/block/badblocks.c#L1498-L1536) la lista generale e il sottoinsieme non confermato. I tratti sovrapposti o adiacenti si uniscono, quelli in attesa restano separati nel riepilogo. Per accertare sovrapposizioni si sottrae `rdN/offset` da ogni indirizzo componente, verificando `component_size` in KiB × 2, stabilità e assenza di reshape. Gli offset del log rispetto al superblocco, della partizione sul disco e dell'inizio dati hanno significati distinti. I negativi coprono offset diversi per lo stesso LBA e uguali settori fisici relativi che corrispondono a LBA distinti.

### Capacità diagnostica e metadati

| Origine | Bitmap | Feature Map | Riserva per membro |
| --- | --- | --- | --- |
| QNAP ereditato 1.0, due membri reali | assente | 0x0 | assente, confermata da A e B |
| Nuova coppia 1.0 ARM926 | assente / interna | 0x0 / 0x1 | 512 voci, offset −8 settori |
| Nuova coppia 1.2 ARM926 | assente / interna | 0x0 / 0x1 | 512 voci, offset +16 settori |
| G13 1.0 con registrazioni | assente | bit 0x8 attivo sul membro interessato | popolata |

La diagnosi di capacità richiede metadati. Il riscontro fisico isolato di A e B con mdadm 4.3 su DIAG v2/N256 combina esame dei membri, assenza esplicita di log configurato e quattro liste sysfs vuote. L'offset dati è zero. [Il bit 0x8](https://github.com/gregkh/linux/blob/v6.12.119/include/uapi/linux/raid/md_p.h#L311) indica registrazioni. L'assenza del bit o una lista vuota da sola non dimostra l'esistenza della riserva. Durante il monitoraggio si riferiscono soltanto anomalie osservabili. Nessuna nuova lettura dei superblocchi per identificare la capacità. Ruoli diversi restano distinti, inclusi i casi sintetici di log popolato su un solo membro e di bit 0x9 con bitmap.

### Effetti e limiti delle protezioni

- In stato completo la protezione riporta tolleranza zero per rischio noto e nulla per dati insufficienti. Il guasto SMART concorrente segue la politica esistente. Nessuna espulsione, cancellazione, riattivazione BBL o riparazione automatica.
- Il valutatore conserva la transizione per generazione MD nel registro e pubblica l'avviso secondo priorità, dopo la conferma della generazione. Un campione superato non consuma la transizione. La consegna delle notifiche resta senza conferma. Una verifica fallita esclude la dichiarazione di ripristino.
- Boot, ammissione RW, riavvio dei servizi gestiti, verifica del ricambio e manutenzione richiedono la prova pertinente. I percorsi di ritorno RO conservano le verifiche di proprietà. Il riconoscimento storico a freddo può ancora leggere 0x8/0x9 in fase di recupero. Questo non abilita boot ordinario, scrittura o chiusura del ricambio. Uno zero del check non supera una BBL residua.
- La revisione Firefox conferma visibilità in panoramica, gestione RAID, dettaglio SMART, eventi e diagnostica. A 390 px la tabella tecnica può scorrere internamente. Il CGI accetta fino a 8.192 byte per la protezione, con rifiuto a 8.193. La prima composizione `16245267` conservava LCD-EVENT senza titoli dedicati. Dalla [p1 con LCD](h3-191.md#lcd-event) il pannello distingue «Copia a rischio», «Rischio 2 copie» e «Verifica copie». Consultare la dashboard per il dettaglio.
- Ambito della verifica di ridondanza per settore limitato alla coppia RAID1. Le altre personalità conservano i controlli precedenti. Nessuna regolazione del readahead.

## Quali costi e quali prove restano?

La lettura usa attributi MD residenti senza accessi ai dati, nuovi demoni o timer. Il percorso termico C esegue il controllo nello stesso processo. La shell richiama il binario Health una volta per verifica, senza pipeline di parsing. Ogni consumatore con una decisione indipendente rivalida la situazione. Le liste vuote non richiedono allocazione di intervalli.

In tre lotti da 256 scansioni per profilo, su file sintetici in tmpfs, la mediana del costo CPU di scansione più formattazione è circa 92 µs a liste vuote e 94 µs con 15 intervalli su host, circa 199 e 214 µs con QEMU user ARM926. Sono costi del processo di prova su PC, esclusi avvio CLI e servizi. Restano da misurare sul Feroceon CPU globale, latenza dei servizi, standby e assenza di nuovi risvegli. Nessuna stima di banda o di energia deriva dal guest.

La matrice di 12 configurazioni più due con bitmap ha usato la p1 `e0f56823` a parità di ELF e di tutti gli script storage. La p1 di consegna `16245267` differisce nel solo `observer.js` per escludere un falso avviso senza array gestito. Firefox e G13 sono stati ripetuti su questa revisione. Il guest usa inizializzazione isolata e supporti sintetici, senza la sequenza operativa integrale NAS. Il check della matrice controlla contenuti, riassemblaggio RO quando applicabile, e2fsck e ambito del classificatore. Nessun errore viene iniettato al di fuori della fixture dedicata.

## Consegna e ripristino

A confronta la [composizione OPT‑03](opt-03.md) con i 18 file cambiati, verifica le protezioni e integra separatamente le eventuali scelte [RAID1-READ](raid1-read-phy.md). Due costruzioni della p1 finale coincidono, 367 blocchi da 4 KiB diversi dalla base OPT‑03, 1.625 voci confrontate. Verificati kernel ordinario, RootFS1, SATA-01B, moduli MD, LCD a eventi, supervisore C, Samba CTR, MC-14 e N256. La composizione è priva di firma per dispositivo. DIAG V3-TX e V3-TX-RA restano separate.

B verifica con i gate propri che l'immagine di ritorno corrisponda alla p1 realmente installata. La base di composizione OPT‑03 può differire dalla p1 in servizio. Confermare coppia firmata, soccorso, riletture, identità H3 e moduli prima del collaudo ordinario. Su dischi già attivi controllare stato, servizi, allarmi e costo. Confrontare lo standby con la baseline senza sonde che risveglino i membri. Se identità, disponibilità o protezioni divergono, interrompere e ripristinare l'intera immagine di partenza verificata. Il ritorno sul PC dimostra l'inversione esatta del delta di p1. La [transizione USB firmata con LCD](h3-191.md) è stata eseguita sul NAS. Il ripristino fisico rimane escluso dal turno.

## Prove riproducibili

[Composizione](evidence/raid1-bbl-01/v1/summary.json) · [G13](evidence/raid1-bbl-01/v1/g13.json) · [Matrice](evidence/raid1-bbl-01/v1/matrix.json) · [QNAP storico](evidence/raid1-bbl-01/v1/legacy.json) · [Costo](evidence/raid1-bbl-01/v1/cost.json) · [Manifesto](evidence/raid1-bbl-01/v1/manifest.json) · [Impronte](evidence/raid1-bbl-01/v1/SHA256SUMS.txt)

Dalla radice del ramo eseguire `python3 -B tools/raid1-bbl-01/review.py wiki/docs/testing/evidence/raid1-bbl-01/v1`. La [ricetta di laboratorio](https://github.com/LoreXaI/Revival-OS/tree/6c6458aff1f6f43839f5ce0285a31bc949374076/tools/raid1-bbl-01) distingue la verifica pubblica dalle repliche che richiedono immagini, registri e toolchain privati.
