# ALIGN‑01 · Conviene restringere la finestra SMB?

**Mantenere i limiti Samba e le protezioni della candidata.** Con smbclient si può ridurre la profondità da due READ a una senza toccare il NAS. Una READ protetta da 8 MiB conserva però il proprio costo di produzione e il client continua a consegnare a blocchi. La distinzione fra taglia, finestra, crediti e ordine è il risultato trasferibile. I tempi del modello restano ipotesi.

Base del simulatore [2603869b](https://github.com/LoreXaI/Revival-OS/tree/2603869b), candidata [48dbb568](https://github.com/LoreXaI/Revival-OS/blob/48dbb568/wiki/docs/testing/grow512-191.md), Linux 6.12.119 H3 GROW512, MD128. Analisi retrospettiva e offline. Nessun nuovo trasferimento. Per i sorgenti del percorso cifrato, i tempi delle callback e la provenienza delle prove vedere [PIPELINE‑01](../pipeline01/SERVICES.md).

## Prima verifica sui dati già disponibili

1. **ETH‑06 F6 su Feroceon H3/P4**, 49 MiB in RAM, CCM, 12 GET distinti. I [quattro riferimenti](../../../wiki/docs/testing/evidence/eth06/live-92-v1/physical.json), [cinque controlli](../../../wiki/docs/testing/evidence/eth06/physical-94-v1/extras.json) e [tre GET igb](../../../wiki/docs/testing/evidence/eth06/physical-94-v1/igb.json) coincidono con il calcolo di numero READ, picco pendenti e minimo crediti. A 8 e 1 MiB la finestra ordinaria dà rispettivamente 7/2 e 49/16, con minimo comune 7.936. La finestra pari alla taglia dà picco 1 e minimi 8.064/8.176. Nel confronto storico a profondità 1 il vantaggio della taglia piccola cambia segno invertendo l'ordine.
2. **SIM‑07B**, [dieci GET ARM926](../../../wiki/docs/testing/evidence/eth06/f6-86-v1/smb.json) ricontrollati tramite [geometry.delivery](../sim07b/geometry.py). Coincidono numero di richieste e profondità. Con 960 e 1.920 KiB la finestra predefinita ammette 18 e 9 blocchi, cioè fino a 16,875 MiB. Il guest verifica la geometria. Le durate del guest restano escluse dalla previsione fisica.
3. **PIPELINE‑01 su RC2**, [dati client](../../../wiki/docs/testing/evidence/pipeline-01/v1/services.json) da 264 MiB caldi. Ogni 16 MiB l'intervallo mediano al primo traguardo è 1.193,32 ms con firma e 1.017,49 con cifratura. Al nono MiB scende a 79,16 e 79,15. La frequenza è compatibile con blocchi da 8 MiB. In queste due dosi mancano dimensioni sul filo, profondità e crediti. Sono 17 attese lunghe compreso l'avvio. Nessuna evidenza le attribuisce al reclaim TX, al solo server o al solo ricevitore.

## Che cosa controlla iosize

Nel [client 4.23.6](https://github.com/samba-team/samba/blob/samba-4.23.6/source3/client/client.c#L5514-L5557) il vecchio limite di iosize su connessioni cifrate riguarda SMB1. In SMB3 [cli_pull](https://github.com/samba-team/samba/blob/samba-4.23.6/source3/libsmb/clireadwrite.c#L367-L541) usa il MaxRead negoziato allineato alla pagina. Le posizioni sono il rapporto arrotondato in alto fra iosize e tale taglia, da 1 a 256. Zero richiede 16 MiB. Il [budget di ogni invio](https://github.com/samba-team/samba/blob/samba-4.23.6/libcli/smb/smbXcli_base.c#L3097-L3116) con LARGE_MTU è al più 64 KiB per credito disponibile. Senza questa capacità il limite è 64 KiB. Zero crediti sospende l'invio. Un blocco può richiedere più invii. La consegna ordinata aspetta il completamento del blocco salvo lettura corta.

| Ipotesi su 264 MiB, MaxRead effettivo 8 MiB | READ | Picco READ | Consegne complete |
|---|---:|---:|---:|
| Default, 8.192 crediti | 33 | 2 | 33 |
| iosize 65.536 byte, stessi crediti | 33 | 1 | 33 |
| Default, 16 crediti ritornati a ogni completamento | 264 | 1 | 33 |
| Limite teorico senza LARGE_MTU e MaxRead invariato | 4.224 | 2 | 33 |

L'ultima combinazione forza il limite in isolamento. La negoziazione reale può ridurre anche MaxRead. La disponibilità 8.192 è il riferimento di F6. Non si presume costante nei client reali. Il carico logico pendente non equivale alla memoria allocata sul NAS o ai byte già affidati a TCP.

## Sensibilità, ordine e coda

[Il modello](smb.py) usa una produzione seriale, collegamento FIFO da 110 MiB/s, 0,15 ms per invio, 0,2 ms di ritardo di risposta e 0,3 ms/MiB di copia locale. Restituisce i crediti addebitati alla callback. I tempi di processo RC2 di 20.020 e 8.580 ms su 264 MiB sono **scale** della produzione. Il fisso aggiunto è una perturbazione ipotetica. La CPU del worker può già includere costi fissi. Mancano lavoro kernel fuori processo, ritardi del motore crittografico, variazioni di servizio, concorrenza esterna e riordino. Nessuna stima di cicli eliminabili. L'integrità e la sincronizzazione del traffico reale non sono oggetto di questo modello.

| Scenario | Firma MiB/s e massimo ms | Cifratura MiB/s e massimo ms | Esposizione KiB |
|---|---:|---:|---:|
| 8 MiB, predefinita | 13,134 / 682,14 | 30,484 / 335,48 | 16.384 |
| 8 MiB, una posizione | 11,728 / 682,14 | 23,847 / 335,48 | 8.192 |
| 1 MiB, due posizioni | 13,154 / 85,57 | 30,594 / 42,24 | 2.048 |
| 1 MiB, predefinita | 13,154 / 85,57 | 30,594 / 42,24 | 16.384 |

Il modello di base manca persino la prima attesa rappresentativa del cifrato. Per controprova si limita il prefisso che il trasporto può far avanzare mentre lo stesso produttore prepara la seconda risposta già richiesta. Al termine riprende il drenaggio. Con prefisso 256 KiB i primi due intervalli diventano 1.286,69 / 72,73 ms firmati e 593,36 / 72,73 ms cifrati. Il confronto riguarda consegne di blocchi interi mentre RC2 cronometra la pipe per MiB. Si ottiene alternanza senza barriera esplicita sul client, ma la durata cifrata resta largamente sottostimata. Il prefisso è un controllo del modello, non una misura del buffer del NAS.

La frontiera conserva le righe non dominate per banda, p99, massimo, payload impegnato, invii e costo sintetico per MiB. La griglia di 14 scelte per protezione include 256 KiB, 1, 2, 4 e 8 MiB. A taglia 1 MiB, due posizioni nella base conservano la banda di sedici. Su 24 combinazioni di costo fisso, ritardo, copia e serializzazione, la mediana della differenza rimane zero ma la peggiore perdita raggiunge 1,98% firmato e 41,16% cifrato. Rispetto alla situazione da 8 MiB predefinita la variazione cambia segno. Restano aperti i precedenti [timeout sotto contesa](https://github.com/LoreXaI/Revival-OS/blob/48dbb568/docs/evidence/v1.91-rc1/smb-server-qualification.md). Nessuna scelta universale.

## Intervento minimo e confini

* **Solo per isolare il meccanismo** confrontare nella stessa applicazione `iosize 0` e `iosize 65536` a MaxRead attestato 8 MiB, in entrambi gli ordini. Confermare invii, ricezioni, crediti e ordine delle consegne. Conservare firma, cifratura, digest, dimensioni e stato cache. Se le due taglie effettive coincidono ma la doppia cadenza si riduce col picco 2→1, approfondire la sovrapposizione con la preparazione del messaggio. Confrontare anche il tempo per ogni 8 MiB completi, includendo il primo. Se il picco non cambia la prova non distingue le cause.
* **NAS**. L'eventuale controllo separato di `smb2 max read` è globale, nel [modello Samba](https://github.com/LoreXaI/Revival-OS/blob/48dbb568/buildroot/full-system/smb-read-only.conf), con [rendering della policy](https://github.com/LoreXaI/Revival-OS/blob/48dbb568/buildroot/full-system/config/data-policy.sh#L76-L112) e [verifica e pubblicazione](https://github.com/LoreXaI/Revival-OS/blob/48dbb568/buildroot/full-system/revival-smb-read-only#L169-L197). Cambia la negoziazione futura. Il candidato resta invariato. Un confronto isolato a 1 MiB richiede una nuova negoziazione. Evitare di modificare contemporaneamente AIO, crediti o profili crittografici.
* **Manager**. [device/discovery.py](https://github.com/LoreXaI/Revival-OS/blob/48dbb568/manager/src/revival_manager/device/discovery.py#L5-L36) riconosce il servizio mDNS, senza trasporto GET SMB. Nessun punto attivo per imporre iosize. Un eventuale trasferimento gestito dovrebbe scegliere la finestra quando apre la propria sessione. Il mount Linux CIFS, Windows e macOS hanno regolazione indipendente. In RC2 il tentativo CIFS non ha prodotto una copia validata. Nessun risultato smbclient giustifica un'impostazione di sistema per questi client.

## Replay

Da `tools/kirkwood-sim` eseguire `python3 -B -m unittest align01.test_smb` e `python3 -B -m align01.smb`. Il JSON riporta le impronte delle fonti. Le tabelle physical sono READ, picco, minimo crediti. Le righe arm926 contengono limite, finestra, READ, picco e KiB esposti. Gli indici frontier partono da zero. Le coppie cases sono banda e massimo, in ordine 8 MiB default, 8 MiB QD1, 1 MiB QD2, 1 MiB default. I prefissi drain valgono 0, 256, 4.096 e 8.192 KiB. La sensibilità qd2_delta_pct riporta minimo, mediana e massimo del guadagno percentuale del profilo 1 MiB QD2 sulle alternative indicate come limite/finestra in KiB.
