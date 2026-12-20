# K5 · Selezione CESA a parità di READ SMB

Tre GET completi da 16 MiB confermano che sul TS-419P+ il listener temporaneo può cambiare il provider di AES-128-CCM mantenendo lo stesso READ da 120 KiB. I binari `smbd`, GnuTLS e Nettle hanno le impronte della r4. Entrambi i bracci caricano le stesse librerie. Il worker software ha le variabili CESA assenti. Nel braccio hardware il solo listener isolato riceve `REVIVAL_CCM_LAB=afalg`. La build verificata apre i driver nominativi `mv-ecb-aes` e `mv-cbc-aes`. Samba ha negoziato SMB 3.1.1 con CCM e firma obbligatorie. Il NAS usa C2+C0, RX/TX 250/0 µs e RAID1 inattivo. [Generatore GnuTLS](../../../cesa/smb-ccm-transform-lab/prepare.py) · [Audit degli artefatti C2](tools/smb-datapath/provider/c2.md)

| READ | Configurazione del worker | Messaggi dati osservati | Esito sui dati |
|---|---|---|---|
| 120 KiB | Software | 136 × 122.960 B e 1 × 65.616 B | Nettle, da binario ed ambiente del worker |
| 120 KiB | AF_ALG | 136 × 122.960 B e 1 × 65.616 B | CESA, 137 successi corrispondenti e zero fallback dati |
| 128 KiB | AF_ALG | 128 × 131.152 B | Nettle per tutti i READ pieni, 128 fallback per dimensione |

Il relay ha contato le lunghezze dei transform e inoltrato i frame invariati. Ogni file è stato verificato dal client con SHA-256. A 128 KiB il backend ha continuato a lavorare su messaggi di controllo di dimensioni inferiori. Gli IRQ CESA aggregati comprendono quindi anche operazioni associate a una sessione i cui READ pieni sono andati in software. I conteggi per direzione impediscono di attribuire un evento `shape-fallback` a una risposta dati se la stessa dimensione può appartenere al verso opposto.

Il preflight comprende sei tentativi. Due si sono fermati quando l'osservatore non è riuscito a identificare il worker durante il GET. Uno dei rilanci ha confermato il solo braccio software a 120 KiB prima dell'interruzione. Nell'ultima esecuzione il relay ha atteso la verifica del worker prima di inoltrare il primo frame dati grande. Questo passaggio ha esclusivamente finalità di attribuzione. La durata del relay, della traccia e della verifica del worker resta fuori dalle misure di prestazione. Dopo i tentativi il servizio ordinario e il database di produzione sono rimasti operativi, con pulizia verificata delle risorse di banco.

Le prove a 120 KiB isolano la selezione del provider. Il confronto storico fra 120 e 128 KiB variava insieme dimensione e percorso. Per attribuirne l'intero divario e stimare il risparmio di CPU servono le finestre appaiate e il confronto a byte utili uguali. [Test del riduttore](tools/smb-datapath/provider/test_counterproof.py) · [Confronto storico](smb-k5-physical.md#replica-bilanciata-a-nfs-libero)
