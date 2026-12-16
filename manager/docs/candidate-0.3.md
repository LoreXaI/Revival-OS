# Manager 0.3.0 · Candidato di sviluppo

I download della [0.2.0](https://github.com/LoreXaI/Revival-OS/releases/tag/manager-v0.2.0) rimangono invariati. Le nuove funzioni richiedono il candidato. La qualifica del firmware sul TS-419P+ resta [documentata separatamente](../../docs/evidence/v1.90/README.md).

## Operazioni da PC verso Revival

1. Apri **Aggiungi NAS**. Confronta modello e indirizzo con l’etichetta e il router. Salva il modello TS-419P+ con sistema **Revival**. Disattiva **Offline** e **Catalogo di prova**. Il Manager usa il listener HTTPS sulla porta 8443.
2. Dalla dashboard già identificata esporta il certificato pubblico del server in formato PEM. Confronta l’impronta SHA-256 con quella ottenuta da una fonte indipendente e attendibile. Non selezionare la chiave privata. Se il certificato cambia, verifica prima il motivo. Il client richiede esattamente il certificato selezionato e ne controlla la validità prima del login.
3. In **Pacchetti** seleziona il certificato e il pacchetto applicativo .swu, fino a 8 MiB. Inserisci l’account amministrativo del NAS, verifica l’indirizzo e autorizza **Invia per verifica**. Controlla nome, versione, ABI e digest. Ferma il servizio e salva i dati. Per **Installa pacchetto** servono una nuova autenticazione e conferma. Il Manager ripete l’ispezione e blocca l’installazione se il file o la risposta sono cambiati. Controlla servizio e dati dalla dashboard.
4. In **Aggiornamenti** seleziona il certificato e usa **Leggi stato**. Se il sistema è disponibile e lo spazio è sufficiente, seleziona il bundle di sistema firmato per quel NAS. Autorizza **Invia per verifica**. Il Manager controlla l’avanzamento confermato dal NAS per ciascun blocco. Attendi lo stato `ready` e verifica eventuali impedimenti nella dashboard. Solo nella dashboard puoi disporre il riavvio in manutenzione. Non usare questa funzione su QTS.
5. Se l’invio si interrompe, controlla prima lo stato residente e l’eventuale preparazione incompleta in dashboard. Evita tentativi ripetuti. Il Manager non ripete automaticamente operazioni remote. Per il ritorno alla versione precedente segui la [guida al recupero](../../wiki/docs/flows/update-recovery.md).

![Pacchetti sul NAS con inventario dimostrativo](screenshots/resident.png)

L’immagine usa un inventario di esempio. Le prove degli endpoint usano un server HTTPS locale con certificati temporanei. Non è stata inviata alcuna modifica a un NAS operativo per queste prove.

## Prove sulla revisione 02eca8e

| Ambito | Evidenza | Limite |
| --- | --- | --- |
| [Desktop](https://github.com/LoreXaI/Revival-OS/actions/runs/49701184690) | Ubuntu 137 superati e 4 esclusi. Windows 125 superati e 16 esclusi. Installazione e rimozione dell’EXE su Windows Server 2025 | Le esclusioni dipendono da piattaforma e disponibilità del kit |
| [WSL 2](https://github.com/LoreXaI/Revival-OS/actions/runs/49701251327) | Importazione di Ubuntu, compilazione dello strumento DTC compatibile, assemblaggio e aggiornamento firmato con identità sintetica | WSL 2 disponibile sul runner. Abilitazione e riavvio su un PC privo di WSL restano separati |
| [Disco virtuale](https://github.com/LoreXaI/Revival-OS/actions/runs/49701258294) | Backup, scrittura nativa, flush e rilettura su VHDX temporaneo da 64 MiB | [Comando di laboratorio](windows.md#scrittura-usb-sperimentale) per USB dedicata e vuota. Nessuna prova del trasporto USB fisico |
| [Authenticode](https://github.com/LoreXaI/Revival-OS/actions/runs/49701254900) | Firma di programma e installer, rifiuto delle copie alterate e avvio nativo | Certificati effimeri di laboratorio. [Code signing policy](code-signing.md) |
| [Distribuzione TUF](adr/tuf-publication.md) | Test con ruoli distinti, doppio backup, recupero, rotazione e ritiro | L’inclusione della prima radice pubblica richiede una nuova build approvata. Il catalogo di produzione resta disattivato |

La suite locale sulla revisione integrata ha superato 141 test con gli archivi reali. Con la prova aggiuntiva della copia cifrata fra filesystem il totale è di 142 test superati. Il revisore ha rieseguito separatamente i 93 test originali della 0.2.0 senza esclusioni. Ha inoltre controllato falsi certificati, cambi di pacchetto, copie danneggiate, validità delle firme precedenti e nuove e supporti contenenti dati.
