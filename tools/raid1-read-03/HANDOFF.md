# RAID1-READ-03 · Consegna del pacchetto sperimentale

Per A e B. Solo laboratorio offline. Nessuna firma, installazione, autorizzazione al banco o dipendenza dalle immagini Ethernet.

## Scopo e prerequisiti

Un kernel diagnostico Kirkwood ospita REF disarmato, GROW512 e ADAPTIVE sullo stesso avvio. Rimane disponibile il controllo GROW1024. La sola differenza prevista del firmware è la uImage. Il rientro usa la coppia H3 ordinaria di consolidamento 96, con la p1 SMART-FINAL-01 combined-8 mantenuta in entrambi i versi. Sono escluse le precedenti coppie TX-RA e unificata RX, con basi USB o moduli differenti.

Confermare sullo stato effettivo le impronte di seguito prima di scegliere la coppia. Una p1 successiva richiede la riconciliazione del manifesto e dei moduli. La revisione del solo numero di versione non distingue le immagini.

| Componente | SHA256 |
| --- | --- |
| p1 combined-8 | `464d73db847e8dc7cf052d7cfb195f2ac49827eff6c28b15b79bf20a881fdd4a` |
| Manifesto p1.json | `57705fb9cb666ac8685d0c02a26f2ca5d3d94c742a1c18d054b8edac48005414` |
| H3 ordinaria, SHA256SUMS di rientro | `ec53dde349cdddf75a1e0826d65916186d1b6cc6eeeba1ae9cee4a63dda08f87` |
| RootFS1 | `217a04359f43607524f885fec439ab102dbcc9854ce5780844b66fe95ff0a86b` |
| H3 ordinaria, /sys/kernel/notes | `ae6beb31593c8e28ee77e7e9f441b43fd9e8e940843311ce8b42c92577f722be` |

## Riproduzione

Usare un checkout dello sviluppo con i due script in tools/raid1-read-03 e gli archivi privati di laboratorio. R indica il checkout, L la radice privata out/lab-results, SIM il checkout di experimental/kirkwood-sim e OUT una nuova directory privata vuota. I due alberi compilati con build.sh devono conservare original.c e src/mm/readahead.c. Non viene invocato alcun compilatore dal confezionamento.

```sh
set -eu
umask 077
T="$R/tools/raid1-read-03"
C="$L/raid1-read-03/c/kernel"
nice -n 19 python3 -B "$T/package.py" "$R" "$L" "$C/target" "$C/replica" "$OUT/kit"
nice -n 19 python3 -B "$T/package.py" "$R" "$L" "$C/replica" "$C/target" "$OUT/repeat"
nice -n 19 python3 -B "$T/verify_pack.py" "$R" "$L" "$SIM" "$OUT/kit" "$OUT/repeat" > "$OUT/audit.json"
sha256sum "$OUT/kit/diag.json" "$OUT/audit.json"
```

La ricetta riusa kernel/hr-softirq-01/package.py e verifica gli strumenti originali per impronta. Controlla la configurazione, i simboli esportati, gli oggetti sensibili e tutti i 50 moduli H3. Verifica anche le dipendenze e il contenuto dei 49 moduli di p1, 48 comuni più algif_skcipher. Dei 25 moduli di soccorso i 12 anteriori al passaggio alla USB coincidono con H3. I tre scarti storici di MD, RAID1 e CESA sono confinati al soccorso. L'assenza di MODVERSIONS richiede che A controlli anche l'assenza di modifiche alle strutture condivise nel delta di sorgente. Il pacchetto identifica le varianti con le note ELF, con la stringa U-Boot e con /proc/revival_ra.

La ricostruzione H3, la finestra di decompressione, i limiti NOR, le due CRC e la posizione esatta del DTB sono verificati prima dell'uso. Il secondo controllo confronta i sette file dei due kit, verifica separatamente l'intestazione, il corpo e il ritorno, rifiuta mutazioni e applica il simulatore diagv3/rebase in entrambe le direzioni. Il modello tratta p1 come impronta invariata, le regioni protette come sentinelle e il passaggio vendor come blocchi sintetici. Le interruzioni comprendono cancellazione, scrittura a metà e completamento dei singoli blocchi. Il risultato riguarda i file e la decisione di ammissione simulata. Non certifica la scrittura o il riavvio del dispositivo.

## Consegna ad A e B

1. A replica la coppia dai due alberi e riconcilia diag.json, p1, DTB, note kernel e note dei moduli MD. B dispone del rientro H3 indipendente e ne verifica la disponibilità prima di qualsiasi transizione.
2. Il percorso storico TFTP vendor sovrascrive anche RootFS1. Il suo contenuto identico a destinazione richiede comunque il ripristino dei 36 blocchi mtd2 oltre ai sette del prefisso mtd1. L'ultimo blocco mtd1 e le altre regioni restano protetti. Nessuna scrittura USB prevista. Non assumere l'esistenza di un writer mtd1 esclusivo. H3 ordinaria è priva di MTD e kexec.
3. B verifica con il proprio modello autorizzato la convenzione di riempimento del prefisso prima di confrontare le due riletture. I campi forward_prefix e return_prefix usano ff. Per il percorso QTS con riempimento 00 usare esclusivamente prefix_00.forward o prefix_00.return. Verificare anche la regione RootFS1 integrale e l'invarianza esterna all'intervento. Dopo interruzione, tornare al soccorso se non sono confermati l'intero stato previsto e il completamento.
4. Ad avvio diagnostico attestare le note, la p1 e il caricamento dei moduli previsti, poi REF e MD128. Il controllo è esclusivo e riservato. Usare un unico titolare dell'interfaccia, una sola fixture su ext4 md0 e il percorso di rilascio del controllore. Tenere distinti il drenaggio degli invii del readahead e il completamento delle letture. Prima di confrontare varianti verificare le condizioni di cache e le aperture del file. Separare le misure sulle soglie di 16 e 117 MiB dalla conferma di crescita sull'intera dose.
5. Conclusi i test rientrare alla coppia H3 attestata. Verificare note ordinarie, assenza del controllo RA, p1 immutata, servizi, array, stato SMART e segnalazioni BBL con le verifiche di B. Nessun recupero di un vecchio stato del turno SMART.

## Edizione su combined-8

Directory privata relativa a L, `raid1-read-03/c/kit4`. La verifica usa il checkout di questo ramo per R nei comandi di confezionamento. Gli output di laboratorio precedenti hanno una diversa politica di memoria. Non usare draft-1.

| Oggetto | SHA-256 |
| --- | --- |
| kit/diag.json | `865bcfd62d9b1d5141030f2c725bb9f6d855d63ddb12f3551404fa39a3433d82` |
| Manifesto forward | `d4018eef5d7da94d55a2e280cbea3ce65d42ac935290512ffef84feb2490732c` |
| Note diagnostiche | `745c83f61f0d7b9ed44e0d8d29f532850ae49fd51bc216502218357e4c1424b1` |
| audit.json | `500412b1d474a3cdb8518c5f128762862cc1b580d8c79bf06715a81ffe2ff8c6` |
| Controllore ARM keeper1/hold | `d702c28799cdeb04e64d6c0f4fed74ea19698d76f84825f38eae770b38285cb3` |

## Interfaccia diagnostica per A e B

Attestare boot, moduli, volume, identità dell'inode e contenuto della fixture attraverso il custode esterno. Fornire al processo isolato hold il file di prova già aperto in lettura su FD 3, stdin dedicato e stdout drenato. Nessun percorso in ingresso. Richiede CAP_SYS_ADMIN. L'unico argomento è 0 per REF, 1 per GROW1024, 3 per GROW512 oppure 4 per ADAPTIVE. Il custode apre /proc/revival_ra esclusivamente in lettura e scrittura. La vecchia risposta corta non basta ad ammettere il nuovo kit.

L'uscita RA3 contiene venti u32 nativi. Nell'ordine sono versione 3, modo, visite, concessioni, primo indice, rifiuti, conflitto BDI, altra apertura, ultimo indice, passi da 256 KiB, riprese brevi, salti validi, memoria, contesa, MD, tetto ADAPTIVE, sincrone, inattese, altri rifiuti, massima distanza positiva fra due concessioni. Unità in pagine da 4 KiB per gli indici assoluti e in KiB per il tetto. I primi otto campi restano leggibili con 32 byte. Il limite vale solo in modo 4. In modo zero i contatori possono essere quelli dell'ultima prova, ignorarli.

Il protocollo usa byte singoli senza terminatore. Attendere la risposta di stato iniziale a zero e quella col modo scelto. Inviare `?` ai bordi stabiliti. In modo 4 soltanto, `1`, `2`, `5` impostano 128, 256 o 512 KiB. La prima opzione sospende la crescita lasciando il readahead nativo. Il limite più basso drena gli invii pendenti. Il titolare non deve duplicare i descrittori né avviare figli. Chiudere con `Q`, attendere lo zero e il secondo zero da riapertura, poi l'uscita 0. EOF o byte errato fanno ritirare il controllo con esito anomalo. L'allarme locale di 120 secondi e la terminazione lasciano il rilascio al kernel. Verificare di nuovo lo zero, gli I/O e i lettori. Un arresto non ritira i dati già inviati. Le prove keeper ed edge coprono EOF, byte errato, cambio di tetto e SIGKILL. La scadenza reale e il rientro di un dispositivo bloccato non sono stati cronometrati.

Sul banco usare un file sacrificabile già ammesso da B. Verificare il digest fuori dalla finestra prestazionale. Correlare la posizione assoluta dell'ultimo grant con l'offset di partenza e con l'ultimo byte utile. Una lettura tardiva può confermare l'attivazione, senza provare la durata nel tratto mancante. In presenza di altre aperture registrare la contesa e separare la prova dal singolo flusso. Il pin del primo lettore rimane fino al disarmo. Dopo riapertura del file da parte di NFSD la crescita può restare assente fino alla dose successiva. Tornare a REF prima di cambiare il BDI e rinnovare le aperture per ciascuna dose.
