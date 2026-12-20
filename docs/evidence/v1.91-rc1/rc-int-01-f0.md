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
