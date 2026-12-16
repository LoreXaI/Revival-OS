# Contratti dal kit preview 2 a Revival OS 1.90

Il confronto riguarda il commit `d633b8b9388d798132407d3263877e02d12adcef` della preview 2 e `15850a19714bd41dd13674e608ebdb58d1ec97c7` di v1.90. Il secondo tag distribuisce sorgenti e strumenti. L’[aggiornamento sul TS-419P+](../../docs/evidence/v1.90/README.md) è qualificato. Il kit generico scaricabile della preview 2 produce ancora immagini della preview 2.

| Area | Risultato e conseguenza |
| --- | --- |
| Build | In kit cambia soltanto build-preview-template.sh. La versione arriva da VERSION tramite build-ext4-root.sh. Usare l’archivio del commit completo e verificare la versione risultante. |
| Provisioning e USB | Invariati gli script di provisioning, assemblaggio GPT, lettura layout e firma. Rimangono validi i controlli dell’adattatore su questi contratti. Ogni bundle resta vincolato alla propria root iniziale e alle proprie chiavi. |
| Aggiornamento e soccorso | Cambiano revival-system-update, usb-release-rescue.c, maintenance-worker e usb-root. Distinguere le impronte delle immagini verificate dalla ricevuta della root scritta. La seconda dipende dal writer e dall’avvio osservato. |
| Dashboard | Cambia il client settings.js. Il broker di gestione resta invariato. Usare il pannello residente per verifica, riavvio e controllo dei servizi. Il Manager non simula una risposta del NAS. |
| Applicazioni e dati | Il gestore dei pacchetti resta invariato. I cambiamenti a RAID, diagnostica, controllo accessi e NFS richiedono riscontri su volumi e servizi dopo il riavvio. |

Per ripetere il confronto da manager/ usare `python tools/audit_release.py v1.90 --repo ..` e `git diff v1.0-rc25-preview.2 v1.90 -- ../kit ../buildroot ../ui`. La classificazione automatica individua percorsi da esaminare. Le differenze fuori elenco vanno lette insieme alle dipendenze indirette.

Il percorso da sorgenti esatti è distinto dall’assemblaggio standard. Per quest’ultimo occorrono un template generico coerente, gli input della stessa versione, il manifest e le verifiche di pubblicazione. Non sostituire il commit dentro kit.json. Il catalogo TUF ufficiale resta da attivare.
