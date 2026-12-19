# Prima installazione di Revival da QTS

**Modello del banco** · QNAP TS-419P+, U-Boot originale, flash NOR da 16 MiB. L’inventario iniziale comprende QTS 4.3.3.2784. La programmazione documentata è avvenuta partendo da QTS 4.0.1 build 20130604 ottenuto con il [recupero QNAP](../qnap-vendor/README.md). Altre versioni e altri modelli richiedono una verifica dedicata. L’aggiornamento firmware di QTS accetta i pacchetti previsti da QNAP. Un bundle `.swu` Revival richiede Revival già in funzione.

## Preparare sul PC

1. Registra modello, versione QTS, variante del pannello, ordine delle porte e configurazione di avvio. Conserva privatamente i dati specifici del NAS. Verifica una copia esterna dei dati e della configurazione, il recupero del loader e la disponibilità degli accessi amministrativi. Se mancano queste condizioni, fermati qui.
2. Prepara il [Live CD QNAP verificato](../checksums/README.md) su un PC separato. Per la prova fisica isola il banco dalla rete di produzione e, a NAS spento, estrai e identifica i vassoi. Il recupero del firmware e l’adozione del volume sono operazioni separate.
3. Usa il [Manager](../../wiki/docs/flows/manager.md) o il [kit](../../kit/README.md) appropriato alla versione. Genera l’immagine USB per la capacità effettiva del supporto, con root ext4 su `p1` e stato su `p2`. Verifica GPT, UUID e moduli del kernel in uso. Custodisci separatamente chiavi di firma, chiave amministrativa, identità del dispositivo, vault e copia integrale della USB.
4. Prepara insieme `revival-direct.uImage` e `RootFS1-stock.bin` usando [pack-rescue.py](../../kit/pack-rescue.py). Controlla [identità USB e chiavi fidate](../rescue/README.md) e i checksum dell’assemblaggio. Un template generico richiede il provisioning del proprio NAS.
5. Confronta la tabella MTD e due acquisizioni indipendenti dell’intera NOR nella sessione di lavoro. Se il [preflight offline](../nor-preflight/README.md) fallisce, il modello di riempimento del programmatore è incerto o l’identità della coppia è dubbia, interrompi la procedura.

**Limite degli strumenti pubblici.** La preparazione termina con file e rapporti sul PC. Per la scrittura fisica occorre un procedimento qualificato per la specifica configurazione, con possibilità di rilettura e di recupero. Non trasferire un dump di un altro TS-419P+ sulla propria unità.

## Sequenza verificata sul banco storico

| Fase | Riscontro |
| --- | --- |
| Rientro a QTS | Avvio e accesso amministrativo con vassoi estratti |
| Programmazione mirata | Primi sette blocchi di `mtd1` e intero `mtd2`. U-Boot, ambiente, configurazione NAS, RootFS2 e ultimo blocco di `mtd1` conservati |
| Verifica prima del riavvio | Confronto delle riletture con le regioni previste. La [coppia di manutenzione RC11](../rescue/README.md) è stata identificata nelle due riletture storiche concordi |
| Primo soccorso | Accensione ordinaria senza USB e senza dischi, accesso SSH in RAM e rilevamento dei controller |
| Avvio operativo | Dopo le correzioni al profilo USB, passaggio automatico a Buildroot, root in sola lettura e accesso amministrativo |
| Dati | Identificazione dei due membri RAID1 ext4 prima dell’adozione. L’abilitazione in scrittura è una decisione successiva. [Gestione dei dischi](../../wiki/docs/domains/storage.md) |

Per spostare i supporti usa la sequenza di arresto e controllo descritta nella [guida al primo avvio gestito](../../wiki/docs/flows/first-install.md#primo-avvio-gestito). La conferma di spegnimento include lo smontaggio dei volumi e l’arresto di Linux MD.

Il primo soccorso e la successiva variante RC11 con manutenzione di `p2` appartengono a fasi diverse. La [qualifica della r4](https://github.com/LoreXaI/Revival-OS/blob/v1.91-rc1-r4/docs/evidence/v1.91-rc1/storage-r4.md) riguarda un aggiornamento della root USB. Restano da ripetere sull’insieme esatto di immagini da distribuire il passaggio da QTS, il soccorso, l’avvio USB, l’aggiornamento, il rollback e il ritorno a QTS. [Criteri di rilascio](../../wiki/docs/testing/release.md)
