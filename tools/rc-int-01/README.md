# RC-INT-01 v2 · integrazione per TS-419P+

**r5.** Vedere la [procedura H3 e S1](r5.md). Il piano v2 sotto rimane il riferimento storico.

**Proposta sperimentale per 1.91.** La [scheda di qualifica](../../wiki/docs/testing/rc-int-01.md) distingue ciò che è riprodotto offline dai controlli che competono a B sul NAS. Nessuna release, distribuzione o promozione automatica.

| Domanda | Riferimento |
|---|---|
| Che cosa cambia rispetto al codice della candidata? | [Distinta A](series.md) e [ricostruzione delle root](root/README.md) |
| Che cosa misurare per scegliere R1? | [Ethernet e NAPI](ethernet/README.md) e [piano originale](ethernet/bench/plan.py) |
| Quali coppie si possono provare? | [Configurazioni, moduli, wrapper e ritorno](kernel/README.md) |
| Dove si attiva S1? | [Installazione privata](../../buildroot/full-system/samba-s1/install.py) e [selettore Samba](../../buildroot/full-system/revival-smb-read-only) |
| Come riprodurre le prove? | [Qualifica ARM926](qualification/README.md), [QK-01](root/README.md#qk-01) e [riconciliazione](root/qk-results.json) |
| Dove sono i limiti dell'offload? | [Casi di errore](xor/README.md) e [futura prova RAID5](xor-loop.md) |

## Ordine e dipendenze

La candidata `71e1978` conserva la successione r4 `8e196b6` → recupero volumi `ea61388` → rinvio termico `22def70` → avanzamento `ebcf659` → dashboard `71e1978`. La p1 fisica in servizio deve essere riletta. Non usare il passaggio da r4+C2+C0 come effetto netto di C0. Cambiano anche root, gestione storage e avvii periodici.

| Commit | Destinazione proposta | Annullamento e criterio |
|---|---|---|
| `088e22e` | Profili reversibili Ethernet. R0 come controllo, ETH-H come correzione, R1 come opzione | Applicare le patch dal manifesto su sorgenti puliti. Per ogni passaggio accertare l'hash del driver. H richiede stabilità, R1 beneficio ripetibile rispetto a H |
| `e3e8fdf`, `1586f22`, `535c033` | Strumenti di laboratorio e verifiche. La prima p1 senza riconciliazione cron è scartata | Ricostruire solo con la correzione di `8d1e28a`. Mai installare il simulatore o lo staging minimale |
| `eca9220` da `fc6ddb3` di B | S1 sperimentale, dipendente dall'ABI Samba 4.22.11 e dal percorso CESA privato | Smontare la selezione a servizio fermo con s1-disable, riavviare il servizio e verificare eseguibile e provider. Tornare alla p1 storica con la procedura firmata se necessario |
| `8d1e28a` | Composizione rev2, quattro azioni cron e controllo del pacchetto | Riscontro con le ricette della candidata. Rientro con la coppia concordata, p2 e GPT protette |
| `9da1a42` e prove successive | Evidenze indipendenti, controlli negativi e piani per il banco | Archiviare anche in caso di esito fisico negativo. Nessun cambio a SATA o alle riserve K5 e SIM-07 |

La serie Ethernet si seleziona in laboratorio, senza modificare la serie Linux ordinaria di chi compila la preview. Il ramo non elegge un vincitore. La review dovrà scegliere il sottoinsieme provato e portarlo nella ricetta di destinazione con le evidenze e le esclusioni. Se cambia il binario serve una verifica mirata.

## Piano che A sottopone a B

| Avvio | Root e profilo | Obiettivo | Dopo |
|---|---|---|---|
| Servizio confermato da B | r4+C2+C0, p1 e S0 da leggere | Salute, baseline operativa e rientro. Convalida della p1, p2, spazio e bundle. Nessuna inferenza di prestazione | R0 |
| 1 · R0 | p1 rev2, S0 iniziale | A/A e soglie prima delle alternative, F1 RX, TX, misto, intermittente e taglie, F2 S0/S1 poi S0 | ETH-H |
| 2 · ETH-H | stessa p1, S0 | Sole guardie, identici carichi F1 | R1 |
| 3 · R1 | stessa p1, S0 | Confronto allocatore, digest e CPU per frame RX e per MiB per verso | ETH-H |
| 4 · ETH-H | stessa p1, S0 | Conferma a ordine inverso | R0 |
| 5 · R0 | stessa p1, S0 | Deriva della baseline e scelta condizionata | Scelta o rientro |
| 0 o 1 cambio aggiuntivo | driver scelto, S0/S1 | F2 se manca un confronto equivalente. F3 resilienza e controllo pacchetto | Rientro concordato da B |

Sono cinque cambi di kernel per la sequenza simmetrica partendo dal servizio, più eventuale scelta diversa da R0 e rientro. Non corrispondono a un conteggio di RESET. Ogni cambio NOR richiede controllo del percorso vendor e dell'intervento manuale col responsabile del banco. Prima di ogni scrittura, verifica locale del deposito, doppia lettura, mappa e regione protetta. Dopo, doppia rilettura e avvio RAM con impronta e prova digest in entrambi i versi prima del rientro con supporti. S0/S1 è una transizione del solo servizio. Niente array di prova su dischi di produzione.

Acquisire e congelare dati A/A su R0 prima delle alternative. Sei coppie per classe definiscono la ripetibilità empirica su R0. Il [metodo B](https://github.com/LoreXaI/Revival-OS/tree/2585177c3138561cf1ae0c77b980ac81a8328055/tools/rc-int-01/bench) conserva i profili, gli ordini e gli arresti. I tempi e le misure fisiche saranno quelli dei lotti chiusi. Attribuire il provider solo alle prove che lo osservano, con risultati ignoti nelle finestre senza sonde. Sospendere su integrità, deriva fuori soglia, anomalie di memoria, IRQ, DMA, storage, rete o servizi. Un percorso abbreviato richiede accordo esplicito e non permette di promuovere R1 sulla sola salita.

I [digest dei kernel](kernel/result.json) e la distinta privata vincolano gli artefatti. L'immagine X1 resta nel percorso di prova autonomo X0/X1. Nessuna transizione XOR in questa finestra. Per il futuro banco serviranno anche supporto loop e prova di esecuzione sul provider.


## Piano congelato G2/rev2

La [review indipendente](ethernet/evidence/bench-review.json) riguarda il codice di banco a 8e4de41, identico sotto tools/rc-int-01/bench al commit B 2585177. I piani condividono 284 posizioni, comprese 144 finestre A/A, 90 F1 e 50 posizioni Samba sul primo R0. F3 aggiunge cinque posizioni. Su ETH-H o R1 si aggiungono anche 50 posizioni Samba. Si arriva a **289 o 339** posizioni, rispettivamente 3 h 20 min 51 s o 4 h 03 min 21 s di carichi fissi e assestamento. Le durate escludono PUT variabili, diagnostica, interventi, recuperi e transizioni.

La policy comune ha SHA-256 `575e128685d7d62a96ca43a26a9b8f642291141fa2aa44ba442389c308a2b232`. Applicare le guardie preregistrate, inclusa quella a 5 500 IRQ/s. Conservare interruzioni e telemetria mancante. Per F2 l'ordine è 01, 10, 10, 01. F3 con manutenzione richiede un turno compatibile. Le soglie empiriche da A/A, i dati fisici e il verdetto di promozione restano da acquisire. Se si cambia un artefatto dopo il congelamento occorrono nuova identità e prove mirate.
