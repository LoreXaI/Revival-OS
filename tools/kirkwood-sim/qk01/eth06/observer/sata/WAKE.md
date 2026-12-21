# SATA-02 · campionamento SMART dopo stato incerto

Il replay controlla solo i membri 0 e 1. S indica standby, U una lettura incerta e P una risposta di rotazione. La base e7fc907 di revival-storage-health conta S→P. La variante con impronta 56e0b907 recupera S→U→P con conferma iniziale risalente al massimo a 75 secondi, stessa identità e nuova interrogazione positiva. Non usa U per acquisire attributi. La causa block-io dipende dalla differenza fra contatori di lettura o scrittura al passo P. È una correlazione al campionamento, senza identificazione del processo né prova della causa fisica.

## Riproduzione

Dalla cartella tools/kirkwood-sim/qk01 specificare in DATA la cartella contenente i due estratti originali snapshots.json e wake-result.json. Il replay verifica le impronte prima di leggere i dati. Non serve hardware.

    python3 -B -m unittest -v eth06.observer.sata.test_unknown
    python3 -B -m eth06.observer.sata.unknown "$DATA" | cmp - "$DATA/output.json"

I due JSON in ingresso sono due viste della medesima osservazione. L'uscita distingue observed e hypothetical. Il replay di potenza usa soltanto righe con pubblicazione e tempo della sonda coincidenti, senza duplicare la stessa interrogazione. Non prova la simultaneità delle letture. Per il primo disco la sonda passa da 3335 a 3368 s e registra un risveglio. Per il secondo passa da 3335 a 3368 s con U, poi a 3401 s con P, senza registrare il risveglio. Entrambi mostrano una differenza di 12 letture e una nuova acquisizione SMART sul passo P. Tenendo fissi gli ingressi del secondo, il modello della variante registrerebbe un risveglio con causa block-io. Non si stima un guadagno di tempo o il numero di ulteriori letture reali. L'ora della rotazione e la precisa causa della richiesta SMART originaria rimangono ignote.

## Casi ipotetici

I 30 confronti variano cron e termica, età iniziale di 5 o 2200 s o campione assente, I/O al primo passo, al secondo dove presente o assente. Gli ingressi ipotizzati includono timer ATA in finestra, esito positivo se SMART è richiesto, nessun errore o manutenzione e nessuna attività MD. In tutti i 12 casi S→P le decisioni coincidono. In 18 casi S→U→P il contatore passa da 0 a 1. Otto casi già richiedevano una lettura, sei per dato mancante e due per attività a scadenza. Dieci casi aggiungono una richiesta. Le frequenze descrivono il disegno scelto, senza stima della probabilità in esercizio.

Il confronto distingue la precedenza di member_wake alla riga 562 da quella dell'I/O a scadenza alla 574 della base. La termica ha scadenza ordinaria di 210 s e può riprendere attività MD entro 75 s. Nel confronto cron ha scadenza di 1800 s. Il ponte in manutenzione conta il passaggio ma non abilita da solo una richiesta. Restano le condizioni indipendenti già consentite. La prova copre anche età di 75 e 76 s, cambio di membro o chiave, perdita del record, risposta sospesa, esito incerto della seconda interrogazione, mancata estensione con riuso, timer, urgenze e nuovo tentativo dopo 30 s. La funzione outcome rappresenta solo il contributo di questo passaggio all'attributo di protezione, assumendo cache altrimenti valida e assenza di errori precedenti persistenti. Non simula il decodificatore SMART, l'intera politica termica, i lock o la persistenza effettiva dei file. Nessuna calibrazione o promozione.

## Archivio e verifica della curva

Usare la directory assoluta `wiki/docs/testing/evidence/eth06/wake-v1` per DATA. Il [protocollo](wake-protocol.md) precede le due letture. Per il confronto con la [prova ARM926](wake-qk/README.md) eseguire dalla stessa directory qk01 i seguenti controlli.

~~~sh
python3 -B -m unittest eth06.observer.sata.test_wake eth06.observer.sata.test_unknown
python3 -B -m eth06.observer.sata.wake "$DATA/snapshots.json" | cmp - "$DATA/wake-result.json"
cd eth06/observer/sata/wake-qk
sha256sum -c SHA256SUMS
python3 -B verify.py
python3 -B link.py "$DATA/snapshots.json" stock.json | cmp - "$DATA/link.json"
~~~

Per il controllo aggiuntivo della ventola, usare QEMU_ARM (qemu-arm), ROOT (estrazione della p1, con BusyBox e librerie ARM) e POLICY (il file fan-policy.sh della stessa immagine). Le impronte di BusyBox e policy vengono controllate. Da wake-qk eseguire senza ottimizzazioni Python.

~~~sh
python3 -B fan.py . "$POLICY" "$QEMU_ARM" "$ROOT" | cmp - "$DATA/fan.json"
~~~

La prova usa le 56 coppie termiche di ciascuno dei due avvii di riferimento e finale, la curva predefinita, SoC a 36 °C, PIC normale, livello iniziale medium. Il replay rappresenta un controllore che consuma ciascun campione una volta. Con la coppia indisponibile la richiesta è full. A 3401 s in early il ramo originale resta privo della coppia, quello sperimentale richiede high ma conserva full in attesa. Un vettore indipendente verifica la riduzione dopo 60 secondi e il ritorno immediato a full su ingresso mancante. Non sono emulati la consegna al PIC, il regime meccanico o letture intermedie della curva. Un esito logico in QEMU non permette di dedurre che il controllore fisico abbia consumato la stessa pubblicazione.
