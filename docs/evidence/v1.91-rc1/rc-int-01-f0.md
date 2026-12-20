# RC-INT-01 v2 sul TS-419P+ · installazione e controllo R0

F0 è riuscita. Il NAS usa R0 con la root di laboratorio S1 rev2 e Samba S0 attivo. Gli esiti riguardano installazione, recuperabilità e rientro dei servizi. Le prove comparative ETH-H, R1 e Samba S1 sono sessioni distinte.

| Componente | Riferimento |
|---|---|
| Integrazione offline | `8749da7f210011050a734c7de2965ce50638701d` |
| Root USB di laboratorio con S0 al boot | `f89c806db4b41391f4c4b6fc2f5999b5081e829f562f270ffff373bd86da30be` |
| Root USB di ritorno r4 | `65c00ffdad2cb00efa58563571c1eae24d9935d3dbcceafa3640c78368f345fc` |
| R0 uImage | `bb7cad51be7b50dabadb51b3e3620b9c7fe3b48578c35b2370c80040a341c622` |
| R0 note del kernel avviato | `ffc080d08956009b542228c0e9e7787e2e6ae95cf75c0c286e6eaf75cc3af155` |
| Manifest G2 | `8a8b70a947258159e8c1fc29966aae8facc1d353de6f6399cdb219f343618ac0` |

Durante l'integrazione l'audit dell'immagine r4 ha rilevato l'assenza di tre voci cron. Il controllo è riuscito con la tabella completa già presente in r3. Gli orari e i programmi corrispondono alla ricetta 1.91. La nuova root ha superato boot USB, applicazione di SWUpdate e ritorno in ARM926 prima dell’installazione. Sul NAS la root verificata ha prodotto il digest atteso, il modulo MD ha mantenuto la stessa impronta e le due copie GPT sono rimaste invariate. Dopo l'avvio di R0 RAID1 risultava integro e inattivo, con zero errori ext4. Samba, NFS, rTorrent, SSH e dashboard sono stati verificati. `crond` è attivo, con campionamento salute, eventi, ciclo di vita Media e tick di manutenzione. [Qualifica e piano congiunti](https://github.com/LoreXaI/Revival-OS/blob/8749da7f210011050a734c7de2965ce50638701d/wiki/docs/testing/rc-int-01.md)

La root è stata aggiornata con il kernel C2+C0 già in servizio. Il primo RESET è arrivato prima del completamento dello staging sul router. La procedura di banco ora richiede conferma di attivazione e rilettura completa via TFTP prima di RESET. Un nuovo tentativo ha ricevuto l'immagine QNAP con digest verificato indipendentemente dal PC. QTS 4.0.1 ha avviato il banco senza supporti. Per il ritorno a Revival, le due letture NOR prima e le due letture dopo corrispondono al modello integrale. L'intervento ha conservato U-Boot, il suo ambiente, RootFS2, l’ultimo blocco di mtd1 e la configurazione acquisita all'inizio della sessione QTS. [Recupero QNAP](https://github.com/LoreXaI/Revival-OS/blob/8791b53a3867d55b9c648b61bcb85d4208e19049/wiki/docs/flows/qnap-recovery.md)

Il primo avvio R0 in RAM ha verificato l'identità della build, entrambe le interfacce e 4 MiB integri in ricezione e trasmissione. Zero incrementi di IRQ non gestiti nel campione del controllo breve. Tornata la USB con i vassoi nelle posizioni originali, R0 è ripartito con root in sola lettura e Samba S0 attivo. I parametri RX/TX sono 250/0 µs, il ring RX è 128 e la porta del banco ha negoziato 1 GbE full-duplex. Il TFTP temporaneo è stato rimosso e la configurazione ordinaria del router verificata. Le ricevute originali, compresi trasferimenti e letture NOR, restano nell'archivio privato.

## Riferimento Ethernet su R0

Il download SSH era l’unica classe ammessa dalla calibrazione A/A. Ha completato tutte e tre le repliche di riferimento F1 da 64 MiB con digest verificato. Il confronto con ETH-H e R1 richiede le relative acquisizioni negli altri avvii. [Esiti delle sei classi A/A](../../../wiki/docs/testing/evidence/rc-int-01/f0/physical.tsv)

Tre trasferimenti RX funzionali hanno verificato 64 MiB via SSH, 128 MiB via TCP e 2 MiB via TCP con scritture applicative da 64 B. Tutti i digest e i controlli finali corrispondono. Il caso da 128 MiB ha confermato la prevalenza dei frame MAC grandi. Nel caso da 2 MiB la distribuzione MAC resta sotto il criterio per la classe piccola. I contatori di classe MAC sommano entrambe le direzioni. Queste tre prove hanno identificativi separati dalle misure F1.

| Ricevuta privata | SHA-256 del manifest |
|---|---|
| R0 F1 download SSH | `752de39f6809d401fb2fa951656986d7c24776f862dca1c853b82c9f3b471f58` |
| R0 RX funzionale, upload | `5b85d3db998e4e51d117ce6aeddfcb182eccf526ffdd8057e471c4dc88d81f18` |
| R0 RX funzionale, TCP 128 MiB | `e6c26b0d5e44339af3dd430e69e1c2a771de4acc259f3afb33ec7ba49eb087ea` |
| R0 RX funzionale, TCP 2 MiB | `599225a3048391e3ccb73a717ba7328a25a23e926d9f57e7a3ea5be1a50dabc2` |

## Ripetibilità Samba su R0

| Carico | Finestre del primo lotto | Esito |
|---|---:|---|
| SMB isolato | 12 su 12 integre | Ammesso al confronto S0/S1 |
| SMB con NFS a 8 MiB/s | 12 su 12 integre | Sospeso. Differenza massima interna alle coppie di 4,30 s per la pausa massima SMB e di 24.856 KiB per la memoria disponibile, oltre i limiti di 3 s e 16.384 KiB |
| SMB con NFS libero | 3 integre, 1 interrotta, 8 non avviate | Sospeso. Scadenza del segnale del guardiano di salute nella quarta finestra. Chiusura e servizio ordinario verificati |
| Due client SMB | 1 integra ammessa, 1 interrotta, 10 non avviate | Sospeso. Nella seconda finestra 64 MiB integri per client. I tick occupati (67,630 s) superano di 30 ms il valore centrale dei contatori (67,600 s), entro l’intervallo temporale campionato (67,460–67,740 s). Il criterio congelato richiede coerenza con il valore centrale |
| Due client SMB con NFS a 8 MiB/s | 12 non avviate | Classe con due client incompleta |
| Upload SMB | 1 interrotta, 11 non avviate | Digest del primo PUT verificato. Un errore nello strumento ha richiesto la revisione del controllo finale, che cercava due GET al termine del PUT |
| Upload SMB, secondo lotto | 6 integre ammesse, 1 interrotta, 5 non avviate | Sospeso. Il settimo PUT è integro, con 10,060 s di tick CPU occupati su 10,055 s fra i punti centrali. Zero errori, drop e overrun MAC. Pulizia e servizio ordinario verificati |

Gli esiti sospesi restano esclusi dal confronto cronometrato. La prova diagnostica a 9 MiB per stack attribuisce a Marvell le due risposte S1 e a Nettle le due risposte S0. È distinta dai tempi OFF, durante i quali il provider per finestra resta ignoto.

La correzione del banco PUT è stata testata offline su 11 casi. Il secondo lotto riparte dalla prima finestra ed è legato all’inventario SHA-256 del primo. Le soglie e il criterio dei contatori sono quelli già fissati. La ricevuta di calibrazione `5a56f5163b66186ab608e2bf583653d8cf323ab610c411b7a27cfcab3f2b6654` vincola i sei esiti e ammette il solo SMB isolato.

## Confronto S0/S1 isolato su R0

Le otto finestre da 60 s hanno concluso i trasferimenti e la verifica dei prefissi. I quattro confronti appaiati alternano 01, 10, 10 e 01. Il NAS usa RAID1 inattivo e file inizialmente freddi. Il listener di produzione resta su S0. Durante la misura la diagnostica provider è spenta.

| Indicatore | S0 | S1 |
|---|---:|---:|
| Throughput SMB, minimo–massimo | 2,40–2,67 MiB/s | 6,40–7,20 MiB/s |
| CPU NAS per MiB nella finestra dei contatori, mediana | 412 ms | 151 ms |
| CPU worker per MiB sul tratto campionato, mediana | 147 ms | 40 ms |
| Pausa massima di avanzamento locale, minimo–massimo | 7,10–9,60 s | 4,00–4,60 s |

La mediana dei delta S1–S0 è +264 MiB in ordine 01 e +240 MiB in ordine 10. Il p95 dashboard cresce rispettivamente di 138 e 438 ms, entro il margine appaiato. La cadenza TX cresce oltre il margine. La pausa massima del controllo S0 scende di 2,50 s tra il primo e l’ultimo riferimento. Supera il margine di circa 2,00 s, quindi il confronto resta inconcludente ai fini della qualifica. Il guadagno osservato riguarda SMB in isolamento. Le classi con NFS, due client e upload restano sospese. La pulizia e il servizio ordinario sono stati verificati al termine.

Il report del confronto, ricalcolato dalla review offline del lotto chiuso, ha SHA-256 `ecab225c91c19ac01af038e74739b6df4de6232b46e085639b12907a5d85211c`. Inventario delle fonti private `cfae1dee1faf21ad0d88eff7faabe4776ca109fec1885c72133ad227e30743cf`.

## Andata ETH-H e R1 sul TS-419P+

Per ETH-H e R1, l'arresto ordinato ha confermato lo smontaggio e l'arresto del RAID prima dell'estrazione dei supporti. Il recupero QNAP ha avviato QTS 4.0.1 senza USB né vassoi. La NOR è stata letta due volte prima e due volte dopo ciascun intervento. Le riletture finali coincidono con il modello di sessione e verificano U-Boot, il suo ambiente, RootFS2, l’ultimo blocco di mtd1 e la configurazione QTS acquisita prima della scrittura Revival. Entrambe le immagini hanno superato il soccorso in RAM, con 4 MiB integri in ricezione e trasmissione per immagine.

Al rientro con i supporti, entrambe le sessioni hanno verificato il digest p1 S1 rev2, GPT, build ID MD, RAID1 `[UU]` inattivo, zero errori ext4, Samba S0, NFS, SSH, rTorrent, cron e dashboard. Il primo controllo R1 è partito durante l'avvio dei servizi e si è fermato. La verifica completa ha atteso root USB montata, RAID sano e monitoraggio termico pronto. [Estratto fisico](../../../wiki/docs/testing/evidence/rc-int-01/f0/physical.tsv)

| Immagine | RX funzionale | F1 download SSH | SHA-256 manifest F1 |
|---|---:|---:|---|
| ETH-H | 3 su 3 integri | 3 su 3 integri | `ffabfb21623cbc1941ce21a9512bbeb22f432404b8ca3abe61a5d5e5444cf181` |
| R1 | 3 su 3 integri | 3 su 3 integri | `3809007b2d287fc6c1867ca17b83a6d65f9e41cde99037c0ae28a7574ad3886c` |

Il carico TCP RX ha confermato la prevalenza dei frame grandi nelle prove da 128 MiB. Le prove da 2 MiB con scritture da 64 B applicativi hanno mantenuto l’integrità, con distribuzione MAC fuori dal criterio per la classe piccola. Entrambi i riscontri sono esclusi dal confronto prestazionale. F1 ammette il download. Nel confronto di andata ETH-H e R0, gli istogrammi sono compatibili nelle tre coppie. Una coppia supera il margine del p95 dashboard di circa 6 ms e una supera quello di cadenza TX di 5 frame/s. La prima riduzione provvisoria aveva accoppiato due repliche secondo l’ordine di acquisizione. La review ha ricalcolato il confronto per ID di replica a partire dai lotti originali.

Con lo stesso abbinamento per ID, il p95 dashboard cresce su R1 rispetto a ETH-H di 647, 214 e 501 ms. Due coppie superano il margine di 450,17 ms. Questi sono risultati di andata. Per il verdetto sul driver servono i controlli in ritorno. Il ricalcolo di andata ha SHA-256 `a8da3fbe822e4a0b0ca55fe8e494bbeb2e36a05e3c7fa5a82b9e1db33aafac17`.

## Ritorno e chiusura del banco

La sequenza fisica si è chiusa con R0 → ETH-H → R1 → ETH-H → R0. Durante la prima preparazione del ritorno a ETH-H, due RESET sono avvenuti con il cavo Ethernet male inserito. Il router ha registrato il trasferimento dopo il reinserimento del cavo e il nuovo RESET. I due rientri hanno superato le verifiche di NOR, il soccorso in RAM con 4 MiB integri in ciascun verso e l'avvio da USB. [Estratto fisico](../../../wiki/docs/testing/evidence/rc-int-01/f0/physical.tsv)

In totale sono riusciti **15 trasferimenti RX funzionali e 15 download F1**. I cinque test TCP da 128 MiB confermano la prevalenza dei frame grandi. I cinque test TCP da 2 MiB confermano il digest, con distribuzione MAC fuori dal criterio per la classe piccola. Anche i cinque upload via SSH sono integri. Le classi RX restano fuori dai contrasti prestazionali in base ai riferimenti A/A. Il download conserva tre repliche appaiate per ciascuna permanenza e istogrammi compatibili.

| Contrasto download | CPU sistema per MiB TX, delta mediano | Dashboard p95, delta mediano |
|---|---:|---:|
| ETH-H meno R0, andata | −7,81 ms | −60,34 ms |
| ETH-H meno R0, ritorno | −4,53 ms | +109,79 ms |
| R1 meno ETH-H, andata | −4,38 ms | +500,72 ms |
| R1 meno ETH-H, ritorno | −15,94 ms | +238,70 ms |

Il p95 di queste finestre corrisponde al massimo su 11 campioni. In una replica, tra i due controlli ETH-H variano oltre margine CPU per MiB TX, p95 dashboard, durata e cadenza TX. I due R0 variano per memoria disponibile oltre margine in una replica. I benefici misurati sul TX rimangono inconcludenti. R1 supera il controllo funzionale, con prestazioni RX ancora indeterminate. Il p95 dashboard peggiore nell’andata R1 merita una verifica in una futura campagna. Il verdetto sul pacchetto S1 resta inconcludente per la deriva del riferimento in F2. La resilienza F3 e il comportamento durante un check RAID1 restano pendenti per la combinazione sperimentale. CESA incrementale resta una priorità di qualifica.

Per scelta dell’operatore resta in servizio **R0/S0 con root rev2**. La verifica da una nuova sessione ha confermato il kernel, RAID1 `[UU]` inattivo, zero errori ext4, i quattro job cron e i servizi. Router e listener temporanei sono stati ripuliti. Gli SHA-256 per gli indici privati sono `58b153cf0b862b8362a9ae84bda6c17b25b4350f264700742bad744889c24371` per il confronto TX, `3b925d9bd2b0c678c6b1f0632200948f0ded69a298c0e42bd8f4c1a7e2003f8b` per la consegna G3 e `aeb60b7d0b88141aee9d6238e70accabe4df9dbb7d924b491cb8c7d539ea3705` per lo stato finale del NAS.
